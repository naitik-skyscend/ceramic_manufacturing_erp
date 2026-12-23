from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

from .common import GRADES, SEGMENTS

TEST_STAGES = [('receipt', 'Receipt'), ('process', 'In Production'), ('final', 'After Firing'),
               ('dispatch', 'Before Dispatch'), ('return', 'On Return')]


class CeramicQualityPlan(models.Model):
    _name = 'ceramic.quality.plan'
    _description = 'Test Plan'
    _order = 'segment, stage, name'

    name = fields.Char(required=True)
    segment = fields.Selection(SEGMENTS, required=True)
    stage = fields.Selection(TEST_STAGES, required=True, default='final')
    product_tmpl_ids = fields.Many2many('product.template', string='Products', help="Leave empty for the whole segment.")
    frequency = fields.Char(help="For example: every lot, or every 2 hours.")
    standard = fields.Char('Test Standard', help="For example IS 15622:2017.")
    line_ids = fields.One2many('ceramic.quality.plan.line', 'plan_id', 'Tests', copy=True)
    active = fields.Boolean(default=True)

    @api.model
    def _ceramic_find(self, product, stage):
        plans = self.search([('segment', '=', product.ceramic_segment), ('stage', '=', stage)])
        return plans.filtered(lambda p: product.product_tmpl_id in p.product_tmpl_ids)[:1] \
            or plans.filtered(lambda p: not p.product_tmpl_ids)[:1]


