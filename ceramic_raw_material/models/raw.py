from itertools import product as cartesian

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

ELEMENTS = [('sio2', 'SiO₂ (%)'), ('al2o3', 'Al₂O₃ (%)'), ('fe2o3', 'Fe₂O₃ (%)'), ('loi', 'Loss on Ignition (%)'), ('whiteness', 'Whiteness (%)')]


class StockLot(models.Model):
    _inherit = 'stock.lot'

    raw_sio2 = fields.Float('SiO₂ (%)')
    raw_al2o3 = fields.Float('Al₂O₃ (%)')
    raw_fe2o3 = fields.Float('Fe₂O₃ (%)', digits=(16, 3))
    raw_loi = fields.Float('Loss on Ignition (%)')
    raw_whiteness = fields.Float('Whiteness (%)')
    raw_mine_id = fields.Many2one('ceramic.mine', 'Mine')


class CeramicMine(models.Model):
    _name = 'ceramic.mine'
    _description = 'Mine'
    _inherit = ['mail.thread']
    _order = 'name'

    name = fields.Char(required=True)
    lease_no = fields.Char('Lease Number')
    lease_expiry = fields.Date()
    partner_id = fields.Many2one('res.partner', 'Owner')
    mineral = fields.Char()
    place = fields.Char('Village and District')
    royalty_rate = fields.Float('Royalty per Tonne')
    dispatch_ids = fields.One2many('ceramic.mine.trip', 'mine_id', 'Trips')
    total_tonnes = fields.Float('Total Tonnes', compute='_compute_totals')
    total_royalty = fields.Float('Total Royalty', compute='_compute_totals')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    def _compute_totals(self):
        for mine in self:
            mine.total_tonnes = sum(mine.dispatch_ids.mapped('tonnes'))
            mine.total_royalty = sum(mine.dispatch_ids.mapped('royalty'))


