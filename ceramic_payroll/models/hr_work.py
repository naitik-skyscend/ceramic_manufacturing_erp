import base64
import csv
import io
from datetime import datetime, timedelta

import pytz

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError


class ResPartner(models.Model):
    _inherit = 'res.partner'

    contractor_licence = fields.Char('Labour Licence Number')
    contractor_licence_expiry = fields.Date('Labour Licence Expiry')
    contractor_workers = fields.Integer('Licensed Workers')
    contractor_pf = fields.Char('PF Code')
    contractor_esi = fields.Char('ESI Code')


class CeramicRoster(models.Model):
    _name = 'ceramic.roster'
    _description = 'Shift Roster'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'ROS'
    _order = 'date_from desc'

    date_from = fields.Date('From', required=True)
    date_to = fields.Date('To', required=True)
    department_id = fields.Many2one('hr.department', 'Department')
    rotate = fields.Boolean('Rotate Shifts Weekly', default=True)
    line_ids = fields.One2many('ceramic.roster.line', 'roster_id', 'Workers', copy=True)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Published')], default='draft', tracking=True)

    def action_fill(self):
        """Add the department's workers, with the next shift after the last roster."""
        self._ceramic_expect('draft')
        shifts = self.env['ceramic.shift'].search([])
        for roster in self:
            domain = [('company_id', '=', roster.company_id.id)]
            if roster.department_id:
                domain.append(('department_id', '=', roster.department_id.id))
            for index, employee in enumerate(self.env['hr.employee'].search(domain) - roster.line_ids.employee_id):
                last = self.env['ceramic.roster.line'].search([
                    ('employee_id', '=', employee.id), ('roster_id.state', '=', 'done'), ('roster_id.date_to', '<', roster.date_from)], order='id desc', limit=1)
                if last and roster.rotate:
                    shift = shifts[(list(shifts.ids).index(last.shift_id.id) + 1) % len(shifts)]
                else:
                    shift = last.shift_id or shifts[index % len(shifts)]
                roster.line_ids = [Command.create({'employee_id': employee.id, 'shift_id': shift.id})]

    def action_publish(self):
        self._ceramic_expect('draft')
        self.state = 'done'


class CeramicRosterLine(models.Model):
    _name = 'ceramic.roster.line'
    _description = 'Roster Worker'

    roster_id = fields.Many2one('ceramic.roster', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='roster_id.company_id', store=True)
    date_from = fields.Date(related='roster_id.date_from', store=True)
    date_to = fields.Date(related='roster_id.date_to', store=True)
    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift', required=True)
    workcenter_id = fields.Many2one('mrp.workcenter', 'Machine or Line')
    weekly_off = fields.Selection([(str(i), d) for i, d in enumerate(('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'))], default='6', required=True)


class CeramicAttendanceImport(models.TransientModel):
    _name = 'ceramic.attendance.import'
    _description = 'Import Attendance File'

    file = fields.Binary('CSV File', required=True)
    file_name = fields.Char()
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    def action_import(self):
        """Read a device file with the columns: barcode, check_in, check_out (YYYY-MM-DD HH:MM, local time)."""
        self.ensure_one()
        try:
            rows = list(csv.DictReader(io.StringIO(self.file.content.decode('utf-8-sig'))))
        except (UnicodeDecodeError, csv.Error) as error:
            raise UserError(self.env._("The file could not be read. Save it as CSV in UTF-8.")) from error
        if not rows or not {'barcode', 'check_in', 'check_out'} <= set(rows[0]):
            raise UserError(self.env._("The first row must have the columns barcode, check_in and check_out."))
        tz = pytz.timezone(self.env.user.tz or 'Asia/Kolkata')
        created = skipped = 0
        for number, row in enumerate(rows, start=2):
            employee = self.env['hr.employee'].search([('barcode', '=', row['barcode'].strip()), ('company_id', '=', self.company_id.id)], limit=1)
            if not employee:
                raise UserError(self.env._("Row %(row)s: no employee has the badge %(badge)s.", row=number, badge=row['barcode']))
            try:
                start, end = (tz.localize(datetime.strptime(row[c].strip(), '%Y-%m-%d %H:%M')).astimezone(pytz.utc).replace(tzinfo=None) if row[c].strip() else False
                              for c in ('check_in', 'check_out'))
            except ValueError as error:
                raise UserError(self.env._("Row %s: write date and time as 2026-12-23 06:05.", number)) from error
            if self.env['hr.attendance'].search_count([('employee_id', '=', employee.id), ('check_in', '=', start)]):
                skipped += 1
                continue
            self.env['hr.attendance'].create({'employee_id': employee.id, 'check_in': start, 'check_out': end})
            created += 1
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': self.env._("Attendance imported"), 'message': self.env._("%(new)s added, %(old)s already present.", new=created, old=skipped),
            'next': {'type': 'ir.actions.act_window_close'}}}


