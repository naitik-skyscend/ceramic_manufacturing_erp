# Part of the Ceramic Industry suite. See LICENSE file for full copyright and licensing details.
from datetime import date

from odoo import api, fields, models
from odoo.exceptions import UserError

SEGMENTS = [
    ('raw', 'Raw Materials'),
    ('machinery', 'Machinery'),
    ('tile', 'Tiles'),
    ('sanitary', 'Sanitaryware'),
    ('brick', 'Bricks and Refractories'),
    ('stone', 'Stone'),
    ('technical', 'Technical Ceramics'),
]
GRADES = [
    ('premium', 'Premium'),
    ('standard', 'Standard'),
    ('commercial', 'Commercial'),
]
QUALITY_STATES = [
    ('pending', 'Waiting for Test'),
    ('accepted', 'Accepted'),
    ('deviation', 'Accepted with Deviation'),
    ('hold', 'On Hold'),
    ('rejected', 'Rejected'),
]
USABLE_QUALITY = ('accepted', 'deviation')
SQFT_PER_SQM = 10.7639


class CeramicDocument(models.AbstractModel):
    """Common behaviour of every ceramic document.

    It gives the document a number that restarts each Indian financial year,
    a company, a history, and protection against deleting confirmed records.
    """
    _name = 'ceramic.document'
    _description = 'Ceramic Document'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _ceramic_prefix = 'DOC'
    _check_company_auto = True

    name = fields.Char('Number', default='New', copy=False, readonly=True, index=True)
    company_id = fields.Many2one(
        'res.company', 'Company', required=True, index=True, default=lambda self: self.env.company)
    note = fields.Text('Notes')

    @api.model
    def _ceramic_next_number(self, company, day=None):
        """Return the next number, for example KLN/26-27/0001."""
        day = day or fields.Date.context_today(self)
        start = date(day.year if day.month >= 4 else day.year - 1, 4, 1)
        end = date(start.year + 1, 3, 31)
        Sequence = self.env['ir.sequence'].sudo()
        sequence = Sequence.search([('code', '=', self._name), ('company_id', '=', company.id)], limit=1)
        if not sequence:
            sequence = Sequence.create({
                'name': f'{self._description} ({company.name})',
                'code': self._name,
                'company_id': company.id,
                'padding': 4,
                'use_date_range': True,
                'implementation': 'no_gap',
            })
        if not sequence.date_range_ids.filtered(lambda r: r.date_from <= day <= r.date_to):
            self.env['ir.sequence.date_range'].sudo().create({
                'sequence_id': sequence.id, 'date_from': start, 'date_to': end})
        number = sequence.with_context(ir_sequence_date=day).next_by_id(sequence_date=day)
        return f"{self._ceramic_prefix}/{start.year % 100:02d}-{end.year % 100:02d}/{number}"

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                company = self.env['res.company'].browse(vals.get('company_id')) or self.env.company
                vals['name'] = self._ceramic_next_number(company)
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if 'state' not in self._fields:
            return
        for record in self:
            if record.state not in ('draft', 'new', 'cancel'):
                raise UserError(self.env._(
                    "%(name)s is already confirmed, so it cannot be deleted. Cancel or reverse it.", name=record.name))

    def _ceramic_check_approver(self, requester):
        """Nobody approves their own request, unless the company allows it."""
        for record in self:
            company = record.company_id or self.env.company
            if requester and requester == self.env.user and not company.ceramic_allow_self_approval:
                raise UserError(self.env._(
                    "You created or requested %(name)s, so another authorised user must approve it.",
                    name=record.display_name))

    def _ceramic_expect(self, *states):
        for record in self:
            if record.state not in states:
                labels = dict(record._fields['state']._description_selection(self.env))
                raise UserError(self.env._(
                    "%(name)s is in status \"%(state)s\", so this action is not possible.",
                    name=record.display_name, state=labels.get(record.state, record.state)))


class CeramicShift(models.Model):
    _name = 'ceramic.shift'
    _description = 'Work Shift'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    hour_from = fields.Float('Starts At')
    hour_to = fields.Float('Ends At')
    break_minutes = fields.Integer('Break (Minutes)', default=30)
    planned_minutes = fields.Float(compute='_compute_planned_minutes', store=True)
    is_night = fields.Boolean('Night Shift')
    active = fields.Boolean(default=True)

    @api.depends('hour_from', 'hour_to', 'break_minutes')
    def _compute_planned_minutes(self):
        for shift in self:
            hours = shift.hour_to - shift.hour_from
            if hours <= 0:
                hours += 24
            shift.planned_minutes = hours * 60 - shift.break_minutes


class ResCompany(models.Model):
    _inherit = 'res.company'

    ceramic_allow_self_approval = fields.Boolean(
        'Allow Self Approval', help="Let a user approve their own request. Keep this off for proper control.")
    ceramic_discount_limit = fields.Float('Discount Limit (%)', default=5.0)
    ceramic_overdue_days = fields.Integer('Overdue Days Allowed', default=30)
    ceramic_hold_days = fields.Integer('Stock Hold Days', default=7)
    ceramic_weight_tolerance = fields.Float('Weight Tolerance (%)', default=1.0)
    ceramic_eway_limit = fields.Float('E-way Bill Limit', default=50000.0)
    ceramic_container_limit = fields.Float('Container Weight Limit (kg)', default=27500.0)
    ceramic_slow_days = fields.Integer('Slow Stock After (Days)', default=180)
    ceramic_yield_alert = fields.Float('Low Yield Alert (%)', default=90.0)
    ceramic_demo_loaded = fields.Boolean(readonly=True)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    ceramic_allow_self_approval = fields.Boolean(related='company_id.ceramic_allow_self_approval', readonly=False)
    ceramic_discount_limit = fields.Float(related='company_id.ceramic_discount_limit', readonly=False)
    ceramic_overdue_days = fields.Integer(related='company_id.ceramic_overdue_days', readonly=False)
    ceramic_hold_days = fields.Integer(related='company_id.ceramic_hold_days', readonly=False)
    ceramic_weight_tolerance = fields.Float(related='company_id.ceramic_weight_tolerance', readonly=False)
    ceramic_eway_limit = fields.Float(related='company_id.ceramic_eway_limit', readonly=False)
    ceramic_container_limit = fields.Float(related='company_id.ceramic_container_limit', readonly=False)
    ceramic_slow_days = fields.Integer(related='company_id.ceramic_slow_days', readonly=False)
    ceramic_yield_alert = fields.Float(related='company_id.ceramic_yield_alert', readonly=False)

    def action_ceramic_load_demo(self):
        """Load the expo demo company from Settings, for databases created without demo data."""
        if not self.env.user.has_group('base.group_system'):
            raise UserError(self.env._("Only a system administrator can load demo data."))
        self.env['ceramic.demo']._load_all()
        return {'type': 'ir.actions.client', 'tag': 'reload'}
