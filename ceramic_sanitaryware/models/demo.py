from datetime import timedelta

from odoo import Command, fields, models


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['sanitaryware']

    def _demo_sanitaryware(self):
        self._make('wh_sanitary', 'stock.warehouse', name='Sanitaryware Plant', code='SAN', company_id=self.env.company.id)
        bench = self._workcenter('bench', 'Casting Bench A', 'sanitary', 'casting', 25, warehouse='sanitary')
        kiln = self._workcenter('tunnel', 'Tunnel Kiln', 'sanitary', 'kiln', 40, 'TK', 'sanitary')
        sorting = self._workcenter('san_sort', 'Sanitary Sorting', 'sanitary', 'sorting', 60, 'SS', 'sanitary')
        stock = self._warehouse('sanitary').lot_stock_id
        slip = self._raw('slip', 'Vitreous China Body Mix', 'sanitary', 14, hsn='38249900')
        glaze = self._raw('san_glaze', 'White Zircon Glaze', 'sanitary', 62, hsn='32072010')
        self._stock(slip, 20000, 'SLIP-0912', stock)
        self._stock(glaze, 2000, 'ZRG-0912', stock)
        grade = self.env.ref('ceramic_base.attribute_grade')
        values = grade.value_ids.filtered(lambda v: v.ceramic_grade in ('premium', 'standard'))

        def piece(key, name, kind, price, weight, cost, **extra):
            template = self._make(
                f'tmpl_{key}', 'product.template', name=name, type='consu', is_storable=True, tracking='lot', categ_id=self._category('san', 'Sanitaryware').id,
                uom_id=self.env.ref('uom.product_uom_unit').id, list_price=price, weight=weight, l10n_in_hsn_code='69101000', ceramic_segment='sanitary', ceramic_body='vitreous',
                sanitary_type=kind, sanitary_colour='White', ceramic_firing_temp=1220, ceramic_expected_loss=12, ceramic_qc_required=True,
                taxes_id=[Command.set(self._tax('sgst_sale_18').ids)],
                attribute_line_ids=[Command.create({'attribute_id': grade.id, 'value_ids': [Command.set(values.ids)]})], **extra)
            for ptav in template.attribute_line_ids.product_template_value_ids:
                ptav.price_extra = 0 if ptav.product_attribute_value_id.ceramic_grade == 'premium' else -price * 0.3
            for variant in template.product_variant_ids:
                variant.standard_price = cost
            return template.product_variant_ids.filtered(lambda p: p.ceramic_grade == 'premium')

        closet = piece('closet', 'Aqua Closet', 'two_piece', 4200, 26, 1650, sanitary_trap='s', sanitary_trap_size=220, sanitary_flush='3 / 6', sanitary_fittings='Fixing screws, flange')
        cistern = piece('cistern', 'Aqua Cistern', 'cistern', 2300, 12, 900, sanitary_flush='3 / 6', sanitary_fittings='Dual flush valve')
        basin = piece('basin', 'Oval Counter Basin', 'basin', 1900, 9, 720)
        seat = self._make('seat', 'product.product', name='Soft-close Seat Cover', type='consu', is_storable=True, standard_price=420, list_price=900, ceramic_segment='sanitary',
                          uom_id=self.env.ref('uom.product_uom_unit').id, categ_id=self._category('san', 'Sanitaryware').id, l10n_in_hsn_code='39222000')
        quality = {'ceramic_production_date': self._today(-25)}
        self._stock(cistern, 180, 'CIS-0912', stock, **quality)
        self._stock(basin, 140, 'BAS-0912', stock, **quality)
        self._stock(seat, 250, None, stock)
        # A set is sold as one line, while stock is kept by piece.
        bundle = self._make('set', 'product.product', name='Aqua Closet Set', type='consu', is_storable=True, list_price=7200, uom_id=self.env.ref('ceramic_base.uom_set').id,
                            ceramic_segment='sanitary', categ_id=self._category('san', 'Sanitaryware').id, l10n_in_hsn_code='69101000', taxes_id=[Command.set(self._tax('sgst_sale_18').ids)])
        self._make('bom_set', 'mrp.bom', product_tmpl_id=bundle.product_tmpl_id.id, product_qty=1, uom_id=bundle.uom_id.id, type='phantom', company_id=self.env.company.id, ceramic_state='approved',
                   bom_line_ids=[Command.create({'product_id': p.id, 'product_qty': 1}) for p in (closet, cistern, seat)])
        self._bom('closet', closet, 1, [(slip, 31), (glaze, 2.2)], [('fuel', 5.4, 62), ('power', 9, 7.8), ('labour', 1, 210), ('tool', 1, 55), ('overhead', 1, 140)])
        moulds = [self._make(f'mould_{n}', 'ceramic.tool', title=f'Aqua Closet Mould {n:02d}', kind='mould', product_tmpl_id=closet.product_tmpl_id.id, life_limit=100, warn_pct=85,
                             used=used, cost=9500, location='Bench A', company_id=self.env.company.id) for n, used in ((1, 20), (2, 64), (3, 22), (4, 41))]
        self._make('mould_master', 'ceramic.tool', title='Aqua Closet Master', kind='master', product_tmpl_id=closet.product_tmpl_id.id, life_limit=30, used=4, cost=65000, location='Mould Shop', company_id=self.env.company.id)
        order = self._mo('closet', closet, 100, 'sanitary', start=-6)
        casting = self._as(self.env['ceramic.casting'], 'operator').create({
            'production_id': order.id, 'date': self._today(-6), 'shift_id': self.env.ref('ceramic_base.shift_a').id, 'workcenter_id': bench.id, 'slip_density': 1.81, 'slip_viscosity': 42,
            'slip_temp': 32, 'casting_minutes': 70, 'line_ids': [Command.create({'mould_id': m.id, 'caster': c, 'cast_qty': 25, 'good_qty': g}) for m, c, g in zip(moulds, ('Ramji', 'Ramji', 'Haresh', 'Haresh'), (24, 25, 23, 24))]})
        casting.action_confirm()
        stage = lambda key: self.env.ref(f'ceramic_sanitaryware.stage_{key}')
        self._log(order, stage('finish'), 96, 94, 2, 0, -5)
        self._log(order, stage('drying'), 94, 92, 1, 1, -4)
        self._log(order, stage('glaze'), 92, 92, 0, 0, -3)
        cars = [self._make(f'car_{n}', 'ceramic.kiln.car', name=f'Car {n:02d}', capacity=24, company_id=self.env.company.id) for n in range(1, 5)]
        begin = fields.Datetime.now() - timedelta(days=3)
        run = self._as(self.env['ceramic.kiln.run'], 'operator').create({
            'workcenter_id': kiln.id, 'date_start': begin, 'date_end': begin + timedelta(hours=16), 'cycle_minutes': 960, 'peak_temp': 1222, 'fuel_type': 'gas', 'fuel_start': 90000, 'fuel_end': 90520,
            'line_ids': [Command.create({'production_id': order.id, 'car_id': car.id, 'position': f'Row {i + 1}', 'input_pieces': 23, 'good_pieces': g, 'car_in': begin, 'car_out': begin + timedelta(hours=16)})
                         for i, (car, g) in enumerate(zip(cars, (23, 22, 23, 23)))]})
        for step in ('action_load', 'action_fire', 'action_unload', 'action_close'):
            getattr(run, step)()
        self._log(order, stage('kiln'), 92, 91, 1, 0, -2)
        pin = self.env.ref('ceramic_sanitaryware.defect_sanitary_0')
        # 12 pieces are repaired and fired again. They are counted once, after the second firing.
        self._sort(order, 91, [('good', 'premium', None, None, 72, None), ('good', 'standard', None, None, 5, None), ('refire', False, None, None, 12, pin), ('reject', False, None, None, 2, pin)], run.sudo(), sorting, -2)
        again = self._kiln(order, kiln, 12, 11, 90, -1, 90520, temp=1190, cycle=900, refire=True, position='Row 1')
        self._sort(order, 12, [('good', 'premium', None, None, 9, None), ('good', 'standard', None, None, 2, None), ('reject', False, None, None, 1, None)], again, sorting, -1, 'refire')
        self._as(order, 'production_manager').action_ceramic_close()
        for lot in order.ceramic_sorting_ids.line_ids.lot_id:
            self._test(lot)
        order.action_ceramic_cost_sheet()
        self._sale('sanitary', self._get('partner_builder'), [{'product_id': bundle.id, 'product_uom_qty': 24}, {'product_id': basin.id, 'product_uom_qty': 30}], role='sales_manager', warehouse_id=self._warehouse('sanitary').id)
