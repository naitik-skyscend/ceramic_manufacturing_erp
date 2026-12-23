from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from .common import GRADES, QUALITY_STATES, USABLE_QUALITY


class StockLot(models.Model):
    _inherit = 'stock.lot'

    ceramic_segment = fields.Selection(related='product_id.ceramic_segment', store=True)
    ceramic_grade = fields.Selection(related='product_id.ceramic_grade', store=True)
    ceramic_design_id = fields.Many2one(related='product_id.ceramic_design_id', store=True)
    ceramic_shade_id = fields.Many2one('ceramic.shade', 'Shade', tracking=True, index='btree_not_null')
    ceramic_caliber_id = fields.Many2one('ceramic.caliber', 'Caliber', tracking=True, index='btree_not_null')
    ceramic_quality = fields.Selection(
        QUALITY_STATES, 'Quality Status', compute='_compute_ceramic_quality', store=True, readonly=False,
        precompute=True, tracking=True, copy=False)
    ceramic_production_date = fields.Date('Production Date')
    ceramic_shift_id = fields.Many2one('ceramic.shift', 'Shift')
    ceramic_line_id = fields.Many2one('mrp.workcenter', 'Production Line')
    ceramic_kiln_run_id = fields.Many2one('ceramic.kiln.run', 'Kiln Run', index='btree_not_null')
    ceramic_production_id = fields.Many2one('mrp.production', 'Production Order', index='btree_not_null')
    ceramic_weighbridge_id = fields.Many2one('ceramic.weighbridge', 'Weighbridge Ticket')
    ceramic_source = fields.Char('Mine or Source')
    ceramic_moisture = fields.Float('Tested Moisture (%)')
    ceramic_expiry = fields.Date('Use Before')
    ceramic_test_ids = fields.One2many('ceramic.quality.test', 'lot_id', 'Quality Tests')
    ceramic_test_count = fields.Integer(compute='_compute_ceramic_counts')
    ceramic_complaint_count = fields.Integer(compute='_compute_ceramic_counts')

    # Order links on a lot stay empty for people who may not open those orders.
    def _compute_purchase_order_ids(self):
        if self.env['purchase.order'].has_access('read') and self.env['stock.picking'].has_access('read'):
            return super()._compute_purchase_order_ids()
        self.sudo().purchase_order_ids = False
        self.purchase_order_count = 0

    def _compute_sale_order_ids(self):
        if self.env['sale.order.line'].has_access('read'):
            return super()._compute_sale_order_ids()
        self.sudo().sale_order_ids = False
        self.sale_order_count = 0

    @api.depends('product_id')
    def _compute_ceramic_quality(self):
        for lot in self:
            if not lot.ceramic_quality:
                lot.ceramic_quality = 'pending' if lot.product_id.ceramic_qc_required else 'accepted'

    def _compute_ceramic_counts(self):
        for lot in self:
            lot.ceramic_test_count = len(lot.ceramic_test_ids)
            lot.ceramic_complaint_count = self.env['ceramic.complaint'].sudo().search_count([('lot_id', '=', lot.id)])

    def _ceramic_set_quality(self, state, reason=''):
        """Change quality status and write the reason in the history. Called by quality documents only."""
        label = dict(QUALITY_STATES)[state]
        for lot in self.sudo():
            lot.with_context(ceramic_quality_change=True).ceramic_quality = state
            lot.message_post(body=self.env._("Quality status: %(label)s. %(reason)s", label=label, reason=reason))

    def write(self, vals):
        if 'ceramic_quality' in vals and not self.env.context.get('ceramic_quality_change') and not self.env.su \
                and not self.env.user.has_group('ceramic_base.group_quality_manager'):
            raise UserError(self.env._("Only a Quality Manager can change the quality status by hand."))
        return super().write(vals)

    def action_ceramic_tests(self):
        return {
            'type': 'ir.actions.act_window', 'name': self.env._("Quality Tests"), 'res_model': 'ceramic.quality.test',
            'view_mode': 'list,form', 'domain': [('lot_id', 'in', self.ids)],
            'context': {'default_lot_id': self.id, 'default_product_id': self.product_id.id},
        }

    def _ceramic_trace(self):
        """Return raw material lots, production, kiln and customers of a lot for the trace report."""
        self.ensure_one()
        lot = self.sudo()
        raw = lot.ceramic_production_id.move_raw_ids.move_line_ids.lot_id
        lines = self.env['stock.move.line'].sudo().search([
            ('lot_id', '=', lot.id), ('state', '=', 'done'), ('location_dest_id.usage', '=', 'customer')])
        return {'raw': raw, 'deliveries': lines}


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    ceramic_segment = fields.Selection(related='product_id.ceramic_segment', store=True)
    ceramic_grade = fields.Selection(related='product_id.ceramic_grade', store=True)
    ceramic_design_id = fields.Many2one(related='product_id.ceramic_design_id', store=True)
    ceramic_size_id = fields.Many2one(related='product_id.ceramic_size_id', store=True)
    ceramic_shade_id = fields.Many2one(related='lot_id.ceramic_shade_id', store=True)
    ceramic_caliber_id = fields.Many2one(related='lot_id.ceramic_caliber_id', store=True)
    ceramic_quality = fields.Selection(related='lot_id.ceramic_quality', store=True)
    ceramic_free = fields.Float('Free Quantity', compute='_compute_ceramic_free', store=True)
    ceramic_area = fields.Float('Area (m²)', compute='_compute_ceramic_free', store=True)

    @api.depends('quantity', 'reserved_quantity', 'product_id.ceramic_area_per_box', 'lot_id.ceramic_quality')
    def _compute_ceramic_free(self):
        for quant in self:
            usable = not quant.lot_id or quant.lot_id.ceramic_quality in USABLE_QUALITY
            quant.ceramic_free = quant.quantity - quant.reserved_quantity if usable else 0.0
            quant.ceramic_area = quant.quantity * quant.product_id.ceramic_area_per_box

    @api.model
    def _get_gather_domain(self, *args, **kwargs):
        domain = super()._get_gather_domain(*args, **kwargs)
        extra = self.env.context.get('ceramic_reserve_domain')
        return Domain.AND([domain, extra]) if extra else domain