class CeramicOvertime(models.Model):
    _name = 'ceramic.overtime'
    _description = 'Overtime'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'OT'
    _order = 'date desc'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    hours = fields.Float(required=True)
    reason = fields.Char(required=True)
    consent = fields.Boolean('Worker Agreed', help="Overtime needs the worker's consent.")
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Requested'), ('approved', 'Approved'), ('cancel', 'Refused')], default='draft', tracking=True)

    @api.constrains('hours')
    def _check_hours(self):
        if any(not 0 < o.hours <= 12 for o in self):
            raise ValidationError(self.env._("Overtime must be between 0 and 12 hours."))

    def action_approve(self):
        self._ceramic_expect('draft')
        for record in self:
            if not record.consent:
                raise UserError(self.env._("Record the worker's consent first."))
            record._ceramic_check_approver(record.create_uid)
            record.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_refuse(self):
        self._ceramic_expect('draft')
        self.state = 'cancel'


class CeramicPieceRate(models.Model):
    _name = 'ceramic.piece.rate'
    _description = 'Piece Rate'
    _order = 'stage_id, date_from desc'

    stage_id = fields.Many2one('ceramic.stage', 'Work Stage', required=True)
    product_tmpl_id = fields.Many2one('product.template', 'Product', help="Leave empty for all products.")
    per = fields.Integer('Rate for Pieces', default=1, required=True, help="Use 1000 for bricks.")
    rate = fields.Float(required=True, digits=(16, 4))
    date_from = fields.Date('From', required=True, default=fields.Date.context_today)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    _per_positive = models.Constraint('CHECK(per > 0)', 'The number of pieces must be more than zero.')

    @api.model
    def _get_rate(self, stage, template, day, company):
        rates = self.search([('stage_id', '=', stage.id), ('date_from', '<=', day), ('company_id', '=', company.id), ('product_tmpl_id', 'in', (template.id, False))], order='date_from desc')
        rate = rates.filtered(lambda r: r.product_tmpl_id == template)[:1] or rates[:1]
        return rate.rate / rate.per if rate else 0.0


class CeramicPieceEntry(models.Model):
    _name = 'ceramic.piece.entry'
    _description = 'Piece Work'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'PCW'
    _order = 'date desc'

    log_id = fields.Many2one('ceramic.stage.log', 'Stage Entry', required=True, domain="[('state', '=', 'done')]")
    stage_id = fields.Many2one(related='log_id.stage_id', store=True)
    product_id = fields.Many2one(related='log_id.product_id', store=True)
    date = fields.Date(related='log_id.date', store=True)
    accepted_qty = fields.Float(related='log_id.good_qty', string='Accepted Pieces')
    line_ids = fields.One2many('ceramic.piece.entry.line', 'entry_id', 'Workers', copy=True)
    divided_qty = fields.Float('Divided', compute='_compute_divided', store=True)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Confirmed')], default='draft', tracking=True)

    @api.depends('line_ids.quantity')
    def _compute_divided(self):
        for record in self:
            record.divided_qty = sum(record.line_ids.mapped('quantity'))

    def action_confirm(self):
        """Only accepted pieces are paid, and never more than were accepted."""
        self._ceramic_expect('draft')
        for record in self:
            others = self.search([('log_id', '=', record.log_id.id), ('state', '=', 'done')])
            if record.divided_qty + sum(others.mapped('divided_qty')) > record.accepted_qty + 0.001:
                raise UserError(self.env._("Workers cannot be paid for more than the %s accepted pieces.", f"{record.accepted_qty:g}"))
            if any(not line.rate for line in record.line_ids):
                raise UserError(self.env._("Set a piece rate for %s first.", record.stage_id.name))
            record.state = 'done'


class CeramicPieceEntryLine(models.Model):
    _name = 'ceramic.piece.entry.line'
    _description = 'Piece Work of a Worker'

    entry_id = fields.Many2one('ceramic.piece.entry', required=True, ondelete='cascade')
    date = fields.Date(related='entry_id.date', store=True)
    state = fields.Selection(related='entry_id.state', store=True)
    employee_id = fields.Many2one('hr.employee', 'Worker', required=True)
    quantity = fields.Float('Accepted Pieces', required=True)
    rate = fields.Float(compute='_compute_amount', store=True, digits=(16, 4))
    amount = fields.Float(compute='_compute_amount', store=True)

    @api.depends('quantity', 'entry_id.log_id')
    def _compute_amount(self):
        for line in self:
            log = line.entry_id.log_id
            line.rate = self.env['ceramic.piece.rate'].sudo()._get_rate(log.stage_id, log.product_id.product_tmpl_id, log.date, line.entry_id.company_id) if log else 0.0
            line.amount = line.quantity * line.rate


