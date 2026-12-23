from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    machine_model = fields.Char('Machine Model')
    machine_capacity = fields.Char('Capacity')
    machine_power = fields.Float('Power (kW)')
    machine_warranty = fields.Integer('Warranty (Months)', default=12)
    machine_exclusions = fields.Text('Not Included')
    machine_spare_ids = fields.Many2many('product.product', 'ceramic_machine_spare_rel', 'machine_id', 'spare_id', 'Spare Parts')


class CeramicMachineOrder(models.Model):
    _name = 'ceramic.machine.order'
    _description = 'Machine Order'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'MCH'
    _order = 'id desc'

    order_id = fields.Many2one('sale.order', 'Sales Order', required=True, domain="[('state', '=', 'sale')]")
    partner_id = fields.Many2one(related='order_id.partner_id', store=True)
    product_id = fields.Many2one('product.product', 'Machine', required=True, domain="[('ceramic_segment', '=', 'machinery')]")
    serial_no = fields.Char('Serial Number', required=True, tracking=True)
    currency_id = fields.Many2one(related='order_id.currency_id')
    amount = fields.Monetary('Machine Value')
    project_id = fields.Many2one('project.project', 'Project', readonly=True, copy=False)
    milestone_ids = fields.One2many('ceramic.machine.milestone', 'machine_id', 'Payment Stages', copy=True)
    share_total = fields.Float('Total Share (%)', compute='_compute_share')
    trial_date = fields.Date('Factory Trial')
    trial_result = fields.Text('Factory Trial Result')
    trial_passed = fields.Boolean()
    dispatch_date = fields.Date()
    install_date = fields.Date('Installed On')
    install_report = fields.Text('Installation Report')
    site_trial_result = fields.Text('Customer Trial Result')
    signed_by = fields.Char('Customer Signed By')
    warranty_start = fields.Date()
    warranty_end = fields.Date(compute='_compute_warranty', store=True)
    under_warranty = fields.Boolean(compute='_compute_under')
    visit_ids = fields.One2many('ceramic.service.visit', 'machine_id', 'Service Visits')
    state = fields.Selection([
        ('draft', 'Order'), ('build', 'Design and Assembly'), ('trial', 'Factory Trial'), ('dispatched', 'Dispatched'), ('installed', 'Installed'), ('done', 'Accepted')],
        default='draft', tracking=True, group_expand=True)

    @api.depends('milestone_ids.percent')
    def _compute_share(self):
        for record in self:
            record.share_total = sum(record.milestone_ids.mapped('percent'))

    @api.depends('warranty_start', 'product_id')
    def _compute_warranty(self):
        for record in self:
            record.warranty_end = fields.Date.add(record.warranty_start, months=record.product_id.machine_warranty) if record.warranty_start else False

    def _compute_under(self):
        today = fields.Date.context_today(self)
        for record in self:
            record.under_warranty = bool(record.warranty_end and record.warranty_end >= today)

    @api.onchange('order_id')
    def _onchange_order(self):
        line = self.order_id.order_line.filtered(lambda l: l.product_id.ceramic_segment == 'machinery')[:1]
        self.product_id, self.amount = line.product_id, line.price_subtotal

    def action_start(self):
        """Open the project with the usual tasks."""
        self._ceramic_expect('draft')
        for record in self:
            if abs(record.share_total - 100) > 0.01:
                raise UserError(self.env._("Payment stages must add up to 100%."))
            record.project_id = self.env['project.project'].sudo().create({
                'name': f"{record.name} {record.product_id.name}", 'partner_id': record.partner_id.id, 'company_id': record.company_id.id,
                'task_ids': [Command.create({'name': name, 'company_id': record.company_id.id}) for name in (
                    self.env._("Design"), self.env._("Purchase of parts"), self.env._("Assembly"), self.env._("Wiring and control panel"), self.env._("Factory trial"), self.env._("Packing and dispatch"))]})
            record.state = 'build'

    def action_trial(self):
        self._ceramic_expect('build')
        self.state = 'trial'

    def action_trial_failed(self):
        self._ceramic_expect('trial')
        self.write({'state': 'build', 'trial_passed': False})

    def action_dispatch(self):
        self._ceramic_expect('trial')
        for record in self:
            if not record.trial_passed:
                raise UserError(self.env._("The factory trial must pass before dispatch."))
            unpaid = record.milestone_ids.filtered(lambda m: m.stage in ('advance', 'dispatch') and not m.is_paid)
            if unpaid:
                raise UserError(self.env._("Payment stage \"%s\" is not paid yet.", unpaid[0].name))
            record.write({'state': 'dispatched', 'dispatch_date': record.dispatch_date or fields.Date.context_today(self)})

    def action_install(self):
        self._ceramic_expect('dispatched')
        for record in self:
            if not record.install_report:
                raise UserError(self.env._("Write the installation report."))
            record.write({'state': 'installed', 'install_date': record.install_date or fields.Date.context_today(self)})

    def action_accept(self):
        self._ceramic_expect('installed')
        for record in self:
            if not (record.site_trial_result and record.signed_by):
                raise UserError(self.env._("Enter the customer trial result and who signed."))
            record.write({'state': 'done', 'warranty_start': record.warranty_start or fields.Date.context_today(self)})


