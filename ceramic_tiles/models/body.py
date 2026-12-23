from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class CeramicMillBatch(models.Model):
    _name = 'ceramic.mill.batch'
    _description = 'Mill Batch'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'MIL'
    _order = 'date desc, id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    workcenter_id = fields.Many2one('mrp.workcenter', 'Ball Mill', domain="[('ceramic_kind', '=', 'mill')]", required=True)
    operator = fields.Char()
    line_ids = fields.One2many('ceramic.mill.batch.line', 'batch_id', 'Materials', copy=True)
    dry_weight = fields.Float('Dry Material (kg)', compute='_compute_weights', store=True)
    wet_weight = fields.Float('Weight to Load (kg)', compute='_compute_weights', store=True)
    water_in_material = fields.Float('Water in Material (kg)', compute='_compute_weights', store=True)
    water_target = fields.Float('Total Water Needed (kg)')
    water_to_add = fields.Float('Water to Add (kg)', compute='_compute_weights', store=True)
    chemicals = fields.Float('Chemicals (kg)')
    hours = fields.Float('Grinding Hours')
    density = fields.Float('Slurry Density (kg per litre)', digits=(16, 3))
    viscosity = fields.Float('Flow Time (Seconds)')
    residue = fields.Float('Residue (%)', digits=(16, 2))
    solid_density = fields.Float('Solid Density', default=2.6, help="Density of the dry body, used to find dry weight in slurry.")
    volume = fields.Float('Slurry Volume (Litres)')
    slurry_dry = fields.Float('Dry Weight in Slurry (kg)', compute='_compute_slurry', store=True)
    tank_id = fields.Many2one('ceramic.tank', 'Slurry Tank')
    state = fields.Selection([('draft', 'Loading'), ('grinding', 'Grinding'), ('done', 'Discharged'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('line_ids.dry_qty', 'line_ids.wet_qty', 'water_target')
    def _compute_weights(self):
        for batch in self:
            batch.dry_weight = sum(batch.line_ids.mapped('dry_qty'))
            batch.wet_weight = sum(batch.line_ids.mapped('wet_qty'))
            batch.water_in_material = batch.wet_weight - batch.dry_weight
            batch.water_to_add = max(0.0, batch.water_target - batch.water_in_material)

    @api.depends('volume', 'density', 'solid_density')
    def _compute_slurry(self):
        for batch in self:
            batch.slurry_dry = self.env['ceramic.tank']._dry_weight(batch.volume, batch.density, batch.solid_density)

    def action_start(self):
        self._ceramic_expect('draft')
        if any(not b.line_ids for b in self):
            raise UserError(self.env._("Add the materials first."))
        self.state = 'grinding'

    def action_discharge(self):
        self._ceramic_expect('grinding')
        for batch in self:
            if not (batch.density and batch.volume and batch.residue and batch.tank_id):
                raise UserError(self.env._("Enter density, volume, residue and the slurry tank."))
            batch.tank_id._move(batch.volume, batch.slurry_dry, batch.name)
            batch.state = 'done'

    def action_cancel(self):
        self._ceramic_expect('draft')
        self.state = 'cancel'


class CeramicMillBatchLine(models.Model):
    _name = 'ceramic.mill.batch.line'
    _description = 'Mill Batch Material'

    batch_id = fields.Many2one('ceramic.mill.batch', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Material', required=True, domain="[('ceramic_is_raw', '=', True)]")
    lot_id = fields.Many2one('stock.lot', 'Lot', domain="[('product_id', '=', product_id)]")
    dry_qty = fields.Float('Recipe Dry Weight (kg)', required=True)
    moisture = fields.Float('Moisture Today (%)', compute='_compute_moisture', store=True, readonly=False)
    wet_qty = fields.Float('Weight to Load (kg)', compute='_compute_wet', store=True)

    @api.depends('lot_id', 'product_id')
    def _compute_moisture(self):
        for line in self:
            line.moisture = line.lot_id.ceramic_moisture or line.product_id.ceramic_agreed_moisture

    @api.depends('dry_qty', 'moisture')
    def _compute_wet(self):
        for line in self:
            line.wet_qty = line.dry_qty / (1 - min(line.moisture, 90) / 100)


class CeramicTank(models.Model):
    _name = 'ceramic.tank'
    _description = 'Slurry Tank'
    _order = 'name'

    name = fields.Char(required=True)
    capacity = fields.Float('Capacity (Litres)')
    volume = fields.Float('Volume Now (Litres)', readonly=True)
    dry_weight = fields.Float('Dry Weight Now (kg)', readonly=True)
    fill_pct = fields.Float('Filled (%)', compute='_compute_fill')
    move_ids = fields.One2many('ceramic.tank.move', 'tank_id', 'History')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    def _compute_fill(self):
        for tank in self:
            tank.fill_pct = tank.volume / tank.capacity * 100 if tank.capacity else 0.0

    @api.model
    def _dry_weight(self, volume, density, solid):
        """Brongniart's formula: dry material in a slurry of known density."""
        return max(0.0, volume * (density - 1) * solid / (solid - 1)) if solid > 1 and density else 0.0

    def _move(self, volume, dry, document):
        for tank in self:
            if tank.capacity and tank.volume + volume > tank.capacity:
                raise UserError(self.env._("Tank %s does not have enough space.", tank.name))
            if tank.volume + volume < -0.01:
                raise UserError(self.env._("Tank %s does not have enough slurry.", tank.name))
            tank.sudo().write({'volume': tank.volume + volume, 'dry_weight': tank.dry_weight + dry,
                               'move_ids': [Command.create({'volume': volume, 'dry_weight': dry, 'document': document})]})


class CeramicTankMove(models.Model):
    _name = 'ceramic.tank.move'
    _description = 'Slurry Movement'
    _order = 'id desc'

    tank_id = fields.Many2one('ceramic.tank', required=True, ondelete='cascade')
    date = fields.Datetime(default=fields.Datetime.now)
    document = fields.Char()
    volume = fields.Float('Litres')
    dry_weight = fields.Float('Dry Weight (kg)')


class CeramicPowderBatch(models.Model):
    _name = 'ceramic.powder.batch'
    _description = 'Powder Batch'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'PWD'
    _order = 'id desc'

    workcenter_id = fields.Many2one('mrp.workcenter', 'Spray Dryer', domain="[('ceramic_kind', '=', 'dryer')]", required=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    tank_id = fields.Many2one('ceramic.tank', 'Slurry Tank', required=True)
    slurry_used = fields.Float('Slurry Used (Litres)', required=True)
    powder_qty = fields.Float('Powder Made (kg)', required=True)
    moisture = fields.Float('Powder Moisture (%)')
    dry_used = fields.Float('Dry Weight Used (kg)', compute='_compute_loss', store=True)
    loss_pct = fields.Float('Drying Loss (%)', compute='_compute_loss', store=True)
    coarse = fields.Float('Grains above 0.5 mm (%)')
    medium = fields.Float('Grains 0.2 to 0.5 mm (%)')
    fine = fields.Float('Grains below 0.2 mm (%)')
    fuel_used = fields.Float('Fuel Used')
    fuel_per_tonne = fields.Float('Fuel per Tonne', compute='_compute_loss', store=True, aggregator='avg')
    silo_id = fields.Many2one('stock.location', 'Silo', domain="[('usage', '=', 'internal')]", required=True)
    date_made = fields.Datetime('Made At', default=fields.Datetime.now, required=True)
    rest_hours = fields.Float('Resting Hours Needed', default=24)
    date_ready = fields.Datetime('Ready At', compute='_compute_ready', store=True)
    state = fields.Selection([('draft', 'Draft'), ('resting', 'Resting'), ('ready', 'Ready to Press'), ('used', 'Used')], default='draft', tracking=True)

    @api.depends('date_made', 'rest_hours')
    def _compute_ready(self):
        for batch in self:
            batch.date_ready = batch.date_made + timedelta(hours=batch.rest_hours) if batch.date_made else False

    @api.depends('slurry_used', 'powder_qty', 'moisture', 'fuel_used', 'tank_id')
    def _compute_loss(self):
        for batch in self:
            if batch.state == 'draft':
                tank = batch.tank_id
                batch.dry_used = tank.dry_weight / tank.volume * batch.slurry_used if tank.volume else 0.0
            dry_powder = batch.powder_qty * (1 - batch.moisture / 100)
            batch.loss_pct = (batch.dry_used - dry_powder) / batch.dry_used * 100 if batch.dry_used else 0.0
            batch.fuel_per_tonne = batch.fuel_used / batch.powder_qty * 1000 if batch.powder_qty else 0.0

    def action_store(self):
        self._ceramic_expect('draft')
        for batch in self:
            total = batch.coarse + batch.medium + batch.fine
            if total and abs(total - 100) > 1:
                raise UserError(self.env._("Grain size shares must add up to 100%."))
            batch.tank_id._move(-batch.slurry_used, -batch.dry_used, batch.name)
            batch.state = 'resting'

    def action_ready(self):
        self._ceramic_expect('resting')
        for batch in self:
            if batch.date_ready > fields.Datetime.now():
                raise UserError(self.env._("The powder must rest until %s.", fields.Datetime.context_timestamp(self, batch.date_ready).strftime('%d-%m-%Y %H:%M')))
        self.state = 'ready'

    def action_used(self):
        self._ceramic_expect('ready')
        self.state = 'used'


class CeramicStageLog(models.Model):
    _inherit = 'ceramic.stage.log'

    powder_batch_id = fields.Many2one('ceramic.powder.batch', 'Powder Batch', domain="[('state', '=', 'ready')]")

    def action_confirm(self):
        for log in self:
            if log.powder_batch_id and log.powder_batch_id.state != 'ready':
                raise UserError(self.env._("Powder batch %s is not ready for pressing.", log.powder_batch_id.name))
        return super().action_confirm()
