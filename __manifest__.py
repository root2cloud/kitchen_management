{
    'name': 'Sri Sri Kameshwari Kitchen - Online Ordering',
    'version': '18.0.2.0.0',
    'category': 'Website',
    'summary': 'Online food ordering with UPI payment, kitchen / packing / delivery dashboards and live tracking',
    'author': 'Sri Sri Kameshwari Kitchen',
    'license': 'LGPL-3',
    'depends': ['website', 'mail'],
    'data': [
        'security/sskk_security.xml',
        'security/ir.model.access.csv',
        'data/sskk_data.xml',
        'views/sskk_backend_views.xml',
        'views/sskk_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'sskk_kitchen/static/src/css/sskk.css',
            'sskk_kitchen/static/src/js/sskk.js',
        ],
    },
    'application': True,
    'installable': True,
}