class CeramicMachineMilestone(models.Model):
    _name = 'ceramic.machine.milestone'
    _description = 'Machine Payment Stage'
    _order = 'sequence, id'

    machine_id = fields.Many2one('ceramic.machine.order', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char('Stage', required=True)
    stage = fields.Selection([('advance', 'Advance'), ('dispatch', 'Before Dispatch'), ('install', 'After Installation'), ('final', 'Final')], 'Due At', required=True, default='advance')
    percent = fields.Float('Share (%)', required=True)
    currency_id = fields.Many2one(related='machine_id.currency_id')
    amount = fields.Monetary(compute='_compute_amount', store=True)
    invoice_id = fields.Many2one('account.move', 'Invoice', readonly=True, copy=False)
    is_paid = fields.Boolean('Paid', compute='_compute_paid')

    @api.depends('percent', 'machine_id.amount')
    def _compute_amount(self):
        for line in self:
            line.amount = line.machine_id.amount * line.percent / 100

    def _compute_paid(self):
        for line in self:
            invoice = line.sudo().invoice_id
            line.is_paid = invoice.state == 'posted' and invoice.currency_id.is_zero(invoice.amount_residual)

    def action_invoice(self):
        for line in self:
            if line.invoice_id:
                raise UserError(self.env._("This stage already has an invoice."))
            machine = line.machine_id
            taxes = machine.sudo().order_id.order_line.filtered(lambda l: l.product_id == machine.product_id)[:1].tax_ids
            line.invoice_id = self.env['account.move'].sudo().with_company(machine.company_id).create({
                'move_type': 'out_invoice', 'partner_id': machine.partner_id.id, 'company_id': machine.company_id.id, 'currency_id': line.currency_id.id, 'invoice_origin': machine.name,
                'invoice_line_ids': [Command.create({
                    'name': f"{machine.product_id.name}, {machine.serial_no}: {line.name} {line.percent:g}%", 'quantity': 1, 'price_unit': line.amount, 'tax_ids': [Command.set(taxes.ids)]})]})


class CeramicServiceContract(models.Model):
    _name = 'ceramic.service.contract'
    _description = 'Service Contract'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'AMC'
    _order = 'date_end'

    machine_id = fields.Many2one('ceramic.machine.order', 'Machine', required=True)
    partner_id = fields.Many2one(related='machine_id.partner_id', store=True)
    kind = fields.Selection([('full', 'With Parts'), ('labour', 'Labour Only')], default='labour', required=True)
    date_start = fields.Date(required=True, default=fields.Date.context_today)
    date_end = fields.Date(required=True)
    visits = fields.Integer('Visits per Year', default=4, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount = fields.Monetary('Contract Value')
    visit_ids = fields.One2many('ceramic.service.visit', 'contract_id', 'Visits')
    state = fields.Selection([('draft', 'Draft'), ('running', 'Running'), ('done', 'Ended')], default='draft', tracking=True)

    def action_start(self):
        """Plan all visits evenly over the contract period."""
        self._ceramic_expect('draft')
        for record in self:
            days = (record.date_end - record.date_start).days
            if days <= 0 or record.visits < 1:
                raise UserError(self.env._("Check the contract dates and number of visits."))
            record.visit_ids = [Command.create({
                'machine_id': record.machine_id.id, 'kind': 'contract', 'date': record.date_start + timedelta(days=days * (n + 1) // record.visits), 'company_id': record.company_id.id})
                for n in range(record.visits)]
            record.state = 'running'

    def action_end(self):
        self._ceramic_expect('running')
        self.state = 'done'


class CeramicServiceVisit(models.Model):
    _name = 'ceramic.service.visit'
    _description = 'Service Visit'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SVC'
    _order = 'date'

    machine_id = fields.Many2one('ceramic.machine.order', 'Machine', required=True)
    partner_id = fields.Many2one(related='machine_id.partner_id', store=True)
    contract_id = fields.Many2one('ceramic.service.contract', 'Contract')
    kind = fields.Selection([('free', 'Free Service'), ('warranty', 'Warranty'), ('contract', 'Contract'), ('paid', 'Paid')], default='warranty', required=True)
    date = fields.Date('Planned Date', required=True, default=fields.Date.context_today)
    engineer_id = fields.Many2one('res.users', 'Engineer')
    problem = fields.Text()
    work_done = fields.Text()
    hours = fields.Float()
    line_ids = fields.One2many('ceramic.service.part', 'visit_id', 'Parts Used')
    currency_id = fields.Many2one(related='company_id.currency_id')
    labour_charge = fields.Monetary()
    travel_charge = fields.Monetary()
    parts_amount = fields.Monetary(compute='_compute_total', store=True)
    total = fields.Monetary(compute='_compute_total', store=True)
    signed_by = fields.Char('Customer Signed By')
    invoice_id = fields.Many2one('account.move', 'Invoice', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Planned'), ('done', 'Completed'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('line_ids.amount', 'labour_charge', 'travel_charge')
    def _compute_total(self):
        for record in self:
            record.parts_amount = sum(record.line_ids.mapped('amount'))
            record.total = record.parts_amount + record.labour_charge + record.travel_charge

    def action_done(self):
        self._ceramic_expect('draft')
        for record in self:
            if not (record.work_done and record.signed_by):
                raise UserError(self.env._("Enter the work done and who signed."))
            if record.kind == 'warranty' and not record.machine_id.under_warranty:
                raise UserError(self.env._("This machine is out of warranty. Change the visit type to Paid."))
            chargeable = record.total if record.kind == 'paid' else record.parts_amount if record.kind == 'contract' and record.contract_id.kind == 'labour' else 0.0
            if chargeable:
                lines = [Command.create({'product_id': l.product_id.id, 'quantity': l.quantity, 'price_unit': l.price}) for l in record.line_ids]
                if record.kind == 'paid':
                    lines += [Command.create({'name': n, 'quantity': 1, 'price_unit': a}) for n, a in ((self.env._("Service charge"), record.labour_charge), (self.env._("Travel"), record.travel_charge)) if a]
                record.invoice_id = self.env['account.move'].sudo().with_company(record.company_id).create({
                    'move_type': 'out_invoice', 'partner_id': record.partner_id.id, 'company_id': record.company_id.id, 'invoice_origin': record.name, 'invoice_line_ids': lines})
            record.state = 'done'


class CeramicServicePart(models.Model):
    _name = 'ceramic.service.part'
    _description = 'Service Part'

    visit_id = fields.Many2one('ceramic.service.visit', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Part', required=True)
    quantity = fields.Float(default=1, required=True)
    price = fields.Float(compute='_compute_price', store=True, readonly=False)
    amount = fields.Float(compute='_compute_amount', store=True)

    @api.depends('product_id')
    def _compute_price(self):
        for line in self:
            line.price = line.product_id.lst_price

    @api.depends('quantity', 'price')
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.price
