import math
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .common import SEGMENTS, SQFT_PER_SQM


class ResPartner(models.Model):
    _inherit = 'res.partner'

    ceramic_type = fields.Selection([
        ('dealer', 'Dealer'), ('subdealer', 'Sub-dealer'), ('distributor', 'Distributor'), ('builder', 'Builder'),
        ('architect', 'Architect'), ('government', 'Government'), ('retail', 'Retail'), ('exporter', 'Export Buyer'),
        ('brand', 'Contract Brand Buyer'), ('transporter', 'Transporter'), ('contractor', 'Labour Contractor')],
        'Ceramic Role', index=True)
    ceramic_territory = fields.Char('Territory')
    ceramic_transporter_id = fields.Many2one('res.partner', 'Usual Transporter')
    ceramic_parent_dealer_id = fields.Many2one('res.partner', 'Main Dealer')
    ceramic_overdue_days = fields.Integer('Overdue Days Allowed', help="Leave zero to use the company setting.")
    ceramic_small_lots = fields.Boolean('Accepts Small Lots', help="Can be offered leftover shades.")
    ceramic_last_order = fields.Date('Last Order', compute='_compute_ceramic_last_order', search='_search_ceramic_last_order')

    def _compute_ceramic_last_order(self):
        data = dict(self.env['sale.order'].sudo()._read_group(
            [('partner_id', 'in', self.ids), ('state', '=', 'sale')], ['partner_id'], ['date_order:max']))
        for partner in self:
            partner.ceramic_last_order = data.get(partner)

    def _search_ceramic_last_order(self, operator, value):
        """Supports "last order before a date", used to find silent dealers."""
        if operator not in ('<', '<='):
            return NotImplemented
        recent = self.env['sale.order'].sudo()._read_group(
            [('state', '=', 'sale'), ('date_order', '>=', value)], ['partner_id'])
        return [('id', 'not in', [partner.id for (partner,) in recent])]

    def _ceramic_overdue(self, company):
        """Return (overdue amount, oldest overdue days) of a customer."""
        self.ensure_one()
        today = fields.Date.context_today(self)
        lines = self.env['account.move.line'].sudo().search([
            ('partner_id', 'child_of', self.commercial_partner_id.id), ('company_id', '=', company.id),
            ('account_id.account_type', '=', 'asset_receivable'), ('parent_state', '=', 'posted'),
            ('reconciled', '=', False), ('amount_residual', '>', 0), ('date_maturity', '<', today)])
        days = max(((today - line.date_maturity).days for line in lines), default=0)
        return sum(lines.mapped('amount_residual')), days


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    ceramic_source = fields.Selection([
        ('expo', 'Expo'), ('dealer', 'Dealer'), ('website', 'Website'), ('phone', 'Phone'),
        ('architect', 'Architect'), ('visit', 'Field Visit')], 'Enquiry Source', index=True)
    ceramic_expo_name = fields.Char('Expo Name')
    ceramic_segment = fields.Selection(SEGMENTS, 'Interested In')
    ceramic_design_ids = fields.Many2many('ceramic.design', string='Designs Liked')
    ceramic_quantity = fields.Float('Expected Quantity (m²)')
    ceramic_next_step = fields.Char('Next Step')
    ceramic_site = fields.Char('Project Site')
    ceramic_architect_id = fields.Many2one('res.partner', 'Architect or Consultant')
    ceramic_competitor = fields.Char('Competitor')
    ceramic_phase_note = fields.Text('Delivery Phases')


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    ceramic_approval = fields.Selection([
        ('none', 'Not Needed'), ('waiting', 'Waiting Approval'), ('approved', 'Approved'), ('rejected', 'Rejected')],
        'Approval', default='none', copy=False, tracking=True)
    ceramic_approval_reason = fields.Text('Approval Reason', copy=False, readonly=True)
    ceramic_approval_total = fields.Monetary('Approved Amount', copy=False, readonly=True)
    ceramic_requested_by_id = fields.Many2one('res.users', 'Requested By', copy=False, readonly=True)
    ceramic_approved_by_id = fields.Many2one('res.users', 'Approved By', copy=False, readonly=True)
    ceramic_approval_date = fields.Datetime('Decision Date', copy=False, readonly=True)
    ceramic_hold_until = fields.Date('Hold Stock Until', copy=False)
    ceramic_freight_type = fields.Selection([
        ('paid', 'Paid'), ('topay', 'To Pay'), ('included', 'Included in Rate'), ('extra', 'Charged Extra')],
        'Freight', default='topay')
    ceramic_transporter_id = fields.Many2one('res.partner', 'Transporter')
    ceramic_agent_id = fields.Many2one('res.partner', 'Agent or Architect')
    ceramic_commission_pct = fields.Float('Commission (%)')
    ceramic_area = fields.Float('Total Area (m²)', compute='_compute_ceramic_totals', store=True)
    ceramic_boxes = fields.Float('Total Boxes', compute='_compute_ceramic_totals', store=True)
    ceramic_weight = fields.Float('Total Weight (kg)', compute='_compute_ceramic_totals', store=True)
    ceramic_segment = fields.Selection(SEGMENTS, compute='_compute_ceramic_totals', store=True)
    ceramic_complaint_id = fields.Many2one('ceramic.complaint', 'Replacement For', copy=False)

    @api.depends('order_line.product_uom_qty', 'order_line.product_id')
    def _compute_ceramic_totals(self):
        for order in self:
            lines = order.order_line.filtered(lambda l: l.product_id and not l.display_type)
            order.ceramic_area = sum(lines.mapped('ceramic_area'))
            order.ceramic_boxes = sum(l.product_uom_qty for l in lines if l.product_id.ceramic_area_per_box)
            order.ceramic_weight = sum(lines.mapped('ceramic_weight'))
            order.ceramic_segment = next((l.product_id.ceramic_segment for l in lines if l.product_id.ceramic_segment), False)

    @api.onchange('partner_id')
    def _onchange_ceramic_partner(self):
        if self.partner_id.ceramic_transporter_id:
            self.ceramic_transporter_id = self.partner_id.ceramic_transporter_id

    def _ceramic_approval_reasons(self):
        """List the limits this order crosses."""
        self.ensure_one()
        order, company = self.sudo(), self.company_id
        partner = order.partner_id.commercial_partner_id.with_company(company)
        reasons = []
        if partner.use_partner_credit_limit and partner.credit_limit:
            open_orders = self.env['sale.order'].sudo().search([
                ('partner_id', 'child_of', partner.id), ('company_id', '=', company.id),
                ('state', '=', 'sale'), ('id', '!=', order.id)])
            used = partner.credit + sum(o.currency_id._convert(
                o.amount_to_invoice, company.currency_id, company, fields.Date.today()) for o in open_orders)
            total = order.currency_id._convert(order.amount_total, company.currency_id, company, fields.Date.today())
            if used + total > partner.credit_limit:
                reasons.append(self.env._(
                    "Credit limit %(limit)s is crossed: %(used)s already used, this order is %(total)s.",
                    limit=f"{partner.credit_limit:,.2f}", used=f"{used:,.2f}", total=f"{total:,.2f}"))
        amount, days = partner._ceramic_overdue(company)
        allowed = partner.ceramic_overdue_days or company.ceramic_overdue_days
        if days > allowed:
            reasons.append(self.env._(
                "%(amount)s is overdue. The oldest bill is %(days)s days late and %(allowed)s are allowed.",
                amount=f"{amount:,.2f}", days=days, allowed=allowed))
        high = order.order_line.filtered(lambda l: l.discount > company.ceramic_discount_limit)
        if high:
            reasons.append(self.env._(
                "Discount of %(discount)s%% is above the limit of %(limit)s%%.",
                discount=f"{max(high.mapped('discount')):g}", limit=f"{company.ceramic_discount_limit:g}"))
        return reasons

    def action_confirm(self):
        ready = self.env['sale.order']
        for order in self:
            if not order.order_line.product_id.filtered('ceramic_segment'):
                ready |= order
                continue
            discontinued = order.order_line.filtered(
                lambda l: l.product_id.ceramic_design_id.state == 'discontinued' and l.product_id.free_qty < l.product_uom_qty)
            if discontinued:
                raise UserError(self.env._(
                    "%s is discontinued and there is not enough stock.", discontinued[0].product_id.display_name))
            reasons = order._ceramic_approval_reasons()
            # An approval covers only the amount that was approved.
            approved = order.ceramic_approval == 'approved' \
                and order.currency_id.compare_amounts(order.amount_total, order.ceramic_approval_total) <= 0
            if reasons and not approved:
                order._ceramic_request_approval(reasons)
            else:
                ready |= order
        res = super(SaleOrder, ready).action_confirm() if ready else True
        for order in ready:
            if not order.ceramic_hold_until and order.order_line.ceramic_lot_ids:
                order.ceramic_hold_until = fields.Date.context_today(self) + timedelta(days=order.company_id.ceramic_hold_days)
        waiting = self - ready
        if waiting:
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {
                    'title': self.env._("Approval needed"), 'type': 'warning', 'sticky': True,
                    'message': '\n'.join(waiting.mapped('ceramic_approval_reason')),
                    'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
                },
            }
        return res

    def _ceramic_request_approval(self, reasons):
        self.ensure_one()
        self.sudo().write({
            'ceramic_approval': 'waiting', 'ceramic_approval_reason': '\n'.join(reasons),
            'ceramic_requested_by_id': self.env.uid, 'ceramic_approved_by_id': False})
        group = self.env.ref('ceramic_base.group_sales_manager')
        manager = group.sudo().user_ids.filtered(lambda u: self.company_id in u.company_ids and u != self.env.user)[:1]
        if manager:
            self.activity_schedule('mail.mail_activity_data_todo', user_id=manager.id, summary=self.env._("Approve this order"))

    def _ceramic_decide(self, decision):
        if not self.env.user.has_group('ceramic_base.group_sales_manager') \
                and not self.env.user.has_group('ceramic_base.group_finance_manager'):
            raise UserError(self.env._("Only a Sales Manager or Finance Manager can decide this."))
        for order in self:
            if order.ceramic_approval != 'waiting':
                raise UserError(self.env._("%s is not waiting for approval.", order.name))
            if order.ceramic_requested_by_id == self.env.user and not order.company_id.ceramic_allow_self_approval:
                raise UserError(self.env._("You requested this approval, so another authorised user must decide."))
            order.sudo().write({
                'ceramic_approval': decision, 'ceramic_approved_by_id': self.env.uid,
                'ceramic_approval_total': order.amount_total, 'ceramic_approval_date': fields.Datetime.now()})
            order.activity_unlink(['mail.mail_activity_data_todo'])

    def action_ceramic_approve(self):
        self._ceramic_decide('approved')

    def action_ceramic_reject(self):
        self._ceramic_decide('rejected')

    @api.model
    def _cron_ceramic_release_holds(self):
        """Release stock held for orders whose hold date has passed."""
        orders = self.search([('state', '=', 'sale'), ('ceramic_hold_until', '<', fields.Date.context_today(self))])
        for order in orders:
            pickings = order.picking_ids.filtered(
                lambda p: p.state in ('assigned', 'confirmed') and not p.ceramic_gate_pass_id)
            if pickings:
                pickings.do_unreserve()
                order.message_post(body=self.env._("The stock hold has ended, so reserved stock was released."))
            order.ceramic_hold_until = False


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    ceramic_segment = fields.Selection(related='product_id.ceramic_segment')
    ceramic_area_needed = fields.Float('Needed Area (m²)', help="Rounded up to full boxes.")
    ceramic_wastage = fields.Float('Wastage (%)')
    ceramic_area = fields.Float('Area (m²)', compute='_compute_ceramic_measure', store=True)
    ceramic_sqft = fields.Float('Area (sq ft)', compute='_compute_ceramic_measure', store=True)
    ceramic_pieces = fields.Float('Pieces', compute='_compute_ceramic_measure', store=True)
    ceramic_weight = fields.Float('Weight (kg)', compute='_compute_ceramic_measure', store=True)
    ceramic_basis = fields.Selection([
        ('unit', 'Stock Unit'), ('sqm', 'm²'), ('sqft', 'sq ft'), ('piece', 'Piece')], 'Rate Per', default='unit')
    ceramic_basis_price = fields.Float('Rate per Unit Chosen')
    ceramic_shade_id = fields.Many2one('ceramic.shade', 'Shade')
    ceramic_caliber_id = fields.Many2one('ceramic.caliber', 'Caliber')
    ceramic_lot_ids = fields.Many2many(
        'stock.lot', string='Chosen Lots', domain="[('product_id', '=', product_id)]",
        help="Use this to reserve an exact lot, slab or bundle.")
    ceramic_mix_allowed = fields.Boolean('Mixed Shades Agreed')
    ceramic_mix_consent = fields.Char('Customer Consent', help="Who agreed, when and how, for example email of 12 May.")
    ceramic_free = fields.Float('Free Stock', compute='_compute_ceramic_free')
    ceramic_box_brand_id = fields.Many2one('ceramic.collection', 'Box Brand')

    @api.depends('product_uom_qty', 'product_uom_id', 'product_id.ceramic_area_per_box', 'product_id.weight')
    def _compute_ceramic_measure(self):
        for line in self:
            product = line.product_id
            qty = line.product_uom_id._compute_quantity(line.product_uom_qty, product.uom_id) \
                if product and line.product_uom_id else 0.0
            line.ceramic_area = qty * product.ceramic_area_per_box
            line.ceramic_sqft = line.ceramic_area * SQFT_PER_SQM
            line.ceramic_pieces = qty * product.ceramic_pieces_per_box if product.ceramic_segment else 0.0
            line.ceramic_weight = qty * product.weight

    @api.depends('product_id', 'ceramic_shade_id', 'ceramic_caliber_id')
    def _compute_ceramic_free(self):
        for line in self:
            domain = [('product_id', '=', line.product_id.id), ('location_id.usage', '=', 'internal'),
                      ('company_id', '=', line.company_id.id)]
            if line.ceramic_shade_id:
                domain.append(('ceramic_shade_id', '=', line.ceramic_shade_id.id))
            if line.ceramic_caliber_id:
                domain.append(('ceramic_caliber_id', '=', line.ceramic_caliber_id.id))
            quants = self.env['stock.quant'].sudo().search(domain) if line.product_id else self.env['stock.quant']
            line.ceramic_free = sum(quants.mapped('ceramic_free'))

    def _ceramic_boxes_for_area(self):
        self.ensure_one()
        per_box = self.product_id.ceramic_area_per_box
        if not per_box:
            return 0
        area = self.ceramic_area_needed * (1 + self.ceramic_wastage / 100)
        return math.ceil(round(area / per_box, 6))

    @api.onchange('ceramic_area_needed', 'ceramic_wastage', 'product_id')
    def _onchange_ceramic_area(self):
        if self.ceramic_area_needed and self.product_id.ceramic_area_per_box:
            self.product_uom_qty = self._ceramic_boxes_for_area()

    @api.onchange('ceramic_basis', 'ceramic_basis_price')
    def _onchange_ceramic_basis(self):
        if self.ceramic_basis != 'unit' and self.ceramic_basis_price and self.product_id:
            self.price_unit = self.product_id._ceramic_price_from_basis(self.ceramic_basis, self.ceramic_basis_price)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line, vals in zip(lines, vals_list):
            if vals.get('ceramic_area_needed') and 'product_uom_qty' not in vals and line.product_id.ceramic_area_per_box:
                line.product_uom_qty = line._ceramic_boxes_for_area()
            if vals.get('ceramic_basis_price') and 'price_unit' not in vals and line.ceramic_basis != 'unit':
                line.price_unit = line.product_id._ceramic_price_from_basis(line.ceramic_basis, line.ceramic_basis_price)
        return lines

    @api.constrains('ceramic_mix_allowed', 'ceramic_mix_consent')
    def _check_ceramic_consent(self):
        for line in self:
            if line.ceramic_mix_allowed and not (line.ceramic_mix_consent or '').strip():
                raise UserError(self.env._("Write who agreed to mixed shades and when, before allowing them."))

    def action_ceramic_shade_stock(self):
        return self.product_id.action_ceramic_shade_stock()


