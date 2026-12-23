import csv
import io
from calendar import monthrange
from datetime import datetime, time, timedelta

import pytz

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round
from odoo.tools.binary import BinaryBytes

CODES = [
    ('pf_employee', 'PF, Employee Share (%)'), ('pf_employer', 'PF, Employer Share (%)'), ('pf_ceiling', 'PF Wage Ceiling'),
    ('esi_employee', 'ESI, Employee Share (%)'), ('esi_employer', 'ESI, Employer Share (%)'), ('esi_limit', 'ESI Wage Limit'),
    ('wage_share', 'Minimum Wage Share of Pay (%)'), ('overtime', 'Overtime Rate (Times)'), ('pt_limit', 'Professional Tax Applies Above'),
    ('pt_amount', 'Professional Tax per Month'), ('minimum_day', 'Minimum Wage per Day'), ('night', 'Night Allowance per Shift'),
    ('attendance_bonus', 'Full Attendance Bonus'), ('bonus', 'Yearly Bonus (%)'), ('settle_days', 'Final Settlement Working Days'),
]
EARNINGS = ('basic', 'da', 'hra', 'travel', 'other', 'incentive', 'overtime', 'night', 'attendance', 'piece', 'topup')


def rupees(value):
    return float_round(value, precision_digits=0)


class CeramicStatutoryRate(models.Model):
    _name = 'ceramic.statutory.rate'
    _description = 'Statutory Rate'
    _order = 'code, date_from desc'

    code = fields.Selection(CODES, 'Rate', required=True)
    date_from = fields.Date('From', required=True)
    value = fields.Float(required=True, digits=(16, 4))
    state_id = fields.Many2one('res.country.state', 'State', help="Leave empty for all of India.")
    note = fields.Char('Source or Remark')

    @api.model
    def _value(self, code, day, state=None):
        """Latest rate for the date. A state rate wins over the general rate."""
        rates = self.search([('code', '=', code), ('date_from', '<=', day), ('state_id', 'in', (state.id if state else False, False))], order='date_from desc, id desc')
        return (rates.filtered('state_id')[:1] or rates[:1]).value


class CeramicSalary(models.Model):
    _name = 'ceramic.salary'
    _description = 'Salary Setup'
    _inherit = ['mail.thread']
    _order = 'employee_id, date_from desc'
    _rec_name = 'employee_id'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True, index=True)
    company_id = fields.Many2one(related='employee_id.company_id', store=True)
    worker_type = fields.Selection([('staff', 'Staff'), ('worker', 'Worker'), ('apprentice', 'Apprentice'), ('driver', 'Driver')], default='worker', required=True)
    date_from = fields.Date('From', required=True, default=fields.Date.context_today, tracking=True)
    pay_type = fields.Selection([('month', 'Monthly'), ('day', 'Daily'), ('hour', 'Hourly'), ('piece', 'Piece Rate')], default='month', required=True, tracking=True)
    basic = fields.Float('Basic', tracking=True)
    da = fields.Float('Dearness Allowance', tracking=True)
    hra = fields.Float('House Rent', tracking=True)
    travel = fields.Float('Travel', tracking=True)
    other = fields.Float('Other Allowance', tracking=True)
    incentive = fields.Float('Fixed Incentive', tracking=True)
    total = fields.Float('Total Monthly Pay', compute='_compute_total', store=True)
    day_rate = fields.Float(tracking=True)
    hour_rate = fields.Float(tracking=True)
    pf = fields.Boolean('PF Applies', default=True)
    esi = fields.Boolean('ESI Applies', default=True)
    pt = fields.Boolean('Professional Tax Applies', default=True)
    tds_month = fields.Float('TDS per Month', help="From the yearly tax estimate prepared by the accountant.")
    weekly_off = fields.Selection([(str(i), d) for i, d in enumerate(('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'))], default='6', required=True)
    workcenter_id = fields.Many2one('mrp.workcenter', 'Usual Machine or Line')
    warehouse_id = fields.Many2one('stock.warehouse', 'Plant')
    uan = fields.Char('PF Number (UAN)')
    esi_no = fields.Char('ESI Number')
    bank_account = fields.Char('Bank Account Number')
    bank_ifsc = fields.Char('Bank IFSC')

    @api.depends('basic', 'da', 'hra', 'travel', 'other', 'incentive')
    def _compute_total(self):
        for record in self:
            record.total = record.basic + record.da + record.hra + record.travel + record.other + record.incentive

    @api.model
    def _statutory_wage(self, basic_da, total, share):
        """Basic and DA, plus any allowance above the allowed share of total pay."""
        return max(basic_da, total * share / 100)

    @api.model
    def _for(self, employee, day):
        return self.search([('employee_id', '=', employee.id), ('date_from', '<=', day)], order='date_from desc', limit=1)


