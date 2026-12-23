{
    'name': 'Ceramic Machinery',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Machine orders, payment stages, factory trial, installation, warranty and service contracts',
    'author': 'Ceramic Industry Suite',
    'license': 'LGPL-3',
    'depends': ['ceramic_base', 'project'],
    'data': [
        'security/ir.access.csv',
        'views/views.xml',
        'views/inherit.xml',
        'report/reports.xml',
        'views/menus.xml',
    ],
    'demo': ['data/demo.xml'],
    'application': False,
    'installable': True,
}