class CeramicLoan(models.Model):
    _name = 'ceramic.loan'
    _description = 'Loan or Advance'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'LON'
    _order = 'id desc'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount = fields.Monetary(required=True)
    instalment = fields.Monetary('Monthly Recovery', required=True)
    recovery_from = fields.Date('Recover From', required=True, default=fields.Date.context_today)
    recovered = fields.Monetary(compute='_compute_balance')
    balance = fields.Monetary(compute='_compute_balance')
    reason = fields.Char()
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Requested'), ('approved', 'Running'), ('done', 'Recovered'), ('cancel', 'Refused')], default='draft', tracking=True)

    def _compute_balance(self):
        for loan in self:
            lines = self.env['ceramic.payslip.line'].sudo().search([('loan_id', '=', loan.id), ('payslip_id.state', 'in', ('approved', 'paid', 'locked'))])
            loan.recovered = sum(lines.mapped('amount'))
            loan.balance = loan.amount - loan.recovered

    def action_approve(self):
        self._ceramic_expect('draft')
        for loan in self:
            if loan.amount <= 0 or loan.instalment <= 0:
                raise UserError(self.env._("Amount and monthly recovery must be more than zero."))
            loan._ceramic_check_approver(loan.create_uid)
            loan.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_refuse(self):
        self._ceramic_expect('draft')
        self.state = 'cancel'


class CeramicDeduction(models.Model):
    _name = 'ceramic.deduction'
    _description = 'Monthly Deduction'
    _order = 'date desc, id desc'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    date = fields.Date(required=True, default=fields.Date.context_today)
    kind = fields.Selection([('canteen', 'Canteen'), ('hostel', 'Hostel'), ('transport', 'Transport'), ('damage', 'Damage or Loss'), ('fine', 'Fine'), ('other', 'Other')], required=True, default='canteen')
    amount = fields.Float(required=True)
    remark = fields.Char()
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)


class CeramicIssue(models.Model):
    _name = 'ceramic.issue'
    _description = 'Issued Item'
    _order = 'date desc, id desc'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    item = fields.Selection([('shoes', 'Safety Shoes'), ('mask', 'Dust Mask'), ('uniform', 'Uniform'), ('gloves', 'Gloves'), ('helmet', 'Helmet'), ('tool', 'Tool'), ('phone', 'Phone'), ('other', 'Other')], required=True)
    description = fields.Char()
    quantity = fields.Float(default=1)
    date = fields.Date('Issued On', default=fields.Date.context_today, required=True)
    must_return = fields.Boolean()
    returned_on = fields.Date()
    value = fields.Float('Recovery Value')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)


class CeramicWorkerRecord(models.Model):
    _name = 'ceramic.worker.record'
    _description = 'Training, Medical and Conduct'
    _order = 'date desc, id desc'

    employee_id = fields.Many2one('hr.employee', 'Employee', required=True)
    kind = fields.Selection([
        ('induction', 'Safety Induction'), ('training', 'Training'), ('medical', 'Medical Test'), ('dust', 'Silica Dust Health Check'), ('skill', 'Skill Test'),
        ('award', 'Award'), ('warning', 'Warning'), ('review', 'Yearly Review')], required=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    date_next = fields.Date('Next Due')
    result = fields.Char()
    score = fields.Float('Score (1 to 5)')
    note = fields.Text()
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)


