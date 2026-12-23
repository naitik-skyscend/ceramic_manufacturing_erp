from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    brick_class = fields.Char('Strength Class', help="For example 10 N/mm²")
    brick_density = fields.Float('Density (kg per m³)')
    brick_alumina = fields.Float('Alumina (%)')
    brick_iron_max = fields.Float('Iron, Maximum (%)')
    brick_service_temp = fields.Float('Service Temperature (°C)')


class CeramicDryingRow(models.Model):
    _name = 'ceramic.drying.row'
    _description = 'Drying Row'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'DRY'
    _order = 'date_in desc, id desc'

    production_id = fields.Many2one('mrp.production', 'Production Order', required=True, check_company=True, domain="[('ceramic_segment', '=', 'brick')]")
    product_id = fields.Many2one(related='production_id.product_id', store=True)
    place = fields.Selection([('yard', 'Open Yard'), ('shed', 'Covered Shed'), ('dryer', 'Dryer Car')], default='yard', required=True)
    row = fields.Char('Row or Car', required=True)
    date_in = fields.Date('Laid On', default=fields.Date.context_today, required=True)
    days_needed = fields.Integer('Drying Days Needed', default=7)
    date_expected = fields.Date('Expected Dry On', compute='_compute_expected', store=True)
    laid_qty = fields.Float('Bricks Laid', required=True)
    rain_qty = fields.Float('Rain Damage')
    broken_qty = fields.Float('Broken')
    good_qty = fields.Float('Dry and Good', compute='_compute_good', store=True)
    moisture = fields.Float('Moisture (%)')
    max_moisture = fields.Float('Moisture Allowed (%)', default=3)
    state = fields.Selection([('draft', 'Drying'), ('done', 'Dry'), ('loaded', 'Loaded in Kiln')], default='draft', tracking=True)

    @api.depends('date_in', 'days_needed')
    def _compute_expected(self):
        for record in self:
            record.date_expected = fields.Date.add(record.date_in, days=record.days_needed) if record.date_in else False

    @api.depends('laid_qty', 'rain_qty', 'broken_qty')
    def _compute_good(self):
        for record in self:
            record.good_qty = record.laid_qty - record.rain_qty - record.broken_qty

    def action_dry(self):
        self._ceramic_expect('draft')
        for record in self:
            if not record.moisture or record.moisture > record.max_moisture:
                raise UserError(self.env._("Measure the moisture. It must be %s%% or less before the kiln.", record.max_moisture))
            if record.good_qty < 0:
                raise UserError(self.env._("Damage cannot be more than the bricks laid."))
            log = self.env['ceramic.stage.log'].create({
                'production_id': record.production_id.id, 'stage_id': self.env.ref('ceramic_brick.stage_drying').id, 'input_qty': record.laid_qty,
                'good_qty': record.good_qty, 'broken_qty': record.broken_qty, 'reject_qty': record.rain_qty, 'company_id': record.company_id.id, 'note': record.name})
            log.action_confirm()
        self.state = 'done'

    def action_loaded(self):
        self._ceramic_expect('done')
        self.state = 'loaded'


class CeramicChamberCycle(models.Model):
    _name = 'ceramic.chamber.cycle'
    _description = 'Kiln Chamber Cycle'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'CHM'
    _order = 'id desc'

    workcenter_id = fields.Many2one('mrp.workcenter', 'Kiln', required=True, domain="[('ceramic_kind', '=', 'kiln'), ('ceramic_segment', '=', 'brick')]")
    chamber = fields.Char('Chamber Number', required=True)
    production_id = fields.Many2one('mrp.production', 'Production Order', required=True, check_company=True, domain="[('ceramic_segment', '=', 'brick')]")
    kiln_run_id = fields.Many2one('ceramic.kiln.run', 'Kiln Run')
    row_ids = fields.Many2many('ceramic.drying.row', string='Drying Rows', domain="[('state', '=', 'done'), ('production_id', '=', production_id)]")
    loaded_qty = fields.Float('Bricks Loaded')
    unloaded_qty = fields.Float('Bricks Unloaded')
    date_load = fields.Date('Loading', default=fields.Date.context_today)
    date_fire = fields.Date('Firing')
    date_cool = fields.Date('Cooling')
    date_unload = fields.Date('Unloading')
    cycle_days = fields.Integer('Cycle Days', compute='_compute_days', store=True, aggregator='avg')
    team_id = fields.Many2one('res.partner', 'Loading Team', domain="[('ceramic_type', '=', 'contractor')]")
    state = fields.Selection([('draft', 'Loading'), ('firing', 'Firing'), ('cooling', 'Cooling'), ('done', 'Unloaded')], default='draft', tracking=True, group_expand=True)

    @api.depends('date_load', 'date_unload')
    def _compute_days(self):
        for record in self:
            record.cycle_days = (record.date_unload - record.date_load).days if record.date_unload and record.date_load else 0

    def action_fire(self):
        self._ceramic_expect('draft')
        for record in self:
            if not record.loaded_qty:
                raise UserError(self.env._("Enter the bricks loaded."))
            record.row_ids.action_loaded()
            record.write({'state': 'firing', 'date_fire': record.date_fire or fields.Date.context_today(self)})

    def action_cool(self):
        self._ceramic_expect('firing')
        for record in self:
            record.write({'state': 'cooling', 'date_cool': record.date_cool or fields.Date.context_today(self)})

    def action_unload(self):
        self._ceramic_expect('cooling')
        for record in self:
            if not 0 < record.unloaded_qty <= record.loaded_qty:
                raise UserError(self.env._("Enter the bricks unloaded. It cannot be more than the bricks loaded."))
            record.write({'state': 'done', 'date_unload': record.date_unload or fields.Date.context_today(self)})