class CeramicPayrollRun(models.Model):
    _name = 'ceramic.payroll.run'
    _description = 'Monthly Payroll'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'PAY'
    _order = 'date_from desc'

    date_from = fields.Date('Month Starts', required=True, default=lambda self: fields.Date.add(fields.Date.context_today(self).replace(day=1), months=-1))
    date_to = fields.Date('Month Ends', compute='_compute_to', store=True)
    department_id = fields.Many2one('hr.department', 'Department', help="Leave empty for everyone.")
    slip_ids = fields.One2many('ceramic.payslip', 'run_id', 'Payslips')
    slip_count = fields.Integer(compute='_compute_totals', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    gross = fields.Monetary(compute='_compute_totals', store=True)
    net = fields.Monetary('Net Pay', compute='_compute_totals', store=True)
    employer_cost = fields.Monetary('Total Company Cost', compute='_compute_totals', store=True)
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    journal_id = fields.Many2one('account.journal', 'Salary Journal', domain="[('type', '=', 'general')]", check_company=True)
    expense_account_id = fields.Many2one('account.account', 'Salary Expense Account')
    payable_account_id = fields.Many2one('account.account', 'Salary Payable Account')
    statutory_account_id = fields.Many2one('account.account', 'PF, ESI and Tax Payable Account')
    move_id = fields.Many2one('account.move', 'Journal Entry', readonly=True, copy=False)
    bank_file = fields.Binary('Bank Transfer File', readonly=True, copy=False)
    bank_file_name = fields.Char()
    state = fields.Selection([('draft', 'Draft'), ('calculated', 'Calculated'), ('approved', 'Approved'), ('paid', 'Paid'), ('locked', 'Locked')], default='draft', tracking=True)

    @api.depends('date_from')
    def _compute_to(self):
        for run in self:
            run.date_to = run.date_from and run.date_from.replace(day=monthrange(run.date_from.year, run.date_from.month)[1])

    @api.depends('slip_ids.gross', 'slip_ids.net', 'slip_ids.employer_cost')
    def _compute_totals(self):
        for run in self:
            run.slip_count = len(run.slip_ids)
            run.gross = sum(run.slip_ids.mapped('gross'))
            run.net = sum(run.slip_ids.mapped('net'))
            run.employer_cost = sum(run.slip_ids.mapped('employer_cost'))

    def action_calculate(self):
        self._ceramic_expect('draft', 'calculated')
        for run in self:
            if run.date_from.day != 1:
                raise UserError(self.env._("The payroll month must start on day 1."))
            salaries = self.env['ceramic.salary'].search([('company_id', '=', run.company_id.id), ('date_from', '<=', run.date_to)])
            employees = salaries.employee_id.filtered(lambda e: not run.department_id or e.department_id == run.department_id)
            paid = self.env['ceramic.payslip'].search([('employee_id', 'in', employees.ids), ('date_from', '=', run.date_from), ('run_id', '!=', run.id)]).employee_id
            for employee in employees - run.slip_ids.employee_id - paid:
                run.slip_ids = [Command.create({'employee_id': employee.id, 'company_id': run.company_id.id})]
            run.slip_ids._ceramic_calculate()
            run.state = 'calculated'

    def action_approve(self):
        self._ceramic_expect('calculated')
        for run in self:
            run._ceramic_check_approver(run.create_uid)
            negative = run.slip_ids.filtered(lambda s: s.net < 0)
            if negative:
                raise UserError(self.env._("Net pay of %s is below zero. Reduce the deductions.", negative[0].employee_id.name))
            run.write({'state': 'approved', 'approved_by_id': self.env.uid})
            for loan in run.slip_ids.line_ids.loan_id.filtered(lambda l: l.state == 'approved' and l.balance <= 0):
                loan.state = 'done'
            run._ceramic_bank_file()
        self._ceramic_post_entry()

    def _ceramic_accounts(self):
        """Use the chosen accounts, or find suitable ones in the company chart."""
        self.ensure_one()
        Account = self.env['account.account'].sudo().with_company(self.company_id)
        find = lambda kinds, words: next((a for w in words for a in Account.search([
            ('company_ids', 'in', self.company_id.ids), ('account_type', 'in', kinds), ('name', 'ilike', w)], limit=1)), Account.search([
                ('company_ids', 'in', self.company_id.ids), ('account_type', 'in', kinds)], limit=1))
        if not self.expense_account_id:
            self.expense_account_id = find(('expense',), ('salar', 'wage', 'employee'))
        if not self.payable_account_id:
            self.payable_account_id = find(('liability_current',), ('salar', 'wage', 'employee'))
        if not self.statutory_account_id:
            self.statutory_account_id = find(('liability_current',), ('provident', 'statutory', 'tds', 'payable'))
        if not self.journal_id:
            self.journal_id = self.env['account.journal'].sudo().search([('type', '=', 'general'), ('company_id', '=', self.company_id.id)], limit=1)

    def _ceramic_post_entry(self):
        for run in self.filtered(lambda r: not r.move_id):
            run._ceramic_accounts()
            if not (run.expense_account_id and run.payable_account_id and run.statutory_account_id and run.journal_id):
                raise UserError(self.env._("Select the salary journal and accounts."))
            # Expense by plant and line is available in the payslip analysis.
            withheld = run.employer_cost - run.net
            run.move_id = self.env['account.move'].sudo().create({
                'move_type': 'entry', 'journal_id': run.journal_id.id, 'company_id': run.company_id.id, 'date': run.date_to, 'ref': run.name,
                'line_ids': [
                    Command.create({'name': self.env._("Salary cost %s", run.name), 'account_id': run.expense_account_id.id, 'debit': run.employer_cost}),
                    Command.create({'name': self.env._("Net salary payable"), 'account_id': run.payable_account_id.id, 'credit': run.net}),
                    Command.create({'name': self.env._("PF, ESI, tax and recoveries"), 'account_id': run.statutory_account_id.id, 'credit': withheld})]})
            run.sudo().move_id._post()

    def _ceramic_bank_file(self):
        self.ensure_one()
        handle = io.StringIO()
        writer = csv.writer(handle)
        writer.writerow(['Employee', 'Account Number', 'IFSC', 'Amount', 'Narration'])
        for slip in self.slip_ids:
            writer.writerow([slip.employee_id.name, slip.salary_id.bank_account or '', slip.salary_id.bank_ifsc or '', f"{slip.net:.2f}", f"Salary {self.date_from:%b %Y}"])
        self.write({'bank_file': BinaryBytes(handle.getvalue().encode()), 'bank_file_name': f"salary_{self.date_from:%Y_%m}.csv"})

    def action_paid(self):
        self._ceramic_expect('approved')
        self.state = 'paid'

    def action_lock(self):
        self._ceramic_expect('paid')
        self.state = 'locked'

    def action_send(self):
        """Email payslips to employees who have a work email."""
        template = self.env.ref('ceramic_payroll.mail_payslip')
        for slip in self.slip_ids.filtered(lambda s: s.employee_id.work_email and s.state in ('approved', 'paid', 'locked')):
            template.send_mail(slip.id)

    def action_view_slips(self):
        return {'type': 'ir.actions.act_window', 'name': self.env._("Payslips"), 'res_model': 'ceramic.payslip', 'view_mode': 'list,form,pivot', 'domain': [('run_id', 'in', self.ids)]}


class CeramicPayslip(models.Model):
    _name = 'ceramic.payslip'
    _description = 'Payslip'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SLP'
    _order = 'date_from desc, employee_id'

    run_id = fields.Many2one('ceramic.payroll.run', 'Payroll', required=True, ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    department_id = fields.Many2one(related='employee_id.department_id', store=True)
    salary_id = fields.Many2one('ceramic.salary', 'Salary Setup', readonly=True)
    pay_type = fields.Selection(related='salary_id.pay_type', store=True)
    workcenter_id = fields.Many2one(related='salary_id.workcenter_id', store=True)
    warehouse_id = fields.Many2one(related='salary_id.warehouse_id', store=True)
    date_from = fields.Date(related='run_id.date_from', store=True)
    date_to = fields.Date(related='run_id.date_to', store=True)
    month_days = fields.Integer(readonly=True)
    present_days = fields.Float(readonly=True)
    leave_days = fields.Float('Paid Leave Days', readonly=True)
    off_days = fields.Float('Weekly Offs and Holidays', readonly=True)
    absent_days = fields.Float('Unpaid Days', readonly=True)
    worked_hours = fields.Float(readonly=True)
    overtime_hours = fields.Float(readonly=True)
    night_shifts = fields.Integer(readonly=True)
    line_ids = fields.One2many('ceramic.payslip.line', 'payslip_id', 'Pay Lines')
    currency_id = fields.Many2one(related='company_id.currency_id')
    gross = fields.Monetary(compute='_compute_totals', store=True)
    deductions = fields.Monetary(compute='_compute_totals', store=True)
    net = fields.Monetary('Net Pay', compute='_compute_totals', store=True)
    employer_part = fields.Monetary('Employer Contributions', compute='_compute_totals', store=True)
    employer_cost = fields.Monetary('Total Company Cost', compute='_compute_totals', store=True)
    statutory_wage = fields.Monetary('Statutory Wage', readonly=True)
    last_net = fields.Monetary('Last Month Net', compute='_compute_last')
    change_pct = fields.Float('Change (%)', compute='_compute_last')
    state = fields.Selection(related='run_id.state', store=True)

    _employee_month = models.Constraint('UNIQUE(employee_id, run_id)', 'This employee already has a payslip in this payroll.')

    @api.depends('line_ids.amount', 'line_ids.kind')
    def _compute_totals(self):
        for slip in self:
            total = lambda kind: sum(slip.line_ids.filtered(lambda l: l.kind == kind).mapped('amount'))
            slip.gross, slip.deductions, slip.employer_part = total('earning'), total('deduction'), total('employer')
            slip.net = slip.gross - slip.deductions
            slip.employer_cost = slip.gross + slip.employer_part

    def _compute_last(self):
        for slip in self:
            last = self.search([('employee_id', '=', slip.employee_id.id), ('date_from', '<', slip.date_from)], order='date_from desc', limit=1)
            slip.last_net = last.net
            slip.change_pct = (slip.net - last.net) / last.net * 100 if last.net else 0.0

    def _ceramic_days(self):
        """Read attendance, paid leave, weekly offs and public holidays of the month."""
        self.ensure_one()
        tz = pytz.timezone(self.employee_id.tz or 'Asia/Kolkata')
        utc = lambda day: tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        start, end = utc(self.date_from), utc(self.date_to + timedelta(days=1))
        attendance = self.env['hr.attendance'].sudo().search([('employee_id', '=', self.employee_id.id), ('check_in', '>=', start), ('check_in', '<', end), ('check_out', '!=', False)])
        present, nights = set(), 0
        for record in attendance:
            local = pytz.utc.localize(record.check_in).astimezone(tz)
            present.add(local.date())
            nights += local.hour >= 21 or local.hour < 3
        paid = set()
        for leave in self.env['hr.leave'].sudo().search([('employee_id', '=', self.employee_id.id), ('state', '=', 'validate'), ('date_from', '<', end), ('date_to', '>', start)]):
            if leave.work_entry_type_id.unpaid:
                continue
            day, last = pytz.utc.localize(leave.date_from).astimezone(tz).date(), pytz.utc.localize(leave.date_to).astimezone(tz).date()
            while day <= last:
                paid.add(day)
                day += timedelta(days=1)
        holidays = set()
        for holiday in self.env['resource.calendar.leaves'].sudo().search([('resource_id', '=', False), ('company_id', 'in', (self.company_id.id, False)), ('date_from', '<', end), ('date_to', '>', start)]):
            day, last = pytz.utc.localize(holiday.date_from).astimezone(tz).date(), pytz.utc.localize(holiday.date_to).astimezone(tz).date()
            while day <= last:
                holidays.add(day)
                day += timedelta(days=1)
        result = {'present': 0, 'leave': 0, 'off': 0, 'absent': 0}
        day = self.date_from
        while day <= self.date_to:
            if day in present:
                result['present'] += 1
            elif day in holidays or str(day.weekday()) == self.salary_id.weekly_off:
                result['off'] += 1
            elif day in paid:
                result['leave'] += 1
            else:
                result['absent'] += 1
            day += timedelta(days=1)
        # Nobody is paid for weekly offs in a month without any work or paid leave.
        if not result['present'] and not result['leave']:
            result['absent'] += result['off']
            result['off'] = 0
        return result, sum(attendance.mapped('worked_hours')), nights

    def _ceramic_calculate(self):
        Rate = self.env['ceramic.statutory.rate'].sudo()
        for slip in self:
            slip.salary_id = salary = self.env['ceramic.salary']._for(slip.employee_id, slip.date_to)
            state = slip.company_id.state_id
            rate = lambda code: Rate._value(code, slip.date_to, state)
            days, hours, nights = slip._ceramic_days()
            month = (slip.date_to - slip.date_from).days + 1
            payable = month - days['absent']
            overtime = sum(self.env['ceramic.overtime'].sudo().search([
                ('employee_id', '=', slip.employee_id.id), ('state', '=', 'approved'), ('date', '>=', slip.date_from), ('date', '<=', slip.date_to)]).mapped('hours'))
            slip.write({'month_days': month, 'present_days': days['present'], 'leave_days': days['leave'], 'off_days': days['off'], 'absent_days': days['absent'],
                        'worked_hours': hours, 'overtime_hours': overtime, 'night_shifts': nights})
            pay = dict.fromkeys(EARNINGS, 0.0)
            if salary.pay_type == 'month':
                for key in ('basic', 'da', 'hra', 'travel', 'other', 'incentive'):
                    pay[key] = salary[key] * payable / month
                hourly = (salary.basic + salary.da) / 26 / 8
            elif salary.pay_type == 'day':
                pay['basic'] = salary.day_rate * (days['present'] + days['leave'])
                hourly = salary.day_rate / 8
            elif salary.pay_type == 'hour':
                pay['basic'] = salary.hour_rate * hours
                hourly = salary.hour_rate
            else:
                pay['piece'] = sum(self.env['ceramic.piece.entry.line'].sudo().search([
                    ('employee_id', '=', slip.employee_id.id), ('state', '=', 'done'), ('date', '>=', slip.date_from), ('date', '<=', slip.date_to)]).mapped('amount'))
                pay['topup'] = max(0.0, rate('minimum_day') * days['present'] - pay['piece'])
                hourly = rate('minimum_day') / 8
            pay['overtime'] = overtime * hourly * (rate('overtime') or 1)
            pay['night'] = nights * rate('night')
            if not days['absent'] and not days['leave'] and days['present'] and salary.worker_type == 'worker':
                pay['attendance'] = rate('attendance_bonus')
            pay = {key: rupees(value) for key, value in pay.items()}
            labels = {'basic': 'Basic', 'da': 'Dearness Allowance', 'hra': 'House Rent', 'travel': 'Travel', 'other': 'Other Allowance', 'incentive': 'Incentive', 'overtime': 'Overtime',
                      'night': 'Night Allowance', 'attendance': 'Attendance Bonus', 'piece': 'Piece Work', 'topup': 'Minimum Wage Top-up'}
            lines = [('earning', labels[key], value, False) for key, value in pay.items() if value]
            gross = sum(pay.values())
            core = pay['basic'] + pay['da'] + pay['piece'] + pay['topup']
            regular = gross - pay['overtime']
            wage = salary._statutory_wage(core, regular, rate('wage_share') or 50)
            slip.statutory_wage = wage
            if salary.pf and wage:
                base = min(wage, rate('pf_ceiling') or wage)
                lines += [('deduction', 'Provident Fund', rupees(base * rate('pf_employee') / 100), False), ('employer', 'Provident Fund, Company Share', rupees(base * rate('pf_employer') / 100), False)]
            if salary.esi and gross and wage <= rate('esi_limit'):
                lines += [('deduction', 'ESI', rupees(wage * rate('esi_employee') / 100), False), ('employer', 'ESI, Company Share', rupees(wage * rate('esi_employer') / 100), False)]
            if salary.pt and gross > rate('pt_limit'):
                lines.append(('deduction', 'Professional Tax', rate('pt_amount'), False))
            if salary.tds_month and gross:
                lines.append(('deduction', 'Income Tax (TDS)', salary.tds_month, False))
            for loan in self.env['ceramic.loan'].sudo().search([('employee_id', '=', slip.employee_id.id), ('state', '=', 'approved'), ('recovery_from', '<=', slip.date_to)]):
                due = min(loan.instalment, loan.balance)
                if due > 0:
                    lines.append(('deduction', f'Loan {loan.name}', due, loan.id))
            for item in self.env['ceramic.deduction'].sudo().search([('employee_id', '=', slip.employee_id.id), ('date', '>=', slip.date_from), ('date', '<=', slip.date_to)]):
                lines.append(('deduction', dict(item._fields['kind'].selection)[item.kind], item.amount, False))
            slip.line_ids = [Command.clear()] + [Command.create({'sequence': i, 'kind': k, 'name': n, 'amount': a, 'loan_id': loan}) for i, (k, n, a, loan) in enumerate(lines) if a]

    def write(self, vals):
        if any(slip.run_id.state == 'locked' for slip in self) and set(vals) - {'message_ids', 'activity_ids', 'message_follower_ids', 'state'}:
            raise UserError(self.env._("This payroll is locked. Correct it in the next month."))
        return super().write(vals)


class CeramicPayslipLine(models.Model):
    _name = 'ceramic.payslip.line'
    _description = 'Payslip Line'
    _order = 'sequence, id'

    payslip_id = fields.Many2one('ceramic.payslip', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='payslip_id.company_id', store=True)
    date_from = fields.Date(related='payslip_id.date_from', store=True)
    employee_id = fields.Many2one(related='payslip_id.employee_id', store=True)
    sequence = fields.Integer()
    kind = fields.Selection([('earning', 'Earning'), ('deduction', 'Deduction'), ('employer', 'Company Contribution')], required=True)
    name = fields.Char(required=True)
    amount = fields.Float(required=True)
    loan_id = fields.Many2one('ceramic.loan', 'Loan')


class CeramicSettlement(models.Model):
    _name = 'ceramic.settlement'
    _description = 'Final Settlement'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'FNF'
    _order = 'id desc'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    reason = fields.Selection([('resign', 'Resignation'), ('retire', 'Retirement'), ('dismiss', 'Dismissal'), ('retrench', 'Retrenchment'), ('death', 'Death')], required=True, default='resign')
    joined_on = fields.Date(required=True)
    last_day = fields.Date('Last Working Day', required=True)
    date_due = fields.Date('Payment Due By', compute='_compute_due', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    years = fields.Float('Years of Service', compute='_compute_amounts', store=True)
    wage = fields.Monetary('Monthly Statutory Wage', compute='_compute_amounts', store=True, readonly=False)
    pending_salary = fields.Monetary()
    leave_days = fields.Float('Leave Days to Pay')
    leave_amount = fields.Monetary('Leave Payment', compute='_compute_amounts', store=True)
    bonus_months = fields.Float('Bonus Months Due')
    bonus_amount = fields.Monetary('Bonus', compute='_compute_amounts', store=True)
    gratuity_years = fields.Integer('Minimum Years for Gratuity', default=5, help="Confirm with your labour consultant. Fixed-term workers may qualify earlier.")
    gratuity = fields.Monetary(compute='_compute_amounts', store=True)
    loan_balance = fields.Monetary('Loan Balance', compute='_compute_recovery')
    item_value = fields.Monetary('Items Not Returned', compute='_compute_recovery')
    other_deduction = fields.Monetary()
    total = fields.Monetary('Net Settlement', compute='_compute_net')
    clear_store = fields.Boolean('Store Cleared')
    clear_accounts = fields.Boolean('Accounts Cleared')
    clear_it = fields.Boolean('Systems and Documents Cleared')
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('approved', 'Approved'), ('paid', 'Paid')], default='draft', tracking=True)

    @api.depends('last_day')
    def _compute_due(self):
        for record in self:
            day = record.last_day
            if not day:
                record.date_due = False
                continue
            left = int(self.env['ceramic.statutory.rate'].sudo()._value('settle_days', day) or 2)
            while left:
                day += timedelta(days=1)
                left -= day.weekday() != 6
            record.date_due = day

    @api.depends('employee_id', 'joined_on', 'last_day', 'leave_days', 'bonus_months', 'gratuity_years', 'wage')
    def _compute_amounts(self):
        Rate = self.env['ceramic.statutory.rate'].sudo()
        for record in self:
            if record.employee_id and record.last_day and not record.wage:
                salary = self.env['ceramic.salary'].sudo()._for(record.employee_id, record.last_day)
                monthly = salary.total or salary.day_rate * 26
                record.wage = salary._statutory_wage(salary.basic + salary.da or monthly, monthly, Rate._value('wage_share', record.last_day) or 50)
            days = (record.last_day - record.joined_on).days + 1 if record.last_day and record.joined_on else 0
            record.years = days / 365.25
            record.leave_amount = rupees(record.wage / 26 * record.leave_days)
            record.bonus_amount = rupees(record.wage * record.bonus_months * (Rate._value('bonus', record.last_day or fields.Date.today()) or 0) / 100)
            counted = int(record.years) + (record.years % 1 > 0.5)
            eligible = record.years >= record.gratuity_years or record.reason == 'death'
            record.gratuity = rupees(record.wage * 15 / 26 * counted) if eligible else 0.0

    @api.depends('employee_id')
    def _compute_recovery(self):
        for record in self:
            record.loan_balance = sum(self.env['ceramic.loan'].sudo().search([('employee_id', '=', record.employee_id.id), ('state', '=', 'approved')]).mapped('balance'))
            record.item_value = sum(self.env['ceramic.issue'].sudo().search([('employee_id', '=', record.employee_id.id), ('must_return', '=', True), ('returned_on', '=', False)]).mapped('value'))

    @api.depends('pending_salary', 'leave_amount', 'bonus_amount', 'gratuity', 'loan_balance', 'item_value', 'other_deduction')
    def _compute_net(self):
        for record in self:
            record.total = record.pending_salary + record.leave_amount + record.bonus_amount + record.gratuity - record.loan_balance - record.item_value - record.other_deduction

    def action_approve(self):
        self._ceramic_expect('draft')
        for record in self:
            if not (record.clear_store and record.clear_accounts and record.clear_it):
                raise UserError(self.env._("Complete all clearances first."))
            record._ceramic_check_approver(record.create_uid)
            record.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_paid(self):
        self._ceramic_expect('approved')
        for record in self:
            self.env['ceramic.loan'].sudo().search([('employee_id', '=', record.employee_id.id), ('state', '=', 'approved')]).state = 'done'
        self.state = 'paid'


class CeramicBonus(models.Model):
    _name = 'ceramic.bonus'
    _description = 'Yearly Bonus'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'BON'
    _order = 'date_to desc'

    date_from = fields.Date('Year Starts', required=True)
    date_to = fields.Date('Year Ends', required=True)
    percent = fields.Float('Bonus (%)', compute='_compute_percent', store=True, readonly=False)
    currency_id = fields.Many2one(related='company_id.currency_id')
    line_ids = fields.One2many('ceramic.bonus.line', 'bonus_id', 'Employees')
    total = fields.Monetary(compute='_compute_total', store=True)
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('approved', 'Approved')], default='draft', tracking=True)

    @api.depends('date_to')
    def _compute_percent(self):
        for record in self:
            record.percent = self.env['ceramic.statutory.rate'].sudo()._value('bonus', record.date_to) if record.date_to else 0.0

    @api.depends('line_ids.amount')
    def _compute_total(self):
        for record in self:
            record.total = sum(record.line_ids.mapped('amount'))

    def action_calculate(self):
        self._ceramic_expect('draft')
        for record in self:
            data = self.env['ceramic.payslip'].sudo()._read_group([
                ('date_from', '>=', record.date_from), ('date_from', '<=', record.date_to), ('company_id', '=', record.company_id.id), ('state', 'in', ('approved', 'paid', 'locked'))],
                ['employee_id'], ['statutory_wage:sum'])
            record.line_ids = [Command.clear()] + [Command.create({'employee_id': e.id, 'wage': w}) for e, w in data]

    def action_approve(self):
        self._ceramic_expect('draft')
        for record in self:
            record._ceramic_check_approver(record.create_uid)
            record.write({'state': 'approved', 'approved_by_id': self.env.uid})