class StockMove(models.Model):
    _inherit = 'stock.move'

    ceramic_breakage_id = fields.Many2one('ceramic.breakage', 'Breakage', index='btree_not_null')
    ceramic_regrade_id = fields.Many2one('ceramic.regrade', 'Regrade', index='btree_not_null')

    def _ceramic_is_use(self):
        """True when goods go to a customer or are consumed in production."""
        self.ensure_one()
        return self.location_dest_id.usage in ('customer', 'production') and self.location_id.usage == 'internal'

    def _ceramic_reserve_domain(self):
        """Lots that this move may reserve: accepted quality, and one shade per sales line."""
        self.ensure_one()
        domain = ['|', ('lot_id', '=', False), ('lot_id.ceramic_quality', 'in', USABLE_QUALITY)]
        line = self.sale_line_id
        if not line or self.product_id.tracking == 'none' or line.ceramic_mix_allowed:
            return domain
        if line.ceramic_lot_ids:
            return domain + [('lot_id', 'in', line.ceramic_lot_ids.ids)]
        shade, caliber = line.ceramic_shade_id, line.ceramic_caliber_id
        used = line.move_ids.move_line_ids.filtered(lambda ml: ml.lot_id and ml.quantity).lot_id
        if used:
            shade, caliber = used[0].ceramic_shade_id, used[0].ceramic_caliber_id
        elif not shade:
            shade, caliber = self._ceramic_best_shade(domain)
        if shade:
            domain = domain + [('lot_id.ceramic_shade_id', '=', shade.id)]
            if caliber:
                domain = domain + [('lot_id.ceramic_caliber_id', '=', caliber.id)]
        return domain

    def _ceramic_best_shade(self, domain):
        """Smallest single shade and caliber group that covers the whole need, so big lots stay whole."""
        quants = self.env['stock.quant'].sudo().search(Domain.AND([domain, [
            ('product_id', '=', self.product_id.id), ('location_id', 'child_of', self.location_id.id),
            ('company_id', '=', self.company_id.id), ('lot_id.ceramic_shade_id', '!=', False)]]))
        groups = defaultdict(float)
        for quant in quants:
            groups[quant.lot_id.ceramic_shade_id, quant.lot_id.ceramic_caliber_id] += \
                quant.quantity - quant.reserved_quantity
        need = self.product_qty
        enough = [item for item in groups.items() if item[1] >= need]
        if enough:
            return min(enough, key=lambda item: item[1])[0]
        if groups:
            return max(groups.items(), key=lambda item: item[1])[0]
        return self.env['ceramic.shade'], self.env['ceramic.caliber']

    def _action_assign(self, force_qty=False):
        controlled = self.filtered(lambda m: m.product_id.ceramic_segment and m._ceramic_is_use())
        others = self - controlled
        res = super(StockMove, others)._action_assign(force_qty=force_qty) if others else None
        for move in controlled:
            move = move.with_context(ceramic_reserve_domain=move._ceramic_reserve_domain())
            res = super(StockMove, move)._action_assign(force_qty=force_qty)
        return res

    def _ceramic_check_release(self):
        """Refuse blocked lots and mixed shades, however the lots were chosen."""
        for move in self:
            if not move.product_id.ceramic_segment or not move._ceramic_is_use():
                continue
            lots = move.move_line_ids.filtered('quantity').lot_id
            blocked = lots.filtered(lambda l: l.ceramic_quality not in USABLE_QUALITY)
            if blocked and not move.is_scrap:
                raise UserError(self.env._(
                    "Lot %(lots)s has not been accepted by Quality, so it cannot be used or dispatched.",
                    lots=', '.join(blocked.mapped('name'))))
            line = move.sale_line_id
            if line and not line.ceramic_mix_allowed:
                shipped = (line.move_ids.filtered(lambda m: m.state == 'done') | move).move_line_ids.filtered('quantity').lot_id
                kinds = {(l.ceramic_shade_id.id, l.ceramic_caliber_id.id) for l in shipped if l.ceramic_shade_id}
                if len(kinds) > 1:
                    raise UserError(self.env._(
                        "%(product)s has more than one shade or caliber on this order line. Load one shade, "
                        "or record the customer's consent on the sales order line.", product=move.product_id.display_name))

    def _action_done(self, cancel_backorder=False):
        self._ceramic_check_release()
        return super()._action_done(cancel_backorder=cancel_backorder)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    ceramic_gate_pass_id = fields.Many2one('ceramic.gate.pass', 'Gate Pass', copy=False, index='btree_not_null')
    ceramic_weight = fields.Float('Calculated Weight (kg)', compute='_compute_ceramic_weight')

    @api.depends('move_ids.quantity', 'move_ids.product_id.weight')
    def _compute_ceramic_weight(self):
        for picking in self:
            picking.ceramic_weight = sum(
                m.uom_id._compute_quantity(m.quantity, m.product_id.uom_id) * m.product_id.weight for m in picking.move_ids)

    def button_validate(self):
        for picking in self.filtered(lambda p: p.picking_type_code == 'incoming'):
            needs = picking.move_ids.filtered(lambda m: m.quantity and m.product_id.ceramic_weighbridge)
            if needs and not self.env.context.get('ceramic_weighbridge_ok'):
                raise UserError(self.env._(
                    "%(product)s is received through the weighbridge. Accept its weighbridge ticket and the "
                    "receipt is completed automatically.", product=needs[0].product_id.display_name))
        return super().button_validate()


