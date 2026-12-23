from odoo import Command, models


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['technical']

    def _demo_technical(self):
        self._make('wh_tech', 'stock.warehouse', name='Technical Ceramics Unit', code='TEC', company_id=self.env.company.id)
        stock = self._warehouse('tech').lot_stock_id
        press = self._workcenter('iso', 'Isostatic Press', 'technical', 'press', 40, warehouse='tech')
        furnace = self._workcenter('furnace', 'High Temperature Furnace', 'technical', 'kiln', 20, 'HT', 'tech')
        inspection = self._workcenter('tech_sort', 'Inspection Room', 'technical', 'sorting', 30, 'IR', 'tech')
        powder = self._raw('alumina', 'Alumina Powder 99.5%', 'technical', 340, hsn='28182010')
        self._stock(powder, 500, 'AL995-7781', stock, ceramic_source='Supplier batch 7781')
        product = self._make('tech_sleeve', 'product.product', name='Alumina Wear Sleeve 50x40x80', type='consu', is_storable=True, tracking='lot', uom_id=self.env.ref('uom.product_uom_unit').id, list_price=1450, weight=0.22,
                             ceramic_segment='technical', ceramic_body='alumina', ceramic_firing_temp=1620, ceramic_expected_loss=15, ceramic_qc_required=True, l10n_in_hsn_code='69091100',
                             categ_id=self._category('tech', 'Technical Ceramics').id, taxes_id=[Command.set(self._tax('sgst_sale_18').ids)])
        buyer = self._make('partner_tech', 'res.partner', name='Precision Pumps Ltd', is_company=True, ceramic_type='brand', country_id=self.env.ref('base.in').id, state_id=self.env.ref('base.state_in_mh').id, city='Pune')
        drawing = self._as(self.env['ceramic.drawing'], 'sales_manager').create({
            'drawing_no': 'PP-2207', 'revision': 'B', 'title': 'Wear Sleeve', 'partner_id': buyer.id, 'product_id': product.id, 'material': 'al99', 'shrinkage': 17, 'density_min': 3.85,
            'line_ids': [Command.create({'name': n, 'nominal': v, 'tol_minus': a, 'tol_plus': b, 'critical': c}) for n, v, a, b, c in (
                ('Outer diameter', 50, 0.02, 0.02, True), ('Inner diameter', 40, 0, 0.03, True), ('Length', 80, 0.1, 0.1, False))]})
        self._as(drawing, 'quality_manager').action_approve()
        estimate = self._as(self.env['ceramic.estimate'], 'sales_manager').create({
            'drawing_id': drawing.id, 'quantity': 200, 'powder_kg': 0.29, 'powder_rate': 340, 'tooling': 24000, 'process_minutes': 22, 'machine_rate': 900, 'firing_cost': 95, 'yield_pct': 85, 'margin_pct': 30})
        estimate.action_quote()
        self._as(estimate.sudo().order_id, 'sales_manager').write({'warehouse_id': self._warehouse('tech').id})
        self._as(estimate.sudo().order_id, 'sales_manager').action_confirm()
        program = self._make('program_al', 'ceramic.sinter.program', name='Alumina 1620 °C, 2 hours', material='al99', purpose='sinter', atmosphere='air',
                             step_ids=[Command.create({'sequence': i, 'ramp': r, 'target': t, 'hold': h}) for i, (r, t, h) in enumerate(((60, 600, 60), (150, 1200, 30), (120, 1620, 120), (180, 200, 0)))])
        self._bom('tech', product, 1, [(powder, 0.29)], [('power', 14, 7.8), ('labour', 1, 180), ('tool', 1, 60), ('overhead', 1, 110)])
        order = self._mo('tech', product, 240, 'tech', start=-9)
        stage = lambda key: self.env.ref(f'ceramic_technical.stage_{key}')
        self._log(order, stage('powder'), 240, 240, day=-9)
        self._log(order, stage('shape'), 240, 234, 4, 2, -8, press)
        piece = self._as(self.env['ceramic.first.piece'], 'quality').create({'production_id': order.id, 'density': 3.89})
        for line, value in zip(piece.line_ids, (50.01, 40.02, 80.04)):
            line.measured = value
        self._as(piece, 'quality_manager').action_approve()
        run = self._kiln(order, furnace, 234, 226, 3164, -4, 0, 'power', 1620, 1800, position='Tray 1 to 6')
        run.sinter_program_id = program.id
        self._log(order, stage('sinter'), 234, 226, 8, 0, -4, furnace)
        self._log(order, stage('grind'), 226, 220, 2, 4, -2)
        size = self.env.ref('ceramic_technical.defect_technical_1')
        self._sort(order, 220, [('good', False, None, None, 212, None), ('reject', False, None, None, 8, size)], run, inspection, -1)
        self._as(order, 'production_manager').action_ceramic_close()
        self._test(order.ceramic_sorting_ids.line_ids.lot_id, values={'Density': 3.89, 'Hardness': 1580})
        order.action_ceramic_cost_sheet()
