from odoo import api, fields, models
from odoo.exceptions import UserError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    sanitary_type = fields.Selection([
        ('one_piece', 'One-piece Closet'), ('wall_hung', 'Wall-hung Closet'), ('two_piece', 'Two-piece Closet'), ('squat', 'Squatting Pan'),
        ('cistern', 'Cistern'), ('basin', 'Wash Basin'), ('pedestal', 'Pedestal'), ('urinal', 'Urinal'), ('sink', 'Sink')], 'Sanitaryware Type')
    sanitary_trap = fields.Selection([('p', 'P Trap'), ('s', 'S Trap')], 'Trap Type')
    sanitary_trap_size = fields.Integer('Trap Size (mm)')
    sanitary_flush = fields.Char('Flush Volume (Litres)', help="For example 3 / 6")
    sanitary_colour = fields.Char('Colour')
    sanitary_fittings = fields.Char('Fittings Included')
    sanitary_cast_minutes = fields.Float('Casting Time (Minutes)')


class CeramicKilnCar(models.Model):
    _name = 'ceramic.kiln.car'
    _description = 'Kiln Car'
    _order = 'name'

    name = fields.Char('Car Number', required=True)
    capacity = fields.Integer('Capacity (Pieces)')
    cycles = fields.Integer('Firing Cycles', compute='_compute_cycles')
    under_repair = fields.Boolean()
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    def _compute_cycles(self):
        data = dict(self.env['ceramic.kiln.run.line'].sudo()._read_group(
            [('car_id', 'in', self.ids), ('run_id.state', '=', 'done')], ['car_id'], ['__count']))
        for car in self:
            car.cycles = data.get(car, 0)


class CeramicKilnRunLine(models.Model):
    _inherit = 'ceramic.kiln.run.line'

    car_id = fields.Many2one('ceramic.kiln.car', 'Kiln Car', domain="[('under_repair', '=', False)]")
    car_in = fields.Datetime('Car In')
    car_out = fields.Datetime('Car Out')


class CeramicCasting(models.Model):
    _name = 'ceramic.casting'
    _description = 'Casting Entry'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'CAS'
    _order = 'date desc, id desc'

    production_id = fields.Many2one('mrp.production', 'Production Order', required=True, check_company=True,
                                    domain="[('ceramic_segment', '=', 'sanitary'), ('state', 'in', ('confirmed', 'progress', 'to_close'))]")
    product_id = fields.Many2one(related='production_id.product_id', store=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    workcenter_id = fields.Many2one('mrp.workcenter', 'Casting Bench', domain="[('ceramic_kind', '=', 'casting')]")
    slip_density = fields.Float('Slip Density (kg per litre)', digits=(16, 3))
    slip_viscosity = fields.Float('Slip Flow Time (Seconds)')
    slip_temp = fields.Float('Slip Temperature (°C)')
    casting_minutes = fields.Float('Casting Time (Minutes)')
    line_ids = fields.One2many('ceramic.casting.line', 'casting_id', 'Castings', copy=True)
    cast_qty = fields.Float('Pieces Cast', compute='_compute_totals', store=True)
    good_qty = fields.Float('Good Pieces', compute='_compute_totals', store=True)
    loss_pct = fields.Float('Loss (%)', compute='_compute_totals', store=True, aggregator='avg')
    log_id = fields.Many2one('ceramic.stage.log', 'Stage Entry', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Confirmed')], default='draft', tracking=True)

    @api.depends('line_ids.cast_qty', 'line_ids.good_qty')
    def _compute_totals(self):
        for record in self:
            record.cast_qty = sum(record.line_ids.mapped('cast_qty'))
            record.good_qty = sum(record.line_ids.mapped('good_qty'))
            record.loss_pct = (record.cast_qty - record.good_qty) / record.cast_qty * 100 if record.cast_qty else 0.0

    def action_confirm(self):
        """Count one use for every cast of each mould and create the casting stage entry."""
        self._ceramic_expect('draft')
        stage = self.env.ref('ceramic_sanitaryware.stage_casting')
        for record in self:
            if not record.line_ids:
                raise UserError(self.env._("Enter the castings."))
            if any(line.good_qty > line.cast_qty for line in record.line_ids):
                raise UserError(self.env._("Good pieces cannot be more than pieces cast."))
            for line in record.line_ids.filtered('mould_id'):
                line.mould_id._ceramic_use(line.cast_qty, record)
            log = self.env['ceramic.stage.log'].create({
                'production_id': record.production_id.id, 'stage_id': stage.id, 'date': record.date, 'shift_id': record.shift_id.id,
                'workcenter_id': record.workcenter_id.id, 'operator': ', '.join(filter(None, record.line_ids.mapped('caster'))),
                'input_qty': record.cast_qty, 'good_qty': record.good_qty, 'broken_qty': record.cast_qty - record.good_qty, 'company_id': record.company_id.id})
            for reading in log.reading_ids:
                reading.value = {'Slip Density': record.slip_density, 'Flow Time': record.slip_viscosity, 'Casting Time': record.casting_minutes}.get(reading.name, 0.0)
            log.action_confirm()
            record.write({'state': 'done', 'log_id': log.id})


class CeramicCastingLine(models.Model):
    _name = 'ceramic.casting.line'
    _description = 'Casting Line'

    casting_id = fields.Many2one('ceramic.casting', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='casting_id.company_id', store=True)
    date = fields.Date(related='casting_id.date', store=True)
    product_id = fields.Many2one(related='casting_id.product_id', store=True)
    mould_id = fields.Many2one('ceramic.tool', 'Mould', domain="[('kind', '=', 'mould'), ('state', 'in', ('ready', 'warning'))]")
    caster = fields.Char('Caster')
    cast_qty = fields.Float('Cast', required=True)
    good_qty = fields.Float('Good', required=True)
    mould_remaining = fields.Float(related='mould_id.remaining', string='Mould Life Left')