class CeramicBonusLine(models.Model):
    _name = 'ceramic.bonus.line'
    _description = 'Bonus Line'

    bonus_id = fields.Many2one('ceramic.bonus', required=True, ondelete='cascade')
    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    wage = fields.Float('Yearly Statutory Wage')
    amount = fields.Float(compute='_compute_amount', store=True)

    @api.depends('wage', 'bonus_id.percent')
    def _compute_amount(self):
        for line in self:
            line.amount = rupees(line.wage * line.bonus_id.percent / 100)


class CeramicDashboard(models.AbstractModel):
    _inherit = 'ceramic.dashboard'

    def _boards(self):
        return super()._boards() + [('hr', self.env._("HR"), 'ceramic_payroll.group_hr_user')]

    def _board_hr(self, ctx):
        today = ctx['today']
        start, end = self._utc_bounds({**ctx, 'from': today, 'to': today})
        employees = self._scope('hr.employee', [], ctx)
        present_ids = self.env['hr.attendance'].sudo().search([('check_in', '>=', start), ('check_in', '<', end), ('employee_id.company_id', 'in', self.env.companies.ids)]).employee_id.ids
        overtime = self._scope('ceramic.overtime', [('state', '=', 'approved')] + self._d('date', ctx), ctx)
        month = ctx['from'].replace(day=1)
        slips = self._scope('ceramic.payslip', [('state', 'in', ('approved', 'paid', 'locked')), ('date_from', '<=', fields.Date.to_string(ctx['to'])),
                                                ('date_from', '>=', fields.Date.to_string(fields.Date.add(month, months=-3)))], ctx, None, 'warehouse_id')
        contractors = self._scope('ceramic.contractor.attendance', self._d('date', ctx), ctx)
        records = self._scope('ceramic.worker.record', [('date_next', '!=', False), ('date_next', '<', fields.Date.to_string(today))], ctx)
        attendance = [('employee_id.company_id', 'in', self.env.companies.ids)] + self._dt('check_in', ctx)
        return {
            'kpis': [
                self._kpi(self.env._("Employees"), 'hr.employee', employees),
                self._kpi(self.env._("Present today"), 'hr.employee', employees + [('id', 'in', present_ids)]),
                self._kpi(self.env._("Not present today"), 'hr.employee', employees + [('id', 'not in', present_ids)]),
                self._kpi(self.env._("Overtime hours"), 'ceramic.overtime', overtime, 'hours:sum', 'decimal'),
                self._kpi(self.env._("Contract worker days"), 'ceramic.contractor.attendance', contractors, 'total:sum'),
                self._kpi(self.env._("Labour cost, last months"), 'ceramic.payslip', slips, 'employer_cost:sum', 'money'),
                self._kpi(self.env._("Training or medical overdue"), 'ceramic.worker.record', records, bad=True),
            ],
            'charts': [
                self._chart(self.env._("Worked hours by day"), self._group('hr.attendance', attendance, 'date:day', 'worked_hours:sum', 31), 'line', model='hr.attendance', domain=attendance),
                self._chart(self.env._("Labour cost by machine or line"), self._group('ceramic.payslip', slips, 'workcenter_id', 'employer_cost:sum'), 'hbar', model='ceramic.payslip', domain=slips),
                self._chart(self.env._("Labour cost by department"), self._group('ceramic.payslip', slips, 'department_id', 'employer_cost:sum'), 'hbar', model='ceramic.payslip', domain=slips),
                self._chart(self.env._("Contract workers by contractor"), self._group('ceramic.contractor.attendance', contractors, 'partner_id', 'total:sum'), model='ceramic.contractor.attendance', domain=contractors),
            ],
        }