class CeramicQualityPlanLine(models.Model):
    _name = 'ceramic.quality.plan.line'
    _description = 'Test Plan Line'
    _order = 'sequence, id'

    plan_id = fields.Many2one('ceramic.quality.plan', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char('Test', required=True)
    unit = fields.Char()
    kind = fields.Selection([('measure', 'Measured Value'), ('check', 'Pass or Fail')], default='measure', required=True)
    minimum = fields.Float()
    maximum = fields.Float()
    method = fields.Char('Test Method')


class CeramicQualityTest(models.Model):
    _name = 'ceramic.quality.test'
    _description = 'Quality Test'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'QT'
    _order = 'id desc'

    plan_id = fields.Many2one('ceramic.quality.plan', 'Test Plan')
    stage = fields.Selection(TEST_STAGES, required=True, default='final')
    product_id = fields.Many2one('product.product', 'Product', required=True)
    segment = fields.Selection(related='product_id.ceramic_segment', store=True)
    lot_id = fields.Many2one('stock.lot', 'Lot', domain="[('product_id', '=', product_id)]", index=True)
    production_id = fields.Many2one('mrp.production', 'Production Order')
    weighbridge_id = fields.Many2one('ceramic.weighbridge', 'Weighbridge Ticket')
    picking_id = fields.Many2one('stock.picking', 'Transfer')
    date = fields.Date(default=fields.Date.context_today, required=True)
    inspector_id = fields.Many2one('res.users', 'Inspector', default=lambda self: self.env.user)
    sample_size = fields.Integer(default=1)
    outside_lab = fields.Char('Outside Laboratory')
    report_no = fields.Char('Lab Report Number')
    instrument_id = fields.Many2one('ceramic.instrument', 'Instrument')
    line_ids = fields.One2many('ceramic.quality.test.line', 'test_id', 'Results', compute='_compute_lines',
                               store=True, readonly=False, copy=True)
    defect_id = fields.Many2one('ceramic.defect', 'Main Defect')
    deviation_reason = fields.Text(copy=False)
    deviation_limit = fields.Char('Deviation Limit', copy=False)
    approved_by_id = fields.Many2one('res.users', 'Deviation Approved By', readonly=True, copy=False)
    ncr_ids = fields.One2many('ceramic.nonconformity', 'test_id', 'Failure Reports')
    state = fields.Selection([
        ('draft', 'To Do'), ('passed', 'Passed'), ('failed', 'Failed'), ('deviation', 'Deviation Approved'), ('cancel', 'Cancelled')],
        'Result', default='draft', tracking=True)

    @api.onchange('product_id', 'stage')
    def _onchange_plan(self):
        if self.product_id:
            self.plan_id = self.env['ceramic.quality.plan']._ceramic_find(self.product_id, self.stage)

    @api.depends('plan_id')
    def _compute_lines(self):
        for test in self:
            if test.state == 'draft' and test.plan_id:
                test.line_ids = [Command.clear()] + [Command.create({
                    'name': l.name, 'unit': l.unit, 'kind': l.kind, 'minimum': l.minimum, 'maximum': l.maximum,
                    'method': l.method}) for l in test.plan_id.line_ids]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('plan_id') and vals.get('product_id') and 'line_ids' not in vals:
                product = self.env['product.product'].browse(vals['product_id'])
                vals['plan_id'] = self.env['ceramic.quality.plan']._ceramic_find(product, vals.get('stage', 'final')).id
        return super().create(vals_list)

    @api.model
    def _ceramic_from_weighbridge(self, ticket):
        """Keep the moisture result as a quality record of the raw material lot."""
        return self.sudo().create({
            'stage': 'receipt', 'product_id': ticket.product_id.id, 'lot_id': ticket.lot_id.id,
            'weighbridge_id': ticket.id, 'company_id': ticket.company_id.id, 'state': 'passed',
            'line_ids': [Command.create({
                'name': 'Moisture', 'unit': '%', 'kind': 'measure',
                'method': self.env._("Agreed %s%%, extra water deducted from weight", ticket.agreed_moisture),
                'value': ticket.tested_moisture, 'checked': True})]})

    def action_validate(self):
        self._ceramic_expect('draft')
        for test in self:
            if not test.line_ids:
                raise UserError(self.env._("Add at least one test result."))
            if test.instrument_id and test.instrument_id.is_due:
                raise UserError(self.env._("%s is past its calibration date and cannot be used.", test.instrument_id.name))
            pending = test.line_ids.filtered(lambda l: not l.checked)
            if pending:
                raise UserError(self.env._("Enter the result of %s.", pending[0].name))
            if all(l.passed for l in test.line_ids):
                test.state = 'passed'
                if test.lot_id and test.lot_id.ceramic_quality in ('pending', 'hold'):
                    test.lot_id._ceramic_set_quality('accepted', self.env._("Passed in %s", test.name))
            else:
                test.state = 'failed'
                if test.lot_id:
                    test.lot_id._ceramic_set_quality('hold', self.env._("Failed in %s", test.name))
                failed = ', '.join(test.line_ids.filtered(lambda l: not l.passed).mapped('name'))
                self.env['ceramic.nonconformity'].sudo().create({
                    'test_id': test.id, 'product_id': test.product_id.id, 'lot_id': test.lot_id.id,
                    'company_id': test.company_id.id, 'defect_id': test.defect_id.id,
                    'description': self.env._("Failed: %s", failed)})

    def action_deviation(self):
        """Accept a failed lot with a written reason and limit."""
        self._ceramic_expect('failed')
        for test in self:
            if not (test.deviation_reason and test.deviation_limit):
                raise UserError(self.env._("Write the deviation reason and limit first."))
            test._ceramic_check_approver(test.inspector_id)
            test.write({'state': 'deviation', 'approved_by_id': self.env.uid})
            if test.lot_id:
                test.lot_id._ceramic_set_quality('deviation', test.deviation_reason)
            test.ncr_ids.filtered(lambda n: n.state != 'closed').sudo().write({'decision': 'accept', 'state': 'action'})

    def action_cancel(self):
        self._ceramic_expect('draft')
        self.state = 'cancel'


class CeramicQualityTestLine(models.Model):
    _name = 'ceramic.quality.test.line'
    _description = 'Test Result'

    test_id = fields.Many2one('ceramic.quality.test', 'Quality Test', required=True, ondelete='cascade')
    product_id = fields.Many2one(related='test_id.product_id', store=True)
    date = fields.Date(related='test_id.date', store=True)
    company_id = fields.Many2one(related='test_id.company_id', store=True)
    name = fields.Char('Test', required=True)
    unit = fields.Char()
    kind = fields.Selection([('measure', 'Measured Value'), ('check', 'Pass or Fail')], default='measure', required=True)
    minimum = fields.Float()
    maximum = fields.Float()
    method = fields.Char('Method')
    value = fields.Float(aggregator='avg')
    ok = fields.Boolean('OK')
    checked = fields.Boolean('Done', help="Tick when the result is entered.")
    passed = fields.Boolean(compute='_compute_passed', store=True)

    @api.depends('value', 'ok', 'kind', 'minimum', 'maximum', 'test_id.stage', 'test_id.weighbridge_id')
    def _compute_passed(self):
        for line in self:
            if line.kind == 'check':
                line.passed = line.ok
            elif line.test_id.weighbridge_id:
                line.passed = True  # moisture above the agreed value is settled by weight deduction
            else:
                line.passed = line.value >= line.minimum and (not line.maximum or line.value <= line.maximum)

    @api.onchange('value', 'ok')
    def _onchange_result(self):
        if self.value or self.ok:
            self.checked = True


class CeramicNonconformity(models.Model):
    _name = 'ceramic.nonconformity'
    _description = 'Failure Report'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'NCR'
    _order = 'id desc'

    test_id = fields.Many2one('ceramic.quality.test', 'Test')
    complaint_id = fields.Many2one('ceramic.complaint', 'Complaint')
    product_id = fields.Many2one('product.product', 'Product')
    lot_id = fields.Many2one('stock.lot', 'Lot')
    defect_id = fields.Many2one('ceramic.defect', 'Defect')
    description = fields.Text(required=True)
    decision = fields.Selection([
        ('rework', 'Rework'), ('refire', 'Re-fire'), ('downgrade', 'Lower Grade'), ('accept', 'Accept with Deviation'),
        ('return', 'Return to Vendor'), ('scrap', 'Scrap')], tracking=True)
    target_grade = fields.Selection(GRADES, 'New Grade')
    root_cause = fields.Text()
    correction = fields.Text('Corrective Action')
    owner_id = fields.Many2one('res.users', 'Action Owner')
    date_due = fields.Date('Due Date')
    date_closed = fields.Date('Closed On', readonly=True, copy=False)
    effective = fields.Boolean('Correction Worked')
    state = fields.Selection([('draft', 'New'), ('action', 'In Action'), ('closed', 'Closed')], default='draft', tracking=True)

    def action_apply(self):
        """Carry out the decision in stock."""
        self._ceramic_expect('draft')
        for record in self:
            if not record.decision:
                raise UserError(self.env._("Select a decision."))
            if record.decision in ('scrap', 'downgrade') and record.lot_id:
                quants = record.lot_id.sudo().quant_ids.filtered(lambda q: q.location_id.usage == 'internal' and q.quantity > 0)
                for quant in quants:
                    if record.decision == 'scrap':
                        doc = self.env['ceramic.breakage'].sudo().create({
                            'product_id': quant.product_id.id, 'lot_id': record.lot_id.id, 'location_id': quant.location_id.id,
                            'quantity': quant.quantity, 'cause': 'other', 'place': 'storage', 'company_id': record.company_id.id,
                            'note': record.name})
                        doc.action_post()
                    else:
                        if not record.target_grade:
                            raise UserError(self.env._("Select the new grade."))
                        doc = self.env['ceramic.regrade'].sudo().create({
                            'lot_id': record.lot_id.id, 'location_id': quant.location_id.id, 'quantity': quant.quantity,
                            'grade': record.target_grade, 'reason': record.name, 'company_id': record.company_id.id})
                        doc.action_submit()
            if record.decision in ('scrap', 'return') and record.lot_id:
                record.lot_id._ceramic_set_quality('rejected', record.name)
            record.state = 'action'

    def action_close(self):
        self._ceramic_expect('action')
        for record in self:
            if not (record.root_cause and record.correction and record.effective):
                raise UserError(self.env._("Record the cause, the correction, and that the correction worked."))
            record.write({'state': 'closed', 'date_closed': fields.Date.context_today(self)})


class CeramicInstrument(models.Model):
    _name = 'ceramic.instrument'
    _description = 'Test Instrument'
    _inherit = ['mail.thread']
    _order = 'next_calibration'

    name = fields.Char(required=True)
    serial_no = fields.Char('Serial Number')
    location = fields.Char()
    last_calibration = fields.Date()
    next_calibration = fields.Date(tracking=True)
    certificate_no = fields.Char()
    is_due = fields.Boolean('Calibration Overdue', compute='_compute_due', search='_search_due')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    def _compute_due(self):
        today = fields.Date.context_today(self)
        for record in self:
            record.is_due = bool(record.next_calibration and record.next_calibration < today)

    def _search_due(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return [('next_calibration', '<', fields.Date.context_today(self))]


class CeramicLicence(models.Model):
    _name = 'ceramic.licence'
    _description = 'Licence and Certificate'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_expiry'

    name = fields.Char('Licence Number', required=True)
    kind = fields.Selection([
        ('bis', 'BIS Licence'), ('pollution', 'Pollution Consent'), ('factory', 'Factory Licence'), ('fire', 'Fire Safety'),
        ('mining', 'Mining or Royalty'), ('contract', 'Contract Labour'), ('iso', 'ISO or Export Certificate'), ('other', 'Other')],
        required=True, default='bis')
    standard = fields.Char('Standard', help="For example IS 15622:2017")
    segment = fields.Selection(SEGMENTS)
    print_mark = fields.Boolean('Print Mark on Labels')
    date_issue = fields.Date('Issued On')
    date_expiry = fields.Date('Valid Until', required=True, tracking=True)
    remind_days = fields.Integer('Remind Before (Days)', default=60)
    user_id = fields.Many2one('res.users', 'Responsible', default=lambda self: self.env.user)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    @api.model
    def _cron_ceramic_reminders(self):
        today = fields.Date.context_today(self)
        for record in self.search([('date_expiry', '!=', False)]):
            if (record.date_expiry - today).days <= record.remind_days and not record.activity_ids:
                record.activity_schedule('mail.mail_activity_data_todo', date_deadline=record.date_expiry,
                                         user_id=record.user_id.id or self.env.uid,
                                         summary=self.env._("Renew %s", record.name))
