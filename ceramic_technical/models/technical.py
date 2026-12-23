from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError


class CeramicDrawing(models.Model):
    _name = 'ceramic.drawing'
    _description = 'Customer Drawing'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'DWG'
    _rec_name = 'drawing_no'
    _order = 'drawing_no, revision desc'

    drawing_no = fields.Char('Drawing Number', required=True, tracking=True)
    revision = fields.Char(required=True, default='A', tracking=True)
    title = fields.Char('Part Name', required=True)
    partner_id = fields.Many2one('res.partner', 'Customer', required=True)
    product_id = fields.Many2one('product.product', 'Product', domain="[('ceramic_segment', '=', 'technical')]")
    material = fields.Selection([
        ('al95', 'Alumina 95%'), ('al99', 'Alumina 99.5%'), ('zro2', 'Zirconia'), ('sic', 'Silicon Carbide'), ('si3n4', 'Silicon Nitride'), ('steatite', 'Steatite')], required=True, default='al99')
    file = fields.Binary('Drawing File', attachment=True)
    file_name = fields.Char()
    shrinkage = fields.Float('Shrinkage (%)', required=True, default=17)
    density_min = fields.Float('Minimum Density (g/cm³)', digits=(16, 3))
    line_ids = fields.One2many('ceramic.drawing.line', 'drawing_id', 'Dimensions', copy=True)
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('approved', 'Approved'), ('old', 'Replaced')], default='draft', tracking=True)

    _revision_unique = models.Constraint('UNIQUE(drawing_no, revision, company_id)', 'This drawing revision already exists.')

    @api.depends('drawing_no', 'revision')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f"{record.drawing_no or ''} Rev {record.revision or ''}"

    @api.constrains('shrinkage')
    def _check_shrinkage(self):
        if any(not 0 <= d.shrinkage < 60 for d in self):
            raise ValidationError(self.env._("Shrinkage must be from 0 to less than 60%."))

    def action_approve(self):
        self._ceramic_expect('draft')
        for record in self:
            if not record.line_ids:
                raise UserError(self.env._("Enter the dimensions first."))
            others = self.search([('drawing_no', '=', record.drawing_no), ('state', '=', 'approved'), ('company_id', '=', record.company_id.id)])
            others.state = 'old'
            record.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_revise(self):
        self._ceramic_expect('approved')
        self.ensure_one()
        letter = self.revision
        revision = chr(ord(letter) + 1) if len(letter) == 1 and letter.isalpha() and letter.upper() != 'Z' else f'{letter}1'
        new = self.copy({'revision': revision})
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': new.id, 'view_mode': 'form'}