class CeramicSample(models.Model):
    _name = 'ceramic.sample.request'
    _description = 'Sample Request'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SMP'
    _order = 'id desc'

    partner_id = fields.Many2one('res.partner', 'Customer', required=True)
    lead_id = fields.Many2one('crm.lead', 'Enquiry')
    user_id = fields.Many2one('res.users', 'Requested By', default=lambda self: self.env.user, required=True)
    date = fields.Date(default=fields.Date.context_today, required=True)
    kind = fields.Selection([('sample', 'Sample Piece'), ('board', 'Display Board'), ('stand', 'Display Stand'),
                             ('catalogue', 'Catalogue')], required=True, default='sample')
    line_ids = fields.One2many('ceramic.sample.line', 'request_id', 'Items', copy=True)
    is_returnable = fields.Boolean('Must Come Back')
    return_date = fields.Date('Expected Return')
    returned_on = fields.Date('Returned On', readonly=True, copy=False)
    follow_up = fields.Date('Follow Up On')
    courier = fields.Char('Courier and Tracking')
    order_id = fields.Many2one('sale.order', 'Order Won')
    order_amount = fields.Monetary(related='order_id.amount_untaxed', string='Order Value')
    currency_id = fields.Many2one(related='company_id.currency_id')
    cost = fields.Monetary('Sample Cost', compute='_compute_cost', store=True)
    approved_by_id = fields.Many2one('res.users', readonly=True, copy=False)
    state = fields.Selection([
        ('draft', 'Draft'), ('submitted', 'Waiting Approval'), ('approved', 'Approved'), ('sent', 'Sent'),
        ('won', 'Order Won'), ('lost', 'No Order'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('line_ids.quantity', 'line_ids.product_id')
    def _compute_cost(self):
        for record in self:
            record.cost = sum(l.quantity * l.product_id.sudo().with_company(record.company_id).standard_price for l in record.line_ids)

    def action_submit(self):
        self._ceramic_expect('draft')
        if any(not record.line_ids for record in self):
            raise UserError(self.env._("Add at least one item."))
        self.state = 'submitted'

    def action_approve(self):
        self._ceramic_expect('submitted')
        for record in self:
            record._ceramic_check_approver(record.user_id)
        self.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_send(self):
        self._ceramic_expect('approved')
        self.state = 'sent'

    def action_returned(self):
        self.returned_on = fields.Date.context_today(self)

    def action_won(self):
        self._ceramic_expect('sent')
        if any(not record.order_id for record in self):
            raise UserError(self.env._("Select the order that was won."))
        self.state = 'won'

    def action_lost(self):
        self._ceramic_expect('sent')
        self.state = 'lost'


class CeramicSampleLine(models.Model):
    _name = 'ceramic.sample.line'
    _description = 'Sample Item'

    request_id = fields.Many2one('ceramic.sample.request', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Product', required=True)
    quantity = fields.Float(default=1.0)
    remark = fields.Char()


class CeramicSalesTarget(models.Model):
    _name = 'ceramic.sales.target'
    _description = 'Sales Target'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'TGT'
    _order = 'date_from desc'

    date_from = fields.Date('From', required=True)
    date_to = fields.Date('To', required=True)
    user_id = fields.Many2one('res.users', 'Salesperson')
    partner_id = fields.Many2one('res.partner', 'Dealer')
    segment = fields.Selection(SEGMENTS)
    currency_id = fields.Many2one(related='company_id.currency_id')
    target = fields.Monetary(required=True)
    achieved = fields.Monetary(compute='_compute_achieved')
    percent = fields.Float('Achieved (%)', compute='_compute_achieved')

    def _compute_achieved(self):
        for record in self:
            domain = [('state', '=', 'sale'), ('company_id', '=', record.company_id.id),
                      ('date_order', '>=', record.date_from), ('date_order', '<', record.date_to and record.date_to + timedelta(days=1))]
            if record.user_id:
                domain.append(('user_id', '=', record.user_id.id))
            if record.partner_id:
                domain.append(('partner_id', 'child_of', record.partner_id.id))
            if record.segment:
                domain.append(('ceramic_segment', '=', record.segment))
            orders = self.env['sale.order'].sudo().search(domain)
            record.achieved = sum(o.currency_id._convert(o.amount_untaxed, record.currency_id, record.company_id,
                                                         o.date_order.date()) for o in orders)
            record.percent = record.achieved / record.target * 100 if record.target else 0.0


class CeramicVisit(models.Model):
    _name = 'ceramic.dealer.visit'
    _description = 'Dealer Visit'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'VST'
    _order = 'date desc'

    partner_id = fields.Many2one('res.partner', 'Dealer', required=True)
    user_id = fields.Many2one('res.users', 'Salesperson', default=lambda self: self.env.user, required=True)
    date = fields.Date('Visit Date', default=fields.Date.context_today, required=True)
    purpose = fields.Selection([('order', 'Order'), ('collection', 'Collection'), ('complaint', 'Complaint'),
                                ('launch', 'New Launch'), ('general', 'General')], default='general', required=True)
    result = fields.Text()
    order_promised = fields.Float('Order Promised')
    payment_promised = fields.Float('Payment Promised')
    promise_date = fields.Date('Promised By')
    state = fields.Selection([('draft', 'Planned'), ('done', 'Completed'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    def action_done(self):
        self._ceramic_expect('draft')
        self.state = 'done'


class CeramicScheme(models.Model):
    _name = 'ceramic.scheme'
    _description = 'Dealer Scheme'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SCH'
    _order = 'date_from desc'

    title = fields.Char('Scheme Name', required=True)
    date_from = fields.Date('From', required=True)
    date_to = fields.Date('To', required=True)
    basis = fields.Selection([('amount', 'Sales Amount'), ('area', 'Quantity (m²)')], required=True, default='amount')
    segment = fields.Selection(SEGMENTS)
    partner_ids = fields.Many2many('res.partner', string='Dealers', help="Leave empty for all dealers.")
    line_ids = fields.One2many('ceramic.scheme.line', 'scheme_id', 'Slabs', copy=True)
    claim_ids = fields.One2many('ceramic.scheme.claim', 'scheme_id', 'Dealer Claims')
    state = fields.Selection([('draft', 'Draft'), ('running', 'Running'), ('closed', 'Closed')], default='draft', tracking=True)

    def action_start(self):
        self._ceramic_expect('draft')
        if any(not s.line_ids for s in self):
            raise UserError(self.env._("Add at least one slab."))
        self.state = 'running'

    def action_close(self):
        self._ceramic_expect('running')
        self.state = 'closed'

    def action_calculate(self):
        """Work out the scheme amount of each dealer from posted invoices."""
        self._ceramic_expect('running')
        for scheme in self:
            domain = [
                ('move_id.move_type', 'in', ('out_invoice', 'out_refund')), ('parent_state', '=', 'posted'),
                ('move_id.invoice_date', '>=', scheme.date_from), ('move_id.invoice_date', '<=', scheme.date_to),
                ('company_id', '=', scheme.company_id.id), ('display_type', '=', 'product'), ('product_id', '!=', False)]
            if scheme.partner_ids:
                domain.append(('partner_id', 'child_of', scheme.partner_ids.ids))
            else:
                domain.append(('partner_id.commercial_partner_id.ceramic_type', 'in', ('dealer', 'subdealer', 'distributor')))
            if scheme.segment:
                domain.append(('product_id.ceramic_segment', '=', scheme.segment))
            totals = {}
            for line in self.env['account.move.line'].sudo().search(domain):
                partner = line.partner_id.commercial_partner_id
                sign = -1 if line.move_id.move_type == 'out_refund' else 1
                amount, area = totals.get(partner, (0.0, 0.0))
                totals[partner] = (amount - line.balance, area + sign * line.quantity * line.product_id.ceramic_area_per_box)
            for partner, (amount, area) in totals.items():
                reached = amount if scheme.basis == 'amount' else area
                slab = scheme.line_ids.filtered(lambda l: l.minimum <= reached).sorted('minimum')[-1:]
                claim = scheme.claim_ids.filtered(lambda c: c.partner_id == partner)
                if claim.filtered(lambda c: c.state != 'draft'):
                    continue
                vals = {'sales_amount': amount, 'sales_area': area, 'percent': slab.percent, 'amount': amount * slab.percent / 100}
                if claim:
                    claim.write(vals)
                elif slab:
                    self.env['ceramic.scheme.claim'].create({
                        'scheme_id': scheme.id, 'partner_id': partner.id, 'company_id': scheme.company_id.id, **vals})


class CeramicSchemeLine(models.Model):
    _name = 'ceramic.scheme.line'
    _description = 'Scheme Slab'
    _order = 'minimum'

    scheme_id = fields.Many2one('ceramic.scheme', required=True, ondelete='cascade')
    minimum = fields.Float('From', required=True)
    percent = fields.Float('Benefit (%)', required=True)


class CeramicSchemeClaim(models.Model):
    _name = 'ceramic.scheme.claim'
    _description = 'Dealer Scheme Claim'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'SCL'

    scheme_id = fields.Many2one('ceramic.scheme', required=True, ondelete='cascade')
    partner_id = fields.Many2one('res.partner', 'Dealer', required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    sales_amount = fields.Monetary('Net Sales', readonly=True)
    sales_area = fields.Float('Net Area (m²)', readonly=True)
    percent = fields.Float('Benefit (%)', readonly=True)
    amount = fields.Monetary('Scheme Amount', readonly=True)
    move_id = fields.Many2one('account.move', 'Credit Note', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Calculated'), ('approved', 'Credit Note Made')], default='draft', tracking=True)

    def action_approve(self):
        self._ceramic_expect('draft')
        for claim in self:
            claim._ceramic_check_approver(claim.create_uid)
            claim.move_id = self.env['account.move'].sudo().with_company(claim.company_id).create({
                'move_type': 'out_refund', 'partner_id': claim.partner_id.id, 'company_id': claim.company_id.id,
                'invoice_origin': claim.name,
                'invoice_line_ids': [(0, 0, {
                    'name': self.env._("Scheme %(scheme)s", scheme=claim.scheme_id.title),
                    'quantity': 1, 'price_unit': claim.amount, 'tax_ids': [(5, 0, 0)]})]})
            claim.state = 'approved'


class CeramicCommission(models.Model):
    _name = 'ceramic.commission'
    _description = 'Commission Statement'
    _inherit = 'ceramic.document'
    _ceramic_prefix = 'COM'
    _order = 'date_from desc'

    partner_id = fields.Many2one('res.partner', 'Agent or Architect', required=True)
    date_from = fields.Date('From', required=True)
    date_to = fields.Date('To', required=True)
    basis = fields.Selection([('sale', 'On Invoice'), ('collection', 'On Full Payment')], default='collection', required=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    line_ids = fields.One2many('ceramic.commission.line', 'statement_id', 'Invoices')
    amount = fields.Monetary(compute='_compute_amount', store=True)
    bill_id = fields.Many2one('account.move', 'Vendor Bill', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('approved', 'Approved'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('line_ids.amount')
    def _compute_amount(self):
        for record in self:
            record.amount = sum(record.line_ids.mapped('amount'))

    def action_calculate(self):
        self._ceramic_expect('draft')
        for record in self:
            record.line_ids.unlink()
            domain = [
                ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('company_id', '=', record.company_id.id),
                ('invoice_date', '>=', record.date_from), ('invoice_date', '<=', record.date_to),
                ('line_ids.sale_line_ids.order_id.ceramic_agent_id', '=', record.partner_id.id)]
            paid_before = self.env['ceramic.commission.line'].sudo().search([
                ('statement_id.partner_id', '=', record.partner_id.id), ('statement_id.state', '!=', 'cancel')]).invoice_id
            for invoice in self.env['account.move'].sudo().search(domain) - paid_before:
                if record.basis == 'collection' and not invoice.currency_id.is_zero(invoice.amount_residual):
                    continue
                percent = max(invoice.line_ids.sale_line_ids.order_id.mapped('ceramic_commission_pct'), default=0)
                base = invoice.amount_untaxed_signed
                record.line_ids = [(0, 0, {'invoice_id': invoice.id, 'base': base, 'percent': percent, 'amount': base * percent / 100})]

    def action_approve(self):
        self._ceramic_expect('draft')
        for record in self:
            record._ceramic_check_approver(record.create_uid)
            if not record.line_ids:
                raise UserError(self.env._("Calculate the commission first."))
            record.bill_id = self.env['account.move'].sudo().with_company(record.company_id).create({
                'move_type': 'in_invoice', 'partner_id': record.partner_id.id, 'company_id': record.company_id.id,
                'invoice_origin': record.name, 'invoice_line_ids': [(0, 0, {
                    'name': self.env._("Commission %(name)s", name=record.name), 'quantity': 1,
                    'price_unit': record.amount, 'tax_ids': [(5, 0, 0)]})]})
            record.state = 'approved'


class CeramicCommissionLine(models.Model):
    _name = 'ceramic.commission.line'
    _description = 'Commission Line'

    statement_id = fields.Many2one('ceramic.commission', required=True, ondelete='cascade')
    currency_id = fields.Many2one(related='statement_id.currency_id')
    invoice_id = fields.Many2one('account.move', 'Invoice', required=True)
    base = fields.Monetary('Invoice Value')
    percent = fields.Float('%')
    amount = fields.Monetary('Commission')