class CeramicMineTrip(models.Model):
    _name = 'ceramic.mine.trip'
    _description = 'Mine Trip'
    _order = 'date desc, id desc'

    mine_id = fields.Many2one('ceramic.mine', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='mine_id.company_id', store=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    royalty_pass = fields.Char('Royalty Pass', required=True)
    vehicle_no = fields.Char('Vehicle Number')
    heap = fields.Char('Heap Number')
    tonnes = fields.Float(required=True)
    royalty = fields.Float(compute='_compute_royalty', store=True)

    _pass_unique = models.Constraint('UNIQUE(royalty_pass, company_id)', 'This royalty pass is already used.')

    @api.depends('tonnes', 'mine_id.royalty_rate')
    def _compute_royalty(self):
        for trip in self:
            trip.royalty = trip.tonnes * trip.mine_id.royalty_rate


class CeramicProcessing(models.Model):
    _name = 'ceramic.processing'
    _description = 'Mineral Processing'
    _inherit = 'ceramic.stock.document'
    _ceramic_prefix = 'PRC'
    _order = 'id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    source_lot_id = fields.Many2one('stock.lot', 'Input Lot', required=True)
    source_product_id = fields.Many2one(related='source_lot_id.product_id', store=True, string='Input Material')
    source_location_id = fields.Many2one('stock.location', 'Take From', required=True, domain="[('usage', '=', 'internal')]")
    input_qty = fields.Float('Input Quantity', required=True)
    product_id = fields.Many2one('product.product', 'Finished Material', required=True, domain="[('ceramic_segment', '=', 'raw')]")
    dest_location_id = fields.Many2one('stock.location', 'Store In', required=True, domain="[('usage', '=', 'internal')]")
    step_ids = fields.One2many('ceramic.processing.step', 'processing_id', 'Steps', copy=True)
    output_qty = fields.Float('Output Quantity (kg)')
    process_cost = fields.Float('Processing Cost')
    yield_pct = fields.Float('Yield (%)', compute='_compute_yield', store=True, aggregator='avg')
    lot_id = fields.Many2one('stock.lot', 'Finished Lot', readonly=True, copy=False)
    sio2 = fields.Float('SiO₂ (%)')
    al2o3 = fields.Float('Al₂O₃ (%)')
    fe2o3 = fields.Float('Fe₂O₃ (%)', digits=(16, 3))
    loi = fields.Float('Loss on Ignition (%)')
    whiteness = fields.Float('Whiteness (%)')
    state = fields.Selection([('draft', 'Draft'), ('running', 'Running'), ('done', 'Done'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('input_qty', 'output_qty', 'source_product_id', 'product_id')
    def _compute_yield(self):
        kilo = self.env.ref('uom.product_uom_kgm')
        for record in self:
            unit = record.source_product_id.uom_id
            used = unit._compute_quantity(record.input_qty, kilo) if unit and unit._has_common_reference(kilo) else record.input_qty
            record.yield_pct = record.output_qty / used * 100 if used else 0.0

    def action_start(self):
        self._ceramic_expect('draft')
        self.state = 'running'

    def action_done(self):
        self._ceramic_expect('running')
        kilo = self.env.ref('uom.product_uom_kgm')
        for record in self:
            if record.output_qty <= 0 or record.yield_pct > 100:
                raise UserError(self.env._("Output must be more than zero and not more than the input."))
            production = record.product_id.with_company(record.company_id).property_stock_production
            used = record._ceramic_post_move(record.source_product_id, record.input_qty, record.source_location_id, production, record.source_lot_id)
            qty = kilo._compute_quantity(record.output_qty, record.product_id.uom_id)
            record.lot_id = self.env['stock.lot'].sudo().create({
                'name': record.name, 'product_id': record.product_id.id, 'company_id': record.company_id.id, 'ceramic_production_date': record.date,
                'raw_mine_id': record.source_lot_id.raw_mine_id.id, 'ceramic_source': record.source_lot_id.ceramic_source,
                **{f'raw_{key}': record[key] for key, _label in ELEMENTS}})
            record._ceramic_post_move(record.product_id, qty, production, record.dest_location_id, record.lot_id,
                                      {'price_unit': (abs(used.value) + record.process_cost) / qty})
            record.state = 'done'


class CeramicProcessingStep(models.Model):
    _name = 'ceramic.processing.step'
    _description = 'Processing Step'
    _order = 'sequence, id'

    processing_id = fields.Many2one('ceramic.processing', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    kind = fields.Selection([
        ('crushing', 'Crushing'), ('washing', 'Washing'), ('drying', 'Drying'), ('grinding', 'Grinding'), ('magnetic', 'Magnetic Cleaning'),
        ('screening', 'Screening'), ('melting', 'Frit Melting'), ('mixing', 'Mixing'), ('bagging', 'Bagging')], required=True)
    workcenter_id = fields.Many2one('mrp.workcenter', 'Machine')
    hours = fields.Float()
    output_qty = fields.Float('Output (kg)')
    remark = fields.Char()


class CeramicBlend(models.Model):
    _name = 'ceramic.blend'
    _description = 'Lot Blending'
    _inherit = 'ceramic.stock.document'
    _ceramic_prefix = 'BLD'
    _order = 'id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    product_id = fields.Many2one('product.product', 'Blended Material', required=True, domain="[('ceramic_segment', '=', 'raw')]")
    location_id = fields.Many2one('stock.location', 'Location', required=True, domain="[('usage', '=', 'internal')]")
    quantity = fields.Float('Quantity to Make', required=True)
    line_ids = fields.One2many('ceramic.blend.line', 'blend_id', 'Lots', copy=True)
    target_sio2 = fields.Float('Target SiO₂ (%)')
    target_al2o3 = fields.Float('Target Al₂O₃ (%)')
    max_fe2o3 = fields.Float('Maximum Fe₂O₃ (%)', digits=(16, 3))
    mix_sio2 = fields.Float('Mix SiO₂ (%)', compute='_compute_mix')
    mix_al2o3 = fields.Float('Mix Al₂O₃ (%)', compute='_compute_mix')
    mix_fe2o3 = fields.Float('Mix Fe₂O₃ (%)', compute='_compute_mix', digits=(16, 3))
    mix_loi = fields.Float('Mix Loss on Ignition (%)', compute='_compute_mix')
    mix_whiteness = fields.Float('Mix Whiteness (%)', compute='_compute_mix')
    mix_cost = fields.Float('Cost per Unit', compute='_compute_mix', groups='ceramic_base.group_cost')
    total_share = fields.Float('Total Share (%)', compute='_compute_mix')
    lot_id = fields.Many2one('stock.lot', 'Blended Lot', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('line_ids.share', 'line_ids.lot_id')
    def _compute_mix(self):
        for blend in self:
            blend.total_share = sum(blend.line_ids.mapped('share'))
            for key, _label in ELEMENTS:
                blend[f'mix_{key}'] = sum(l.share * l.lot_id[f'raw_{key}'] for l in blend.line_ids) / 100
            blend.mix_cost = sum(l.share * l.lot_id.product_id.sudo().with_company(blend.company_id).standard_price for l in blend.line_ids) / 100

    def action_suggest(self):
        """Try all shares in steps of 5% and keep the mix closest to the target analysis."""
        self._ceramic_expect('draft')
        for blend in self:
            lines = blend.line_ids
            if not 2 <= len(lines) <= 5:
                raise UserError(self.env._("Add 2 to 5 lots to blend."))
            best, best_score = None, None
            values = [(l.lot_id.raw_sio2, l.lot_id.raw_al2o3, l.lot_id.raw_fe2o3) for l in lines]
            for shares in cartesian(range(0, 105, 5), repeat=len(lines) - 1):
                last = 100 - sum(shares)
                if last < 0:
                    continue
                shares = (*shares, last)
                si, al, fe = (sum(s * v[i] for s, v in zip(shares, values)) / 100 for i in range(3))
                score = (blend.target_sio2 and (si - blend.target_sio2) ** 2 or 0) + (blend.target_al2o3 and (al - blend.target_al2o3) ** 2 or 0)
                if blend.max_fe2o3 and fe > blend.max_fe2o3:
                    score += 1000 + (fe - blend.max_fe2o3) * 1000
                if best_score is None or score < best_score:
                    best, best_score = shares, score
            for line, share in zip(lines, best):
                line.share = share

    def action_done(self):
        self._ceramic_expect('draft')
        for blend in self:
            if abs(blend.total_share - 100) > 0.01:
                raise UserError(self.env._("Shares must add up to 100%."))
            if blend.max_fe2o3 and blend.mix_fe2o3 > blend.max_fe2o3:
                raise UserError(self.env._("Iron in the mix is above the limit."))
            production = blend.product_id.with_company(blend.company_id).property_stock_production
            value = 0.0
            for line in blend.line_ids.filtered('share'):
                value += abs(blend._ceramic_post_move(line.lot_id.product_id, line.quantity, blend.location_id, production, line.lot_id).value)
            blend.lot_id = self.env['stock.lot'].sudo().create({
                'name': blend.name, 'product_id': blend.product_id.id, 'company_id': blend.company_id.id, 'ceramic_production_date': blend.date,
                **{f'raw_{key}': blend[f'mix_{key}'] for key, _label in ELEMENTS}})
            blend._ceramic_post_move(blend.product_id, blend.quantity, production, blend.location_id, blend.lot_id, {'price_unit': value / blend.quantity})
            blend.state = 'done'


class CeramicBlendLine(models.Model):
    _name = 'ceramic.blend.line'
    _description = 'Blend Lot'

    blend_id = fields.Many2one('ceramic.blend', required=True, ondelete='cascade')
    lot_id = fields.Many2one('stock.lot', 'Lot', required=True, domain="[('ceramic_segment', '=', 'raw')]")
    available = fields.Float(related='lot_id.product_qty')
    sio2 = fields.Float(related='lot_id.raw_sio2')
    al2o3 = fields.Float(related='lot_id.raw_al2o3')
    fe2o3 = fields.Float(related='lot_id.raw_fe2o3')
    share = fields.Float('Share (%)')
    quantity = fields.Float(compute='_compute_quantity', store=True)

    @api.depends('share', 'blend_id.quantity')
    def _compute_quantity(self):
        for line in self:
            line.quantity = line.blend_id.quantity * line.share / 100