class CeramicContractorBill(models.Model):
    _name = 'ceramic.contractor.bill'
    _description = 'Contractor Bill'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'CLB'
    _order = 'date_to desc'

    partner_id = fields.Many2one('res.partner', 'Contractor', required=True, domain="[('ceramic_type', '=', 'contractor')]")
    date_from = fields.Date('From', required=True)
    date_to = fields.Date('To', required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    line_ids = fields.One2many('ceramic.contractor.bill.line', 'bill_id', 'Work', copy=True)
    service_pct = fields.Float('Service Charge (%)', default=8)
    subtotal = fields.Monetary(compute='_compute_total', store=True)
    service_amount = fields.Monetary('Service Charge', compute='_compute_total', store=True)
    total = fields.Monetary(compute='_compute_total', store=True)
    pf_proof = fields.Char('PF Payment Reference')
    esi_proof = fields.Char('ESI Payment Reference')
    proof_checked = fields.Boolean('PF and ESI Proof Checked')
    tax_ids = fields.Many2many('account.tax', string='Taxes', domain="[('type_tax_use', '=', 'purchase')]")
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    move_id = fields.Many2one('account.move', 'Vendor Bill', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('checked', 'Checked'), ('approved', 'Billed'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('line_ids.amount', 'service_pct')
    def _compute_total(self):
        for bill in self:
            bill.subtotal = sum(bill.line_ids.mapped('amount'))
            bill.service_amount = bill.subtotal * bill.service_pct / 100
            bill.total = bill.subtotal + bill.service_amount

    def action_read_output(self):
        """Add lines from the accepted output of this contractor's teams."""
        self._ceramic_expect('draft')
        for bill in self:
            logs = self.env['ceramic.stage.log'].sudo().search([
                ('contractor_id', '=', bill.partner_id.id), ('state', '=', 'done'), ('date', '>=', bill.date_from), ('date', '<=', bill.date_to), ('company_id', '=', bill.company_id.id)])
            billed = self.search([('partner_id', '=', bill.partner_id.id), ('state', '!=', 'cancel'), ('id', '!=', bill.id)]).line_ids.log_ids
            bill.line_ids.filtered('log_ids').unlink()
            for (stage, template), group in (logs - billed).grouped(lambda l: (l.stage_id, l.product_id.product_tmpl_id)).items():
                rate = self.env['ceramic.piece.rate'].sudo()._get_rate(stage, template, bill.date_to, bill.company_id)
                bill.line_ids = [Command.create({'name': f"{stage.name}: {template.name}", 'basis': 'output', 'quantity': sum(group.mapped('good_qty')), 'rate': rate, 'log_ids': [Command.set(group.ids)]})]

    def action_check(self):
        self._ceramic_expect('draft')
        for bill in self:
            if not bill.line_ids or not bill.total:
                raise UserError(self.env._("Enter the work and rates."))
            partner = bill.partner_id
            if not partner.contractor_licence or (partner.contractor_licence_expiry and partner.contractor_licence_expiry < bill.date_to):
                raise UserError(self.env._("The labour licence of %s is missing or expired.", partner.name))
            if not (bill.pf_proof and bill.esi_proof and bill.proof_checked):
                raise UserError(self.env._("Check the contractor's PF and ESI payment proof first."))
        self.state = 'checked'

    def action_approve(self):
        self._ceramic_expect('checked')
        for bill in self:
            bill._ceramic_check_approver(bill.create_uid)
            bill.move_id = self.env['account.move'].sudo().with_company(bill.company_id).create({
                'move_type': 'in_invoice', 'partner_id': bill.partner_id.id, 'company_id': bill.company_id.id, 'invoice_origin': bill.name, 'invoice_date': fields.Date.context_today(self), 'ref': bill.name,
                'invoice_line_ids': [Command.create({'name': self.env._("Labour charges %(start)s to %(end)s", start=bill.date_from, end=bill.date_to), 'quantity': 1, 'price_unit': bill.total, 'tax_ids': [Command.set(bill.tax_ids.ids)]})]})
            bill.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_cancel(self):
        self._ceramic_expect('draft', 'checked')
        self.state = 'cancel'


class CeramicContractorBillLine(models.Model):
    _name = 'ceramic.contractor.bill.line'
    _description = 'Contractor Work'

    bill_id = fields.Many2one('ceramic.contractor.bill', required=True, ondelete='cascade')
    name = fields.Char('Work', required=True)
    basis = fields.Selection([('days', 'Worker Days'), ('output', 'Accepted Output'), ('load', 'Boxes, Pallets or Tonnes')], default='days', required=True)
    quantity = fields.Float(required=True)
    rate = fields.Float(required=True, digits=(16, 4))
    amount = fields.Float(compute='_compute_amount', store=True)
    log_ids = fields.Many2many('ceramic.stage.log', string='Stage Entries')

    @api.depends('quantity', 'rate')
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.rate


class CeramicContractorAttendance(models.Model):
    _name = 'ceramic.contractor.attendance'
    _description = 'Contract Worker Count'
    _order = 'date desc, id desc'

    partner_id = fields.Many2one('res.partner', 'Contractor', required=True, domain="[('ceramic_type', '=', 'contractor')]")
    date = fields.Date(required=True, default=fields.Date.context_today)
    shift_id = fields.Many2one('ceramic.shift', 'Shift', required=True)
    stage_id = fields.Many2one('ceramic.stage', 'Work')
    skilled = fields.Integer('Skilled Workers')
    unskilled = fields.Integer('Unskilled Workers')
    total = fields.Integer(compute='_compute_total', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    _one_per_shift = models.Constraint('UNIQUE(partner_id, date, shift_id, stage_id, company_id)', 'This contractor count is already entered.')

    @api.depends('skilled', 'unskilled')
    def _compute_total(self):
        for record in self:
            record.total = record.skilled + record.unskilled

    @api.constrains('skilled', 'unskilled', 'partner_id')
    def _check_licence(self):
        for record in self:
            allowed = record.partner_id.contractor_workers
            if allowed:
                day = self.search([('partner_id', '=', record.partner_id.id), ('date', '=', record.date)])
                if sum(day.mapped('total')) > allowed:
                    raise ValidationError(self.env._("The labour licence of %(name)s allows only %(count)s workers.", name=record.partner_id.name, count=allowed))
