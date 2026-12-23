from odoo import Command, models


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['raw']

    def _demo_raw(self):
        yard = self._get('loc_yard')
        mine = self._make('mine', 'ceramic.mine', name='Bhuj Mine 4', lease_no='ML-2291', lease_expiry=self._today(900), partner_id=self._get('partner_clay').id, mineral='China clay', place='Mamuara, Kutch', royalty_rate=60, company_id=self.env.company.id,
                          dispatch_ids=[Command.create({'royalty_pass': f'RP-880{n}', 'vehicle_no': 'GJ12AB4321', 'heap': 'H-3', 'tonnes': 29 + n, 'date': self._today(-10 + n)}) for n in range(1, 5)])
        crude = self._raw('crude', 'Crude China Clay', 'raw', 900, 18, 'uom.product_uom_ton', hsn='25070010')
        crude_lot = self._stock(crude, 200, 'CRUDE-H3', yard, ceramic_source='Bhuj Mine 4', raw_mine_id=mine.id, raw_sio2=52, raw_al2o3=32, raw_fe2o3=0.9, raw_loi=11.5, raw_whiteness=72)
        washed = self._make('washed', 'product.product', name='Washed China Clay, Grade A', type='consu', is_storable=True, tracking='lot', uom_id=self.env.ref('uom.product_uom_kgm').id, list_price=6.8, weight=1, ceramic_segment='raw',
                            ceramic_qc_required=True, l10n_in_hsn_code='25070021', categ_id=self._category('rawsale', 'Raw Materials for Sale').id, taxes_id=[Command.set(self._tax('sgst_sale_18').ids)])
        processing = self._as(self.env['ceramic.processing'], 'operator').create({
            'source_lot_id': crude_lot.id, 'source_location_id': yard.id, 'input_qty': 60, 'product_id': washed.id, 'dest_location_id': yard.id, 'process_cost': 42000,
            'step_ids': [Command.create({'sequence': i, 'kind': k, 'hours': h, 'output_qty': q}) for i, (k, h, q) in enumerate((('crushing', 4, 59500), ('washing', 9, 41000), ('drying', 14, 37800), ('grinding', 7, 37500), ('magnetic', 5, 37200), ('bagging', 6, 37000)))]})
        processing.action_start()
        processing.write({'output_qty': 37000, 'sio2': 47, 'al2o3': 37.2, 'fe2o3': 0.42, 'loi': 13.1, 'whiteness': 86})
        processing.action_done()
        lot_a = processing.sudo().lot_id
        self._test(lot_a, values={'Iron': 0.42, 'Moisture': 9, 'Whiteness': 86})
        # A lot with too much iron is blended down to the limit.
        lot_b = self._stock(washed, 20000, 'WCC-HIGHFE', yard, raw_sio2=49, raw_al2o3=35.5, raw_fe2o3=0.8, raw_loi=12.4, raw_whiteness=79)
        blend = self._as(self.env['ceramic.blend'], 'operator').create({
            'product_id': washed.id, 'location_id': yard.id, 'quantity': 10000, 'target_sio2': 47.5, 'target_al2o3': 36.8, 'max_fe2o3': 0.55,
            'line_ids': [Command.create({'lot_id': lot_a.id}), Command.create({'lot_id': lot_b.id})]})
        blend.action_suggest()
        blend.action_done()
        self._test(blend.sudo().lot_id, values={'Iron': 0.52, 'Moisture': 9.4, 'Whiteness': 84})
        self._sale('raw', self._get('partner_builder'), [{'product_id': washed.id, 'product_uom_qty': 8000}], role='sales_manager')
