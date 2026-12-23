from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command

COST_TYPES = [('material', 'Material'), ('fuel', 'Fuel'), ('power', 'Power'), ('labour', 'Labour'), ('tool', 'Tools'),
              ('overhead', 'Overhead')]


class CeramicCostSheet(models.Model):
    _name = 'ceramic.cost.sheet'
    _description = 'Cost Sheet'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'CST'
    _order = 'id desc'

    production_id = fields.Many2one('mrp.production', 'Production Order', required=True, check_company=True)
    product_id = fields.Many2one(related='production_id.product_id', store=True)
    segment = fields.Selection(related='production_id.ceramic_segment', store=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    good_qty = fields.Float('Good Boxes or Units', compute='_compute_output', store=True)
    good_pieces = fields.Float('Good Pieces', compute='_compute_output', store=True)
    good_area = fields.Float('Good Area (m²)', compute='_compute_output', store=True)
    good_weight = fields.Float('Good Weight (kg)', compute='_compute_output', store=True)
    normal_loss = fields.Float('Normal Loss (%)', compute='_compute_output', store=True)
    actual_loss = fields.Float('Actual Loss (%)', compute='_compute_output', store=True)
    abnormal_cost = fields.Monetary('Abnormal Loss Cost', compute='_compute_totals', store=True)
    line_ids = fields.One2many('ceramic.cost.sheet.line', 'sheet_id', 'Cost Lines', copy=True)
    grade_ids = fields.One2many('ceramic.cost.sheet.grade', 'sheet_id', 'Cost by Grade')
    standard_total = fields.Monetary('Standard Cost', compute='_compute_totals', store=True)
    actual_total = fields.Monetary('Actual Cost', compute='_compute_totals', store=True)
    difference = fields.Monetary(compute='_compute_totals', store=True)
    sales_value = fields.Monetary('Selling Value', compute='_compute_totals', store=True)
    margin = fields.Monetary('Expected Margin', compute='_compute_totals', store=True)
    margin_pct = fields.Float('Margin (%)', compute='_compute_totals', store=True, aggregator='avg')
    cost_unit = fields.Monetary('Cost per Box or Unit', compute='_compute_totals', store=True, aggregator='avg')
    cost_piece = fields.Monetary('Cost per Piece', compute='_compute_totals', store=True, aggregator='avg')
    cost_area = fields.Monetary('Cost per m²', compute='_compute_totals', store=True, aggregator='avg')
    cost_tonne = fields.Monetary('Cost per Tonne', compute='_compute_totals', store=True, aggregator='avg')
    cost_thousand = fields.Monetary('Cost per 1,000 Pieces', compute='_compute_totals', store=True, aggregator='avg')
    sim_fuel = fields.Float('Fuel Price Change (%)')
    sim_material = fields.Float('Material Price Change (%)')
    sim_yield = fields.Float('Yield Change (Points)')
    sim_cost_unit = fields.Monetary('New Cost per Unit', compute='_compute_simulation')
    sim_cost_area = fields.Monetary('New Cost per m²', compute='_compute_simulation')
    sim_margin = fields.Monetary('New Margin', compute='_compute_simulation')
    state = fields.Selection([('draft', 'Draft'), ('done', 'Confirmed')], default='draft', tracking=True)

    @api.depends('production_id', 'production_id.ceramic_saleable', 'production_id.ceramic_yield')
    def _compute_output(self):
        for sheet in self:
            order = sheet.production_id
            good = order.ceramic_sorting_ids.filtered(lambda s: s.state == 'done').line_ids.filtered(lambda l: l.result == 'good')
            sheet.good_qty = sum(good.mapped('quantity'))
            sheet.good_pieces = sum(good.mapped('pieces'))
            sheet.good_area = sum(good.mapped('area'))
            sheet.good_weight = sheet.good_qty * order.product_id.weight
            sheet.normal_loss = order.product_id.ceramic_expected_loss
            sheet.actual_loss = 100 - order.ceramic_yield if order.ceramic_yield else 0.0

    @api.depends('line_ids.standard', 'line_ids.actual', 'good_qty', 'good_pieces', 'good_area', 'good_weight', 'grade_ids.value',
                 'actual_loss', 'normal_loss')
    def _compute_totals(self):
        for sheet in self:
            actual = sum(sheet.line_ids.mapped('actual'))
            standard = sum(sheet.line_ids.mapped('standard'))
            sheet.standard_total, sheet.actual_total, sheet.difference = standard, actual, actual - standard
            sheet.sales_value = sum(sheet.grade_ids.mapped('value'))
            sheet.margin = sheet.sales_value - actual
            sheet.margin_pct = sheet.margin / sheet.sales_value * 100 if sheet.sales_value else 0.0
            sheet.abnormal_cost = actual * max(0.0, sheet.actual_loss - sheet.normal_loss) / 100
            sheet.cost_unit = actual / sheet.good_qty if sheet.good_qty else 0.0
            sheet.cost_piece = actual / sheet.good_pieces if sheet.good_pieces else 0.0
            sheet.cost_thousand = sheet.cost_piece * 1000
            sheet.cost_area = actual / sheet.good_area if sheet.good_area else 0.0
            sheet.cost_tonne = actual / sheet.good_weight * 1000 if sheet.good_weight else 0.0

    @api.depends('sim_fuel', 'sim_material', 'sim_yield', 'line_ids.actual', 'good_qty', 'good_area')
    def _compute_simulation(self):
        for sheet in self:
            total = 0.0
            for line in sheet.line_ids:
                change = sheet.sim_fuel if line.cost_type == 'fuel' else sheet.sim_material if line.cost_type == 'material' else 0.0
                total += line.actual * (1 + change / 100)
            yield_now = 100 - sheet.actual_loss
            factor = (yield_now + sheet.sim_yield) / yield_now if yield_now else 1.0
            qty, area = sheet.good_qty * factor, sheet.good_area * factor
            sheet.sim_cost_unit = total / qty if qty else 0.0
            sheet.sim_cost_area = total / area if area else 0.0
            sheet.sim_margin = sheet.sales_value * factor - total

    def action_calculate(self):
        """Compare the approved recipe with what was really used."""
        self._ceramic_expect('draft')
        for sheet in self:
            order = sheet.sudo().production_id
            company = sheet.company_id
            bom = order.bom_id
            qty = sheet.good_qty or order.product_uom_qty
            allowed = 1 - min(sheet.normal_loss, 95) / 100  # normal loss is part of the standard
            factor = qty / allowed / (bom.uom_id._compute_quantity(bom.product_qty, order.product_id.uom_id) or 1) if bom else 0
            lines = [Command.clear()]
            for move in order.move_raw_ids.filtered(lambda m: m.state != 'cancel'):
                product = move.product_id.with_company(company)
                bom_line = move.bom_line_id
                std_qty = bom_line.uom_id._compute_quantity(bom_line.product_qty, product.uom_id) * factor if bom_line else 0.0
                act_qty = move.uom_id._compute_quantity(move.quantity, product.uom_id)
                actual = abs(move.value) if move.state == 'done' else act_qty * product.standard_price
                lines.append(Command.create({
                    'cost_type': 'material', 'name': product.display_name, 'uom_id': product.uom_id.id,
                    'standard_qty': std_qty, 'standard_rate': product.standard_price, 'actual_qty': act_qty,
                    'actual_rate': actual / act_qty if act_qty else product.standard_price}))
            fuel = sheet._ceramic_actual_fuel()
            for cost in bom.ceramic_cost_ids:
                std_qty = cost.quantity * qty
                act_qty, act_rate = std_qty, cost.rate
                if cost.cost_type == 'fuel' and fuel:
                    act_qty, act_rate = fuel
                lines.append(Command.create({
                    'cost_type': cost.cost_type, 'name': dict(COST_TYPES)[cost.cost_type],
                    'standard_qty': std_qty, 'standard_rate': cost.rate, 'actual_qty': act_qty, 'actual_rate': act_rate}))
            sheet.line_ids = lines
            sheet._ceramic_grades()

    def _ceramic_actual_fuel(self):
        """Fuel of each kiln run, divided by the good weight or pieces of this order in the run."""
        self.ensure_one()
        qty = cost = 0.0
        for line in self.sudo().production_id.ceramic_kiln_line_ids.filtered(lambda l: l.run_id.state == 'done'):
            run = line.run_id
            total = run.fired_weight or run.good_pieces
            share = (line.weight if run.fired_weight else line.good_pieces) / total if total else 0.0
            qty += run.fuel_used * share
            cost += run.fuel_cost * share
        return (qty, cost / qty) if qty else False

    def _ceramic_grades(self):
        """Divide joint cost by selling value of each grade."""
        for sheet in self:
            groups = {}
            for line in sheet.production_id.ceramic_sorting_ids.filtered(lambda s: s.state == 'done').line_ids.filtered(lambda l: l.result == 'good'):
                groups[line.product_id] = groups.get(line.product_id, 0.0) + line.quantity
            values = {p: q * p.with_company(sheet.company_id).lst_price for p, q in groups.items()}
            total = sum(values.values())
            cost = sum(sheet.line_ids.mapped('actual'))
            sheet.grade_ids = [Command.clear()] + [Command.create({
                'product_id': p.id, 'quantity': q, 'value': values[p],
                'share': values[p] / total * 100 if total else 0.0,
                'cost': cost * values[p] / total if total else 0.0}) for p, q in groups.items()]

    def action_confirm(self):
        self._ceramic_expect('draft')
        if any(not sheet.line_ids for sheet in self):
            raise UserError(self.env._("Calculate the cost first."))
        self.state = 'done'


class CeramicCostSheetLine(models.Model):
    _name = 'ceramic.cost.sheet.line'
    _description = 'Cost Line'

    sheet_id = fields.Many2one('ceramic.cost.sheet', required=True, ondelete='cascade')
    product_id = fields.Many2one(related='sheet_id.product_id', store=True, string='Finished Product')
    company_id = fields.Many2one(related='sheet_id.company_id', store=True)
    date = fields.Date(related='sheet_id.date', store=True)
    cost_type = fields.Selection(COST_TYPES, required=True, default='material')
    name = fields.Char('Item', required=True)
    uom_id = fields.Many2one('uom.uom', 'Unit')
    standard_qty = fields.Float('Standard Quantity', digits=(16, 3))
    standard_rate = fields.Float('Standard Rate', digits=(16, 4), aggregator='avg')
    actual_qty = fields.Float('Actual Quantity', digits=(16, 3))
    actual_rate = fields.Float('Actual Rate', digits=(16, 4), aggregator='avg')
    standard = fields.Float('Standard Cost', compute='_compute_cost', store=True)
    actual = fields.Float('Actual Cost', compute='_compute_cost', store=True)
    price_difference = fields.Float('Due to Price', compute='_compute_cost', store=True)
    usage_difference = fields.Float('Due to Usage', compute='_compute_cost', store=True)

    @api.depends('standard_qty', 'standard_rate', 'actual_qty', 'actual_rate')
    def _compute_cost(self):
        for line in self:
            line.standard = line.standard_qty * line.standard_rate
            line.actual = line.actual_qty * line.actual_rate
            line.price_difference = (line.actual_rate - line.standard_rate) * line.actual_qty
            line.usage_difference = (line.actual_qty - line.standard_qty) * line.standard_rate


class CeramicCostSheetGrade(models.Model):
    _name = 'ceramic.cost.sheet.grade'
    _description = 'Cost by Grade'

    sheet_id = fields.Many2one('ceramic.cost.sheet', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Product', required=True)
    quantity = fields.Float()
    value = fields.Float('Selling Value')
    share = fields.Float('Cost Share (%)')
    cost = fields.Float('Cost')


class MrpProductionCost(models.Model):
    _inherit = 'mrp.production'

    def _ceramic_close(self):
        """Add fuel, power, labour, tools and overhead to the stock value before finishing."""
        order = self.sudo()
        good = order.ceramic_sorting_ids.filtered(lambda s: s.state == 'done').line_ids.filtered(lambda l: l.result == 'good')
        main = sum(good.filtered(lambda l: l.product_id == order.product_id).mapped('quantity'))
        total = sum(good.mapped('quantity'))
        conversion = sum(c.amount for c in order.bom_id.ceramic_cost_ids) * total
        fuel_std = sum(c.amount for c in order.bom_id.ceramic_cost_ids if c.cost_type == 'fuel') * total
        sheet = self.env['ceramic.cost.sheet'].sudo().new({'production_id': order.id, 'company_id': order.company_id.id})
        fuel = sheet._ceramic_actual_fuel()
        if fuel:
            conversion += fuel[0] * fuel[1] - fuel_std
        if main:
            # Odoo multiplies this by the main product quantity and then shares it with the other grades.
            order.extra_cost = conversion / main
        return super()._ceramic_close()

    def action_ceramic_cost_sheet(self):
        self.ensure_one()
        sheet = self.env['ceramic.cost.sheet'].search([('production_id', '=', self.id)], limit=1)
        if not sheet:
            sheet = self.env['ceramic.cost.sheet'].create({'production_id': self.id, 'company_id': self.company_id.id})
            sheet.action_calculate()
        return {'type': 'ir.actions.act_window', 'res_model': 'ceramic.cost.sheet', 'res_id': sheet.id, 'view_mode': 'form'}


class CeramicCheque(models.Model):
    _name = 'ceramic.cheque'
    _description = 'Post-dated Cheque'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'PDC'
    _order = 'date_due'

    partner_id = fields.Many2one('res.partner', 'Customer', required=True)
    cheque_no = fields.Char('Cheque Number', required=True)
    bank = fields.Char(required=True)
    date_received = fields.Date(default=fields.Date.context_today, required=True)
    date_due = fields.Date('Cheque Date', required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount = fields.Monetary(required=True)
    journal_id = fields.Many2one('account.journal', 'Deposit Bank', domain="[('type', '=', 'bank')]", check_company=True)
    bounce_charge = fields.Monetary('Return Charges')
    bounce_reason = fields.Char()
    payment_id = fields.Many2one('account.payment', 'Payment', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Received'), ('deposited', 'Deposited'), ('cleared', 'Cleared'), ('bounced', 'Returned'), ('cancel', 'Given Back')],
        default='draft', tracking=True)

    def action_deposit(self):
        self._ceramic_expect('draft', 'bounced')
        for record in self:
            if record.date_due > fields.Date.context_today(self):
                raise UserError(self.env._("This cheque is dated %s, so it cannot be deposited yet.", record.date_due))
            if not record.journal_id:
                raise UserError(self.env._("Select the deposit bank."))
        self.state = 'deposited'

    def action_clear(self):
        """Record the customer payment only when the money is received."""
        self._ceramic_expect('deposited')
        for record in self:
            payment = self.env['account.payment'].sudo().with_company(record.company_id).create({
                'payment_type': 'inbound', 'partner_type': 'customer', 'partner_id': record.partner_id.id,
                'amount': record.amount, 'journal_id': record.journal_id.id, 'date': fields.Date.context_today(self),
                'memo': f"{record.name} {record.cheque_no}"})
            payment.action_post()
            record.write({'payment_id': payment.id, 'state': 'cleared'})

    def action_bounce(self):
        self._ceramic_expect('deposited')
        for record in self:
            if not record.bounce_reason:
                raise UserError(self.env._("Write the return reason."))
        self.state = 'bounced'

    def action_return(self):
        self._ceramic_expect('draft', 'bounced')
        self.state = 'cancel'
