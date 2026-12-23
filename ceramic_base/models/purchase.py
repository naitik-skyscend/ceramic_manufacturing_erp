from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class CeramicPurchaseRequest(models.Model):
    _name = 'ceramic.purchase.request'
    _description = 'Purchase Request'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'PRQ'
    _order = 'id desc'

    department = fields.Selection([
        ('production', 'Production'), ('store', 'Store'), ('maintenance', 'Maintenance'), ('quality', 'Laboratory'),
        ('packing', 'Packing'), ('admin', 'Administration')], required=True, default='production')
    warehouse_id = fields.Many2one('stock.warehouse', 'Plant', check_company=True)
    user_id = fields.Many2one('res.users', 'Requested By', default=lambda self: self.env.user, required=True)
    date_needed = fields.Date('Needed By', required=True, default=fields.Date.context_today)
    is_capital = fields.Boolean('Capital Purchase')
    budget_amount = fields.Float('Approved Budget')
    reason = fields.Char(required=True)
    line_ids = fields.One2many('ceramic.purchase.request.line', 'request_id', 'Items', copy=True)
    estimated = fields.Float('Estimated Value', compute='_compute_estimated', store=True)
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    order_ids = fields.One2many('purchase.order', 'ceramic_request_id', 'Purchase Orders')
    order_count = fields.Integer(compute='_compute_order_count')
    state = fields.Selection([
        ('draft', 'Draft'), ('submitted', 'Submitted'), ('approved', 'Approved'), ('ordered', 'Ordered'),
        ('closed', 'Closed'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('line_ids.quantity', 'line_ids.estimated_price')
    def _compute_estimated(self):
        for record in self:
            record.estimated = sum(l.quantity * l.estimated_price for l in record.line_ids)

    def _compute_order_count(self):
        for record in self:
            record.order_count = len(record.sudo().order_ids)

    def action_submit(self):
        self._ceramic_expect('draft')
        if any(not r.line_ids for r in self):
            raise UserError(self.env._("Add at least one item."))
        self.state = 'submitted'

    def action_approve(self):
        self._ceramic_expect('submitted')
        for record in self:
            record._ceramic_check_approver(record.user_id)
            if record.is_capital and record.budget_amount and record.estimated > record.budget_amount:
                raise UserError(self.env._("The estimate is above the approved budget."))
        self.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_create_order(self):
        """Create one draft purchase order per vendor."""
        self._ceramic_expect('approved')
        for record in self:
            missing = record.line_ids.filtered(lambda l: not l.vendor_id)
            if missing:
                raise UserError(self.env._("Select a vendor for %s.", missing[0].product_id.display_name))
            for vendor, lines in record.line_ids.grouped('vendor_id').items():
                self.env['purchase.order'].create({
                    'partner_id': vendor.id, 'company_id': record.company_id.id, 'origin': record.name,
                    'ceramic_request_id': record.id,
                    'order_line': [(0, 0, {
                        'product_id': l.product_id.id, 'product_qty': l.quantity, 'uom_id': l.uom_id.id,
                        **({'price_unit': l.estimated_price} if l.estimated_price else {})}) for l in lines]})
            record.state = 'ordered'
        return self.action_view_orders()

    def action_view_orders(self):
        return {'type': 'ir.actions.act_window', 'name': self.env._("Purchase Orders"), 'res_model': 'purchase.order',
                'view_mode': 'list,form', 'domain': [('ceramic_request_id', 'in', self.ids)]}

    def action_close(self):
        self._ceramic_expect('ordered')
        self.state = 'closed'

    def action_cancel(self):
        self._ceramic_expect('draft', 'submitted', 'approved')
        self.state = 'cancel'


class CeramicPurchaseRequestLine(models.Model):
    _name = 'ceramic.purchase.request.line'
    _description = 'Purchase Request Item'

    request_id = fields.Many2one('ceramic.purchase.request', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Product', required=True)
    uom_id = fields.Many2one('uom.uom', 'Unit', compute='_compute_uom', store=True, readonly=False)
    quantity = fields.Float(required=True, default=1.0)
    estimated_price = fields.Float('Estimated Rate')
    vendor_id = fields.Many2one('res.partner', 'Suggested Vendor', compute='_compute_uom', store=True, readonly=False)
    remark = fields.Char()

    @api.depends('product_id')
    def _compute_uom(self):
        for line in self:
            line.uom_id = line.product_id.uom_id
            line.vendor_id = line.product_id.seller_ids[:1].partner_id or line.vendor_id


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    ceramic_request_id = fields.Many2one('ceramic.purchase.request', 'Purchase Request', copy=False)
    ceramic_weighbridge_ids = fields.One2many('ceramic.weighbridge', 'purchase_id', 'Weighbridge Tickets')
    ceramic_weighbridge_count = fields.Integer(compute='_compute_ceramic_weighbridge_count')

    def _compute_ceramic_weighbridge_count(self):
        for order in self:
            order.ceramic_weighbridge_count = len(order.sudo().ceramic_weighbridge_ids)

    def action_ceramic_weighbridge(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._("Weighbridge Tickets"),
                'res_model': 'ceramic.weighbridge', 'view_mode': 'list,form', 'domain': [('purchase_id', '=', self.id)],
                'context': {'default_purchase_id': self.id}}


class CeramicWeighbridge(models.Model):
    _name = 'ceramic.weighbridge'
    _description = 'Weighbridge Ticket'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'WBT'
    _order = 'id desc'

    purchase_id = fields.Many2one('purchase.order', 'Purchase Order', required=True, check_company=True,
                                  domain="[('state', '=', 'purchase')]")
    partner_id = fields.Many2one(related='purchase_id.partner_id', store=True, string='Vendor')
    purchase_line_id = fields.Many2one('purchase.order.line', 'Order Item', required=True,
                                       domain="[('order_id', '=', purchase_id)]")
    product_id = fields.Many2one(related='purchase_line_id.product_id', store=True)
    date_in = fields.Datetime('Arrived At', default=fields.Datetime.now, required=True)
    vehicle_no = fields.Char('Vehicle Number', required=True)
    driver = fields.Char()
    challan_no = fields.Char('Vendor Challan')
    source = fields.Char('Mine or Source')
    royalty_pass = fields.Char('Royalty Pass')
    vendor_weight = fields.Float('Vendor Weight (t)', digits=(16, 3))
    gross_weight = fields.Float('Loaded Weight (t)', digits=(16, 3))
    tare_weight = fields.Float('Empty Weight (t)', digits=(16, 3))
    net_weight = fields.Float('Net Weight (t)', compute='_compute_weights', store=True, digits=(16, 3))
    difference_pct = fields.Float('Weight Difference (%)', compute='_compute_weights', store=True)
    agreed_moisture = fields.Float('Agreed Moisture (%)', compute='_compute_agreed', store=True, readonly=False)
    tested_moisture = fields.Float('Tested Moisture (%)')
    quality_deduction = fields.Float('Quality Deduction (%)', help="For impurity, oversize or a failed test.")
    deduction_reason = fields.Char()
    dry_weight = fields.Float('Dry Weight (t)', compute='_compute_weights', store=True, digits=(16, 3))
    payable_weight = fields.Float('Payable Weight (t)', compute='_compute_weights', store=True, digits=(16, 3))
    water_deduction = fields.Float('Weight Not Paid (t)', compute='_compute_weights', store=True, digits=(16, 3))
    over_tolerance = fields.Boolean(compute='_compute_weights', store=True)
    approved_by_id = fields.Many2one('res.users', 'Difference Approved By', readonly=True, copy=False)
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True, copy=False)
    picking_id = fields.Many2one('stock.picking', 'Receipt', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Vehicle In'), ('lab', 'Lab Pending'), ('accepted', 'Accepted'), ('rejected', 'Rejected')],
        default='draft', tracking=True)

    @api.depends('product_id')
    def _compute_agreed(self):
        for ticket in self:
            ticket.agreed_moisture = ticket.product_id.ceramic_agreed_moisture

    @api.depends('gross_weight', 'tare_weight', 'vendor_weight', 'agreed_moisture', 'tested_moisture', 'quality_deduction')
    def _compute_weights(self):
        for ticket in self:
            net = ticket.gross_weight - ticket.tare_weight
            ticket.net_weight = net
            ticket.difference_pct = (net - ticket.vendor_weight) / ticket.vendor_weight * 100 if ticket.vendor_weight else 0.0
            ticket.over_tolerance = abs(ticket.difference_pct) > (ticket.company_id.ceramic_weight_tolerance or 0.0)
            dry = net * (1 - ticket.tested_moisture / 100)
            ticket.dry_weight = dry
            payable = net
            # Vendors are not paid extra for material that is drier than agreed.
            if ticket.tested_moisture > ticket.agreed_moisture and ticket.agreed_moisture < 100:
                payable = dry / (1 - ticket.agreed_moisture / 100)
            payable *= 1 - ticket.quality_deduction / 100
            ticket.payable_weight = round(payable, 3)
            ticket.water_deduction = round(net - payable, 3)

    @api.constrains('tested_moisture', 'agreed_moisture', 'quality_deduction', 'gross_weight', 'tare_weight')
    def _check_values(self):
        for ticket in self:
            for value in (ticket.tested_moisture, ticket.agreed_moisture, ticket.quality_deduction):
                if not 0 <= value < 100:
                    raise ValidationError(self.env._("Percentages must be from 0 to less than 100."))
            if ticket.gross_weight and ticket.tare_weight and ticket.gross_weight <= ticket.tare_weight:
                raise ValidationError(self.env._("Loaded weight must be more than empty weight."))

    @api.onchange('purchase_id')
    def _onchange_purchase(self):
        lines = self.purchase_id.order_line.filtered('product_id')
        self.purchase_line_id = lines[:1] if len(lines) == 1 else False

    def action_to_lab(self):
        self._ceramic_expect('draft')
        for ticket in self:
            if ticket.net_weight <= 0:
                raise UserError(self.env._("Enter loaded and empty weight first."))
        self.state = 'lab'

    def action_approve_difference(self):
        for ticket in self:
            ticket._ceramic_check_approver(ticket.create_uid)
        self.approved_by_id = self.env.uid

    def action_accept(self):
        """Create the lot and complete the receipt with the payable quantity."""
        self._ceramic_expect('lab')
        tonne = self.env.ref('uom.product_uom_ton')
        for ticket in self:
            if ticket.over_tolerance and not ticket.approved_by_id:
                raise UserError(self.env._(
                    "The weight difference of %(diff).2f%% is above the tolerance, so it needs approval.", diff=ticket.difference_pct))
            line = ticket.purchase_line_id.sudo()
            move = line.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))[:1]
            if not move:
                raise UserError(self.env._("%s has no open receipt for this item.", ticket.purchase_id.name))
            product = ticket.product_id
            qty = tonne._compute_quantity(ticket.payable_weight, move.uom_id, rounding_method='HALF-UP')
            values = {'product_id': product.id, 'uom_id': move.uom_id.id, 'quantity': qty,
                      'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
                      'picking_id': move.picking_id.id, 'company_id': ticket.company_id.id}
            if product.tracking != 'none':
                ticket.lot_id = self.env['stock.lot'].sudo().create({
                    'name': ticket.name, 'product_id': product.id, 'company_id': ticket.company_id.id,
                    'ceramic_weighbridge_id': ticket.id, 'ceramic_source': ticket.source,
                    'ceramic_moisture': ticket.tested_moisture, 'ceramic_production_date': fields.Date.context_today(self)})
                ticket.lot_id._ceramic_set_quality('accepted', self.env._("Accepted on weighbridge ticket %s", ticket.name))
                values['lot_id'] = ticket.lot_id.id
            picking = move.picking_id
            picking.move_ids.filtered(lambda m: m != move and m.state not in ('done', 'cancel')).write({'picked': False})
            move.move_line_ids.unlink()
            move.move_line_ids = [(0, 0, values)]
            move.picked = True
            picking.with_context(
                ceramic_weighbridge_ok=True, skip_backorder=True, cancel_backorder=False).button_validate()
            ticket.write({'picking_id': picking.id, 'state': 'accepted'})
            self.env['ceramic.quality.test']._ceramic_from_weighbridge(ticket)

    def action_reject(self):
        self._ceramic_expect('lab')
        for ticket in self:
            if not ticket.deduction_reason:
                raise UserError(self.env._("Write the reason for rejection."))
        self.state = 'rejected'


class CeramicVendorRating(models.Model):
    _name = 'ceramic.vendor.rating'
    _description = 'Vendor Rating'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'VRT'
    _order = 'score desc'

    partner_id = fields.Many2one('res.partner', 'Vendor', required=True)
    date_from = fields.Date('From', required=True)
    date_to = fields.Date('To', required=True)
    quality_score = fields.Float('Quality', readonly=True)
    weight_score = fields.Float('Weight Accuracy', readonly=True)
    delivery_score = fields.Float('On-time Delivery', readonly=True)
    price_score = fields.Float('Price', default=80.0, help="Entered by the buyer, from 0 to 100.")
    score = fields.Float('Total Score', compute='_compute_score', store=True)

    @api.depends('quality_score', 'weight_score', 'delivery_score', 'price_score')
    def _compute_score(self):
        for record in self:
            record.score = (record.quality_score * 40 + record.delivery_score * 25
                            + record.weight_score * 15 + record.price_score * 20) / 100

    def action_calculate(self):
        for record in self:
            tickets = self.env['ceramic.weighbridge'].sudo().search([
                ('partner_id', '=', record.partner_id.id), ('company_id', '=', record.company_id.id),
                ('date_in', '>=', record.date_from), ('date_in', '<=', record.date_to), ('state', 'in', ('accepted', 'rejected'))])
            clean = tickets.filtered(lambda t: t.state == 'accepted' and not t.quality_deduction and t.tested_moisture <= t.agreed_moisture)
            record.quality_score = len(clean) / len(tickets) * 100 if tickets else 100
            record.weight_score = 100 - min(100, sum(abs(t.difference_pct) for t in tickets) / len(tickets) * 20) if tickets else 100
            receipts = self.env['stock.picking'].sudo().search([
                ('partner_id', '=', record.partner_id.id), ('picking_type_code', '=', 'incoming'), ('state', '=', 'done'),
                ('date_done', '>=', record.date_from), ('date_done', '<=', record.date_to), ('company_id', '=', record.company_id.id)])
            late = receipts.filtered(lambda p: p.date_deadline and p.date_done.date() > p.date_deadline.date())
            record.delivery_score = (len(receipts) - len(late)) / len(receipts) * 100 if receipts else 100


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    @api.depends('name', 'product_id')
    def _compute_display_name(self):
        """A line without its own description is shown by its product."""
        super()._compute_display_name()
        for line in self.filtered(lambda l: not l.name and l.product_id):
            line.display_name = line.product_id.display_name
