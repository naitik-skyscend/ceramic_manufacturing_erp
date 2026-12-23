from datetime import timedelta

from odoo import Command, fields, models
from odoo.tools import BinaryBytes, file_open


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['tiles']

    def _tile(self, key, title, length, width, thickness, pieces, weight, price, surface, body, use, group, loss, minus=(140, 320), temp=1200, state='launched', pallet=40):
        """A design with one product in three grades."""
        size = self.env['ceramic.size'].search([('length', '=', length), ('width', '=', width), ('thickness', '=', thickness)], limit=1) \
            or self.env['ceramic.size'].create({'length': length, 'width': width, 'thickness': thickness})
        collection = self._make('collection_tiles', 'ceramic.collection', name='Royal Collection', brand='Shreeji', segment='tile')
        design = self._make(f'design_{key}', 'ceramic.design', title=title, segment='tile', collection_id=collection.id, state=state,
                            print_file=f'{key.upper()}_V3.tif', print_version='3', printer_profile='GVT-6C', ink_use=20, master_location='Rack M-12',
                            master_approved_on=self._today(-60), master_expiry=self._today(300), company_id=self.env.company.id)
        with file_open(f'ceramic_tiles/static/img/{key}.jpg', 'rb') as handle:
            photo = BinaryBytes(handle.read())
        design.image_1920 = photo
        grade = self.env.ref('ceramic_base.attribute_grade')
        template = self._make(
            f'tmpl_{key}', 'product.template', name=title, type='consu', is_storable=True, tracking='lot', categ_id=self._category('tile', 'Tiles').id,
            uom_id=self.env.ref('ceramic_base.uom_box').id, list_price=price, weight=weight, purchase_ok=False, l10n_in_hsn_code='69072100',
            ceramic_segment='tile', ceramic_design_id=design.id, ceramic_size_id=size.id, ceramic_surface_id=self.env.ref(f'ceramic_base.surface_{surface}').id,
            ceramic_body=body, ceramic_use=use, ceramic_absorption_group=group, ceramic_pieces_per_box=pieces, ceramic_boxes_per_pallet=pallet,
            ceramic_pallets_per_container=22, ceramic_firing_temp=temp, ceramic_expected_loss=loss, ceramic_qc_required=True, image_1920=photo,
            taxes_id=[Command.set(self._tax('sgst_sale_18').ids)],
            attribute_line_ids=[Command.create({'attribute_id': grade.id, 'value_ids': [Command.set(grade.value_ids.ids)]})])
        for ptav in template.attribute_line_ids.product_template_value_ids:
            code = ptav.product_attribute_value_id.ceramic_grade
            ptav.price_extra = {'premium': 0, 'standard': -minus[0], 'commercial': -minus[1]}[code]
        for variant in template.product_variant_ids:
            variant.default_code = f'{key.upper()}-{variant.ceramic_grade[:1].upper()}'
        return template.product_variant_ids.filtered(lambda p: p.ceramic_grade == 'premium')

    def _demo_tiles(self):
        wc = self._workcenter
        press, glaze = wc('press', 'Press 1', 'tile', 'press', 1400), wc('glaze', 'Glaze Line 1', 'tile', 'glaze', 1400)
        mill, spray = wc('mill', 'Ball Mill 1', 'tile', 'mill'), wc('spray', 'Spray Dryer 1', 'tile', 'dryer')
        kiln, polish, sorting = wc('kiln', 'Roller Kiln 1', 'tile', 'kiln', 1250, 'K1'), wc('polish', 'Polishing Line 1', 'tile', 'polish', 1300), wc('sort', 'Sorting Line 1', 'tile', 'sorting', 1300, 'L1')
        premium = self._tile('statuario', 'Statuario Gold 600x1200', 600, 1200, 9, 2, 29, 620, 'polished', 'pgvt', 'both', 'b1a', 5.5)
        wall = self._tile('ivory', 'Ivory Wave 300x600', 300, 600, 8, 8, 21, 310, 'glossy', 'ceramic', 'wall', 'b3', 7, (70, 150), 1120)
        slab = self._tile('onyx', 'Onyx Sky 800x1600', 800, 1600, 9, 2, 54, 1650, 'carving', 'gvt', 'both', 'b1a', 6, (300, 800), 1210)
        step = self._tile('rustic', 'Rustic Stone 600x600', 600, 600, 20, 2, 32, 540, 'rustic', 'porcelain', 'outdoor', 'b1a', 6, (100, 220), 1215)
        old = self._tile('classic', 'Classic Beige 600x600', 600, 600, 9, 4, 28, 380, 'glossy', 'vitrified', 'floor', 'b1a', 5, (80, 160), state='discontinued')
        self._get('design_statuario').similar_ids = self._get('design_onyx')
        for product, cost in ((premium, 405), (wall, 205), (slab, 980), (step, 330), (old, 260)):
            for variant in product.product_tmpl_id.product_variant_ids:
                variant.standard_price = cost * variant.lst_price / product.lst_price

        # Opening stock with several shades, a leftover shade, and old stock.
        done = {'ceramic_production_date': self._today(-40)}
        cal = lambda c: self.env.ref(f'ceramic_base.caliber_{c}').id
        finished = self._get('loc_finished')
        self._stock(wall, 900, 'IVR-0911-A', finished, ceramic_shade_id=self._shade('S-08').id, ceramic_caliber_id=cal('c1'), **done)
        self._stock(slab, 420, 'ONX-0911-A', finished, ceramic_shade_id=self._shade('S-31').id, ceramic_caliber_id=cal('c1'), **done)
        self._stock(slab, 60, 'ONX-0911-B', finished, ceramic_shade_id=self._shade('S-32').id, ceramic_caliber_id=cal('c1'), **done)
        self._stock(step, 300, 'RST-0911-A', finished, ceramic_shade_id=self._shade('S-14').id, ceramic_caliber_id=cal('c2'), **done)
        leftover = self._stock(old, 12, 'CLB-0302-A', finished, ceramic_shade_id=self._shade('S-02').id, ceramic_caliber_id=cal('c1'), ceramic_production_date=self._today(-300))
        slow = self._stock(old, 340, 'CLB-0302-B', finished, ceramic_shade_id=self._shade('S-03').id, ceramic_caliber_id=cal('c1'), ceramic_production_date=self._today(-300))
        self.env['stock.quant'].search([('lot_id', 'in', (leftover | slow).ids), ('location_id', '=', finished.id)]).in_date = fields.Datetime.now() - timedelta(days=300)

        # Body preparation
        tank = self._make('tank_1', 'ceramic.tank', name='Slurry Tank 1', capacity=120000, company_id=self.env.company.id)
        ticket = self._get('ticket_clay')
        batch = self._as(self.env['ceramic.mill.batch'], 'operator').create({
            'workcenter_id': mill.id, 'operator': 'Night Team', 'water_target': 21000, 'chemicals': 180, 'hours': 11, 'tank_id': tank.id, 'date': self._today(-6),
            'line_ids': [Command.create({'product_id': p.id, 'dry_qty': q, 'moisture': w, 'lot_id': lot}) for p, q, w, lot in (
                (self._get('raw_clay'), 18000, 14, ticket.lot_id.id), (self._get('raw_feldspar'), 16500, 2, False), (self._get('raw_quartz'), 6500, 1, False))]})
        batch.action_start()
        batch.write({'density': 1.68, 'viscosity': 28, 'residue': 0.8, 'volume': 36500})
        batch.action_discharge()
        powder = self._as(self.env['ceramic.powder.batch'], 'operator').create({
            'workcenter_id': spray.id, 'tank_id': tank.id, 'slurry_used': 24000, 'powder_qty': 27400, 'moisture': 6.2, 'coarse': 42, 'medium': 48, 'fine': 10,
            'fuel_used': 1180, 'silo_id': self._get('loc_silo').id, 'date_made': fields.Datetime.now() - timedelta(days=5), 'rest_hours': 24})
        powder.action_store()
        powder.action_ready()
        self._demo_tiles_production(premium, wall, kiln, press, glaze, polish, sorting, powder)
        self._demo_tiles_sales(premium, wall, slab, step, sorting)

    def _demo_tiles_production(self, premium, wall, kiln, press, glaze, polish, sorting, powder):
        raw = self._get
        costs = [('fuel', 2.88, 62), ('power', 5.0, 7.8), ('labour', 1, 22), ('tool', 1, 8), ('overhead', 1, 25)]
        self._bom('statuario', premium, 100, [(raw('raw_clay'), 1.4), (raw('raw_feldspar'), 1.3), (raw('raw_quartz'), 0.5), (raw('raw_glaze'), 90),
                                              (raw('raw_ink'), 3), (raw('raw_carton'), 100)], costs)
        self._bom('ivory', wall, 100, [(raw('raw_clay'), 1.3), (raw('raw_feldspar'), 0.6), (raw('raw_quartz'), 0.3), (raw('raw_glaze'), 80),
                                       (raw('raw_ink'), 2), (raw('raw_carton'), 100)], [('fuel', 1.6, 62), ('power', 3.2, 7.8), ('labour', 1, 16), ('overhead', 1, 14)])
        die = self._make('tool_die', 'ceramic.tool', title='Die Set 600x1200 No. 4', kind='die', life_limit=200000, used=152000, cost=480000, location='Press 1',
                         product_tmpl_id=premium.product_tmpl_id.id, company_id=self.env.company.id)
        self._make('tool_die_old', 'ceramic.tool', title='Die Set 300x600 No. 1', kind='die', life_limit=250000, used=251400, cost=360000, location='Tool Room',
                   product_tmpl_id=wall.product_tmpl_id.id, company_id=self.env.company.id)
        self._make('tool_roller', 'ceramic.tool', title='Kiln Roller Set, Zone 14', kind='roller', life_limit=900000, used=430000, cost=720000, location='Roller Kiln 1', company_id=self.env.company.id)
        stage = lambda key: self.env.ref(f'ceramic_tiles.stage_{key}')
        # The main story: 10,000 pieces pressed, 9,450 saleable.
        order = self._mo('statuario', premium, 5000, start=-4)
        team = self._get('partner_contractor')
        log = self._log(order, stage('press'), 10000, 9800, 120, 80, -4, press, tools=die, team=team, waste=2900)
        log.sudo().powder_batch_id = powder.id
        self._log(order, stage('glaze'), 9800, 9700, 60, 40, -4, glaze, team=team, waste=1450)
        run = self._kiln(order, kiln, 9700, 9550, 13752, -3, 480000, readings=[('Preheating Zone', 950, 1050, 1010), ('Firing Zone', 1190, 1215, 1204), ('Cooling Zone', 550, 620, 588)])
        run.carbon_factor = 1.9
        self._log(order, stage('kiln'), 9700, 9550, 150, 0, -3, kiln, team=team, waste=2175)
        crack = self.env.ref('ceramic_tiles.defect_tile_0')
        self._sort(order, 9550, [
            ('good', 'premium', 'S-21', 'C1', 5200, None), ('good', 'premium', 'S-21', 'C2', 1400, None), ('good', 'premium', 'S-22', 'C1', 2000, None),
            ('good', 'standard', 'S-21', 'C1', 650, None), ('good', 'commercial', 'S-22', 'C2', 200, None), ('reject', False, None, None, 100, crack)], run, sorting, -2)
        self._as(order, 'production_manager').action_ceramic_close()
        for index, lot in enumerate(order.ceramic_sorting_ids.line_ids.lot_id):
            if lot.ceramic_grade == 'commercial':
                test = self._test(lot, day=-1, values={'Water Absorption': 0.62})
                self._as(test, 'quality_manager').write({'deviation_reason': 'Slightly high absorption. Safe for indoor walls.', 'deviation_limit': 'Indoor wall use only, up to 0.7%'})
                self._as(test, 'quality_manager').action_deviation()
            else:
                self._test(lot, day=-1)
        order.action_ceramic_cost_sheet()
        # A second order still running, with a stoppage.
        running = self._mo('ivory', wall, 1200, start=-1)
        self._log(running, stage('press'), 9600, 9400, 130, 70, -1, press, team=team)
        self._as(self.env['ceramic.downtime'], 'operator').create({
            'workcenter_id': press.id, 'shift_id': self.env.ref('ceramic_base.shift_a').id, 'reason': 'mechanical', 'date_start': fields.Datetime.now() - timedelta(hours=30),
            'date_end': fields.Datetime.now() - timedelta(hours=29, minutes=20), 'description': 'Hydraulic oil leak on Press 1'}).action_maintenance()
        self._as(self.env['ceramic.downtime'], 'operator').create({
            'workcenter_id': kiln.id, 'reason': 'changeover', 'date_start': fields.Datetime.now() - timedelta(hours=54), 'date_end': fields.Datetime.now() - timedelta(hours=53)})
        report = self._as(self.env['ceramic.shift.report'], 'operator').create({
            'date': self._today(-4), 'shift_id': self.env.ref('ceramic_base.shift_a').id, 'workcenter_id': press.id, 'handover': 'Die temperature stable. Watch thickness on cavity 2.',
            'pending_work': 'Clean powder hopper'})
        report.action_handover()

    def _demo_tiles_sales(self, premium, wall, slab, step, sorting):
        dealer, late, builder, retail = (self._get(f'partner_{k}') for k in ('dealer', 'late', 'builder', 'retail'))
        # 100 m² with 5% wastage is 73 boxes
        order = self._sale('area', dealer, [{'product_id': premium.id, 'ceramic_area_needed': 100, 'ceramic_wastage': 5}], ceramic_agent_id=self._get('partner_architect').id, ceramic_commission_pct=2)
        gate, invoice = self._deliver(order, 'GJ03BT1122')
        self._pay(invoice)
        gate.write({'received_on': self._today(), 'received_by': 'Store keeper'})
        self._as(gate, 'gate').action_delivered()
        big = self._sale('stock', dealer, [{'product_id': premium.id, 'product_uom_qty': 700, 'discount': 4}, {'product_id': wall.id, 'product_uom_qty': 100}])
        gate, invoice = self._deliver(big, 'GJ36T9087', tolerance=0.3)
        gate.write({'received_on': self._today(), 'received_by': 'Patel Tiles godown', 'broken_boxes': 3, 'shortage_boxes': 1})
        self._as(gate, 'gate').action_delivered()
        self._as(gate.claim_ids, 'gate').action_send()
        # Approval cases
        self._sale('credit', late, [{'product_id': wall.id, 'product_uom_qty': 400}])
        discount = self._sale('discount', retail, [{'product_id': slab.id, 'product_uom_qty': 30, 'discount': 9}])
        self._as(discount, 'sales_manager').action_ceramic_approve()
        self._as(discount, 'sales').action_confirm()
        project = self._sale('project', builder, [{'product_id': premium.id, 'product_uom_qty': 900, 'ceramic_basis': 'sqft', 'ceramic_basis_price': 38,
                                                   'ceramic_shade_id': self._shade('S-22').id}], role='sales_manager')
        self.env['sale.order.line'].browse(project.order_line.ids)._compute_ceramic_free()
        self._sale('quote', retail, [{'product_id': step.id, 'product_uom_qty': 40, 'ceramic_basis': 'sqm', 'ceramic_basis_price': 740}], confirm=False)
        vehicle = self._as(self.env['ceramic.gate.pass'], 'gate').create({'kind': 'dispatch', 'vehicle_no': 'MH04KU5510', 'driver': 'Salim', 'transporter_id': self._get('partner_transport').id, 'empty_weight': 9200, 'vehicle_capacity': 30000})
        discount.picking_ids.ceramic_gate_pass_id = vehicle.id
        vehicle.action_start_loading()
        # Samples, complaint, breakage, regrade
        sample = self._as(self.env['ceramic.sample.request'], 'sales').create({
            'partner_id': retail.id, 'lead_id': self._get('lead_expo1').id, 'follow_up': self._today(5), 'line_ids': [Command.create({'product_id': premium.id, 'quantity': 1, 'remark': '2 pieces'})]})
        sample.action_submit()
        self._as(sample, 'sales_manager').action_approve()
        sample.action_send()
        lot = big.picking_ids.move_ids.filtered(lambda m: m.product_id == premium).move_line_ids.lot_id[:1]
        complaint = self._as(self.env['ceramic.complaint'], 'sales').create({
            'partner_id': dealer.id, 'invoice_id': big.invoice_ids[:1].id, 'lot_id': lot.id, 'quantity': 25, 'kind': 'shade', 'contact': 'Mr Patel, +91 90000 11111',
            'description': 'Customer sees a slight shade difference between two walls.', 'site_address': 'Bungalow 12, Ahmedabad'})
        complaint.action_inspect()
        self._as(complaint, 'quality').write({'visit_date': self._today(), 'visited_by_id': self._get('user_quality').id, 'opinion': 'Light angle makes the wall look darker. Lot is within the master range. Goodwill credit suggested.'})
        self._as(complaint, 'quality').action_to_decision()
        self._as(complaint, 'sales_manager').write({'decision': 'credit', 'amount': 6000, 'visit_cost': 1800})
        self._as(complaint, 'sales_manager').action_approve()
        self._as(complaint, 'sales_manager').action_settle()
        self._as(complaint.sudo().credit_id, 'accounts').action_post()
        store = self.env['stock.quant'].search([('product_id', '=', premium.id), ('location_id.usage', '=', 'internal'), ('ceramic_free', '>', 50)], limit=1)
        self._as(self.env['ceramic.breakage'], 'store').create({
            'product_id': premium.id, 'lot_id': store.lot_id.id, 'location_id': store.location_id.id, 'quantity': 2, 'place': 'handling', 'cause': 'forklift'}).action_post()
        regrade = self._as(self.env['ceramic.regrade'], 'quality').create({
            'lot_id': store.lot_id.id, 'location_id': store.location_id.id, 'quantity': 10, 'grade': 'standard', 'reason': 'Edge chips found on re-check'})
        regrade.action_submit()
        self._as(regrade, 'quality_manager').action_approve()
        # Scheme, commission, plan
        scheme = self._as(self.env['ceramic.scheme'], 'sales_manager').create({
            'title': 'Winter Lifting Scheme', 'date_from': self._today(-30), 'date_to': self._today(60), 'segment': 'tile',
            'line_ids': [Command.create({'minimum': 100000, 'percent': 1}), Command.create({'minimum': 400000, 'percent': 2})]})
        scheme.action_start()
        scheme.action_calculate()
        statement = self._as(self.env['ceramic.commission'], 'finance_manager').create({'partner_id': self._get('partner_architect').id, 'date_from': self._today(-30), 'date_to': self._today()})
        statement.action_calculate()
        plan = self._as(self.env['ceramic.production.plan'], 'production_manager').create({'warehouse_id': self._warehouse().id, 'segment': 'tile'})
        plan.action_fetch_demand()
        self._demo_tiles_export(premium)

    def _demo_tiles_export(self, premium):
        usd = self.env.ref('base.USD')
        usd.active = True
        self.env['res.currency.rate'].create({'name': self._today(-10), 'currency_id': usd.id, 'company_id': self.env.company.id, 'inverse_company_rate': 88.0})
        pricelist = self._make('pricelist_usd', 'product.pricelist', name='Export USD', currency_id=usd.id, company_id=self.env.company.id)
        order = self._sale('export', self._get('partner_buyer'), [{'product_id': premium.id, 'product_uom_qty': 880, 'price_unit': 7.9, 'tax_ids': [Command.set(self._tax('igst_sale_0_exp_lut').ids)]}],
                           role='export', pricelist_id=pricelist.id)
        shipment = self._as(self.env['ceramic.export.shipment'], 'export').create({
            'partner_id': self._get('partner_buyer').id, 'order_ids': [Command.set(order.ids)], 'incoterm_id': self.env.ref('account.incoterm_FOB').id,
            'port_loading': 'Mundra', 'port_discharge': 'Jebel Ali', 'final_destination': 'Dubai', 'vessel': 'MV Gulf Star 214W', 'booking_no': 'BKG-55210',
            'date_sail': self._today(6), 'date_arrive': self._today(11), 'shipping_bill_no': '7788123', 'shipping_bill_date': self._today(), 'lut_no': 'AD2404260012345',
            'marks': 'AL NOOR / DUBAI / MADE IN INDIA', 'lc_no': 'LC-88120', 'lc_bank': 'Emirates Bank', 'lc_amount': 6952, 'lc_expiry': self._today(45), 'lc_latest_ship': self._today(15),
            'inspection_done': True, 'container_ids': [Command.create({
                'container_no': 'MSKU7788120', 'seal_no': 'IN554120', 'kind': '20', 'tare_weight': 1100,
                'line_ids': [Command.create({'product_id': premium.id, 'boxes': 880})]})],
            'benefit_ids': [Command.create({'kind': 'drawback', 'amount': 8200})]})
        self._as(shipment, 'finance_manager').write({'cost_ids': [Command.create({'kind': k, 'amount': a}) for k, a in (('inland', 24000), ('clearing', 9500), ('port', 14000))]})
        shipment.action_ready()
        shipment.action_ship()
