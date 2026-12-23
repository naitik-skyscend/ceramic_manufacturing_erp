from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command

from .common import GRADES, SEGMENTS


class CeramicStage(models.Model):
    _name = 'ceramic.stage'
    _description = 'Production Stage'
    _order = 'segment, sequence, id'

    name = fields.Char(required=True, translate=True)
    segment = fields.Selection(SEGMENTS, required=True)
    sequence = fields.Integer(default=10)
    waste_type = fields.Selection([
        ('unfired', 'Unfired, reused in body mix'), ('glazed', 'Glazed unfired, limited reuse'),
        ('fired', 'Fired, crushed or sold'), ('none', 'No waste')], 'Waste', default='unfired', required=True)
    reading_ids = fields.One2many('ceramic.stage.parameter', 'stage_id', 'Readings to Record')
    active = fields.Boolean(default=True)

    @api.depends('segment')
    def _compute_display_name(self):
        labels = dict(SEGMENTS)
        for stage in self:
            stage.display_name = f"{labels.get(stage.segment, '')}: {stage.name}" if stage.segment else stage.name


class CeramicStageParameter(models.Model):
    _name = 'ceramic.stage.parameter'
    _description = 'Stage Reading Setup'
    _order = 'sequence, id'

    stage_id = fields.Many2one('ceramic.stage', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char('Reading', required=True, translate=True)
    unit = fields.Char()
    minimum = fields.Float()
    maximum = fields.Float()


class CeramicDefect(models.Model):
    _name = 'ceramic.defect'
    _description = 'Defect'
    _order = 'segment, name'

    name = fields.Char(required=True, translate=True)
    segment = fields.Selection(SEGMENTS)
    stage_id = fields.Many2one('ceramic.stage', 'Usual Stage')
    likely_cause = fields.Char()
    repairable = fields.Boolean('Can Be Re-fired')


class MrpWorkcenter(models.Model):
    _inherit = 'mrp.workcenter'

    ceramic_segment = fields.Selection(SEGMENTS, 'Ceramic Segment')
    ceramic_kind = fields.Selection([
        ('mill', 'Ball Mill'), ('dryer', 'Spray Dryer or Dryer'), ('press', 'Press or Shaping'),
        ('glaze', 'Glaze Line'), ('kiln', 'Kiln or Furnace'), ('polish', 'Sizing or Polishing'),
        ('sorting', 'Sorting and Packing'), ('casting', 'Casting Bench'), ('cutting', 'Cutting'), ('other', 'Other')],
        'Machine Kind')
    ceramic_rate_hour = fields.Float('Standard Output per Hour')
    ceramic_warehouse_id = fields.Many2one('stock.warehouse', 'Plant')


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    ceramic_version = fields.Integer('Recipe Version', default=1, readonly=True, copy=False)
    ceramic_state = fields.Selection([
        ('draft', 'Draft'), ('approved', 'Approved'), ('old', 'Replaced')], 'Recipe Status', default='draft',
        copy=False, tracking=True)
    ceramic_approved_by_id = fields.Many2one('res.users', 'Recipe Approved By', readonly=True, copy=False)
    ceramic_cost_ids = fields.One2many('ceramic.standard.cost', 'bom_id', 'Standard Cost Rates', copy=True)

    def action_ceramic_approve(self):
        for bom in self:
            bom.write({'ceramic_state': 'approved', 'ceramic_approved_by_id': self.env.uid})

    def action_ceramic_new_version(self):
        """Keep the old recipe for old orders and open an editable copy."""
        self.ensure_one()
        new = self.copy({'ceramic_version': self.ceramic_version + 1, 'ceramic_state': 'draft'})
        self.with_context(ceramic_recipe_change=True).write({'ceramic_state': 'old', 'active': False})
        return {'type': 'ir.actions.act_window', 'res_model': 'mrp.bom', 'res_id': new.id, 'view_mode': 'form'}

    def write(self, vals):
        locked = {'bom_line_ids', 'product_qty', 'uom_id', 'byproduct_ids'}
        if locked & set(vals) and any(b.ceramic_state == 'approved' for b in self) \
                and not self.env.context.get('ceramic_recipe_change'):
            raise UserError(self.env._("This recipe is approved. Create a new version to change it."))
        return super().write(vals)


class MrpBomLine(models.Model):
    _inherit = 'mrp.bom.line'

    def write(self, vals):
        if {'product_id', 'product_qty', 'uom_id'} & set(vals) and any(l.bom_id.ceramic_state == 'approved' for l in self):
            raise UserError(self.env._("This recipe is approved. Create a new version to change it."))
        return super().write(vals)


class CeramicStandardCost(models.Model):
    _name = 'ceramic.standard.cost'
    _description = 'Standard Cost Rate'

    bom_id = fields.Many2one('mrp.bom', required=True, ondelete='cascade')
    cost_type = fields.Selection([
        ('fuel', 'Fuel'), ('power', 'Power'), ('labour', 'Labour'), ('tool', 'Tools'), ('overhead', 'Overhead')],
        required=True)
    quantity = fields.Float('Quantity per Unit', default=1.0, digits=(16, 4),
                            help="For example gas units, power units or labour hours for one box or piece.")
    rate = fields.Float('Rate', digits=(16, 4))
    amount = fields.Float('Cost per Unit', compute='_compute_amount', store=True, digits=(16, 4))

    @api.depends('quantity', 'rate')
    def _compute_amount(self):
        for line in self:
            line.amount = line.quantity * line.rate


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    ceramic_segment = fields.Selection(related='product_id.ceramic_segment', store=True)
    ceramic_plan_line_id = fields.Many2one('ceramic.production.plan.line', 'Plan Line', copy=False)
    ceramic_is_trial = fields.Boolean('Trial or Sample Batch')
    ceramic_shift_id = fields.Many2one('ceramic.shift', 'Shift')
    ceramic_stage_ids = fields.One2many('ceramic.stage.log', 'production_id', 'Stage Entries')
    ceramic_sorting_ids = fields.One2many('ceramic.sorting', 'production_id', 'Sorting')
    ceramic_cost_sheet_ids = fields.One2many('ceramic.cost.sheet', 'production_id', 'Cost Sheets')
    ceramic_kiln_line_ids = fields.One2many('ceramic.kiln.run.line', 'production_id', 'Kiln Runs')
    ceramic_input = fields.Float('Pieces Started', compute='_compute_ceramic_yield', store=True)
    ceramic_saleable = fields.Float('Saleable Pieces', compute='_compute_ceramic_yield', store=True)
    ceramic_yield = fields.Float('Overall Yield (%)', compute='_compute_ceramic_yield', store=True, aggregator='avg')
    ceramic_premium_share = fields.Float('Premium Share (%)', compute='_compute_ceramic_yield', store=True, aggregator='avg')
    ceramic_first_pass = fields.Float('First-pass Yield (%)', compute='_compute_ceramic_yield', store=True, aggregator='avg')
    ceramic_area_done = fields.Float('Saleable Area (m²)', compute='_compute_ceramic_yield', store=True)

    @api.depends('ceramic_stage_ids.state', 'ceramic_stage_ids.input_qty', 'ceramic_sorting_ids.state',
                 'ceramic_sorting_ids.line_ids.pieces', 'ceramic_sorting_ids.line_ids.result')
    def _compute_ceramic_yield(self):
        for order in self:
            logs = order.ceramic_stage_ids.filtered(lambda s: s.state == 'done').sorted(lambda s: (s.stage_id.sequence, s.id))
            sortings = order.ceramic_sorting_ids.filtered(lambda s: s.state == 'done')
            first = sortings.filtered(lambda s: s.kind == 'first')
            good = sortings.line_ids.filtered(lambda l: l.result == 'good')
            saleable = sum(good.mapped('pieces'))
            first_stage = logs[:1].stage_id
            started = sum(logs.filtered(lambda s: s.stage_id == first_stage).mapped('input_qty')) or sum(first.mapped('input_pieces'))
            first_input = sum(first.mapped('input_pieces'))
            order.ceramic_input = started
            order.ceramic_saleable = saleable
            order.ceramic_yield = saleable / started * 100 if started else 0.0
            sorted_pieces = sum(sortings.line_ids.filtered(lambda l: l.result != 'refire').mapped('pieces'))
            premium = sum(good.filtered(lambda l: l.grade == 'premium').mapped('pieces'))
            order.ceramic_premium_share = premium / sorted_pieces * 100 if sorted_pieces else 0.0
            first_good = sum(first.line_ids.filtered(lambda l: l.result == 'good').mapped('pieces'))
            order.ceramic_first_pass = first_good / first_input * 100 if first_input else 0.0
            order.ceramic_area_done = sum(good.mapped('area'))

    def action_confirm(self):
        for order in self:
            if order.ceramic_segment and order.bom_id.ceramic_state == 'draft' and order.bom_id.bom_line_ids and not order.ceramic_is_trial:
                raise UserError(self.env._("The recipe of %s is not approved yet.", order.product_id.display_name))
            if order.product_id.ceramic_design_id.state == 'discontinued':
                raise UserError(self.env._("%s is discontinued, so it cannot be produced.", order.product_id.display_name))
        return super().action_confirm()

    def button_mark_done(self):
        result = super().button_mark_done()
        self.filtered(lambda o: o.state == 'done')._ceramic_low_yield_alert()
        return result

    def _ceramic_low_yield_alert(self):
        """Give the production manager a task for each order that finished below the yield limit."""
        for order in self:
            limit = order.company_id.ceramic_yield_alert
            if not limit or not order.ceramic_input or order.ceramic_yield >= limit or order.ceramic_is_trial:
                continue
            managers = self.env.ref('ceramic_base.group_production_manager').sudo().user_ids
            manager = managers.filtered(lambda u: order.company_id in u.company_ids)[:1]
            if manager:
                order.sudo().activity_schedule(
                    'mail.mail_activity_data_todo', user_id=manager.id,
                    summary=self.env._("Low yield: %(found).1f%%, limit %(limit).1f%%", found=order.ceramic_yield, limit=limit))

    def action_ceramic_sorting(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._("Sorting"), 'res_model': 'ceramic.sorting',
                'view_mode': 'list,form', 'domain': [('production_id', '=', self.id)],
                'context': {'default_production_id': self.id}}

    def action_ceramic_stages(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._("Stage Entries"), 'res_model': 'ceramic.stage.log',
                'view_mode': 'list,form', 'domain': [('production_id', '=', self.id)],
                'context': {'default_production_id': self.id}}

    def action_ceramic_close(self):
        """Turn all sorting results into finished lots and finish the order."""
        for order in self:
            order._ceramic_close()
        return True

    def _ceramic_close(self):
        self.ensure_one()
        order = self.sudo()
        if order.state in ('draft', 'done', 'cancel'):
            raise UserError(self.env._("%s is not in progress.", order.name))
        if order.ceramic_sorting_ids.filtered(lambda s: s.state == 'draft'):
            raise UserError(self.env._("Finish all sorting documents first, including re-fired pieces."))
        good = order.ceramic_sorting_ids.filtered(lambda s: s.state == 'done').line_ids.filtered(lambda l: l.result == 'good')
        if not good:
            raise UserError(self.env._("There is no saleable quantity to finish."))
        by_product = {}
        for line in good:
            product = line.product_id
            if not product:
                raise UserError(self.env._("%(product)s has no variant for grade %(grade)s.",
                                           product=order.product_id.display_name, grade=line.grade))
            by_product.setdefault(product, self.env['ceramic.sorting.line'])
            by_product[product] |= line
        main_lines = by_product.pop(order.product_id, self.env['ceramic.sorting.line'])
        main_qty = sum(main_lines.mapped('quantity'))
        if not main_qty:
            raise UserError(self.env._(
                "Sorting has no %s output. Change the product of this order to a grade that was produced.", order.product_id.display_name))
        order.qty_producing = main_qty
        order.set_qty_producing()
        order._ceramic_consume_started()
        values = {p: sum(l.mapped('quantity')) * p.with_company(order.company_id).lst_price for p, l in by_product.items()}
        main_value = main_qty * order.product_id.with_company(order.company_id).lst_price
        total_value = main_value + sum(values.values())
        order._ceramic_set_finished(order.product_id, main_lines, 0)
        for product, lines in by_product.items():
            # Joint cost is shared by selling value, so a lower grade carries less cost.
            share = values[product] / total_value * 100 if total_value else 0
            order._ceramic_set_finished(product, lines, round(share, 2))
        # Odoo keeps one lot on the order of a lot-tracked product. The other shades stay on the stock lines.
        lots = main_lines.lot_id if order.product_id.tracking == 'serial' else main_lines.lot_id[:1]
        order.lot_producing_ids = [Command.set(lots.ids)]
        order._ceramic_set_finished(order.product_id, main_lines, 0)
        order.with_context(skip_backorder=True, skip_consumption=True, mo_ids_to_backorder=[]).button_mark_done()
        if order.state != 'done':
            raise UserError(self.env._("%s could not be finished. Check the component quantities.", order.name))

    def _ceramic_consume_started(self):
        """Material is used by every piece that was started, not only by the good Premium boxes.

        Quantities that a user already recorded as consumed are kept.
        """
        self.ensure_one()
        per_unit = self.product_id.ceramic_pieces_per_box or 1
        started = self.ceramic_input / per_unit or self.product_qty
        for move in self.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel') and not m.picked):
            move._set_quantity_done(move.uom_id.round(started * move.product_uom_qty / self.product_qty))

    def _ceramic_set_finished(self, product, lines, share):
        self.ensure_one()
        move = self.move_finished_ids.filtered(lambda m: m.product_id == product and m.state not in ('done', 'cancel'))[:1]
        qty = sum(lines.mapped('quantity'))
        if not move:
            vals = self._get_move_finished_values(product.id, qty, product.uom_id.id, cost_share=share)
            vals['move_dest_ids'] = []
            move = self.env['stock.move'].create(vals)
            move._action_confirm(merge=False)
        elif share:
            move.cost_share = share
        for line in lines:
            line._ceramic_make_lot()
        move.move_line_ids.unlink()
        move.move_line_ids = [Command.create({
            'product_id': product.id, 'uom_id': product.uom_id.id, 'quantity': line.quantity, 'lot_id': line.lot_id.id,
            'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
            'company_id': self.company_id.id}) for line in lines]
        # Odoo counts picked main output as already produced, so only by-products are marked here.
        move.picked = product != self.product_id


class CeramicProductionPlan(models.Model):
    _name = 'ceramic.production.plan'
    _description = 'Production Plan'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'PLN'
    _order = 'date_from desc'

    date_from = fields.Date('From', required=True, default=fields.Date.context_today)
    date_to = fields.Date('To', required=True, default=lambda self: fields.Date.context_today(self) + timedelta(days=6))
    warehouse_id = fields.Many2one('stock.warehouse', 'Plant', required=True, check_company=True,
                                   default=lambda self: self.env['stock.warehouse'].search([('company_id', '=', self.env.company.id)], limit=1))
    segment = fields.Selection(SEGMENTS)
    line_ids = fields.One2many('ceramic.production.plan.line', 'plan_id', 'Items', copy=True)
    state = fields.Selection([('draft', 'Draft'), ('released', 'Released'), ('done', 'Done')], default='draft', tracking=True)

    def action_fetch_demand(self):
        """Read open sales orders and add products that are short."""
        self._ceramic_expect('draft')
        for plan in self:
            domain = [('state', '=', 'sale'), ('company_id', '=', plan.company_id.id), ('product_id.ceramic_segment', '!=', False)]
            if plan.segment:
                domain.append(('product_id.ceramic_segment', '=', plan.segment))
            demand = {}
            for line in self.env['sale.order.line'].sudo().search(domain):
                open_qty = line.product_uom_id._compute_quantity(line.product_uom_qty - line.qty_delivered, line.product_id.uom_id)
                if open_qty > 0:
                    demand[line.product_id] = demand.get(line.product_id, 0) + open_qty
            for product, qty in demand.items():
                line = plan.line_ids.filtered(lambda l: l.product_id == product)
                if line:
                    line.order_qty = qty
                else:
                    plan.line_ids = [Command.create({'product_id': product.id, 'order_qty': qty})]
            # Put the same temperature and size together, because each change loses kiln time.
            for index, line in enumerate(plan.line_ids.sorted(lambda l: (l.firing_temp, l.product_id.ceramic_size_id.name or '', l.id))):
                line.sequence = index * 10

    def action_release(self):
        self._ceramic_expect('draft')
        for plan in self:
            todo = plan.line_ids.filtered(lambda l: l.start_qty > 0)
            if not todo:
                raise UserError(self.env._("There is nothing to produce in this plan."))
            for line in todo:
                bom = self.env['mrp.bom']._bom_find(
                    line.product_id, picking_type=plan.warehouse_id.manu_type_id, company_id=plan.company_id.id)[line.product_id]
                if not bom:
                    raise UserError(self.env._("%s has no recipe.", line.product_id.display_name))
                line.production_id = self.env['mrp.production'].create({
                    'product_id': line.product_id.id, 'product_qty': line.start_qty, 'uom_id': line.product_id.uom_id.id,
                    'bom_id': bom.id, 'picking_type_id': plan.warehouse_id.manu_type_id.id, 'company_id': plan.company_id.id,
                    'date_start': fields.Datetime.to_datetime(line.date or plan.date_from), 'origin': plan.name,
                    'ceramic_plan_line_id': line.id, 'ceramic_shift_id': line.shift_id.id})
            plan.state = 'released'

    def action_done(self):
        self._ceramic_expect('released')
        self.state = 'done'


class CeramicProductionPlanLine(models.Model):
    _name = 'ceramic.production.plan.line'
    _description = 'Production Plan Item'
    _order = 'sequence, id'

    plan_id = fields.Many2one('ceramic.production.plan', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one('product.product', 'Product', required=True)
    firing_temp = fields.Float(related='product_id.ceramic_firing_temp', string='Firing Temp (°C)')
    order_qty = fields.Float('Sales Orders')
    forecast_qty = fields.Float('Forecast and Minimum Stock')
    free_qty = fields.Float('Free Stock', compute='_compute_need')
    wip_qty = fields.Float('In Production', compute='_compute_need')
    need_qty = fields.Float('Still Needed', compute='_compute_need')
    loss_pct = fields.Float('Expected Loss (%)', compute='_compute_loss', store=True, readonly=False)
    start_qty = fields.Float('Quantity to Start', compute='_compute_start', store=True, readonly=False)
    workcenter_id = fields.Many2one('mrp.workcenter', 'Line or Kiln')
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    date = fields.Date('Planned Date')
    hours = fields.Float('Machine Hours', compute='_compute_hours')
    production_id = fields.Many2one('mrp.production', 'Production Order', readonly=True, copy=False)

    @api.depends('product_id')
    def _compute_loss(self):
        for line in self:
            line.loss_pct = line.product_id.ceramic_expected_loss

    @api.depends('product_id', 'order_qty', 'forecast_qty')
    def _compute_need(self):
        for line in self:
            company = line.plan_id.company_id or self.env.company
            line.free_qty = line.product_id.sudo().with_company(company).with_context(allowed_company_ids=company.ids).qty_available
            orders = self.env['mrp.production'].sudo().search([
                ('product_id', '=', line.product_id.id), ('company_id', '=', company.id),
                ('state', 'in', ('confirmed', 'progress', 'to_close'))])
            line.wip_qty = sum(orders.mapped('product_uom_qty'))
            line.need_qty = max(0.0, line.order_qty + line.forecast_qty - line.free_qty - line.wip_qty)

    @api.depends('order_qty', 'forecast_qty', 'loss_pct', 'product_id')
    def _compute_start(self):
        for line in self:
            loss = min(line.loss_pct, 95)
            line.start_qty = line.product_id.uom_id.round(line.need_qty / (1 - loss / 100), rounding_method='UP') \
                if line.need_qty else 0.0

    @api.depends('start_qty', 'workcenter_id')
    def _compute_hours(self):
        for line in self:
            rate = line.workcenter_id.ceramic_rate_hour
            line.hours = line.start_qty / rate if rate else 0.0


class CeramicStageLog(models.Model):
    _name = 'ceramic.stage.log'
    _description = 'Stage Entry'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'STG'
    _order = 'date desc, id desc'

    production_id = fields.Many2one('mrp.production', 'Production Order', required=True, check_company=True, index=True)
    product_id = fields.Many2one(related='production_id.product_id', store=True)
    segment = fields.Selection(related='production_id.ceramic_segment', store=True)
    stage_id = fields.Many2one('ceramic.stage', 'Stage', required=True, domain="[('segment', '=?', segment)]")
    date = fields.Date(default=fields.Date.context_today, required=True, index=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    workcenter_id = fields.Many2one('mrp.workcenter', 'Machine or Line')
    user_id = fields.Many2one('res.users', 'Entered By', default=lambda self: self.env.user, readonly=True)
    operator = fields.Char('Operator or Team')
    contractor_id = fields.Many2one('res.partner', 'Contract Team', domain="[('ceramic_type', '=', 'contractor')]")
    input_qty = fields.Float('Input Pieces', required=True)
    good_qty = fields.Float('Good Pieces', required=True)
    broken_qty = fields.Float('Broken Pieces')
    reject_qty = fields.Float('Rejected Pieces')
    loss_qty = fields.Float('Total Loss', compute='_compute_loss', store=True)
    yield_pct = fields.Float('Stage Yield (%)', compute='_compute_loss', store=True, aggregator='avg')
    waste_kg = fields.Float('Waste Weight (kg)')
    waste_type = fields.Selection(related='stage_id.waste_type', store=True)
    defect_id = fields.Many2one('ceramic.defect', 'Main Defect')
    tool_ids = fields.Many2many('ceramic.tool', string='Moulds, Dies or Tools',
                                domain="[('state', 'in', ('ready', 'warning'))]")
    reading_ids = fields.One2many('ceramic.stage.reading', 'log_id', 'Readings', compute='_compute_readings',
                                  store=True, readonly=False, copy=True)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Confirmed'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    _positive = models.Constraint(
        'CHECK(input_qty >= 0 AND good_qty >= 0 AND broken_qty >= 0 AND reject_qty >= 0)', 'Quantities cannot be negative.')

    @api.depends('stage_id')
    def _compute_readings(self):
        for log in self:
            if log.state == 'draft' and not log.reading_ids:
                log.reading_ids = [Command.create({
                    'name': p.name, 'unit': p.unit, 'minimum': p.minimum, 'maximum': p.maximum}) for p in log.stage_id.reading_ids]

    @api.depends('input_qty', 'good_qty', 'broken_qty', 'reject_qty')
    def _compute_loss(self):
        for log in self:
            log.loss_qty = log.broken_qty + log.reject_qty
            log.yield_pct = log.good_qty / log.input_qty * 100 if log.input_qty else 0.0

    def action_confirm(self):
        self._ceramic_expect('draft')
        for log in self:
            if log.input_qty <= 0:
                raise UserError(self.env._("Enter the input quantity."))
            if abs(log.input_qty - log.good_qty - log.loss_qty) > 0.001:
                raise UserError(self.env._(
                    "Input %(input)g must equal good %(good)g plus loss %(loss)g.",
                    input=log.input_qty, good=log.good_qty, loss=log.loss_qty))
            done = log.production_id.ceramic_stage_ids.filtered(lambda s: s.state == 'done' and s != log)
            earlier = done.filtered(lambda s: s.stage_id.sequence < log.stage_id.sequence)
            if earlier:
                last = max(earlier.stage_id.mapped('sequence'))
                available = sum(earlier.filtered(lambda s: s.stage_id.sequence == last).mapped('good_qty'))
                same = sum(done.filtered(lambda s: s.stage_id == log.stage_id).mapped('input_qty'))
                if same + log.input_qty > available + 0.001:
                    raise UserError(self.env._(
                        "Only %(available)g pieces came from the earlier stage, but %(input)g are being entered.",
                        available=available - same, input=log.input_qty))
            log.tool_ids._ceramic_use(log.input_qty, log)
            log.state = 'done'

    def action_cancel(self):
        for log in self:
            if log.production_id.state == 'done':
                raise UserError(self.env._("The production order is finished, so its entries are locked."))
            if log.state == 'done':
                log.tool_ids._ceramic_use(-log.input_qty, log)
        self.state = 'cancel'


class CeramicStageReading(models.Model):
    _name = 'ceramic.stage.reading'
    _description = 'Stage Reading'

    log_id = fields.Many2one('ceramic.stage.log', ondelete='cascade')
    kiln_run_id = fields.Many2one('ceramic.kiln.run', ondelete='cascade')
    name = fields.Char('Reading', required=True)
    unit = fields.Char()
    minimum = fields.Float()
    maximum = fields.Float()
    value = fields.Float()
    out_of_range = fields.Boolean(compute='_compute_out', store=True)

    @api.depends('value', 'minimum', 'maximum')
    def _compute_out(self):
        for reading in self:
            reading.out_of_range = bool(reading.value) and (
                (reading.minimum and reading.value < reading.minimum) or (reading.maximum and reading.value > reading.maximum))


class CeramicKilnRun(models.Model):
    _name = 'ceramic.kiln.run'
    _description = 'Kiln Run'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'KLN'
    _order = 'date_start desc, id desc'

    workcenter_id = fields.Many2one('mrp.workcenter', 'Kiln or Furnace', required=True, domain="[('ceramic_kind', '=', 'kiln')]")
    segment = fields.Selection(related='workcenter_id.ceramic_segment', store=True)
    date_start = fields.Datetime('Started', default=fields.Datetime.now, required=True)
    date_end = fields.Datetime('Finished')
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    cycle_minutes = fields.Float('Cycle Time (Minutes)')
    peak_temp = fields.Float('Peak Temperature (°C)')
    atmosphere = fields.Selection([('oxidising', 'Oxidising'), ('reducing', 'Reducing'), ('neutral', 'Neutral'), ('vacuum', 'Vacuum')],
                                  default='oxidising')
    line_ids = fields.One2many('ceramic.kiln.run.line', 'run_id', 'Loaded Orders', copy=True)
    reading_ids = fields.One2many('ceramic.stage.reading', 'kiln_run_id', 'Zone Readings', copy=True)
    fuel_type = fields.Selection([
        ('gas', 'Natural Gas'), ('propane', 'Propane'), ('coal', 'Coal'), ('biomass', 'Biomass'), ('petcoke', 'Petcoke'),
        ('power', 'Electric')], 'Fuel', default='gas', required=True)
    fuel_start = fields.Float('Meter at Start')
    fuel_end = fields.Float('Meter at End')
    fuel_used = fields.Float('Fuel Used', compute='_compute_totals', store=True)
    fuel_rate = fields.Float('Fuel Rate', compute='_compute_totals', store=True, groups='ceramic_base.group_cost')
    fuel_cost = fields.Float('Fuel Cost', compute='_compute_totals', store=True, groups='ceramic_base.group_cost')
    input_pieces = fields.Float('Loaded Pieces', compute='_compute_totals', store=True)
    good_pieces = fields.Float('Good Pieces', compute='_compute_totals', store=True)
    broken_pieces = fields.Float('Broken Pieces', compute='_compute_totals', store=True)
    fired_area = fields.Float('Fired Area (m²)', compute='_compute_totals', store=True)
    fired_weight = fields.Float('Fired Weight (kg)', compute='_compute_totals', store=True)
    fuel_per_area = fields.Float('Fuel per m²', compute='_compute_totals', store=True, aggregator='avg', digits=(16, 3))
    fuel_per_piece = fields.Float('Fuel per Piece', compute='_compute_totals', store=True, aggregator='avg', digits=(16, 3))
    fuel_per_thousand = fields.Float('Fuel per 1,000 Pieces', compute='_compute_totals', store=True, aggregator='avg')
    fuel_per_tonne = fields.Float('Fuel per Tonne', compute='_compute_totals', store=True, aggregator='avg')
    carbon_factor = fields.Float('CO₂ Factor (kg per Fuel Unit)', help="From the fuel supplier or the buyer's method.")
    carbon_per_area = fields.Float('CO₂ per m² (kg)', compute='_compute_totals', store=True, aggregator='avg')
    state = fields.Selection([
        ('draft', 'Planned'), ('loading', 'Loading'), ('firing', 'Firing'), ('unloading', 'Unloading'), ('done', 'Closed'),
        ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('fuel_start', 'fuel_end', 'fuel_type', 'date_start', 'carbon_factor', 'line_ids.input_pieces',
                 'line_ids.good_pieces', 'line_ids.area', 'line_ids.weight')
    def _compute_totals(self):
        for run in self:
            used = max(0.0, run.fuel_end - run.fuel_start)
            rate = self.env['ceramic.fuel.rate'].sudo()._get_rate(run.fuel_type, run.date_start, run.company_id)
            run.fuel_used, run.fuel_rate, run.fuel_cost = used, rate, used * rate
            run.input_pieces = sum(run.line_ids.mapped('input_pieces'))
            run.good_pieces = sum(run.line_ids.mapped('good_pieces'))
            run.broken_pieces = run.input_pieces - run.good_pieces
            run.fired_area = sum(run.line_ids.mapped('area'))
            run.fired_weight = sum(run.line_ids.mapped('weight'))
            run.fuel_per_area = used / run.fired_area if run.fired_area else 0.0
            run.fuel_per_piece = used / run.good_pieces if run.good_pieces else 0.0
            run.fuel_per_thousand = run.fuel_per_piece * 1000
            run.fuel_per_tonne = used / run.fired_weight * 1000 if run.fired_weight else 0.0
            run.carbon_per_area = run.fuel_per_area * run.carbon_factor

    def action_load(self):
        self._ceramic_expect('draft')
        self.state = 'loading'

    def action_fire(self):
        self._ceramic_expect('loading')
        if any(not run.line_ids for run in self):
            raise UserError(self.env._("Add the orders loaded in the kiln."))
        self.state = 'firing'

    def action_unload(self):
        self._ceramic_expect('firing')
        self.state = 'unloading'

    def action_close(self):
        self._ceramic_expect('unloading')
        for run in self:
            if run.fuel_end < run.fuel_start:
                raise UserError(self.env._("The end meter reading is lower than the start reading."))
            if any(l.good_pieces > l.input_pieces for l in run.line_ids):
                raise UserError(self.env._("Good pieces cannot be more than loaded pieces."))
            run.write({'state': 'done', 'date_end': run.date_end or fields.Datetime.now()})
            run.line_ids.production_id.ceramic_sorting_ids.line_ids.lot_id.sudo().ceramic_kiln_run_id = run

    def action_cancel(self):
        self._ceramic_expect('draft', 'loading')
        self.state = 'cancel'


class CeramicKilnRunLine(models.Model):
    _name = 'ceramic.kiln.run.line'
    _description = 'Kiln Load'

    run_id = fields.Many2one('ceramic.kiln.run', required=True, ondelete='cascade')
    production_id = fields.Many2one('mrp.production', 'Production Order', required=True)
    product_id = fields.Many2one(related='production_id.product_id', store=True)
    position = fields.Char('Car, Chamber or Position')
    is_refire = fields.Boolean('Re-fire')
    input_pieces = fields.Float('Loaded', required=True)
    good_pieces = fields.Float('Good')
    area = fields.Float('Area (m²)', compute='_compute_area', store=True)
    weight = fields.Float('Weight (kg)', compute='_compute_area', store=True)

    @api.depends('good_pieces', 'product_id.ceramic_area_per_box', 'product_id.ceramic_pieces_per_box', 'product_id.weight')
    def _compute_area(self):
        for line in self:
            boxes = line.good_pieces / (line.product_id.ceramic_pieces_per_box or 1)
            line.area = boxes * line.product_id.ceramic_area_per_box
            line.weight = boxes * line.product_id.weight


class CeramicSorting(models.Model):
    _name = 'ceramic.sorting'
    _description = 'Sorting Result'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SRT'
    _order = 'date desc, id desc'

    production_id = fields.Many2one('mrp.production', 'Production Order', required=True, check_company=True, index=True,
                                    domain="[('state', 'in', ('confirmed', 'progress', 'to_close'))]")
    product_id = fields.Many2one(related='production_id.product_id', store=True)
    segment = fields.Selection(related='production_id.ceramic_segment', store=True)
    kind = fields.Selection([('first', 'After Firing'), ('refire', 'After Re-firing')], default='first', required=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    workcenter_id = fields.Many2one('mrp.workcenter', 'Sorting Line')
    kiln_run_id = fields.Many2one('ceramic.kiln.run', 'Kiln Run')
    master_checked = fields.Boolean('Shade Compared with Master')
    input_pieces = fields.Float('Pieces to Sort', required=True)
    line_ids = fields.One2many('ceramic.sorting.line', 'sorting_id', 'Results', copy=True)
    sorted_pieces = fields.Float(compute='_compute_sorted', store=True)
    remaining = fields.Float('Not Sorted Yet', compute='_compute_sorted', store=True)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Confirmed'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('input_pieces', 'line_ids.pieces')
    def _compute_sorted(self):
        for record in self:
            record.sorted_pieces = sum(record.line_ids.mapped('pieces'))
            record.remaining = record.input_pieces - record.sorted_pieces

    @api.onchange('production_id')
    def _onchange_production(self):
        logs = self.production_id.ceramic_stage_ids.filtered(lambda s: s.state == 'done')
        if logs and self.kind == 'first':
            last = max(logs.stage_id.mapped('sequence'))
            self.input_pieces = sum(logs.filtered(lambda s: s.stage_id.sequence == last).mapped('good_qty'))
        self.kiln_run_id = self.production_id.ceramic_kiln_line_ids[:1].run_id

    def action_confirm(self):
        self._ceramic_expect('draft')
        for record in self:
            if not record.line_ids:
                raise UserError(self.env._("Enter the sorting result."))
            if abs(record.remaining) > 0.001:
                raise UserError(self.env._(
                    "Sorted pieces (%(sorted)g) must equal the pieces to sort (%(input)g).",
                    sorted=record.sorted_pieces, input=record.input_pieces))
            if not record.master_checked and record.line_ids.filtered('shade_id'):
                raise UserError(self.env._("Compare the shade with the master before confirming."))
            for line in record.line_ids.filtered(lambda l: l.result == 'good'):
                if not line.grade and line.sorting_id.product_id.ceramic_grade:
                    raise UserError(self.env._("Select a grade for each good line."))
            record.state = 'done'
            refire = sum(record.line_ids.filtered(lambda l: l.result == 'refire').mapped('pieces'))
            if refire:
                record.copy({'kind': 'refire', 'input_pieces': refire, 'line_ids': [], 'kiln_run_id': False,
                             'master_checked': False, 'note': self.env._("Re-fired pieces from %s", record.name)})

    def action_cancel(self):
        self._ceramic_expect('draft')
        self.state = 'cancel'


class CeramicSortingLine(models.Model):
    _name = 'ceramic.sorting.line'
    _description = 'Sorting Line'

    sorting_id = fields.Many2one('ceramic.sorting', required=True, ondelete='cascade')
    production_id = fields.Many2one(related='sorting_id.production_id', store=True)
    company_id = fields.Many2one(related='sorting_id.company_id', store=True)
    date = fields.Date(related='sorting_id.date', store=True)
    segment = fields.Selection(related='sorting_id.segment', store=True)
    result = fields.Selection([
        ('good', 'Saleable'), ('refire', 'Re-fire'), ('reject', 'Reject')], required=True, default='good')
    grade = fields.Selection(GRADES, 'Grade')
    shade_id = fields.Many2one('ceramic.shade', 'Shade')
    caliber_id = fields.Many2one('ceramic.caliber', 'Caliber')
    pieces = fields.Float('Pieces', required=True)
    defect_id = fields.Many2one('ceramic.defect', 'Defect')
    product_id = fields.Many2one('product.product', 'Finished Product', compute='_compute_product', store=True)
    quantity = fields.Float('Boxes or Units', compute='_compute_product', store=True)
    area = fields.Float('Area (m²)', compute='_compute_product', store=True)
    lot_name = fields.Char('Lot Number', help="Leave empty to number it automatically.")
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True, copy=False)

    @api.depends('grade', 'pieces', 'result', 'sorting_id.production_id')
    def _compute_product(self):
        for line in self:
            product = line.sorting_id.production_id.product_id
            if line.result != 'good' or not product:
                line.product_id, line.quantity, line.area = False, 0.0, 0.0
                continue
            line.product_id = product._ceramic_grade_variant(line.grade)
            line.quantity = line.pieces / (product.ceramic_pieces_per_box or 1)
            line.area = line.quantity * product.ceramic_area_per_box

    def _ceramic_lot_vals(self):
        """Values of the finished lot. Segment modules add their own fields here."""
        self.ensure_one()
        sorting = self.sorting_id
        run = sorting.kiln_run_id or self.production_id.ceramic_kiln_line_ids[:1].run_id
        parts = [sorting.date.strftime('%d%m%y'), sorting.workcenter_id.code or '', sorting.shift_id.code or '',
                 self.shade_id.name or '', self.caliber_id.name or '', str(self.id)]
        return {
            'name': self.lot_name or '-'.join(p for p in parts if p), 'product_id': self.product_id.id,
            'company_id': sorting.company_id.id, 'ceramic_shade_id': self.shade_id.id,
            'ceramic_caliber_id': self.caliber_id.id, 'ceramic_production_date': sorting.date,
            'ceramic_shift_id': sorting.shift_id.id, 'ceramic_line_id': sorting.workcenter_id.id,
            'ceramic_kiln_run_id': run.id, 'ceramic_production_id': self.production_id.id,
        }

    def _ceramic_make_lot(self):
        for line in self:
            if not line.lot_id and line.product_id.tracking != 'none':
                line.lot_id = self.env['stock.lot'].sudo().create(line._ceramic_lot_vals())


class CeramicDowntime(models.Model):
    _name = 'ceramic.downtime'
    _description = 'Machine Stoppage'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'STP'
    _order = 'date_start desc'

    workcenter_id = fields.Many2one('mrp.workcenter', 'Machine or Line', required=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift')
    date_start = fields.Datetime('Stopped At', default=fields.Datetime.now, required=True)
    date_end = fields.Datetime('Restarted At')
    minutes = fields.Float(compute='_compute_minutes', store=True)
    reason = fields.Selection([
        ('mechanical', 'Mechanical'), ('electrical', 'Electrical'), ('changeover', 'Size or Design Change'),
        ('material', 'No Material'), ('power', 'Power Failure'), ('fuel', 'Fuel Problem'), ('quality', 'Quality Problem'),
        ('labour', 'No Labour'), ('planned', 'Planned Stop')], required=True, default='mechanical')
    lost_qty = fields.Float('Lost Output', compute='_compute_minutes', store=True)
    description = fields.Text()
    maintenance_id = fields.Many2one('maintenance.request', 'Maintenance Job', readonly=True, copy=False)

    @api.depends('date_start', 'date_end', 'workcenter_id')
    def _compute_minutes(self):
        for record in self:
            record.minutes = (record.date_end - record.date_start).total_seconds() / 60 if record.date_end else 0.0
            record.lost_qty = record.minutes / 60 * record.workcenter_id.ceramic_rate_hour

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        if any(r.date_end and r.date_end < r.date_start for r in self):
            raise ValidationError(self.env._("Restart time must be after the stop time."))

    def action_maintenance(self):
        for record in self.filtered(lambda r: not r.maintenance_id):
            equipment = self.env['maintenance.equipment'].sudo().search([('ceramic_workcenter_id', '=', record.workcenter_id.id)], limit=1)
            record.maintenance_id = self.env['maintenance.request'].sudo().create({
                'name': self.env._("Breakdown: %s", record.workcenter_id.name), 'equipment_id': equipment.id,
                'maintenance_team_id': self.env['maintenance.team']._ceramic_team(record.company_id).id,
                'company_id': record.company_id.id, 'maintenance_type': 'corrective', 'description': record.description or ''})


class CeramicShiftReport(models.Model):
    _name = 'ceramic.shift.report'
    _description = 'Shift Report'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SHR'
    _order = 'date desc, id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    shift_id = fields.Many2one('ceramic.shift', 'Shift', required=True)
    workcenter_id = fields.Many2one('mrp.workcenter', 'Machine or Line', required=True)
    supervisor_id = fields.Many2one('res.users', 'Supervisor', default=lambda self: self.env.user)
    planned_minutes = fields.Float(compute='_compute_oee', store=True)
    stop_minutes = fields.Float('Stopped Minutes', compute='_compute_oee', store=True)
    output_qty = fields.Float('Total Output', compute='_compute_oee', store=True)
    good_qty = fields.Float('Good Output', compute='_compute_oee', store=True)
    availability = fields.Float('Availability (%)', compute='_compute_oee', store=True, aggregator='avg')
    performance = fields.Float('Speed (%)', compute='_compute_oee', store=True, aggregator='avg')
    quality = fields.Float('Quality (%)', compute='_compute_oee', store=True, aggregator='avg')
    oee = fields.Float('Efficiency (OEE %)', compute='_compute_oee', store=True, aggregator='avg')
    handover = fields.Text('Handover Note')
    pending_work = fields.Text()
    state = fields.Selection([('draft', 'Draft'), ('done', 'Handed Over')], default='draft', tracking=True)

    @api.depends('date', 'shift_id', 'workcenter_id', 'state')
    def _compute_oee(self):
        for report in self:
            planned = report.shift_id.planned_minutes
            stops = self.env['ceramic.downtime'].sudo().search([
                ('workcenter_id', '=', report.workcenter_id.id), ('shift_id', '=', report.shift_id.id),
                ('date_start', '>=', report.date), ('date_start', '<', report.date and report.date + timedelta(days=1))])
            logs = self.env['ceramic.stage.log'].sudo().search([
                ('workcenter_id', '=', report.workcenter_id.id), ('shift_id', '=', report.shift_id.id),
                ('date', '=', report.date), ('state', '=', 'done')])
            stopped = min(planned, sum(stops.mapped('minutes')))
            output, good = sum(logs.mapped('input_qty')), sum(logs.mapped('good_qty'))
            run = planned - stopped
            possible = run / 60 * report.workcenter_id.ceramic_rate_hour
            report.planned_minutes, report.stop_minutes = planned, stopped
            report.output_qty, report.good_qty = output, good
            report.availability = run / planned * 100 if planned else 0.0
            report.performance = output / possible * 100 if possible else 0.0
            report.quality = good / output * 100 if output else 0.0
            report.oee = report.availability * report.performance * report.quality / 10000

    def action_handover(self):
        self._ceramic_expect('draft')
        self._compute_oee()
        self.state = 'done'


class CeramicWasteLog(models.Model):
    _name = 'ceramic.waste.log'
    _description = 'Waste and Reuse'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'WST'
    _order = 'date desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    kind = fields.Selection([
        ('unfired', 'Unfired Waste'), ('glazed', 'Glazed Unfired Waste'), ('fired', 'Fired Waste'),
        ('sludge', 'Sludge'), ('water', 'Water Reused')], required=True, default='unfired')
    quantity = fields.Float('Quantity (t or kL)', required=True)
    treatment = fields.Selection([
        ('reuse', 'Reused in Body Mix'), ('grind', 'Crushed for Reuse'), ('sold', 'Sold'), ('disposal', 'Disposed'),
        ('store', 'Stored')], required=True, default='reuse')
    partner_id = fields.Many2one('res.partner', 'Buyer or Disposal Agency')
    production_id = fields.Many2one('mrp.production', 'Production Order')
    amount = fields.Float('Income or Cost')


class CeramicTool(models.Model):
    _name = 'ceramic.tool'
    _description = 'Mould, Die or Tool'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'TL'
    _rec_name = 'title'
    _order = 'title'

    title = fields.Char('Tool Name', required=True)
    kind = fields.Selection([
        ('master', 'Master Mould'), ('case', 'Case Mould'), ('mould', 'Working Mould'), ('die', 'Press Die'),
        ('punch', 'Punch'), ('blade', 'Cutting Blade'), ('head', 'Polishing Head'), ('roller', 'Kiln Roller')],
        required=True, default='die')
    product_tmpl_id = fields.Many2one('product.template', 'Made For')
    size_id = fields.Many2one('ceramic.size', 'Size')
    location = fields.Char()
    vendor_id = fields.Many2one('res.partner', 'Supplier')
    purchase_date = fields.Date()
    currency_id = fields.Many2one(related='company_id.currency_id')
    cost = fields.Monetary('Purchase Cost')
    repair_cost = fields.Monetary(compute='_compute_repair', store=True)
    life_limit = fields.Float('Life (Uses)', required=True, default=1000)
    warn_pct = fields.Float('Warn At (%)', default=90)
    used = fields.Float('Uses So Far', readonly=True, copy=False)
    remaining = fields.Float(compute='_compute_life', store=True)
    life_pct = fields.Float('Life Used (%)', compute='_compute_life', store=True, aggregator='avg')
    cost_per_use = fields.Float(compute='_compute_life', store=True, digits=(16, 4))
    extended_by_id = fields.Many2one('res.users', 'Life Extended By', readonly=True, copy=False)
    usage_ids = fields.One2many('ceramic.tool.usage', 'tool_id', 'Usage')
    repair_ids = fields.One2many('ceramic.tool.repair', 'tool_id', 'Repairs')
    state = fields.Selection([
        ('ready', 'Ready'), ('warning', 'Near Limit'), ('blocked', 'Limit Reached'), ('repair', 'In Repair'), ('scrapped', 'Scrapped')],
        compute='_compute_state', store=True, readonly=False, tracking=True)

    @api.depends('repair_ids.cost')
    def _compute_repair(self):
        for tool in self:
            tool.repair_cost = sum(tool.repair_ids.mapped('cost'))

    @api.depends('used', 'life_limit', 'cost', 'repair_cost')
    def _compute_life(self):
        for tool in self:
            tool.remaining = tool.life_limit - tool.used
            tool.life_pct = tool.used / tool.life_limit * 100 if tool.life_limit else 0.0
            tool.cost_per_use = (tool.cost + tool.repair_cost) / tool.used if tool.used else 0.0

    @api.depends('used', 'life_limit', 'warn_pct')
    def _compute_state(self):
        for tool in self:
            if tool.state in ('repair', 'scrapped'):
                tool.state = tool.state
                continue
            if tool.used >= tool.life_limit:
                tool.state = 'blocked'
            elif tool.used >= tool.life_limit * tool.warn_pct / 100:
                tool.state = 'warning'
            else:
                tool.state = 'ready'

    def _ceramic_use(self, quantity, document):
        for tool in self:
            if quantity > 0 and tool.state not in ('ready', 'warning'):
                labels = dict(tool._fields['state']._description_selection(self.env))
                raise UserError(self.env._(
                    "%(tool)s cannot be used: %(state)s. Repair it, or extend its life with approval.",
                    tool=tool.title, state=labels[tool.state]))
            tool.sudo().used += quantity
            self.env['ceramic.tool.usage'].sudo().create({
                'tool_id': tool.id, 'quantity': quantity, 'document': document.name, 'date': fields.Date.context_today(self)})

    def action_extend(self):
        """Approve ten percent more life."""
        for tool in self:
            tool._ceramic_check_approver(tool.create_uid)
            tool.write({'life_limit': max(tool.life_limit, tool.used) * 1.1, 'extended_by_id': self.env.uid})

    def action_repair(self):
        self.state = 'repair'

    def action_ready(self):
        self.state = 'ready'
        self._compute_state()

    def action_scrap(self):
        self.state = 'scrapped'


class CeramicToolUsage(models.Model):
    _name = 'ceramic.tool.usage'
    _description = 'Tool Usage'
    _order = 'id desc'

    tool_id = fields.Many2one('ceramic.tool', required=True, ondelete='cascade', index=True)
    date = fields.Date()
    document = fields.Char()
    quantity = fields.Float('Uses')


class CeramicToolRepair(models.Model):
    _name = 'ceramic.tool.repair'
    _description = 'Tool Repair'
    _order = 'date desc'

    tool_id = fields.Many2one('ceramic.tool', required=True, ondelete='cascade')
    date = fields.Date(default=fields.Date.context_today, required=True)
    work = fields.Char('Work Done', required=True)
    vendor_id = fields.Many2one('res.partner', 'Done By')
    cost = fields.Float()


class CeramicFuelRate(models.Model):
    _name = 'ceramic.fuel.rate'
    _description = 'Fuel and Power Rate'
    _order = 'fuel_type, date_from desc'

    fuel_type = fields.Selection([
        ('gas', 'Natural Gas'), ('propane', 'Propane'), ('coal', 'Coal'), ('biomass', 'Biomass'), ('petcoke', 'Petcoke'),
        ('diesel', 'Diesel'), ('power', 'Power'), ('solar', 'Solar Power'), ('generator', 'Generator Power'), ('water', 'Water')], required=True)
    date_from = fields.Date('From', required=True)
    rate = fields.Float('Rate per Unit', required=True, digits=(16, 4))
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)

    @api.depends('fuel_type', 'date_from')
    def _compute_display_name(self):
        labels = dict(self._fields['fuel_type'].selection)
        for record in self:
            record.display_name = f"{labels.get(record.fuel_type, '')} {record.date_from or ''}"

    @api.model
    def _get_rate(self, fuel_type, day, company):
        day = fields.Date.to_date(day) if day else fields.Date.context_today(self)
        return self.search([('fuel_type', '=', fuel_type), ('date_from', '<=', day), ('company_id', '=', company.id)],
                           order='date_from desc', limit=1).rate


class CeramicMeter(models.Model):
    _name = 'ceramic.meter'
    _description = 'Utility Meter'
    _order = 'name'

    name = fields.Char(required=True)
    fuel_type = fields.Selection(selection=lambda self: self.env['ceramic.fuel.rate']._fields['fuel_type'].selection, required=True)
    unit = fields.Char(required=True, default='SCM')
    workcenter_id = fields.Many2one('mrp.workcenter', 'Machine or Line')
    warehouse_id = fields.Many2one('stock.warehouse', 'Plant')
    segment = fields.Selection(SEGMENTS)
    is_main = fields.Boolean('Main Supply Meter')
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    reading_ids = fields.One2many('ceramic.meter.reading', 'meter_id', 'Readings')


class CeramicMeterReading(models.Model):
    _name = 'ceramic.meter.reading'
    _description = 'Meter Reading'
    _order = 'date desc, id desc'

    meter_id = fields.Many2one('ceramic.meter', 'Meter', required=True, ondelete='cascade', index=True)
    fuel_type = fields.Selection(related='meter_id.fuel_type', store=True)
    segment = fields.Selection(related='meter_id.segment', store=True)
    company_id = fields.Many2one(related='meter_id.company_id', store=True)
    date = fields.Date(required=True, default=fields.Date.context_today, index=True)
    reading = fields.Float('Meter Reading', required=True)
    previous = fields.Float('Previous Reading', compute='_compute_usage', store=True)
    usage = fields.Float(compute='_compute_usage', store=True)
    rate = fields.Float(compute='_compute_usage', store=True, digits=(16, 4), aggregator='avg')
    cost = fields.Float(compute='_compute_usage', store=True)
    billed_qty = fields.Float('Supplier Bill Quantity')
    bill_difference = fields.Float(compute='_compute_usage', store=True)

    _unique_day = models.Constraint('UNIQUE(meter_id, date)', 'This meter already has a reading for this date.')

    @api.depends('meter_id', 'date', 'reading', 'billed_qty')
    def _compute_usage(self):
        for record in self:
            last = self.search([('meter_id', '=', record.meter_id.id), ('date', '<', record.date)], order='date desc', limit=1)
            record.previous = last.reading if last else record.reading
            record.usage = record.reading - record.previous
            record.rate = self.env['ceramic.fuel.rate'].sudo()._get_rate(record.fuel_type, record.date, record.company_id)
            record.cost = record.usage * record.rate
            record.bill_difference = record.billed_qty - record.usage if record.billed_qty else 0.0

    @api.constrains('reading')
    def _check_reading(self):
        for record in self:
            if record.reading < record.previous:
                raise ValidationError(self.env._("The reading is lower than the previous reading of %s.", record.previous))


class MaintenanceTeam(models.Model):
    _inherit = 'maintenance.team'

    @api.model
    def _ceramic_team(self, company):
        """A team that belongs to the company, so that jobs never cross companies."""
        team = self.sudo().search([('company_id', 'in', (company.id, False))], order='company_id', limit=1)
        return team or self.sudo().create({'name': self.env._("Plant Maintenance"), 'company_id': company.id})


class MaintenanceEquipment(models.Model):
    _inherit = 'maintenance.equipment'

    ceramic_workcenter_id = fields.Many2one('mrp.workcenter', 'Production Machine')
    ceramic_service_qty = fields.Float('Service Every (Output Pieces)')
    ceramic_last_service_qty = fields.Float('Output at Last Service', readonly=True)
    ceramic_output = fields.Float('Output So Far', compute='_compute_ceramic_output')

    def _compute_ceramic_output(self):
        data = dict(self.env['ceramic.stage.log'].sudo()._read_group(
            [('state', '=', 'done'), ('workcenter_id', 'in', self.ceramic_workcenter_id.ids)], ['workcenter_id'], ['input_qty:sum']))
        for equipment in self:
            equipment.ceramic_output = data.get(equipment.ceramic_workcenter_id, 0.0)

    @api.model
    def _cron_ceramic_service(self):
        """Create preventive jobs when a machine reaches its output interval."""
        for equipment in self.search([('ceramic_service_qty', '>', 0), ('ceramic_workcenter_id', '!=', False)]):
            if equipment.ceramic_output - equipment.ceramic_last_service_qty >= equipment.ceramic_service_qty:
                self.env['maintenance.request'].create({
                    'name': self.env._("Service due after %s pieces", f"{equipment.ceramic_output:,.0f}"),
                    'equipment_id': equipment.id, 'maintenance_type': 'preventive', 'company_id': equipment.company_id.id,
                    'maintenance_team_id': (equipment.maintenance_team_id or self.env['maintenance.team']._ceramic_team(equipment.company_id)).id})
                equipment.ceramic_last_service_qty = equipment.ceramic_output
