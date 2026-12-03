import secrets

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

STATUS = [
    ('awaiting', 'Awaiting Payment'),
    ('placed', 'Placed'),
    ('preparing', 'Preparing'),
    ('prepared', 'Prepared'),
    ('packed', 'Packed'),
    ('out_for_delivery', 'Out for Delivery'),
    ('delivered', 'Delivered'),
]

# status -> (group xml id allowed to move INTO this status, notify group)
TRANSITIONS = {
    'preparing': ('sskk_kitchen.group_sskk_kitchen', ['placed']),
    'prepared': ('sskk_kitchen.group_sskk_kitchen', ['preparing']),
    'packed': ('sskk_kitchen.group_sskk_packing', ['prepared']),
    'out_for_delivery': ('sskk_kitchen.group_sskk_delivery', ['packed']),
    'delivered': ('sskk_kitchen.group_sskk_delivery', ['out_for_delivery']),
}


class SskkOrder(models.Model):
    _name = 'sskk.order'
    _description = 'SSKK Customer Order'
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(string='Order ID', readonly=True, copy=False, default='New')
    access_token = fields.Char(copy=False, default=lambda self: secrets.token_urlsafe(16))

    customer_name = fields.Char(string='Customer Name', required=True, groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_delivery,sskk_kitchen.group_sskk_admin')
    customer_phone = fields.Char(string='Phone (10 digits)', required=True, groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_delivery,sskk_kitchen.group_sskk_admin')
    customer_address = fields.Text(string='Delivery Address', required=True, groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_delivery,sskk_kitchen.group_sskk_admin')

    line_ids = fields.One2many('sskk.order.line', 'order_id', string='Items')
    sub_total = fields.Float(digits=(16, 2), groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_admin')
    tax_amount = fields.Float(string='Tax (GST)', digits=(16, 2), groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_admin')
    delivery_charge = fields.Float(digits=(16, 2), groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_admin')
    grand_total = fields.Float(string='Total Payable', digits=(16, 2), groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_admin')

    payment_status = fields.Selection(
        [('pending', 'Pending'), ('success', 'Success'), ('failed', 'Failed')],
        default='pending', required=True)
    paid_date = fields.Datetime()
    order_status = fields.Selection(STATUS, default='awaiting', required=True, tracking=True)

    items_summary = fields.Char(string='Items', compute='_compute_items_summary')
    delivery_user_id = fields.Many2one('res.users', string='Delivery Person', copy=False)
    log_ids = fields.One2many('sskk.order.log', 'order_id', string='Status History')

    rating = fields.Selection(
        [('1', '1 - Poor'), ('2', '2 - Fair'), ('3', '3 - Good'),
         ('4', '4 - Very Good'), ('5', '5 - Excellent')], string='Rating')
    comments = fields.Text(string='Feedback Comments')
    feedback_date = fields.Datetime()

    @api.depends('line_ids.name', 'line_ids.order_qty')
    def _compute_items_summary(self):
        for o in self:
            o.items_summary = ', '.join('%s x %s' % (l.name, l.order_qty) for l in o.line_ids)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code('sskk.order') or 'New'
        orders = super().create(vals_list)
        for order in orders:
            order._log('awaiting')
        return orders

    # ------------------------------------------------------------------ helpers
    def _log(self, status):
        self.env['sskk.order.log'].sudo().create({
            'order_id': self.id, 'status': status, 'user_id': self.env.user.id,
        })

    def _notify_group(self, group_xmlid, subject):
        """Inbox + chatter notification to every user of a group."""
        group = self.env.ref(group_xmlid)
        partners = group.sudo().users.filtered('active').partner_id
        for order in self.sudo():
            order.message_notify(
                partner_ids=partners.ids, subject=subject,
                body=_('Order %s', order.name), subtype_xmlid='mail.mt_note')

    def _move(self, new_status):
        """Single, checked entry point for every staff status change."""
        group_xmlid, allowed_from = TRANSITIONS[new_status]
        if not self.env.user.has_group(group_xmlid):
            raise AccessError(_('You are not allowed to do this step.'))
        for order in self:
            if order.payment_status != 'success':
                raise UserError(_('%s is not paid yet.', order.name))
            if order.order_status not in allowed_from:   # blocks double clicks / duplicates
                raise UserError(_('%(o)s is already %(s)s.', o=order.name, s=order.order_status))
            vals = {'order_status': new_status}
            if new_status == 'out_for_delivery':
                vals['delivery_user_id'] = self.env.user.id
            order.write(vals)
            order._log(new_status)
            if new_status == 'prepared':
                order._notify_group('sskk_kitchen.group_sskk_packing', _('Ready to pack'))
            elif new_status == 'packed':
                order._notify_group('sskk_kitchen.group_sskk_delivery', _('Ready for delivery'))

    # ------------------------------------------------------------- button actions
    def action_confirm_payment(self):
        if not self.env.user.has_group('sskk_kitchen.group_sskk_admin'):
            raise AccessError(_('Only an administrator can confirm payment.'))
        self._confirm_payment()

    def _confirm_payment(self):
        for order in self:
            if order.payment_status == 'success':
                continue
            order.write({'payment_status': 'success', 'paid_date': fields.Datetime.now(),
                         'order_status': 'placed'})
            order._log('placed')
            order._notify_group('sskk_kitchen.group_sskk_kitchen', _('New paid order'))

    def action_preparing(self):
        self._move('preparing')

    def action_prepared(self):
        self._move('prepared')

    def action_packed(self):
        self._move('packed')

    def action_out_for_delivery(self):
        self._move('out_for_delivery')

    def action_delivered(self):
        self._move('delivered')

    def to_payload(self):
        """Order Submission schema from the handoff document (LLD section 3)."""
        self.ensure_one()
        return {
            'orderId': self.name,
            'customer': {'name': self.customer_name},
            'items': [{'id': l.item_code, 'name': l.name, 'price': l.price,
                       'orderQty': l.order_qty, 'total': l.total} for l in self.line_ids],
            'pricing': {'subTotal': self.sub_total, 'taxAmount': self.tax_amount,
                        'deliveryCharge': self.delivery_charge, 'grandTotal': self.grand_total},
            'paymentStatus': (self.payment_status or '').upper(),
            'orderStatus': (self.order_status or '').upper(),
        }


class SskkOrderLine(models.Model):
    _name = 'sskk.order.line'
    _description = 'SSKK Order Line'

    order_id = fields.Many2one('sskk.order', required=True, ondelete='cascade')
    item_id = fields.Many2one('sskk.menu.item', ondelete='set null')
    item_code = fields.Char(string='Item Code')
    name = fields.Char(string='Item', required=True)
    price = fields.Float(digits=(16, 2), groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_admin')
    order_qty = fields.Integer(string='Qty')
    total = fields.Float(digits=(16, 2), groups='sskk_kitchen.group_sskk_packing,sskk_kitchen.group_sskk_admin')


class SskkOrderLog(models.Model):
    _name = 'sskk.order.log'
    _description = 'SSKK Order Status History'
    _order = 'id'

    order_id = fields.Many2one('sskk.order', required=True, ondelete='cascade', index=True)
    status = fields.Selection(STATUS, required=True)
    user_id = fields.Many2one('res.users', string='Changed By')
    date = fields.Datetime(default=fields.Datetime.now, required=True)