class CeramicStockDoc(models.AbstractModel):
    """Helper that posts a single stock move for a ceramic document."""
    _name = 'ceramic.stock.document'
    _description = 'Ceramic Stock Document'
    _inherit = 'ceramic.document'

    def _ceramic_loss_location(self, company):
        location = self.env['stock.location'].search([
            ('usage', '=', 'inventory'), ('company_id', 'in', (company.id, False))], order='company_id desc', limit=1)
        if not location:
            raise UserError(self.env._("No inventory loss location was found for %s.", company.name))
        return location

    def _ceramic_post_move(self, product, qty, source, dest, lot=False, extra=None):
        self.ensure_one()
        if qty <= 0:
            raise UserError(self.env._("Quantity must be more than zero."))
        if lot and source.usage == 'internal':
            free = self.env['stock.quant'].sudo()._get_available_quantity(product, source, lot_id=lot, strict=True)
            if product.uom_id.compare(free, qty) < 0:
                raise UserError(self.env._(
                    "Only %(free)s %(uom)s of lot %(lot)s is free in %(location)s.",
                    free=free, uom=product.uom_id.name, lot=lot.name, location=source.display_name))
        move = self.env['stock.move'].sudo().create({
            'product_id': product.id, 'product_uom_qty': qty, 'uom_id': product.uom_id.id,
            'location_id': source.id, 'location_dest_id': dest.id, 'company_id': self.company_id.id,
            'origin': self.name, 'reference': self.name, **(extra or {}),
            'move_line_ids': [(0, 0, {
                'product_id': product.id, 'uom_id': product.uom_id.id, 'quantity': qty,
                'lot_id': lot.id if lot else False, 'location_id': source.id, 'location_dest_id': dest.id,
                'company_id': self.company_id.id})],
        })
        move._action_confirm(merge=False)
        move.picked = True
        move._action_done()
        return move


