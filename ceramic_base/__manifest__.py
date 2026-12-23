{
    'name': 'Ceramic Industry Base',
    'version': '20.0.1.0.0',
    'category': 'Supply Chain/Manufacturing',
    'summary': 'Shared sales, purchase, stock, production, quality, dispatch, export and costing for ceramic companies',
    'description': """
Common part of the Ceramic Industry suite. Every segment module (tiles, sanitaryware, bricks, stone,
technical ceramics, raw materials, machinery) uses it.
""",
    'author': 'Ceramic Industry Suite',
    'license': 'LGPL-3',
    'depends': [
        'crm', 'sale_management', 'sale_stock', 'sale_mrp', 'sale_crm', 'sale_margin',
        'purchase_stock', 'purchase_requisition', 'purchase_alternative',
        'mrp', 'mrp_account', 'mrp_landed_costs', 'mrp_subcontracting', 'stock_account',
        'maintenance', 'project', 'repair', 'account_debit_note',
        'l10n_in', 'l10n_in_sale_stock', 'l10n_in_purchase_stock', 'l10n_in_ewaybill_stock',
    ],
    'data': [
        'security/groups.xml',
        'security/ir.access.csv',
        'data/data.xml',
        'views/dashboard.xml',
        'views/inherit.xml',
        'views/views.xml',
        'report/reports.xml',
        'views/menus.xml',
    ],
    "demo": ["data/demo.xml"],
    'assets': {
        'web.assets_backend': ['ceramic_base/static/src/dashboard/*'],
    },
    'application': True,
    'installable': True,
}
