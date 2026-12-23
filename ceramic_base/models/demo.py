"""Builds the fictional demo company by running the real processes, one user role per step."""
import logging
from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.tools import BinaryBytes, file_open

_logger = logging.getLogger(__name__)

ROLES = {
    'sales': ('Rahul Sales', 'group_salesperson'), 'sales_manager': ('Meera Sales Manager', 'group_sales_manager'),
    'export': ('Farhan Export', 'group_export'), 'purchase': ('Kiran Purchase', 'group_purchase_user'),
    'purchase_manager': ('Dinesh Purchase Manager', 'group_purchase_manager'), 'store': ('Suresh Store', 'group_store'),
    'gate': ('Jignesh Gate', 'group_dispatch'), 'operator': ('Vikram Operator', 'group_operator'),
    'production_manager': ('Anil Production Manager', 'group_production_manager'), 'quality': ('Pooja Laboratory', 'group_quality_user'),
    'quality_manager': ('Nisha Quality Manager', 'group_quality_manager'), 'maintenance': ('Ramesh Maintenance', 'group_maintenance'),
    'accounts': ('Hetal Accounts', 'group_accounts'), 'finance_manager': ('Sanjay Finance Manager', 'group_finance_manager'),
    'owner': ('Shreeji Owner', 'group_owner'),
}


