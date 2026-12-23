{
    'name': 'Ceramic Sanitaryware',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Moulds, casting benches, kiln cars, re-firing and closet sets',
    'author': 'Ceramic Industry Suite',
    'license': 'LGPL-3',
    'depends': ['ceramic_base'],
    'data': [
        'security/ir.access.csv',
        'data/masters.xml',
        'views/views.xml',
        'views/inherit.xml',
        'views/menus.xml',
    ],
    'demo': ['data/demo.xml'],
    'application': False,
    'installable': True,
}
