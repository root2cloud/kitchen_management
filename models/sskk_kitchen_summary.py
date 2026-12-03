from odoo import fields, models, tools


class SskkKitchenSummary(models.Model):
    """Read-only SQL view: total quantity of each dish still to be cooked.
    Only paid orders in 'placed' / 'preparing' are counted."""
    _name = 'sskk.kitchen.summary'
    _description = 'Kitchen - Total Quantity per Item'
    _auto = False
    _order = 'total_qty desc'

    name = fields.Char(string='Food Item', readonly=True)
    total_qty = fields.Integer(string='Total Quantity Required', readonly=True)
    new_qty = fields.Integer(string='Not Started', readonly=True)
    preparing_qty = fields.Integer(string='Preparing', readonly=True)
    order_count = fields.Integer(string='Orders', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute("""
            CREATE OR REPLACE VIEW %s AS (
                SELECT MIN(l.id) AS id,
                       l.name AS name,
                       SUM(l.order_qty) AS total_qty,
                       SUM(CASE WHEN o.order_status = 'placed' THEN l.order_qty ELSE 0 END) AS new_qty,
                       SUM(CASE WHEN o.order_status = 'preparing' THEN l.order_qty ELSE 0 END) AS preparing_qty,
                       COUNT(DISTINCT o.id) AS order_count
                  FROM sskk_order_line l
                  JOIN sskk_order o ON o.id = l.order_id
                 WHERE o.payment_status = 'success'
                   AND o.order_status IN ('placed', 'preparing')
              GROUP BY l.name
            )""" % self._table)
