from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Command


class CeramicGatePass(models.Model):
    _name = 'ceramic.gate.pass'
    _description = 'Gate Pass'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'GP'
    _order = 'id desc'

    kind = fields.Selection([
        ('dispatch', 'Dispatch'), ('inward', 'Material In'), ('returnable', 'Returnable Item'), ('visitor', 'Visitor')],
        required=True, default='dispatch')
    date_in = fields.Datetime('Arrived', default=fields.Datetime.now, required=True)
    date_out = fields.Datetime('Left', readonly=True, copy=False)
    vehicle_no = fields.Char('Vehicle Number')
    vehicle_capacity = fields.Float('Vehicle Capacity (kg)')
    driver = fields.Char('Driver or Visitor Name')
    driver_phone = fields.Char('Phone')
    transporter_id = fields.Many2one('res.partner', 'Transporter')
    lr_no = fields.Char('Transport Receipt Number')
    route = fields.Char()
    purpose = fields.Char()
    picking_ids = fields.One2many('stock.picking', 'ceramic_gate_pass_id', 'Deliveries',
                                  domain="[('picking_type_code', '=', 'outgoing')]")
    calculated_weight = fields.Float('Calculated Weight (kg)', compute='_compute_load')
    empty_weight = fields.Float('Empty Weight (kg)')
    loaded_weight = fields.Float('Loaded Weight (kg)')
    pallet_weight = fields.Float('Pallets and Packing (kg)')
    actual_weight = fields.Float('Actual Net Weight (kg)', compute='_compute_difference', store=True)
    difference_pct = fields.Float('Weight Difference (%)', compute='_compute_difference', store=True)
    weight_approved_by_id = fields.Many2one('res.users', 'Difference Approved By', readonly=True, copy=False)
    invoice_names = fields.Char('Invoices', compute='_compute_papers')
    goods_value = fields.Float('Consignment Value', compute='_compute_papers')
    eway_needed = fields.Boolean('E-way Bill Needed', compute='_compute_papers')
    eway_no = fields.Char('E-way Bill Number', copy=False)
    papers_ready = fields.Boolean(compute='_compute_papers')
    missing_papers = fields.Char(compute='_compute_papers')
    freight_amount = fields.Float('Freight')
    freight_agreed = fields.Float('Agreed Freight')
    loading_team_id = fields.Many2one('res.partner', 'Loading Team')
    loaded_boxes = fields.Float(compute='_compute_load')
    return_due = fields.Date('Return Due')
    returned_on = fields.Date(readonly=True, copy=False)
    received_on = fields.Date('Received On', copy=False)
    received_by = fields.Char('Received By', copy=False)
    shortage_boxes = fields.Float('Short Boxes', copy=False)
    broken_boxes = fields.Float('Broken Boxes', copy=False)
    claim_ids = fields.One2many('ceramic.transit.claim', 'gate_pass_id', 'Claims')
    state = fields.Selection([
        ('draft', 'Arrived'), ('loading', 'Loading'), ('weighed', 'Weighed'), ('left', 'Left'), ('delivered', 'Delivered'),
        ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('picking_ids.move_ids.quantity', 'picking_ids.state')
    def _compute_load(self):
        for record in self:
            moves = record.sudo().picking_ids.move_ids.filtered(lambda m: m.state != 'cancel')
            record.calculated_weight = sum(record.sudo().picking_ids.mapped('ceramic_weight'))
            record.loaded_boxes = sum(moves.mapped('quantity'))

    @api.depends('empty_weight', 'loaded_weight', 'pallet_weight', 'picking_ids', 'picking_ids.move_ids.quantity')
    def _compute_difference(self):
        for record in self:
            record.actual_weight = max(0.0, record.loaded_weight - record.empty_weight - record.pallet_weight)
            calculated = record.calculated_weight
            record.difference_pct = (record.actual_weight - calculated) / calculated * 100 \
                if calculated and record.loaded_weight else 0.0

    @api.depends('picking_ids', 'eway_no', 'picking_ids.state')
    def _compute_papers(self):
        for record in self:
            pickings = record.sudo().picking_ids
            orders = pickings.move_ids.sale_line_id.order_id
            invoices = orders.invoice_ids.filtered(lambda m: m.state == 'posted' and m.move_type == 'out_invoice')
            record.invoice_names = ', '.join(invoices.mapped('name'))
            value = 0.0
            for move in pickings.move_ids.filtered(lambda m: m.sale_line_id and m.state != 'cancel'):
                line = move.sale_line_id
                qty = move.uom_id._compute_quantity(move.quantity, line.product_uom_id)
                share = line.price_total / line.product_uom_qty * qty if line.product_uom_qty else 0.0
                value += line.currency_id._convert(share, record.company_id.currency_id, record.company_id, fields.Date.today())
            record.goods_value = value
            record.eway_needed = value > record.company_id.ceramic_eway_limit
            generated = pickings.l10n_in_ewaybill_ids.filtered(lambda e: e.name)
            missing = []
            if record.kind == 'dispatch':
                if not pickings:
                    missing.append(self.env._("delivery"))
                elif pickings.filtered(lambda p: p.state != 'done'):
                    missing.append(self.env._("completed delivery"))
                if orders.filtered(lambda o: not (o.invoice_ids & invoices)):
                    missing.append(self.env._("posted invoice"))
                if record.eway_needed and not record.eway_no and not generated:
                    missing.append(self.env._("e-way bill"))
            record.missing_papers = ', '.join(missing)
            record.papers_ready = not missing

    def action_start_loading(self):
        self._ceramic_expect('draft')
        for record in self:
            if record.kind == 'dispatch' and not (record.vehicle_no and record.empty_weight):
                raise UserError(self.env._("Enter the vehicle number and empty weight."))
            if record.vehicle_capacity and record.calculated_weight > record.vehicle_capacity:
                raise UserError(self.env._("The load is heavier than the vehicle capacity."))
        self.state = 'loading'

    def action_weigh(self):
        self._ceramic_expect('loading')
        for record in self:
            if record.kind == 'dispatch' and record.loaded_weight <= record.empty_weight:
                raise UserError(self.env._("Enter the loaded weight."))
        self.state = 'weighed'

    def action_approve_weight(self):
        for record in self:
            record._ceramic_check_approver(record.create_uid)
        self.weight_approved_by_id = self.env.uid

    def action_gate_out(self):
        for record in self:
            if record.kind == 'dispatch':
                record._ceramic_expect('weighed')
                if abs(record.difference_pct) > record.company_id.ceramic_weight_tolerance and not record.weight_approved_by_id:
                    raise UserError(self.env._(
                        "The weight difference of %.2f%% is above the tolerance, so it needs approval.", record.difference_pct))
                if not record.papers_ready:
                    raise UserError(self.env._("The vehicle cannot leave. Missing: %s.", record.missing_papers))
            record.write({'state': 'left', 'date_out': fields.Datetime.now()})

    def action_delivered(self):
        self._ceramic_expect('left')
        for record in self:
            if not record.received_on:
                raise UserError(self.env._("Enter the date the customer received the goods."))
            lost = record.shortage_boxes + record.broken_boxes
            if lost:
                value = record.goods_value / record.loaded_boxes * lost if record.loaded_boxes else 0.0
                self.env['ceramic.transit.claim'].sudo().create({
                    'gate_pass_id': record.id, 'partner_id': record.transporter_id.id, 'company_id': record.company_id.id,
                    'shortage_boxes': record.shortage_boxes, 'broken_boxes': record.broken_boxes, 'amount': value})
            record.state = 'delivered'

    def action_returned(self):
        self.returned_on = fields.Date.context_today(self)

    def action_cancel(self):
        self._ceramic_expect('draft', 'loading')
        self.picking_ids = [Command.clear()]
        self.state = 'cancel'


class CeramicTransitClaim(models.Model):
    _name = 'ceramic.transit.claim'
    _description = 'Transit Claim'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'TCL'
    _order = 'id desc'

    gate_pass_id = fields.Many2one('ceramic.gate.pass', 'Gate Pass', required=True)
    against = fields.Selection([('transporter', 'Transporter'), ('insurance', 'Insurance')], default='transporter', required=True)
    partner_id = fields.Many2one('res.partner', 'Claim From')
    policy_no = fields.Char('Insurance Policy')
    shortage_boxes = fields.Float()
    broken_boxes = fields.Float()
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount = fields.Monetary('Claim Amount')
    settled_amount = fields.Monetary()
    date_settled = fields.Date(readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('sent', 'Sent'), ('settled', 'Settled'), ('refused', 'Refused')],
                             default='draft', tracking=True)

    def action_send(self):
        self._ceramic_expect('draft')
        self.state = 'sent'

    def action_settle(self):
        self._ceramic_expect('sent')
        for record in self:
            if not record.settled_amount:
                raise UserError(self.env._("Enter the settled amount."))
            record.write({'state': 'settled', 'date_settled': fields.Date.context_today(self)})

    def action_refuse(self):
        self._ceramic_expect('sent')
        self.state = 'refused'


class CeramicExportShipment(models.Model):
    _name = 'ceramic.export.shipment'
    _description = 'Export Shipment'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'EXP'
    _order = 'id desc'

    partner_id = fields.Many2one('res.partner', 'Buyer', required=True)
    notify_id = fields.Many2one('res.partner', 'Notify Party')
    order_ids = fields.Many2many('sale.order', string='Sales Orders', domain="[('partner_id', '=', partner_id)]")
    incoterm_id = fields.Many2one('account.incoterms', 'Delivery Term')
    currency_id = fields.Many2one('res.currency', compute='_compute_currency', store=True, readonly=False)
    company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    port_loading = fields.Char('Port of Loading')
    port_discharge = fields.Char('Port of Discharge')
    final_destination = fields.Char()
    vessel = fields.Char('Vessel and Voyage')
    booking_no = fields.Char('Booking Number')
    date_sail = fields.Date('Sailing Date')
    date_arrive = fields.Date('Expected Arrival')
    shipping_bill_no = fields.Char('Shipping Bill Number')
    shipping_bill_date = fields.Date()
    bl_no = fields.Char('Bill of Lading Number')
    bl_date = fields.Date('Bill of Lading Date')
    tax_route = fields.Selection([('lut', 'Under Bond (LUT)'), ('tax', 'With Tax Paid')], 'Export Tax', default='lut', required=True)
    lut_no = fields.Char('LUT Number')
    marks = fields.Text('Marks and Numbers')
    origin_country_id = fields.Many2one('res.country', 'Country of Origin', default=lambda self: self.env.company.country_id)
    lc_no = fields.Char('Letter of Credit Number')
    lc_bank = fields.Char('Issuing Bank')
    lc_amount = fields.Monetary('Credit Amount')
    lc_expiry = fields.Date('Credit Expiry')
    lc_latest_ship = fields.Date('Latest Shipment')
    lc_docs_sent = fields.Date('Documents Sent')
    lc_paid = fields.Date('Bank Payment')
    inspection_done = fields.Boolean('Pre-shipment Inspection Done')
    container_ids = fields.One2many('ceramic.container', 'shipment_id', 'Containers', copy=True)
    cost_ids = fields.One2many('ceramic.export.cost', 'shipment_id', 'Costs')
    benefit_ids = fields.One2many('ceramic.export.benefit', 'shipment_id', 'Export Benefits')
    total_boxes = fields.Float(compute='_compute_totals')
    net_weight = fields.Float('Net Weight (kg)', compute='_compute_totals')
    gross_weight = fields.Float('Gross Weight (kg)', compute='_compute_totals')
    sales_value = fields.Float('Sales Value', compute='_compute_profit', groups='ceramic_base.group_cost')
    goods_cost = fields.Float('Cost of Goods', compute='_compute_profit', groups='ceramic_base.group_cost')
    other_cost = fields.Float('Shipment Costs', compute='_compute_profit', groups='ceramic_base.group_cost')
    benefit = fields.Float('Benefits', compute='_compute_profit', groups='ceramic_base.group_cost')
    exchange_diff = fields.Float('Exchange Difference', groups='ceramic_base.group_cost')
    profit = fields.Float(compute='_compute_profit', groups='ceramic_base.group_cost')
    profit_container = fields.Float('Profit per Container', compute='_compute_profit', groups='ceramic_base.group_cost')
    state = fields.Selection([
        ('draft', 'Planned'), ('ready', 'Ready to Load'), ('shipped', 'Shipped'), ('documents', 'Documents Sent'),
        ('done', 'Paid'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('order_ids')
    def _compute_currency(self):
        for record in self:
            record.currency_id = record.order_ids[:1].currency_id or record.currency_id or record.company_id.currency_id

    @api.depends('container_ids.line_ids.boxes', 'container_ids.tare_weight')
    def _compute_totals(self):
        for record in self:
            record.total_boxes = sum(record.container_ids.mapped('boxes'))
            record.net_weight = sum(record.container_ids.mapped('net_weight'))
            record.gross_weight = sum(record.container_ids.mapped('gross_weight'))

    @api.depends('order_ids', 'cost_ids.amount', 'benefit_ids.amount', 'exchange_diff', 'container_ids')
    def _compute_profit(self):
        for record in self:
            company = record.company_id
            sales = goods = 0.0
            for order in record.sudo().order_ids:
                sales += order.currency_id._convert(order.amount_untaxed, company.currency_id, company, order.date_order.date())
                goods += sum(l.product_uom_id._compute_quantity(l.product_uom_qty, l.product_id.uom_id)
                             * l.product_id.with_company(company).standard_price for l in order.order_line.filtered('product_id'))
            record.sales_value, record.goods_cost = sales, goods
            record.other_cost = sum(record.cost_ids.mapped('amount'))
            record.benefit = sum(record.benefit_ids.mapped('amount'))
            record.profit = sales - goods - record.other_cost + record.benefit + record.exchange_diff
            record.profit_container = record.profit / len(record.container_ids) if record.container_ids else 0.0

    def action_ready(self):
        self._ceramic_expect('draft')
        for record in self:
            if not record.container_ids:
                raise UserError(self.env._("Add at least one container."))
            heavy = record.container_ids.filtered('is_heavy')
            if heavy:
                raise UserError(self.env._("Container %s is above the weight limit.", heavy[0].container_no or heavy[0].id))
            if not record.inspection_done:
                raise UserError(self.env._("Complete the pre-shipment inspection first."))
        self.state = 'ready'

    def action_ship(self):
        self._ceramic_expect('ready')
        for record in self:
            if record.container_ids.filtered(lambda c: not (c.container_no and c.seal_no)):
                raise UserError(self.env._("Enter container and seal numbers."))
            if not record.shipping_bill_no:
                raise UserError(self.env._("Enter the shipping bill number."))
            if record.lc_no and record.lc_latest_ship and record.date_sail and record.date_sail > record.lc_latest_ship:
                raise UserError(self.env._("The sailing date is later than the letter of credit allows."))
        self.state = 'shipped'

    def action_documents(self):
        self._ceramic_expect('shipped')
        for record in self:
            if not record.bl_no:
                raise UserError(self.env._("Enter the bill of lading number."))
            record.write({'state': 'documents', 'lc_docs_sent': record.lc_docs_sent or fields.Date.context_today(self)})

    def action_paid(self):
        self._ceramic_expect('documents')
        for record in self:
            record.write({'state': 'done', 'lc_paid': record.lc_paid or fields.Date.context_today(self)})


class CeramicContainer(models.Model):
    _name = 'ceramic.container'
    _description = 'Export Container'
    _rec_name = 'container_no'

    shipment_id = fields.Many2one('ceramic.export.shipment', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='shipment_id.company_id', store=True)
    container_no = fields.Char('Container Number')
    seal_no = fields.Char('Seal Number')
    kind = fields.Selection([('20', "20 ft"), ('40', "40 ft"), ('40hc', "40 ft High Cube")], default='20', required=True)
    tare_weight = fields.Float('Pallets and Packing (kg)')
    max_weight = fields.Float('Weight Limit (kg)', compute='_compute_max', store=True, readonly=False)
    line_ids = fields.One2many('ceramic.container.line', 'container_id', 'Contents', copy=True)
    boxes = fields.Float(compute='_compute_totals', store=True)
    pallets = fields.Integer(compute='_compute_totals', store=True)
    area = fields.Float('Area (m²)', compute='_compute_totals', store=True)
    net_weight = fields.Float('Net Weight (kg)', compute='_compute_totals', store=True)
    gross_weight = fields.Float('Gross Weight (kg)', compute='_compute_totals', store=True)
    is_heavy = fields.Boolean('Over Limit', compute='_compute_totals', store=True)
    photo = fields.Image('Loading Photo', max_width=1024, max_height=1024)

    @api.depends('shipment_id')
    def _compute_max(self):
        for record in self:
            record.max_weight = record.max_weight or (record.shipment_id.company_id or self.env.company).ceramic_container_limit

    @api.depends('line_ids.boxes', 'line_ids.pallets', 'line_ids.product_id', 'tare_weight', 'max_weight')
    def _compute_totals(self):
        for record in self:
            record.boxes = sum(record.line_ids.mapped('boxes'))
            record.pallets = sum(record.line_ids.mapped('pallets'))
            record.area = sum(record.line_ids.mapped('area'))
            record.net_weight = sum(record.line_ids.mapped('weight'))
            record.gross_weight = record.net_weight + record.tare_weight
            record.is_heavy = bool(record.max_weight) and record.gross_weight > record.max_weight


class CeramicContainerLine(models.Model):
    _name = 'ceramic.container.line'
    _description = 'Container Content'

    container_id = fields.Many2one('ceramic.container', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Product', required=True)
    lot_id = fields.Many2one('stock.lot', 'Lot', domain="[('product_id', '=', product_id)]")
    boxes = fields.Float('Boxes or Pieces', required=True)
    pallets = fields.Integer('Pallets', compute='_compute_measure', store=True, readonly=False)
    area = fields.Float('Area (m²)', compute='_compute_measure', store=True)
    weight = fields.Float('Weight (kg)', compute='_compute_measure', store=True)

    @api.depends('product_id', 'boxes')
    def _compute_measure(self):
        for line in self:
            per_pallet = line.product_id.ceramic_boxes_per_pallet
            line.pallets = -(-line.boxes // per_pallet) if per_pallet else 0
            line.area = line.boxes * line.product_id.ceramic_area_per_box
            line.weight = line.boxes * line.product_id.weight


class CeramicExportCost(models.Model):
    _name = 'ceramic.export.cost'
    _description = 'Export Cost'

    shipment_id = fields.Many2one('ceramic.export.shipment', required=True, ondelete='cascade')
    kind = fields.Selection([
        ('ocean', 'Ocean Freight'), ('inland', 'Inland Freight'), ('clearing', 'Clearing'), ('port', 'Port Charges'),
        ('insurance', 'Insurance'), ('commission', 'Commission'), ('packing', 'Export Packing'), ('other', 'Other')], required=True)
    partner_id = fields.Many2one('res.partner', 'Vendor')
    amount = fields.Float('Amount (Company Currency)', required=True)


class CeramicExportBenefit(models.Model):
    _name = 'ceramic.export.benefit'
    _description = 'Export Benefit'

    shipment_id = fields.Many2one('ceramic.export.shipment', required=True, ondelete='cascade')
    company_id = fields.Many2one(related='shipment_id.company_id', store=True)
    kind = fields.Selection([('drawback', 'Duty Drawback'), ('rodtep', 'RoDTEP'), ('igst', 'Tax Refund'), ('other', 'Other')],
                            required=True, default='drawback')
    reference = fields.Char()
    amount = fields.Float('Expected Amount', required=True)
    received = fields.Float('Received Amount')
    date_received = fields.Date()
    pending = fields.Float(compute='_compute_pending', store=True)

    @api.depends('amount', 'received')
    def _compute_pending(self):
        for record in self:
            record.pending = record.amount - record.received


class CeramicComplaint(models.Model):
    _name = 'ceramic.complaint'
    _description = 'Customer Complaint'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'CMP'
    _order = 'id desc'

    partner_id = fields.Many2one('res.partner', 'Customer', required=True)
    contact = fields.Char('Contact Person and Phone')
    date = fields.Date(default=fields.Date.context_today, required=True)
    invoice_id = fields.Many2one('account.move', 'Invoice', domain="[('move_type', '=', 'out_invoice'), ('partner_id', '=', partner_id)]")
    lot_id = fields.Many2one('stock.lot', 'Lot')
    product_id = fields.Many2one('product.product', 'Product', compute='_compute_product', store=True, readonly=False)
    segment = fields.Selection(related='product_id.ceramic_segment', store=True)
    quantity = fields.Float('Quantity Complained')
    kind = fields.Selection([
        ('shade', 'Shade Variation'), ('size', 'Size Variation'), ('crack', 'Crack or Chip'), ('warpage', 'Warpage'),
        ('surface', 'Surface Defect'), ('leak', 'Leakage or Flushing'), ('breakage', 'Breakage'), ('short', 'Short Supply'),
        ('other', 'Other')], required=True, default='shade')
    description = fields.Text(required=True)
    site_address = fields.Text()
    visit_date = fields.Date('Site Visit')
    visited_by_id = fields.Many2one('res.users', 'Visited By')
    already_laid = fields.Boolean('Already Laid or Installed')
    opinion = fields.Text('Technical Opinion')
    decision = fields.Selection([
        ('replace', 'Replacement'), ('credit', 'Credit Note'), ('refund', 'Refund'), ('reject', 'Not Accepted')], tracking=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount = fields.Monetary('Approved Amount')
    visit_cost = fields.Monetary('Visit and Freight Cost')
    total_cost = fields.Monetary(compute='_compute_total', store=True)
    user_id = fields.Many2one('res.users', 'Handled By', default=lambda self: self.env.user)
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    credit_id = fields.Many2one('account.move', 'Credit Note', readonly=True, copy=False)
    replacement_id = fields.Many2one('sale.order', 'Replacement Order', readonly=True, copy=False)
    ncr_ids = fields.One2many('ceramic.nonconformity', 'complaint_id', 'Failure Reports')
    kiln_run_id = fields.Many2one(related='lot_id.ceramic_kiln_run_id', string='Kiln Run')
    lot_shift_id = fields.Many2one(related='lot_id.ceramic_shift_id', string='Production Shift')
    lot_date = fields.Date(related='lot_id.ceramic_production_date', string='Produced On')
    state = fields.Selection([
        ('draft', 'New'), ('inspection', 'Inspection'), ('decision', 'Decision'), ('approved', 'Approved'),
        ('rejected', 'Not Accepted'), ('settled', 'Settled')], default='draft', tracking=True)

    @api.depends('lot_id')
    def _compute_product(self):
        for record in self:
            record.product_id = record.lot_id.product_id or record.product_id

    @api.depends('amount', 'visit_cost')
    def _compute_total(self):
        for record in self:
            record.total_cost = record.amount + record.visit_cost

    def action_inspect(self):
        self._ceramic_expect('draft')
        self.state = 'inspection'

    def action_to_decision(self):
        self._ceramic_expect('inspection')
        for record in self:
            if not record.opinion:
                raise UserError(self.env._("Write the technical opinion first."))
        self.state = 'decision'

    def action_approve(self):
        self._ceramic_expect('decision')
        for record in self:
            if not record.decision:
                raise UserError(self.env._("Select a decision."))
            record._ceramic_check_approver(record.user_id)
            record.approved_by_id = self.env.uid
            record.state = 'rejected' if record.decision == 'reject' else 'approved'

    def action_settle(self):
        """Create the replacement order or credit note, and a failure report."""
        self._ceramic_expect('approved')
        for record in self:
            if record.decision == 'replace':
                record.replacement_id = self.env['sale.order'].sudo().create({
                    'partner_id': record.partner_id.id, 'company_id': record.company_id.id, 'origin': record.name,
                    'ceramic_complaint_id': record.id, 'order_line': [Command.create({
                        'product_id': record.product_id.id, 'product_uom_qty': record.quantity or 1, 'price_unit': 0.0,
                        'ceramic_shade_id': record.lot_id.ceramic_shade_id.id})]})
            else:
                taxes = record.sudo().invoice_id.invoice_line_ids.filtered(lambda l: l.product_id == record.product_id)[:1].tax_ids
                record.credit_id = self.env['account.move'].sudo().with_company(record.company_id).create({
                    'move_type': 'out_refund', 'partner_id': record.partner_id.id, 'company_id': record.company_id.id,
                    'invoice_origin': record.name, 'reversed_entry_id': record.invoice_id.id,
                    'invoice_line_ids': [Command.create({
                        'name': self.env._("Complaint %(name)s", name=record.name), 'quantity': 1,
                        'price_unit': record.amount, 'tax_ids': [Command.set(taxes.ids)]})]})
            if not record.ncr_ids:
                self.env['ceramic.nonconformity'].sudo().create({
                    'complaint_id': record.id, 'product_id': record.product_id.id, 'lot_id': record.lot_id.id,
                    'company_id': record.company_id.id, 'description': record.description})
            record.state = 'settled'

    def action_open_lot(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'stock.lot', 'res_id': self.lot_id.id, 'view_mode': 'form'}


class CeramicIncident(models.Model):
    _name = 'ceramic.incident'
    _description = 'Safety Record'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SAF'
    _order = 'date desc'

    date = fields.Datetime(default=fields.Datetime.now, required=True)
    kind = fields.Selection([
        ('accident', 'Accident'), ('near', 'Near Miss'), ('permit', 'Work Permit'), ('dust', 'Dust Check'),
        ('gear', 'Safety Gear Check'), ('emission', 'Emission Check')], required=True, default='near')
    place = fields.Char(required=True)
    person = fields.Char('Person Involved')
    lost_days = fields.Integer()
    measured = fields.Float('Measured Value')
    allowed = fields.Float('Allowed Value')
    over_limit = fields.Boolean(compute='_compute_over', store=True)
    description = fields.Text(required=True)
    action_taken = fields.Text()
    owner_id = fields.Many2one('res.users', 'Responsible')
    state = fields.Selection([('draft', 'Open'), ('done', 'Closed')], default='draft', tracking=True)

    @api.depends('measured', 'allowed')
    def _compute_over(self):
        for record in self:
            record.over_limit = bool(record.allowed) and record.measured > record.allowed

    def action_close(self):
        self._ceramic_expect('draft')
        if any(not record.action_taken for record in self):
            raise UserError(self.env._("Write the action taken."))
        self.state = 'done'