class CeramicDrawingLine(models.Model):
    _name = 'ceramic.drawing.line'
    _description = 'Drawing Dimension'
    _order = 'sequence, id'

    drawing_id = fields.Many2one('ceramic.drawing', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char('Dimension', required=True)
    nominal = fields.Float('Fired Size (mm)', digits=(16, 3), required=True)
    tol_minus = fields.Float('Tolerance Minus', digits=(16, 3))
    tol_plus = fields.Float('Tolerance Plus', digits=(16, 3))
    green = fields.Float('Unfired Size (mm)', compute='_compute_green', store=True, digits=(16, 3))
    critical = fields.Boolean()

    @api.depends('nominal', 'drawing_id.shrinkage')
    def _compute_green(self):
        for line in self:
            line.green = line.nominal / (1 - line.drawing_id.shrinkage / 100) if line.drawing_id.shrinkage < 100 else 0.0


class CeramicEstimate(models.Model):
    _name = 'ceramic.estimate'
    _description = 'Part Estimate'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'EST'
    _order = 'id desc'

    drawing_id = fields.Many2one('ceramic.drawing', 'Drawing', required=True)
    partner_id = fields.Many2one(related='drawing_id.partner_id', store=True)
    quantity = fields.Float(default=100, required=True)
    powder_kg = fields.Float('Powder per Piece (kg)', digits=(16, 4))
    powder_rate = fields.Float('Powder Rate per kg')
    tooling = fields.Float('Tooling Cost')
    process_minutes = fields.Float('Process Minutes per Piece')
    machine_rate = fields.Float('Machine Rate per Hour')
    firing_cost = fields.Float('Firing Cost per Piece')
    yield_pct = fields.Float('Expected Yield (%)', default=85, required=True)
    margin_pct = fields.Float('Margin (%)', default=30)
    unit_cost = fields.Float('Cost per Good Piece', compute='_compute_price', store=True)
    unit_price = fields.Float('Price per Piece', compute='_compute_price', store=True)
    order_id = fields.Many2one('sale.order', 'Quotation', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Quoted')], default='draft', tracking=True)

    @api.depends('powder_kg', 'powder_rate', 'tooling', 'process_minutes', 'machine_rate', 'firing_cost', 'yield_pct', 'margin_pct', 'quantity')
    def _compute_price(self):
        for record in self:
            base = record.powder_kg * record.powder_rate + record.process_minutes / 60 * record.machine_rate + record.firing_cost
            cost = base / (record.yield_pct / 100) if record.yield_pct else 0.0
            cost += record.tooling / record.quantity if record.quantity else 0.0
            record.unit_cost = cost
            record.unit_price = cost / (1 - record.margin_pct / 100) if record.margin_pct < 100 else 0.0

    def action_quote(self):
        self._ceramic_expect('draft')
        for record in self:
            if not record.drawing_id.product_id:
                raise UserError(self.env._("Link the drawing to a product first."))
            record.order_id = self.env['sale.order'].create({
                'partner_id': record.partner_id.id, 'company_id': record.company_id.id, 'origin': record.name,
                'order_line': [Command.create({'product_id': record.drawing_id.product_id.id, 'product_uom_qty': record.quantity, 'price_unit': record.unit_price})]})
            record.state = 'done'
        return {'type': 'ir.actions.act_window', 'res_model': 'sale.order', 'res_id': self[:1].order_id.id, 'view_mode': 'form'}


class CeramicFirstPiece(models.Model):
    _name = 'ceramic.first.piece'
    _description = 'First Piece Approval'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'FPA'
    _order = 'id desc'

    production_id = fields.Many2one('mrp.production', 'Production Order', required=True, check_company=True, domain="[('ceramic_segment', '=', 'technical')]")
    drawing_id = fields.Many2one(related='production_id.technical_drawing_id', store=True)
    inspector_id = fields.Many2one('res.users', 'Measured By', default=lambda self: self.env.user)
    line_ids = fields.One2many('ceramic.first.piece.line', 'piece_id', 'Measurements')
    density = fields.Float('Density (g/cm³)', digits=(16, 3))
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Measuring'), ('approved', 'Approved'), ('rejected', 'Rejected')], default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records.filtered(lambda r: not r.line_ids):
            record.line_ids = [Command.create({
                'name': l.name, 'minimum': l.nominal - l.tol_minus, 'maximum': l.nominal + l.tol_plus, 'critical': l.critical}) for l in record.drawing_id.line_ids]
        return records

    def action_approve(self):
        self._ceramic_expect('draft')
        for record in self:
            wrong = record.line_ids.filtered(lambda l: not l.passed)
            if wrong:
                raise UserError(self.env._("%s is outside its tolerance.", wrong[0].name))
            if record.drawing_id.density_min and record.density < record.drawing_id.density_min:
                raise UserError(self.env._("Density is below the drawing limit of %s.", record.drawing_id.density_min))
            record.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_reject(self):
        self._ceramic_expect('draft')
        self.state = 'rejected'


class CeramicFirstPieceLine(models.Model):
    _name = 'ceramic.first.piece.line'
    _description = 'First Piece Measurement'

    piece_id = fields.Many2one('ceramic.first.piece', required=True, ondelete='cascade')
    name = fields.Char('Dimension', required=True)
    minimum = fields.Float(digits=(16, 3))
    maximum = fields.Float(digits=(16, 3))
    measured = fields.Float(digits=(16, 3))
    critical = fields.Boolean()
    passed = fields.Boolean(compute='_compute_passed', store=True)

    @api.depends('measured', 'minimum', 'maximum')
    def _compute_passed(self):
        for line in self:
            line.passed = line.minimum - 1e-6 <= line.measured <= line.maximum + 1e-6


class CeramicSinterProgram(models.Model):
    _name = 'ceramic.sinter.program'
    _description = 'Furnace Program'
    _order = 'name'

    name = fields.Char(required=True)
    material = fields.Selection(selection=lambda self: self.env['ceramic.drawing']._fields['material'].selection)
    purpose = fields.Selection([('debind', 'Binder Removal'), ('sinter', 'Sintering')], default='sinter', required=True)
    atmosphere = fields.Selection([('air', 'Air'), ('nitrogen', 'Nitrogen'), ('argon', 'Argon'), ('vacuum', 'Vacuum')], default='air')
    step_ids = fields.One2many('ceramic.sinter.step', 'program_id', 'Steps', copy=True)
    hours = fields.Float('Total Hours', compute='_compute_hours', store=True)

    @api.depends('step_ids.ramp', 'step_ids.target', 'step_ids.hold')
    def _compute_hours(self):
        for program in self:
            total, now = 0.0, 25.0
            for step in program.step_ids:
                total += (abs(step.target - now) / step.ramp if step.ramp else 0.0) + step.hold / 60
                now = step.target
            program.hours = total


class CeramicSinterStep(models.Model):
    _name = 'ceramic.sinter.step'
    _description = 'Furnace Program Step'
    _order = 'sequence, id'

    program_id = fields.Many2one('ceramic.sinter.program', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    ramp = fields.Float('Rate (°C per Hour)', required=True)
    target = fields.Float('Temperature (°C)', required=True)
    hold = fields.Float('Hold (Minutes)')


class CeramicKilnRun(models.Model):
    _inherit = 'ceramic.kiln.run'

    sinter_program_id = fields.Many2one('ceramic.sinter.program', 'Furnace Program')


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    technical_drawing_id = fields.Many2one('ceramic.drawing', 'Drawing', compute='_compute_technical_drawing', store=True, readonly=False,
                                           domain="[('state', '=', 'approved'), ('product_id', '=', product_id)]")
    technical_piece_ids = fields.One2many('ceramic.first.piece', 'production_id', 'First Pieces')

    @api.depends('product_id')
    def _compute_technical_drawing(self):
        for order in self:
            if order.product_id.ceramic_segment != 'technical':
                order.technical_drawing_id = False
                continue
            order.technical_drawing_id = self.env['ceramic.drawing'].search([
                ('product_id', '=', order.product_id.id), ('state', '=', 'approved'), ('company_id', '=', order.company_id.id)], limit=1)

    def action_confirm(self):
        for order in self:
            if order.product_id.ceramic_segment == 'technical' and not order.product_id.ceramic_is_raw and not order.ceramic_is_trial and order.technical_drawing_id.state != 'approved':
                raise UserError(self.env._("%s needs an approved drawing before production.", order.product_id.display_name))
        return super().action_confirm()


class CeramicStage(models.Model):
    _inherit = 'ceramic.stage'

    after_first_piece = fields.Boolean('Needs First Piece Approval', help="Entries at this stage wait until the first piece is approved.")


class CeramicStageLog(models.Model):
    _inherit = 'ceramic.stage.log'

    def action_confirm(self):
        for log in self:
            if log.stage_id.after_first_piece and not log.production_id.ceramic_is_trial \
                    and 'approved' not in log.production_id.technical_piece_ids.mapped('state'):
                raise UserError(self.env._("Approve the first piece of %s before bulk production.", log.production_id.name))
        return super().action_confirm()