class CeramicDemo(models.AbstractModel):
    _name = 'ceramic.demo'
    _description = 'Ceramic Demo Data'

    # Codes of installed parts, in loading order. Segment modules append their own.
    def _parts(self):
        return ['base']

    @api.model
    def _load_module(self, code):
        """Load the demo of one module. Runs once per part."""
        flag = f'demo_done_{code}'
        if self.env.ref(f'ceramic_base.{flag}', raise_if_not_found=False):
            return True
        company_id = self._company().id
        self = self.env()[self._name]  # noqa: PLW0642
        company = self.env['res.company'].sudo().browse(company_id)
        loader = self.sudo().with_company(company).with_context(
            allowed_company_ids=company.ids, tracking_disable=True, mail_create_nolog=True, lang='en_IN', tz='Asia/Kolkata')
        getattr(loader, f'_demo_{code}')()
        self._xmlid(flag, company)
        _logger.info("Ceramic demo data loaded: %s", code)
        return True

    @api.model
    def _load_all(self):
        # Payroll uses production entries, so it is loaded last.
        for code in sorted(self._parts(), key=lambda c: (c != 'base', c == 'payroll')):
            self._load_module(code)
        return True

    # -- helpers ----------------------------------------------------------

    def _xmlid(self, name, record):
        self.env['ir.model.data'].sudo().create({
            'module': 'ceramic_base', 'name': name, 'model': record._name, 'res_id': record.id, 'noupdate': True})

    def _get(self, name):
        return self.env.ref(f'ceramic_base.demo_{name}')

    def _make(self, key, model, /, **vals):
        """Create a record once and remember it under a name."""
        found = self.env.ref(f'ceramic_base.demo_{key}', raise_if_not_found=False)
        if found:
            return found
        if model in ('product.product', 'product.template', 'product.pricelist'):
            vals.setdefault('company_id', self.env.company.id)  # prices are in the currency of the demo company
        record = self.env[model].create(vals)
        self._xmlid(f'demo_{key}', record)
        return record

    def _as(self, record, role):
        """The same record, seen by the user of a role."""
        return record.with_user(self._get(f'user_{role}')).sudo(False)

    def _today(self, days=0):
        return fields.Date.context_today(self) + timedelta(days=days)

    def _company(self):
        company = self.env.ref('ceramic_base.demo_company', raise_if_not_found=False)
        if company:
            return company
        self.env['res.lang'].sudo()._activate_lang('en_IN')
        india = self.env.ref('base.in')
        company = self.env['res.company'].sudo().create({
            'name': 'Shreeji Ceramic Industries Pvt. Ltd. (Demo)', 'country_id': india.id,
            'state_id': self.env.ref('base.state_in_gj').id, 'city': 'Morbi', 'zip': '363642',
            'street': '8-A National Highway', 'currency_id': self.env.ref('base.INR').id})
        self._xmlid('demo_company', company)
        # Odoo may install Indian add-ons here and rebuild its model list, so a fresh environment is taken each time.
        self = self.env()[self._name]  # noqa: PLW0642
        company = self.env['res.company'].sudo().browse(company.id)
        self.env['account.chart.template'].sudo().try_loading('in', company=company, install_demo=False)
        self = self.env()[self._name]  # noqa: PLW0642
        company = self.env['res.company'].sudo().browse(company.id)
        # Odoo's own test GST number: it is not a real registration.
        company.vat = '24FANCY1234AAZA'
        self.env.flush_all()
        company.l10n_in_gst_registration_type = 'regular'
        with file_open('ceramic_base/static/description/icon.png', 'rb') as handle:
            company.logo = BinaryBytes(handle.read())
        company.write({'email': 'info@shreeji.example.com', 'anglo_saxon_accounting': True, 'account_use_credit_limit': True})
        self.env.ref('base.INR').active = True
        # The Indian chart has no stock valuation account, so the demo company gets its own.
        Account = self.env['account.account'].sudo().with_company(company).with_context(allowed_company_ids=company.ids)
        stock = Account.create({'name': 'Stock in Hand', 'code': '105100', 'account_type': 'asset_current', 'company_ids': [Command.set(company.ids)]})
        variation = Account.create({'name': 'Change in Stock and Production', 'code': '215100', 'account_type': 'expense_direct_cost', 'company_ids': [Command.set(company.ids)]})
        company.account_stock_valuation_id = stock
        if 'account_stock_variation_id' in stock._fields:
            stock.account_stock_variation_id = variation
        users = self.env.ref('base.user_root') | self.env.ref('base.user_admin')
        users.sudo().write({'company_ids': [Command.link(company.id)]})
        self.env.ref('base.user_admin').sudo().write({'company_id': company.id})
        return company

    def _user(self, role, name, group, company=None):
        company = company or self.env.company
        return self._make(
            f'user_{role}', 'res.users', name=f'{name} (Demo)', login=f'ceramic_{role}', password=f'ceramic_{role}',
            email=f'{role}@shreeji.example.com', company_id=company.id, company_ids=[Command.set(company.ids)], tz='Asia/Kolkata', lang='en_IN',
            group_ids=[Command.set([self.env.ref('base.group_user').id, self.env.ref(group).id])])

    def _category(self, key, name):
        return self._make(f'categ_{key}', 'product.category', name=name, property_cost_method='average')

    def _tax(self, code):
        company = self.env.company
        return self.env.ref(f'account.{company.id}_{code}')

    def _raw(self, key, name, segment, cost, moisture=0.0, uom='uom.product_uom_kgm', stock=0, bridge=False, hsn='25070010', qc=False, vendor=None):
        """A raw material with opening stock."""
        product = self._make(
            f'raw_{key}', 'product.product', name=name, type='consu', is_storable=True, tracking='lot', categ_id=self._category('raw', 'Ceramic Raw Materials').id,
            uom_id=self.env.ref(uom).id, sale_ok=False, purchase_ok=True, standard_price=cost, ceramic_segment=segment, ceramic_is_raw=True,
            ceramic_agreed_moisture=moisture, ceramic_weighbridge=bridge, ceramic_qc_required=qc, l10n_in_hsn_code=hsn,
            supplier_taxes_id=[Command.set(self._tax('sgst_purchase_18').ids)],
            seller_ids=[Command.create({'partner_id': vendor.id, 'price': cost})] if vendor else [])
        if stock:
            self._stock(product, stock, f'OPEN-{key.upper()}')
        return product

    def _stock(self, product, quantity, lot_name=None, location=None, **lot_vals):
        """Opening stock through a normal inventory adjustment."""
        location = location or self._warehouse().lot_stock_id
        lot = self.env['stock.lot']
        if lot_name and product.tracking != 'none':
            lot = self.env['stock.lot'].create({'name': lot_name, 'product_id': product.id, 'company_id': self.env.company.id, **lot_vals})
            lot.with_context(ceramic_quality_change=True).ceramic_quality = lot_vals.get('ceramic_quality', 'accepted')
        self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': product.id, 'location_id': location.id, 'lot_id': lot.id, 'inventory_quantity': quantity}).action_apply_inventory()
        return lot

    def _warehouse(self, key='tile'):
        return self._get(f'wh_{key}')

    def _workcenter(self, key, name, segment, kind, rate=0, code=None, warehouse='tile'):
        return self._make(f'wc_{key}', 'mrp.workcenter', name=name, code=code or key[:4].upper(), ceramic_segment=segment, ceramic_kind=kind,
                          ceramic_rate_hour=rate, company_id=self.env.company.id, ceramic_warehouse_id=self._warehouse(warehouse).id)

    def _shade(self, name):
        return self.env['ceramic.shade'].search([('name', '=', name)]) or self.env['ceramic.shade'].create({'name': name})

    def _bom(self, key, product, qty, lines, costs=(), uom=None):
        bom = self._make(
            f'bom_{key}', 'mrp.bom', product_tmpl_id=product.product_tmpl_id.id, product_qty=qty, uom_id=(uom or product.uom_id).id,
            company_id=self.env.company.id,
            bom_line_ids=[Command.create({'product_id': p.id, 'product_qty': q}) for p, q in lines],
            ceramic_cost_ids=[Command.create({'cost_type': t, 'quantity': q, 'rate': r}) for t, q, r in costs])
        if bom.ceramic_state == 'draft':
            self._as(bom, 'production_manager').action_ceramic_approve()
        return bom

    def _mo(self, key, product, qty, warehouse='tile', bom=None, start=None, trial=False):
        """A confirmed production order made by the production manager."""
        warehouse = self._warehouse(warehouse)
        order = self._make(
            f'mo_{key}', 'mrp.production', product_id=product.id, product_qty=qty, uom_id=product.uom_id.id, picking_type_id=warehouse.manu_type_id.id,
            bom_id=(bom or self._get(f'bom_{key}')).id, company_id=self.env.company.id, ceramic_shift_id=self.env.ref('ceramic_base.shift_a').id,
            date_start=fields.Datetime.now() - timedelta(days=-(start or 0)), ceramic_is_trial=trial)
        self._as(order, 'production_manager').action_confirm()
        order.action_assign()
        return order

    def _log(self, order, stage, input_qty, good, broken=0, reject=0, day=0, wc=None, readings=None, tools=None, team=None, waste=0):
        """One confirmed stage entry made by the operator."""
        log = self._as(self.env['ceramic.stage.log'], 'operator').create({
            'production_id': order.id, 'stage_id': stage.id, 'date': self._today(day), 'shift_id': self.env.ref('ceramic_base.shift_a').id,
            'workcenter_id': wc.id if wc else False, 'operator': 'Line Team A', 'contractor_id': team.id if team else False,
            'input_qty': input_qty, 'good_qty': good, 'broken_qty': broken, 'reject_qty': reject, 'waste_kg': waste,
            'tool_ids': [Command.set(tools.ids)] if tools else []})
        for line in log.reading_ids:
            line.value = (readings or {}).get(line.name, (line.minimum + line.maximum) / 2)
        log.action_confirm()
        return log

    def _kiln(self, order, kiln, loaded, good, fuel, day=0, start=0, fuel_type='gas', temp=1200, cycle=50, refire=False, position='', readings=()):
        begin = fields.Datetime.now() + timedelta(days=day, hours=-10)
        run = self._as(self.env['ceramic.kiln.run'], 'operator').create({
            'workcenter_id': kiln.id, 'date_start': begin, 'date_end': begin + timedelta(hours=8), 'shift_id': self.env.ref('ceramic_base.shift_a').id,
            'peak_temp': temp, 'cycle_minutes': cycle, 'fuel_type': fuel_type, 'fuel_start': start, 'fuel_end': start + fuel,
            'line_ids': [Command.create({'production_id': order.id, 'input_pieces': loaded, 'good_pieces': good, 'is_refire': refire, 'position': position})],
            'reading_ids': [Command.create({'name': n, 'unit': '°C', 'minimum': a, 'maximum': b, 'value': v}) for n, a, b, v in readings]})
        run.action_load()
        run.action_fire()
        run.action_unload()
        run.action_close()
        return run.sudo()

    def _sort(self, order, pieces, lines, run=None, wc=None, day=0, kind='first'):
        """A confirmed sorting. Lines: (result, grade, shade, caliber, pieces, defect)."""
        existing = order.ceramic_sorting_ids.filtered(lambda s: s.state == 'draft' and s.kind == kind)[:1]
        vals = {'production_id': order.id, 'kind': kind, 'date': self._today(day), 'shift_id': self.env.ref('ceramic_base.shift_a').id,
                'workcenter_id': wc.id if wc else False, 'kiln_run_id': run.id if run else False, 'master_checked': True, 'input_pieces': pieces,
                'line_ids': [Command.create({
                    'result': r, 'grade': g, 'shade_id': self._shade(s).id if s else False,
                    'caliber_id': self.env.ref(f'ceramic_base.caliber_{c.lower()}').id if c else False, 'pieces': q,
                    'defect_id': d.id if d else False}) for r, g, s, c, q, d in lines]}
        if existing:
            existing.write(vals)
            sorting = self._as(existing, 'operator')
        else:
            sorting = self._as(self.env['ceramic.sorting'], 'operator').create(vals)
        sorting.action_confirm()
        return sorting.sudo()

    def _test(self, lot, stage='final', values=None, day=0, checks=True, **vals):
        """A finished laboratory test. Values not given are set to the middle of the limits."""
        test = self._as(self.env['ceramic.quality.test'], 'quality').create({
            'product_id': lot.product_id.id, 'lot_id': lot.id, 'stage': stage, 'date': self._today(day), 'sample_size': 5, **vals})
        for line in test.line_ids:
            given = (values or {}).get(line.name)
            if line.kind == 'check':
                line.write({'ok': given if given is not None else checks, 'checked': True})
            else:
                middle = (line.minimum + line.maximum) / 2 if line.maximum else line.minimum * 1.1
                line.write({'value': given if given is not None else middle, 'checked': True})
        test.action_validate()
        return test.sudo()

    def _sale(self, key, partner, lines, role='sales', confirm=True, **vals):
        user = self._get(f'user_{role}')
        order = self._make(
            f'so_{key}', 'sale.order', partner_id=partner.id, user_id=user.id, company_id=self.env.company.id,
            warehouse_id=vals.pop('warehouse_id', self._warehouse().id),
            order_line=[Command.create(line) for line in lines], **vals)
        if confirm:
            self._as(order, role).action_confirm()
        return order

    def _deliver(self, order, vehicle, gate=True, tolerance=0.0, eway='381000012345', capacity=25000, transporter=None):
        """Pick, load, weigh, deliver, invoice and gate out."""
        picking = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))[:1]
        picking.action_assign()
        transporter = transporter or self._get('partner_transport')
        gate_pass = self._as(self.env['ceramic.gate.pass'], 'gate').create({
            'kind': 'dispatch', 'vehicle_no': vehicle, 'driver': 'Mahesh Bhai', 'driver_phone': '+91 90000 00000', 'transporter_id': transporter.id,
            'lr_no': f'LR-{order.id}', 'route': order.partner_id.city, 'vehicle_capacity': capacity, 'empty_weight': 9000, 'freight_agreed': 18000, 'freight_amount': 18000})
        picking.ceramic_gate_pass_id = gate_pass.id
        gate_pass.action_start_loading()
        picking.move_ids.picked = True
        self._as(picking, 'gate').with_context(skip_backorder=True, skip_sms=True).button_validate()
        gate_pass.write({'loaded_weight': 9000 + gate_pass.calculated_weight * (1 + tolerance / 100)})
        gate_pass.action_weigh()
        invoice = self._invoice(order)
        if gate_pass.eway_needed:
            gate_pass.eway_no = eway
        if gate:
            gate_pass.action_gate_out()
        return gate_pass.sudo(), invoice

    def _invoice(self, order, day=0):
        invoice = order._create_invoices()
        invoice.invoice_date = self._today(day)
        self._as(invoice, 'accounts').action_post()
        return invoice

    def _pay(self, invoice, amount=None):
        self.env['account.payment.register'].with_context(active_model='account.move', active_ids=invoice.ids).create({
            'journal_id': self.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', self.env.company.id)], limit=1).id,
            **({'amount': amount} if amount else {})})._create_payments()

    # -- base story -------------------------------------------------------

    def _demo_base(self):
        company = self.env.company
        for role, (name, group) in ROLES.items():
            self._user(role, name, f'ceramic_base.{group}')
        main = self.env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
        if main:
            main.write({'name': 'Tile Plant', 'code': 'TILE'})
        else:
            main = main.create({'name': 'Tile Plant', 'code': 'TILE', 'company_id': company.id})
        self._xmlid('demo_wh_tile', main)
        self._make('wh_depot', 'stock.warehouse', name='Ahmedabad Depot', code='AHM', company_id=company.id)
        self._make('wh_depot2', 'stock.warehouse', name='Mumbai Depot', code='MUM', company_id=company.id)
        self._make('wh_showroom', 'stock.warehouse', name='Morbi Showroom', code='SHOW', company_id=company.id)
        for key, name in [('yard', 'Clay Yard'), ('silo', 'Silo'), ('glaze', 'Glaze Store'), ('finished', 'Finished Goods'),
                          ('sample', 'Samples'), ('hold', 'Quality Hold')]:
            self._make(f'loc_{key}', 'stock.location', name=name, location_id=main.lot_stock_id.id, usage='internal', company_id=company.id)
        trading = self._make('trading', 'res.company', name='Shreeji Exim LLP (Demo)', country_id=self.env.ref('base.in').id,
                             state_id=self.env.ref('base.state_in_gj').id, currency_id=self.env.ref('base.INR').id, city='Morbi')
        self.env['account.chart.template'].try_loading('in', company=trading, install_demo=False)
        (self.env.ref('base.user_admin') | self._get('user_owner')).write({'company_ids': [Command.link(trading.id)]})

        india, gujarat = self.env.ref('base.in').id, self.env.ref('base.state_in_gj').id
        maharashtra = self.env.ref('base.state_in_mh').id
        sales = self._get('user_sales').id
        terms = self.env.ref('account.account_payment_term_30days').id
        partner = lambda key, name, role=False, **v: self._make(
            f'partner_{key}', 'res.partner', name=name, is_company=True, ceramic_type=role, country_id=v.pop('country_id', india), **v)
        partner('transport', 'Maruti Road Lines', 'transporter', state_id=gujarat, city='Morbi')
        partner('contractor', 'Om Labour Services', 'contractor', state_id=gujarat, city='Morbi')
        dealer = partner('dealer', 'Patel Tiles Gallery', 'dealer', state_id=gujarat, city='Ahmedabad', ceramic_territory='Gujarat', user_id=sales,
                         property_payment_term_id=terms, ceramic_transporter_id=self._get('partner_transport').id)
        dealer.with_company(company).credit_limit = 5000000
        late = partner('late', 'Kohinoor Ceramics', 'dealer', state_id=maharashtra, city='Pune', ceramic_territory='Maharashtra', user_id=sales)
        late.with_company(company).credit_limit = 300000
        partner('builder', 'Skyline Developers', 'builder', state_id=maharashtra, city='Mumbai', ceramic_territory='Maharashtra', user_id=self._get('user_sales_manager').id)
        partner('retail', 'Mitra Home Decor', 'retail', state_id=gujarat, city='Rajkot', user_id=sales, ceramic_small_lots=True)
        partner('architect', 'Design Axis Studio', 'architect', state_id=maharashtra, city='Mumbai')
        partner('buyer', 'Al Noor Building Materials LLC', 'exporter', country_id=self.env.ref('base.ae').id, city='Dubai')
        clay_vendor = partner('clay', 'Kutch Clay Mines', state_id=gujarat, city='Bhuj')
        feldspar_vendor = partner('feldspar', 'Rajasthan Minerals', state_id=self.env.ref('base.state_in_rj').id, city='Beawar')
        partner('ink', 'Iberia Digital Inks', country_id=self.env.ref('base.es').id, city='Castellon')
        partner('polish', 'Shine Polishing Works', state_id=gujarat, city='Morbi')

        for fuel, rate, days in [('gas', 46.0, -200), ('gas', 62.0, -20), ('power', 7.8, -200), ('coal', 9.5, -200), ('water', 0.05, -200), ('solar', 3.2, -200), ('biomass', 6.0, -200)]:
            self._make(f'rate_{fuel}_{-days}', 'ceramic.fuel.rate', fuel_type=fuel, date_from=self._today(days), rate=rate, company_id=company.id)

        # Raw materials and a clay truck with 14% moisture against 10% agreed.
        tonne = 'uom.product_uom_ton'
        clay = self._raw('clay', 'Ball Clay', 'raw', 1200, 10, tonne, 400, True, vendor=clay_vendor)
        feldspar = self._raw('feldspar', 'Potash Feldspar', 'raw', 2100, 2, tonne, 300, True, '25291010', vendor=feldspar_vendor)
        self._raw('quartz', 'Quartz Powder', 'raw', 1500, 1, tonne, 200, hsn='25061010')
        self._raw('frit', 'Transparent Frit', 'raw', 55, stock=6000, hsn='32074000')
        self._raw('glaze', 'Glossy Glaze', 'raw', 48, stock=40000, hsn='32072010', qc=True)
        self._raw('ink', 'Digital Ink, Mixed Colours', 'raw', 900, stock=800, hsn='32151990')
        self._make('raw_carton', 'product.product', name='Printed Carton', type='consu', ceramic_segment='tile', ceramic_is_raw=True, is_storable=True, standard_price=14, sale_ok=False,
                   uom_id=self.env.ref('uom.product_uom_unit').id, categ_id=self._category('pack', 'Ceramic Packing').id, l10n_in_hsn_code='48191010')
        self._stock(self._get('raw_carton'), 40000)
        self._demo_base_purchase(clay, feldspar, clay_vendor, feldspar_vendor)
        self._demo_base_other()

    def _purchase(self, key, vendor, product, qty, price):
        order = self._make(
            f'po_{key}', 'purchase.order', partner_id=vendor.id, company_id=self.env.company.id, user_id=self._get('user_purchase').id,
            order_line=[Command.create({'product_id': product.id, 'product_qty': qty, 'uom_id': product.uom_id.id, 'price_unit': price})])
        self._as(order, 'purchase').button_confirm()
        if order.state == 'to approve':
            self._as(order, 'purchase_manager').button_approve()
        return order

    def _ticket(self, order, **vals):
        ticket = self._as(self.env['ceramic.weighbridge'], 'store').create({
            'purchase_id': order.id, 'purchase_line_id': order.order_line[:1].id, 'driver': 'Bharat', **vals})
        ticket.action_to_lab()
        return ticket.sudo()

    def _demo_base_purchase(self, clay, feldspar, clay_vendor, feldspar_vendor):
        request = self._as(self.env['ceramic.purchase.request'], 'store').create({
            'department': 'production', 'reason': 'Clay stock for next month', 'warehouse_id': self._warehouse().id,
            'line_ids': [Command.create({'product_id': clay.id, 'quantity': 60, 'estimated_price': 1200})]})
        request.action_submit()
        self._as(request, 'purchase_manager').action_approve()
        self._as(request, 'purchase').action_create_order()
        order = request.sudo().order_ids
        self._xmlid('demo_po_clay', order)
        self._as(order, 'purchase').button_confirm()
        if order.state == 'to approve':
            self._as(order, 'purchase_manager').button_approve()
        ticket = self._ticket(order, vehicle_no='GJ12AB4321', challan_no='KC-1021', source='Bhuj Mine 4', royalty_pass='RP-77812',
                              vendor_weight=30.1, gross_weight=42.5, tare_weight=12.5)
        self._xmlid('demo_ticket_clay', ticket)
        self._as(ticket, 'quality').write({'tested_moisture': 14, 'agreed_moisture': 10})
        self._as(ticket, 'quality').action_accept()
        bill = self.env['account.move'].browse(order.action_create_invoice()['res_id'])
        bill.write({'invoice_date': self._today(), 'ref': 'KC-1021'})
        self._as(bill, 'accounts').action_post()

        order = self._purchase('feldspar', feldspar_vendor, feldspar, 25, 2100)
        ticket = self._ticket(order, vehicle_no='RJ01GA7788', challan_no='RM-332', source='Beawar', vendor_weight=25, gross_weight=37, tare_weight=12)
        self._as(ticket, 'quality').write({'tested_moisture': 3, 'deduction_reason': 'Iron content 1.8%, limit is 0.3%'})
        self._as(ticket, 'quality').action_reject()
        for vendor in (clay_vendor, feldspar_vendor):
            rating = self._as(self.env['ceramic.vendor.rating'], 'purchase').create({
                'partner_id': vendor.id, 'date_from': self._today(-90), 'date_to': self._today(1), 'price_score': 85})
            rating.action_calculate()
        # Imported ink with landed cost
        order = self._purchase('ink', self._get('partner_ink'), self._get('raw_ink'), 200, 850)
        receipt = order.picking_ids
        receipt.move_ids.move_line_ids.unlink()
        receipt.move_ids.move_line_ids = [Command.create({
            'product_id': self._get('raw_ink').id, 'quantity': 200, 'lot_name': 'INK-ES-501', 'uom_id': self._get('raw_ink').uom_id.id,
            'location_id': receipt.location_id.id, 'location_dest_id': receipt.location_dest_id.id, 'picking_id': receipt.id, 'company_id': self.env.company.id})]
        receipt.move_ids.picked = True
        self._as(receipt, 'store').button_validate()

    def _demo_base_other(self):
        lead = lambda key, name, partner, **v: self._make(
            f'lead_{key}', 'crm.lead', name=name, type='opportunity', partner_id=partner.id if partner else False, user_id=self._get('user_sales').id,
            company_id=self.env.company.id, **v)
        lead('expo1', 'Ceramic Expo: showroom stock for Rajkot', self._get('partner_retail'), ceramic_source='expo', ceramic_expo_name='Ceramic Expo 2027',
             ceramic_segment='tile', ceramic_quantity=600, ceramic_next_step='Send samples', expected_revenue=450000)
        lead('expo2', 'Ceramic Expo: bathroom range for hotel project', None, contact_name='Ravi Shah', partner_name='Hotel Sunrise', ceramic_source='expo',
             ceramic_expo_name='Ceramic Expo 2027', ceramic_segment='sanitary', ceramic_next_step='Call on Monday', expected_revenue=1200000)
        lead('project', 'Skyline Tower, 14 floors', self._get('partner_builder'), ceramic_source='architect', ceramic_segment='tile', ceramic_quantity=12000,
             ceramic_architect_id=self._get('partner_architect').id, ceramic_site='Thane, Mumbai', ceramic_competitor='Two local brands',
             ceramic_phase_note='4 floors each month from February', expected_revenue=9600000)
        self._as(self.env['ceramic.dealer.visit'], 'sales').create({
            'partner_id': self._get('partner_late').id, 'purpose': 'collection', 'date': self._today(-3), 'payment_promised': 150000, 'promise_date': self._today(4),
            'result': 'Dealer will pay half after his own collection.'}).action_done()
        self._as(self.env['ceramic.sales.target'], 'sales_manager').create({
            'user_id': self._get('user_sales').id, 'date_from': self._today().replace(day=1), 'date_to': self._today().replace(day=1) + timedelta(days=30),
            'target': 4000000})
        kiln_meter = self._make('meter_gas', 'ceramic.meter', name='Main Gas Meter', fuel_type='gas', unit='SCM', is_main=True, company_id=self.env.company.id,
                                warehouse_id=self._warehouse().id, segment='tile')
        power_meter = self._make('meter_power', 'ceramic.meter', name='Main Power Meter', fuel_type='power', unit='kWh', is_main=True,
                                 company_id=self.env.company.id, warehouse_id=self._warehouse().id, segment='tile')
        gas, power = 100000.0, 500000.0
        for day in range(-30, 1):
            wave = (day * 7) % 11
            gas += 13500 + wave * 90
            power += 21000 + wave * 160
            self.env['ceramic.meter.reading'].create({'meter_id': kiln_meter.id, 'date': self._today(day), 'reading': gas,
                                                      'billed_qty': 14010 if day == 0 else 0})
            self.env['ceramic.meter.reading'].create({'meter_id': power_meter.id, 'date': self._today(day), 'reading': power})
        self._make('licence_bis', 'ceramic.licence', name='7300012345', kind='bis', standard='IS 15622:2017', segment='tile', date_expiry=self._today(45),
                   company_id=self.env.company.id, user_id=self._get('user_quality_manager').id)
        self._make('licence_pollution', 'ceramic.licence', name='GPCB-44821', kind='pollution', date_expiry=self._today(210), company_id=self.env.company.id)
        self._make('instrument_scale', 'ceramic.instrument', name='Moisture Balance', serial_no='MB-204', next_calibration=self._today(120), company_id=self.env.company.id)
        self._make('instrument_old', 'ceramic.instrument', name='Breaking Strength Tester', serial_no='BST-11', next_calibration=self._today(-12), company_id=self.env.company.id)
        self._as(self.env['ceramic.incident'], 'operator').create({
            'kind': 'near', 'place': 'Kiln exit', 'person': 'Contract worker', 'description': 'Loose guard found on the exit roller.', 'action_taken': 'Guard fixed and checked.'}).action_close()
        self._as(self.env['ceramic.incident'], 'quality').create({
            'kind': 'dust', 'place': 'Body preparation', 'measured': 2.4, 'allowed': 3.0, 'description': 'Monthly dust check'})
        self._as(self.env['ceramic.waste.log'], 'operator').create({'kind': 'unfired', 'quantity': 6.4, 'treatment': 'reuse'})
        self._as(self.env['ceramic.waste.log'], 'operator').create({'kind': 'fired', 'quantity': 5.1, 'treatment': 'sold', 'amount': 7650})
        # A dealer with an old unpaid bill and a returned cheque
        opening = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self._get('partner_late').id, 'invoice_date': self._today(-75), 'invoice_date_due': self._today(-45),
            'company_id': self.env.company.id, 'invoice_line_ids': [Command.create({'name': 'Opening balance from old software', 'quantity': 1, 'price_unit': 250000, 'tax_ids': [Command.clear()]})]})
        opening.action_post()
        bank = self.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', self.env.company.id)], limit=1)
        cheque = self._as(self.env['ceramic.cheque'], 'accounts').create({
            'partner_id': self._get('partner_late').id, 'cheque_no': '004512', 'bank': 'State Bank', 'date_received': self._today(-20), 'date_due': self._today(-5),
            'amount': 100000, 'journal_id': bank.id})
        cheque.action_deposit()
        cheque.bounce_reason = 'Funds not enough'
        cheque.action_bounce()
        self._as(self.env['ceramic.cheque'], 'accounts').create({
            'partner_id': self._get('partner_dealer').id, 'cheque_no': '118204', 'bank': 'HDFC Bank', 'date_due': self._today(12), 'amount': 400000, 'journal_id': bank.id})
