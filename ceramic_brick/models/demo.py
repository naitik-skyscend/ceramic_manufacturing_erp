from odoo import Command, models


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['brick']

    def _demo_brick(self):
        self._make('wh_brick', 'stock.warehouse', name='Brick and Refractory Plant', code='BRK', company_id=self.env.company.id)
        stock = self._warehouse('brick').lot_stock_id
        extruder = self._workcenter('extruder', 'Brick Extruder', 'brick', 'press', 6000, warehouse='brick')
        kiln = self._workcenter('hoffman', 'Chamber Kiln', 'brick', 'kiln', 1500, 'HK', 'brick')
        sorting = self._workcenter('brick_sort', 'Brick Sorting Yard', 'brick', 'sorting', 4000, 'BS', 'brick')
        clay = self._raw('red_clay', 'Red Brick Clay', 'brick', 420, 12, 'uom.product_uom_ton', hsn='25084090')
        self._stock(clay, 600, 'RCL-0912', stock)
        grade = self.env.ref('ceramic_base.attribute_grade')
        size = self.env['ceramic.size'].create({'length': 230, 'width': 110, 'thickness': 75})
        template = self._make(
            'tmpl_brick', 'product.template', name='Red Clay Brick 230x110x75', type='consu', is_storable=True, tracking='lot', categ_id=self._category('brick', 'Bricks and Refractories').id,
            uom_id=self.env.ref('uom.product_uom_unit').id, uom_ids=[Command.set(self.env.ref('ceramic_base.uom_thousand').ids)], list_price=8.5, weight=3.0, l10n_in_hsn_code='69041000',
            ceramic_segment='brick', ceramic_body='red', ceramic_size_id=size.id, ceramic_firing_temp=980, ceramic_expected_loss=10, ceramic_qc_required=True, brick_class='10 N/mm²', brick_density=1750,
            taxes_id=[Command.set(self._tax('igst_sale_12').ids)],
            attribute_line_ids=[Command.create({'attribute_id': grade.id, 'value_ids': [Command.set(grade.value_ids.ids)]})])
        for ptav in template.attribute_line_ids.product_template_value_ids:
            ptav.price_extra = {'premium': 0, 'standard': -2, 'commercial': -4}[ptav.product_attribute_value_id.ceramic_grade]
        brick = template.product_variant_ids.filtered(lambda p: p.ceramic_grade == 'premium')
        self._bom('brick', brick, 1000, [(clay, 3.6)], [('fuel', 0.16, 9.5), ('power', 0.02, 7.8), ('labour', 1, 0.9), ('overhead', 1, 0.5)])
        order = self._mo('brick', brick, 30000, 'brick', start=-20)
        team = self._get('partner_contractor')
        stage = lambda key: self.env.ref(f'ceramic_brick.stage_{key}')
        self._log(order, stage('shape'), 30000, 29600, 250, 150, -20, extruder, team=team)
        rows = self.env['ceramic.drying.row']
        for name, laid, rain, broken in (('Row 7', 15000, 220, 90), ('Row 8', 14600, 180, 110)):
            row = self._as(self.env['ceramic.drying.row'], 'operator').create({
                'production_id': order.id, 'row': name, 'laid_qty': laid, 'rain_qty': rain, 'broken_qty': broken, 'date_in': self._today(-20), 'moisture': 2.1})
            row.action_dry()
            rows |= row.sudo()
        run = self._kiln(order, kiln, 29000, 28400, 4600, -8, 0, 'coal', 985, 2880, position='Chambers 5 and 6')
        for chamber, row, loaded, out in (('Chamber 5', rows[0], 14690, 14380), ('Chamber 6', rows[1], 14310, 14020)):
            cycle = self._as(self.env['ceramic.chamber.cycle'], 'operator').create({
                'workcenter_id': kiln.id, 'chamber': chamber, 'production_id': order.id, 'kiln_run_id': run.id, 'row_ids': [Command.set(row.ids)], 'loaded_qty': loaded, 'team_id': team.id,
                'date_load': self._today(-12), 'date_fire': self._today(-10), 'date_cool': self._today(-7), 'date_unload': self._today(-4), 'unloaded_qty': out})
            cycle.action_fire()
            cycle.action_cool()
            cycle.action_unload()
        self._log(order, stage('kiln'), 29000, 28400, 600, 0, -4, kiln, team=team)
        under = self.env.ref('ceramic_brick.defect_brick_1')
        self._sort(order, 28400, [('good', 'premium', None, None, 25000, None), ('good', 'standard', None, None, 2100, None), ('good', 'commercial', None, None, 700, None), ('reject', False, None, None, 600, under)], run, sorting, -3)
        self._as(order, 'production_manager').action_ceramic_close()
        for lot in order.ceramic_sorting_ids.line_ids.lot_id:
            self._test(lot, day=-2)
        order.action_ceramic_cost_sheet()
        self._sale('brick', self._get('partner_builder'), [{'product_id': brick.id, 'product_uom_qty': 12, 'product_uom_id': self.env.ref('ceramic_base.uom_thousand').id, 'price_unit': 8300}],
                   role='sales_manager', warehouse_id=self._warehouse('brick').id)
        # A refractory with expiry and certificate
        castable = self._make(
            'castable', 'product.product', name='High Alumina Castable 70', type='consu', is_storable=True, tracking='lot', uom_id=self.env.ref('ceramic_base.uom_bag_50').id, list_price=2400, standard_price=1500,
            weight=50, l10n_in_hsn_code='38160000', ceramic_segment='brick', ceramic_body='alumina', brick_alumina=70, brick_iron_max=1.5, brick_service_temp=1650,
            categ_id=self._category('brick', 'Bricks and Refractories').id, taxes_id=[Command.set(self._tax('sgst_sale_18').ids)])
        lot = self._stock(castable, 400, 'HAC70-1226', stock, ceramic_production_date=self._today(-30), ceramic_expiry=self._today(150))
        self._test(lot, values={'Alumina': 71.2, 'Iron': 1.1}, plan_id=self.env.ref('ceramic_brick.plan_refractory').id)