class CeramicBreakage(models.Model):
    _name = 'ceramic.breakage'
    _description = 'Breakage'
    _inherit = 'ceramic.stock.document'
    _ceramic_prefix = 'BRK'
    _order = 'date desc, id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    product_id = fields.Many2one('product.product', 'Product', required=True)
    lot_id = fields.Many2one('stock.lot', 'Lot', domain="[('product_id', '=', product_id)]")
    location_id = fields.Many2one('stock.location', 'Location', required=True, domain="[('usage', '=', 'internal')]")
    quantity = fields.Float(required=True)
    place = fields.Selection([
        ('storage', 'Storage'), ('handling', 'Handling'), ('loading', 'Loading'), ('unloading', 'Unloading'),
        ('transfer', 'Plant Transfer'), ('showroom', 'Showroom')], required=True, default='handling')
    cause = fields.Selection([
        ('forklift', 'Forklift'), ('manual', 'Manual Handling'), ('packing', 'Weak Packing'),
        ('stacking', 'Wrong Stacking'), ('other', 'Other')], required=True, default='manual')
    responsible_id = fields.Many2one('res.partner', 'Responsible Person or Team')
    recover = fields.Boolean('Recover the Value')
    value = fields.Float('Value', compute='_compute_value', store=True, groups='ceramic_base.group_cost')
    move_id = fields.Many2one('stock.move', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Posted'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('quantity', 'product_id')
    def _compute_value(self):
        for record in self:
            record.value = record.quantity * record.product_id.sudo().with_company(record.company_id).standard_price

    def action_post(self):
        self._ceramic_expect('draft')
        for record in self:
            record.move_id = record._ceramic_post_move(
                record.product_id, record.quantity, record.location_id,
                record._ceramic_loss_location(record.company_id), record.lot_id,
                {'is_scrap': True, 'ceramic_breakage_id': record.id})
            record.state = 'done'

    def action_cancel(self):
        self._ceramic_expect('draft')
        self.state = 'cancel'


class CeramicRegrade(models.Model):
    _name = 'ceramic.regrade'
    _description = 'Grade or Shade Change'
    _inherit = 'ceramic.stock.document'
    _ceramic_prefix = 'RGD'
    _order = 'id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    lot_id = fields.Many2one('stock.lot', 'Lot', required=True)
    product_id = fields.Many2one(related='lot_id.product_id', store=True)
    location_id = fields.Many2one('stock.location', required=True, domain="[('usage', '=', 'internal')]")
    quantity = fields.Float(required=True)
    grade = fields.Selection(GRADES, 'New Grade')
    shade_id = fields.Many2one('ceramic.shade', 'New Shade')
    caliber_id = fields.Many2one('ceramic.caliber', 'New Caliber')
    reason = fields.Char(required=True)
    requested_by_id = fields.Many2one('res.users', 'Requested By', default=lambda self: self.env.user, readonly=True)
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    new_lot_id = fields.Many2one('stock.lot', 'New Lot', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'), ('submitted', 'Waiting Approval'), ('done', 'Done'), ('cancel', 'Cancelled')],
        default='draft', tracking=True)

    def action_submit(self):
        self._ceramic_expect('draft')
        self.state = 'submitted'

    def action_approve(self):
        self._ceramic_expect('submitted')
        for record in self:
            record._ceramic_check_approver(record.requested_by_id)
            lot = record.lot_id
            product = lot.product_id._ceramic_grade_variant(record.grade)
            if not product:
                raise UserError(self.env._("%s has no variant in the new grade.", lot.product_id.display_name))
            shade = record.shade_id or lot.ceramic_shade_id
            caliber = record.caliber_id or lot.ceramic_caliber_id
            new_lot = self.env['stock.lot'].sudo().create({
                'name': f"{lot.name}-R{record.id}", 'product_id': product.id, 'company_id': record.company_id.id,
                'ceramic_shade_id': shade.id, 'ceramic_caliber_id': caliber.id,
                'ceramic_production_date': lot.ceramic_production_date, 'ceramic_shift_id': lot.ceramic_shift_id.id,
                'ceramic_line_id': lot.ceramic_line_id.id, 'ceramic_kiln_run_id': lot.ceramic_kiln_run_id.id,
                'ceramic_production_id': lot.ceramic_production_id.id, 'ceramic_quality': 'accepted',
            })
            loss = record._ceramic_loss_location(record.company_id)
            cost = lot.product_id.sudo().with_company(record.company_id).standard_price
            record._ceramic_post_move(lot.product_id, record.quantity, record.location_id, loss, lot,
                                      {'ceramic_regrade_id': record.id, 'is_scrap': False})
            record._ceramic_post_move(product, record.quantity, loss, record.location_id, new_lot,
                                      {'ceramic_regrade_id': record.id, 'price_unit': cost})
            record.write({'new_lot_id': new_lot.id, 'approved_by_id': self.env.uid, 'state': 'done'})

    def action_cancel(self):
        self._ceramic_expect('draft', 'submitted')
        self.state = 'cancel'


class CeramicHeapCount(models.Model):
    _name = 'ceramic.heap.count'
    _description = 'Clay Heap Count'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'HPC'
    _order = 'date desc, id desc'

    date = fields.Date(default=fields.Date.context_today, required=True)
    lot_id = fields.Many2one('stock.lot', 'Raw Material Lot', required=True)
    product_id = fields.Many2one(related='lot_id.product_id', store=True)
    uom_id = fields.Many2one(related='product_id.uom_id')
    location_id = fields.Many2one('stock.location', 'Heap or Silo', required=True, domain="[('usage', '=', 'internal')]")
    volume = fields.Float('Measured Volume (m³)', required=True)
    density = fields.Float('Bulk Density (t per m³)', required=True, default=1.4)
    estimated_qty = fields.Float('Estimated Quantity', compute='_compute_qty', store=True)
    book_qty = fields.Float('Book Quantity', compute='_compute_qty', store=True)
    difference = fields.Float(compute='_compute_qty', store=True)
    requested_by_id = fields.Many2one('res.users', 'Counted By', default=lambda self: self.env.user, readonly=True)
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('submitted', 'Waiting Approval'), ('done', 'Corrected')],
                             default='draft', tracking=True)

    @api.depends('volume', 'density', 'lot_id', 'location_id')
    def _compute_qty(self):
        tonne = self.env.ref('uom.product_uom_ton')
        for record in self:
            quants = self.env['stock.quant'].sudo().search([
                ('lot_id', '=', record.lot_id.id), ('location_id', '=', record.location_id.id)])
            record.book_qty = sum(quants.mapped('quantity'))
            qty = record.volume * record.density
            uom = record.uom_id
            record.estimated_qty = tonne._compute_quantity(qty, uom) if uom and uom._has_common_reference(tonne) else qty
            record.difference = record.estimated_qty - record.book_qty

    def action_submit(self):
        self._ceramic_expect('draft')
        self.state = 'submitted'

    def action_approve(self):
        self._ceramic_expect('submitted')
        for record in self:
            record._ceramic_check_approver(record.requested_by_id)
            quant = self.env['stock.quant'].sudo().with_context(inventory_mode=True).create({
                'product_id': record.product_id.id, 'lot_id': record.lot_id.id,
                'location_id': record.location_id.id, 'inventory_quantity': record.estimated_qty})
            quant.action_apply_inventory()
            record.write({'state': 'done', 'approved_by_id': self.env.uid})
