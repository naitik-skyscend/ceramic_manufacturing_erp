from odoo import Command, models


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['machinery']

    def _demo_machinery(self):
        categ = self._category('machine', 'Machinery')
        tax = [Command.set(self._tax('sgst_sale_18').ids)]
        roller = self._make('spare_roller', 'product.product', name='Ceramic Kiln Roller 50 mm', type='consu', is_storable=True, list_price=1850, standard_price=1200, categ_id=categ.id, l10n_in_hsn_code='69091990', taxes_id=tax)
        self._stock(roller, 200)
        kiln = self._make('machine_kiln', 'product.product', name='Roller Kiln RK-120', type='consu', list_price=18500000, categ_id=categ.id, l10n_in_hsn_code='84178090', taxes_id=tax, ceramic_segment='machinery',
                          machine_model='RK-120', machine_capacity='12,000 m² per day', machine_power=320, machine_warranty=12, machine_exclusions='Civil work, gas line and chimney', machine_spare_ids=[Command.set(roller.ids)])
        buyer = self._make('partner_machine', 'res.partner', name='Sunrise Vitrified Pvt. Ltd.', is_company=True, ceramic_type='brand', country_id=self.env.ref('base.in').id, state_id=self.env.ref('base.state_in_gj').id, city='Morbi')
        order = self._sale('machine', buyer, [{'product_id': kiln.id, 'product_uom_qty': 1}], role='sales_manager')
        machine = self._as(self.env['ceramic.machine.order'], 'sales_manager').create({
            'order_id': order.id, 'product_id': kiln.id, 'serial_no': 'RK120-2604', 'amount': 18500000,
            'milestone_ids': [Command.create({'sequence': i, 'name': n, 'stage': s, 'percent': p}) for i, (n, s, p) in enumerate((
                ('Advance', 'advance', 30), ('Before dispatch', 'dispatch', 50), ('After installation', 'install', 15), ('After performance trial', 'final', 5)))]})
        machine.action_start()
        for stage in machine.milestone_ids[:2]:
            stage.action_invoice()
            invoice = stage.sudo().invoice_id
            invoice.invoice_date = self._today(-30)
            self._as(invoice, 'accounts').action_post()
            self._pay(invoice)
        machine.action_trial()
        machine.write({'trial_date': self._today(-20), 'trial_result': 'All zones reached set temperature. Speed 2.4 m per minute.', 'trial_passed': True, 'dispatch_date': self._today(-15)})
        machine.invalidate_recordset()
        machine.action_dispatch()
        machine.write({'install_report': 'Kiln installed and gas line tested. No leak.', 'install_date': self._today(-6)})
        machine.action_install()
        machine.write({'site_trial_result': '11,850 m² in 24 hours', 'signed_by': 'Mr Kavathiya, Plant Head'})
        machine.action_accept()
        visit = self._as(self.env['ceramic.service.visit'], 'maintenance').create({
            'machine_id': machine.id, 'kind': 'warranty', 'engineer_id': self._get('user_maintenance').id, 'problem': 'Two rollers with noise in zone 14', 'work_done': 'Rollers changed', 'hours': 3, 'signed_by': 'Shift supervisor',
            'line_ids': [Command.create({'product_id': roller.id, 'quantity': 2})]})
        visit.action_done()
        contract = self._as(self.env['ceramic.service.contract'], 'sales_manager').create({
            'machine_id': machine.id, 'date_start': self._today(365), 'date_end': self._today(730), 'visits': 4, 'amount': 240000})
        contract.action_start()
