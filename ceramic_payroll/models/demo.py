from datetime import datetime, time, timedelta

import pytz

from odoo import Command, fields, models

WORKERS = [
    # name, department, type, pay type, basic, da, hra, travel, other, day rate, line
    ('Amit Vora', 'Production', 'staff', 'month', 12000, 0, 9000, 5000, 4000, 0, 'press'), ('Bhavesh Rana', 'Production', 'worker', 'month', 11000, 4000, 3000, 1000, 0, 0, 'press'),
    ('Chirag Solanki', 'Production', 'worker', 'month', 11000, 4000, 3000, 1000, 0, 0, 'kiln'), ('Deepak Makwana', 'Production', 'worker', 'month', 10500, 3800, 2600, 900, 0, 0, 'kiln'),
    ('Ganesh Thakor', 'Production', 'worker', 'day', 0, 0, 0, 0, 0, 620, 'glaze'), ('Harish Dabhi', 'Production', 'worker', 'day', 0, 0, 0, 0, 0, 620, 'glaze'),
    ('Imran Shaikh', 'Production', 'worker', 'day', 0, 0, 0, 0, 0, 640, 'polish'), ('Jayesh Parmar', 'Sorting', 'worker', 'piece', 0, 0, 0, 0, 0, 0, 'sort'),
    ('Kalu Bharwad', 'Sorting', 'worker', 'piece', 0, 0, 0, 0, 0, 0, 'sort'), ('Lalji Koli', 'Sorting', 'worker', 'piece', 0, 0, 0, 0, 0, 0, 'sort'),
    ('Manoj Trivedi', 'Laboratory', 'staff', 'month', 18000, 0, 9000, 3000, 2000, 0, None), ('Neha Joshi', 'Laboratory', 'staff', 'month', 16000, 0, 8000, 3000, 1000, 0, None),
    ('Omkar Desai', 'Maintenance', 'worker', 'month', 13000, 4500, 4000, 1200, 0, 0, 'press'), ('Paresh Gohil', 'Maintenance', 'worker', 'month', 12500, 4500, 3800, 1200, 0, 0, 'kiln'),
    ('Rekha Shah', 'Accounts', 'staff', 'month', 22000, 0, 11000, 4000, 3000, 0, None), ('Sachin Patel', 'Sales', 'staff', 'month', 24000, 0, 12000, 6000, 3000, 0, None),
    ('Tejas Modi', 'Dispatch', 'worker', 'month', 10000, 3600, 2500, 900, 0, 0, None), ('Umesh Chavda', 'Dispatch', 'driver', 'month', 11500, 3900, 3000, 900, 0, 0, None),
    ('Vijay Mori', 'Store', 'worker', 'month', 10500, 3700, 2600, 900, 0, 0, None), ('Yash Bhatt', 'Production', 'apprentice', 'month', 9000, 0, 2000, 1000, 0, 0, 'mill'),
]


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['payroll']

    def _demo_payroll(self):
        self._user('hr', 'Kavita HR', 'ceramic_payroll.group_hr_user')
        self._user('hr_manager', 'Mahendra HR Manager', 'ceramic_payroll.group_hr_manager')
        company = self.env.company
        month = fields.Date.add(self._today().replace(day=1), months=-1)
        last = self._today().replace(day=1) - timedelta(days=1)
        tz = pytz.timezone('Asia/Kolkata')
        utc = lambda day, hour, minute=0: tz.localize(datetime.combine(day, time(hour, minute))).astimezone(pytz.utc).replace(tzinfo=None)
        employees = self.env['hr.employee']
        lines = {k: self.env.ref(f'ceramic_base.demo_wc_{k}', raise_if_not_found=False) for k in ('press', 'kiln', 'glaze', 'polish', 'sort', 'mill')}
        for number, (name, department, kind, pay, basic, da, hra, travel, other, day_rate, line) in enumerate(WORKERS, 1):
            unit = self.env['hr.department'].search([('name', '=', department), ('company_id', '=', company.id)], limit=1) or self.env['hr.department'].create({'name': department, 'company_id': company.id})
            employee = self._make(f'employee_{number}', 'hr.employee', name=name, department_id=unit.id, company_id=company.id, barcode=f'CER{number:04d}', job_title=f'{department} {kind}'.title(), tz='Asia/Kolkata')
            employees |= employee
            self.env['ceramic.salary'].create({
                'employee_id': employee.id, 'worker_type': kind, 'pay_type': pay, 'date_from': fields.Date.add(month, months=-6), 'basic': basic, 'da': da, 'hra': hra, 'travel': travel, 'other': other,
                'day_rate': day_rate, 'workcenter_id': lines.get(line).id if lines.get(line) else False, 'warehouse_id': self._warehouse().id, 'uan': f'1009000{number:05d}', 'bank_account': f'50100{number:07d}', 'bank_ifsc': 'HDFC0000123',
                'pf': kind != 'apprentice'})
            values, day = [], month
            while day <= last:
                absent = (number * 7 + day.day) % 29 == 0 and number % 3 == 0
                if day.weekday() != 6 and not absent:
                    night = kind == 'worker' and pay == 'month' and number % 4 == 2 and day.day > 15
                    start = utc(day, 22) if night else utc(day, 6, number % 6)
                    values.append({'employee_id': employee.id, 'check_in': start, 'check_out': start + timedelta(hours=8, minutes=5)})
                day += timedelta(days=1)
            self.env['hr.attendance'].create(values)
        today_in = utc(self._today(), 0, 30)
        self.env['hr.attendance'].create([{'employee_id': e.id, 'check_in': today_in} for e in employees[:17]])
        # Overtime, loan, deductions and piece work
        for index, hours in ((1, 4), (2, 3), (12, 6)):
            overtime = self._as(self.env['ceramic.overtime'], 'hr').create({'employee_id': employees[index].id, 'date': month + timedelta(days=9), 'hours': hours, 'reason': 'Kiln restart', 'consent': True})
            self._as(overtime, 'hr_manager').action_approve()
        loan = self._as(self.env['ceramic.loan'], 'hr').create({'employee_id': employees[1].id, 'date': month - timedelta(days=10), 'amount': 20000, 'instalment': 2500, 'recovery_from': month, 'reason': 'Family medical'})
        self._as(loan, 'hr_manager').action_approve()
        for employee in employees[1:9]:
            self._as(self.env['ceramic.deduction'], 'hr').create({'employee_id': employee.id, 'date': month + timedelta(days=20), 'kind': 'canteen', 'amount': 650})
        roster = self._as(self.env['ceramic.roster'], 'hr').create({'date_from': self._today(-self._today().weekday()), 'date_to': self._today(6 - self._today().weekday()), 'department_id': employees[0].department_id.id})
        roster.action_fill()
        roster.action_publish()
        for item, employee in (('shoes', employees[1]), ('mask', employees[2]), ('phone', employees[15])):
            self._as(self.env['ceramic.issue'], 'hr').create({'employee_id': employee.id, 'item': item, 'must_return': item == 'phone', 'value': 9000 if item == 'phone' else 0})
        self._as(self.env['ceramic.worker.record'], 'hr').create([
            {'employee_id': employees[2].id, 'kind': 'dust', 'date': self._today(-370), 'date_next': self._today(-5), 'result': 'Normal'},
            {'employee_id': employees[1].id, 'kind': 'induction', 'date': self._today(-200), 'result': 'Completed'},
            {'employee_id': employees[10].id, 'kind': 'review', 'date': self._today(-60), 'score': 4, 'result': 'Good'}])
        self._demo_payroll_pieces(month, employees)
        self._demo_payroll_contractor()
        run = self._as(self.env['ceramic.payroll.run'], 'hr').create({'date_from': month})
        run.action_calculate()
        self._as(run, 'hr_manager').action_approve()
        settlement = self._as(self.env['ceramic.settlement'], 'hr').create({
            'employee_id': employees[18].id, 'joined_on': fields.Date.add(self._today(), years=-7, months=-8), 'last_day': self._today(), 'pending_salary': 13100, 'leave_days': 9, 'bonus_months': 8})
        settlement.write({'clear_store': True, 'clear_accounts': True})

    def _demo_payroll_pieces(self, month, employees):
        """Sorting work paid per 100 accepted pieces, on an order of its own."""
        stage = self.env['ceramic.stage'].search([('segment', '=', 'tile')], order='sequence desc', limit=1) or self.env['ceramic.stage'].create({'name': 'Sorting and Packing', 'segment': 'tile', 'sequence': 90})
        self.env['ceramic.piece.rate'].create({'stage_id': stage.id, 'per': 100, 'rate': 55, 'date_from': fields.Date.add(month, months=-6), 'company_id': self.env.company.id})
        product = self._make('packing_work', 'product.product', name='Tile Packing Work', type='consu', ceramic_segment='tile', sale_ok=False)
        order = self._make('mo_packing_work', 'mrp.production', name='Packing Work (Demo)', product_id=product.id, product_qty=1, company_id=self.env.company.id, ceramic_is_trial=True,
                           picking_type_id=self._warehouse().manu_type_id.id)
        log = self.env['ceramic.stage.log'].create({'production_id': order.id, 'stage_id': stage.id, 'date': month + timedelta(days=14), 'input_qty': 92000, 'good_qty': 92000, 'state': 'done',
                                                    'note': 'Packing work of the month, used for piece-rate pay'})
        entry = self._as(self.env['ceramic.piece.entry'], 'hr').create({
            'log_id': log.id, 'line_ids': [Command.create({'employee_id': e.id, 'quantity': q}) for e, q in zip(employees[7:10], (34000, 33000, 21000))]})
        entry.action_confirm()

    def _demo_payroll_contractor(self):
        contractor = self._get('partner_contractor')
        contractor.write({'contractor_licence': 'CL-GJ-4471', 'contractor_licence_expiry': self._today(200), 'contractor_workers': 120, 'contractor_pf': 'GJRAJ0044710', 'contractor_esi': '37000447100001'})
        shift = self.env.ref('ceramic_base.shift_a')
        for day in range(-6, 1):
            self._as(self.env['ceramic.contractor.attendance'], 'hr').create({'partner_id': contractor.id, 'date': self._today(day), 'shift_id': shift.id, 'skilled': 18, 'unskilled': 40 + day})
        bill = self._as(self.env['ceramic.contractor.bill'], 'hr').create({
            'partner_id': contractor.id, 'date_from': self._today(-6), 'date_to': self._today(), 'pf_proof': 'PF-CH-88123', 'esi_proof': 'ESI-CH-4410', 'proof_checked': True,
            'tax_ids': [Command.set(self._tax('sgst_purchase_18').ids)],
            'line_ids': [Command.create({'name': 'Skilled workers', 'basis': 'days', 'quantity': 126, 'rate': 680}), Command.create({'name': 'Unskilled workers', 'basis': 'days', 'quantity': 259, 'rate': 540})]})
        bill.action_check()
        self._as(bill, 'hr_manager').action_approve()
