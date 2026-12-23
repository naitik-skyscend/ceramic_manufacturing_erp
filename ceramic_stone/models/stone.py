from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

FINISHES = [('raw', 'Sawn'), ('polished', 'Polished'), ('honed', 'Honed'), ('leather', 'Leather'), ('flamed', 'Flamed')]


class StockLot(models.Model):
    _inherit = 'stock.lot'

    stone_block_id = fields.Many2one('ceramic.stone.block', 'Block', index='btree_not_null')
    stone_cut_from_id = fields.Many2one('stock.lot', 'Cut From Slab')
    stone_bundle = fields.Char('Bundle')
    stone_sequence = fields.Integer('Cutting Order')
    stone_length = fields.Float('Length (mm)')
    stone_width = fields.Float('Width (mm)')
    stone_thickness = fields.Float('Thickness (mm)')
    stone_gross_area = fields.Float('Gross Area (m²)', digits=(16, 3))
    stone_net_area = fields.Float('Usable Area (m²)', digits=(16, 3))
    stone_finish = fields.Selection(FINISHES, 'Finish')
    stone_photo = fields.Image('Photo', max_width=1024, max_height=1024)
    stone_hold_partner_id = fields.Many2one('res.partner', 'Held For', tracking=True)
    stone_hold_until = fields.Date('Held Until')

    def _stone_held_for_other(self, partner):
        today = fields.Date.context_today(self)
        return self.filtered(lambda l: l.stone_hold_partner_id and (l.stone_hold_until or today) >= today
                             and l.stone_hold_partner_id.commercial_partner_id != partner.commercial_partner_id)

    def action_stone_hold(self):
        for lot in self:
            if not lot.stone_hold_partner_id:
                raise UserError(self.env._("Select the customer first."))
            lot.stone_hold_until = lot.stone_hold_until or fields.Date.context_today(self) + timedelta(days=self.env.company.ceramic_hold_days)

    def action_stone_release(self):
        self.write({'stone_hold_partner_id': False, 'stone_hold_until': False})


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.onchange('ceramic_lot_ids')
    def _onchange_stone_lots(self):
        """Quantity of chosen slabs is their real usable area."""
        if self.product_id.ceramic_segment == 'stone' and self.ceramic_lot_ids:
            self.product_uom_qty = sum(self.ceramic_lot_ids.mapped('stone_net_area'))


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        for order in self:
            held = order.order_line.ceramic_lot_ids._stone_held_for_other(order.partner_id)
            if held:
                raise UserError(self.env._("Slab %(slab)s is held for %(customer)s.", slab=held[0].name, customer=held[0].sudo().stone_hold_partner_id.name))
        return super().action_confirm()


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _ceramic_reserve_domain(self):
        domain = super()._ceramic_reserve_domain()
        if self.product_id.ceramic_segment == 'stone':
            today = fields.Date.context_today(self)
            partner = self.sale_line_id.order_id.partner_id.commercial_partner_id
            domain = domain + ['|', '|', '|', ('lot_id', '=', False), ('lot_id.stone_hold_partner_id', '=', False), ('lot_id.stone_hold_until', '<', today),
                               ('lot_id.stone_hold_partner_id', 'child_of', partner.ids or [0])]
        return domain


class CeramicStoneBlock(models.Model):
    _name = 'ceramic.stone.block'
    _description = 'Stone Block'
    _inherit = 'ceramic.stock.document'
    _ceramic_prefix = 'BLK'
    _order = 'id desc'

    product_id = fields.Many2one('product.product', 'Block Product', required=True, domain="[('ceramic_segment', '=', 'stone'), ('ceramic_is_raw', '=', True)]")
    partner_id = fields.Many2one('res.partner', 'Vendor')
    quarry = fields.Char()
    colour = fields.Char()
    date = fields.Date('Received On', default=fields.Date.context_today, required=True)
    location_id = fields.Many2one('stock.location', 'Yard', required=True, domain="[('usage', '=', 'internal')]")
    length = fields.Float('Length (m)', digits=(16, 3), required=True)
    width = fields.Float('Width (m)', digits=(16, 3), required=True)
    height = fields.Float('Height (m)', digits=(16, 3), required=True)
    allowance = fields.Float('Trimming Allowance (%)', default=5, help="Part of the block that cannot be used.")
    gross_volume = fields.Float('Gross Volume (m³)', compute='_compute_volume', store=True, digits=(16, 3))
    net_volume = fields.Float('Usable Volume (m³)', compute='_compute_volume', store=True, digits=(16, 3))
    weight = fields.Float('Weight (t)', digits=(16, 3), required=True)
    price_tonne = fields.Float('Price per Tonne', groups='ceramic_base.group_cost,ceramic_base.group_purchase_user')
    cost = fields.Float('Block Cost', compute='_compute_cost', store=True, groups='ceramic_base.group_cost,ceramic_base.group_purchase_user')
    cracks = fields.Text('Cracks and Marks')
    photo = fields.Image(max_width=1024, max_height=1024)
    lot_id = fields.Many2one('stock.lot', 'Lot', readonly=True, copy=False)
    cutting_ids = fields.One2many('ceramic.stone.cutting', 'block_id', 'Cutting')
    slab_ids = fields.One2many('stock.lot', 'stone_block_id', 'Slabs')
    slab_count = fields.Integer(compute='_compute_result')
    slab_area = fields.Float('Slab Area (m²)', compute='_compute_result')
    yield_volume = fields.Float('m² per m³', compute='_compute_result')
    yield_tonne = fields.Float('m² per Tonne', compute='_compute_result')
    sold_value = fields.Float('Sold Value', compute='_compute_result', groups='ceramic_base.group_cost')
    profit = fields.Float('Profit so Far', compute='_compute_result', groups='ceramic_base.group_cost')
    state = fields.Selection([('draft', 'New'), ('stock', 'In Yard'), ('cutting', 'Cutting'), ('done', 'Cut'), ('cancel', 'Cancelled')], default='draft', tracking=True)

    @api.depends('length', 'width', 'height', 'allowance')
    def _compute_volume(self):
        for block in self:
            block.gross_volume = block.length * block.width * block.height
            block.net_volume = block.gross_volume * (1 - block.allowance / 100)

    @api.depends('weight', 'price_tonne')
    def _compute_cost(self):
        for block in self:
            block.cost = block.weight * block.price_tonne

    def _compute_result(self):
        for block in self:
            slabs = block.sudo().slab_ids  # includes cut sizes and leftovers
            sawn = slabs.filtered(lambda l: not l.stone_cut_from_id)
            block.slab_count = len(sawn)
            block.slab_area = sum(sawn.mapped('stone_net_area'))
            block.yield_volume = block.slab_area / block.gross_volume if block.gross_volume else 0.0
            block.yield_tonne = block.slab_area / block.weight if block.weight else 0.0
            sold = 0.0
            for line in self.env['stock.move.line'].sudo().search([('lot_id', 'in', slabs.ids), ('state', '=', 'done'), ('location_dest_id.usage', '=', 'customer')]):
                sale = line.move_id.sale_line_id
                price = sale.price_unit * (1 - sale.discount / 100)
                sold += line.quantity * sale.currency_id._convert(price, block.company_id.currency_id, block.company_id, line.date.date())
            block.sold_value = sold
            block.profit = sold - block.sudo().cost - sum(block.sudo().cutting_ids.mapped('process_cost'))

    def action_receive(self):
        """Put the block in stock as one numbered lot, measured in tonnes."""
        self._ceramic_expect('draft')
        for block in self:
            lot = self.env['stock.lot'].sudo().create({'name': block.name, 'product_id': block.product_id.id, 'company_id': block.company_id.id, 'ceramic_source': block.quarry})
            supplier = self.env.ref('stock.stock_location_suppliers')
            block._ceramic_post_move(block.product_id, block.weight, supplier, block.location_id, lot, {'price_unit': block.sudo().price_tonne})
            block.write({'lot_id': lot.id, 'state': 'stock'})

    def action_cancel(self):
        self._ceramic_expect('draft')
        self.state = 'cancel'

    def action_view_slabs(self):
        action = self.env['ir.actions.act_window']._for_xml_id('ceramic_stone.action_stone_slabs')
        action['domain'] = [('stone_block_id', 'in', self.ids)]
        return action


class CeramicStoneCutting(models.Model):
    _name = 'ceramic.stone.cutting'
    _description = 'Block Cutting'
    _inherit = 'ceramic.stock.document'
    _ceramic_prefix = 'CUT'
    _order = 'id desc'

    block_id = fields.Many2one('ceramic.stone.block', 'Block', required=True, domain="[('state', '=', 'stock')]")
    slab_product_id = fields.Many2one('product.product', 'Slab Product', required=True, domain="[('ceramic_segment', '=', 'stone'), ('ceramic_is_raw', '=', False)]")
    workcenter_id = fields.Many2one('mrp.workcenter', 'Cutting Machine', domain="[('ceramic_kind', '=', 'cutting')]")
    date = fields.Date(default=fields.Date.context_today, required=True)
    hours = fields.Float('Machine Hours')
    tool_ids = fields.Many2many('ceramic.tool', string='Blades and Heads', domain="[('kind', 'in', ('blade', 'head'))]")
    thickness = fields.Float('Slab Thickness (mm)', default=18, required=True)
    slab_qty = fields.Integer('Number of Slabs', default=10)
    length = fields.Float('Usual Length (mm)', default=2700)
    width = fields.Float('Usual Width (mm)', default=1600)
    finish = fields.Selection(FINISHES, default='polished', required=True)
    resin = fields.Boolean('Resin Applied', default=True)
    netting = fields.Boolean('Net Applied', default=True)
    bundle_size = fields.Integer('Slabs per Bundle', default=6)
    process_cost = fields.Float('Processing Cost', groups='ceramic_base.group_cost,ceramic_base.group_operator', help="Cutting, resin, polishing and labour for this block.")
    slurry_tonnes = fields.Float('Slurry Disposed (t)')
    line_ids = fields.One2many('ceramic.stone.cutting.line', 'cutting_id', 'Slabs', copy=True)
    total_area = fields.Float('Usable Area (m²)', compute='_compute_total', store=True)
    dest_id = fields.Many2one('stock.location', 'Store Slabs In', required=True, domain="[('usage', '=', 'internal')]")
    state = fields.Selection([('draft', 'Draft'), ('cutting', 'Cutting'), ('done', 'Done')], default='draft', tracking=True)

    @api.depends('line_ids.net_area')
    def _compute_total(self):
        for record in self:
            record.total_area = sum(record.line_ids.mapped('net_area'))

    def action_start(self):
        self._ceramic_expect('draft')
        self.sudo().block_id._ceramic_expect('stock')
        self.sudo().block_id.state = 'cutting'
        self.state = 'cutting'

    def action_fill(self):
        """Create slab lines of the usual size. Each slab is then measured and corrected."""
        self._ceramic_expect('cutting')
        for record in self:
            record.line_ids = [Command.clear()] + [Command.create({
                'sequence': n + 1, 'length': record.length, 'width': record.width, 'usable_pct': 97, 'grade': 'premium'}) for n in range(record.slab_qty)]

    def action_done(self):
        """Consume the block and create one numbered lot per slab. Cost is shared by usable area."""
        self._ceramic_expect('cutting')
        for record in self:
            if not record.line_ids:
                raise UserError(self.env._("Enter the slabs."))
            block = record.sudo().block_id
            slab_product, company = record.slab_product_id, record.company_id
            block_product = block.product_id.sudo().with_company(company)
            production = slab_product.with_company(company).property_stock_production
            quant = block.lot_id.quant_ids.filtered(lambda q: q.location_id.usage == 'internal' and q.quantity > 0)[:1]
            used = record._ceramic_post_move(block_product, quant.quantity, quant.location_id, production, block.lot_id)
            cost = (abs(used.value) + record.sudo().process_cost) / record.total_area if record.total_area else 0.0
            for line in record.line_ids:
                bundle = f"{block.name}-B{(line.sequence - 1) // max(record.bundle_size, 1) + 1}"
                product = slab_product._ceramic_grade_variant(line.grade) or slab_product
                line.lot_id = self.env['stock.lot'].sudo().create({
                    'name': f"{block.name}-{line.sequence:02d}", 'product_id': product.id, 'company_id': company.id, 'stone_block_id': block.id, 'stone_bundle': bundle,
                    'stone_sequence': line.sequence, 'stone_length': line.length, 'stone_width': line.width, 'stone_thickness': record.thickness, 'stone_gross_area': line.gross_area,
                    'stone_net_area': line.net_area, 'stone_finish': record.finish, 'stone_photo': line.photo or block.photo, 'ceramic_production_date': record.date,
                    'ceramic_source': block.quarry, 'ceramic_line_id': record.workcenter_id.id})
                record._ceramic_post_move(product, line.net_area, production, record.dest_id, line.lot_id, {'price_unit': cost})
            record.tool_ids._ceramic_use(record.total_area, record)
            if record.slurry_tonnes:
                self.env['ceramic.waste.log'].sudo().create({'kind': 'sludge', 'quantity': record.slurry_tonnes, 'treatment': 'disposal', 'company_id': company.id, 'note': record.name})
            block.state = 'done'
            record.state = 'done'


class CeramicStoneCuttingLine(models.Model):
    _name = 'ceramic.stone.cutting.line'
    _description = 'Slab Line'
    _order = 'sequence, id'

    cutting_id = fields.Many2one('ceramic.stone.cutting', required=True, ondelete='cascade')
    sequence = fields.Integer('Slab Number', required=True)
    length = fields.Float('Length (mm)', required=True)
    width = fields.Float('Width (mm)', required=True)
    usable_pct = fields.Float('Usable (%)', default=100)
    gross_area = fields.Float('Gross (m²)', compute='_compute_area', store=True, digits=(16, 3))
    net_area = fields.Float('Usable (m²)', compute='_compute_area', store=True, digits=(16, 2))
    grade = fields.Selection([('premium', 'Premium'), ('standard', 'Standard'), ('commercial', 'Commercial')], default='premium', required=True)
    photo = fields.Image(max_width=1024, max_height=1024)
    lot_id = fields.Many2one('stock.lot', 'Slab', readonly=True, copy=False)

    @api.depends('length', 'width', 'usable_pct')
    def _compute_area(self):
        for line in self:
            line.gross_area = line.length * line.width / 1_000_000
            line.net_area = round(line.gross_area * line.usable_pct / 100, 2)

    @api.constrains('usable_pct')
    def _check_usable(self):
        if any(not 0 < line.usable_pct <= 100 for line in self):
            raise ValidationError(self.env._("Usable share must be between 0 and 100."))


class CeramicStoneSizing(models.Model):
    _name = 'ceramic.stone.sizing'
    _description = 'Cut to Size'
    _inherit = 'ceramic.stock.document'
    _ceramic_prefix = 'CTS'
    _order = 'id desc'

    order_id = fields.Many2one('sale.order', 'Sales Order')
    slab_id = fields.Many2one('stock.lot', 'Slab', required=True, domain="[('stone_block_id', '!=', False), ('product_qty', '>', 0)]")
    slab_area = fields.Float(related='slab_id.stone_net_area', string='Slab Area (m²)')
    product_id = fields.Many2one('product.product', 'Cut-size Product', required=True, domain="[('ceramic_segment', '=', 'stone'), ('ceramic_is_raw', '=', False)]")
    location_id = fields.Many2one('stock.location', required=True, domain="[('usage', '=', 'internal')]")
    line_ids = fields.One2many('ceramic.stone.sizing.line', 'sizing_id', 'Size List', copy=True)
    cut_area = fields.Float('Cut Area (m²)', compute='_compute_area', store=True)
    leftover_length = fields.Float('Leftover Length (mm)')
    leftover_width = fields.Float('Leftover Width (mm)')
    leftover_area = fields.Float('Leftover Area (m²)', compute='_compute_area', store=True)
    waste_pct = fields.Float('Waste (%)', compute='_compute_area', store=True)
    leftover_id = fields.Many2one('stock.lot', 'Leftover Slab', readonly=True, copy=False)
    cut_lot_id = fields.Many2one('stock.lot', 'Cut-size Lot', readonly=True, copy=False)
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft', tracking=True)

    @api.depends('line_ids.area', 'leftover_length', 'leftover_width', 'slab_id')
    def _compute_area(self):
        for record in self:
            record.cut_area = round(sum(record.line_ids.mapped('area')), 2)
            record.leftover_area = round(record.leftover_length * record.leftover_width / 1_000_000, 2)
            total = record.slab_id.stone_net_area
            record.waste_pct = (total - record.cut_area - record.leftover_area) / total * 100 if total else 0.0

    def action_done(self):
        self._ceramic_expect('draft')
        for record in self:
            slab = record.sudo().slab_id
            if record.cut_area <= 0 or record.cut_area + record.leftover_area > slab.stone_net_area + 0.001:
                raise UserError(self.env._("Cut pieces and leftover must fit in the slab area of %s m².", slab.stone_net_area))
            production = record.product_id.with_company(record.company_id).property_stock_production
            quant = slab.quant_ids.filtered(lambda q: q.location_id.usage == 'internal' and q.quantity > 0)[:1]
            used = record._ceramic_post_move(slab.product_id, quant.quantity, quant.location_id, production, slab)
            cost = abs(used.value) / (record.cut_area + record.leftover_area)
            record.cut_lot_id = self.env['stock.lot'].sudo().create({'name': record.name, 'product_id': record.product_id.id, 'company_id': record.company_id.id, 'stone_block_id': slab.stone_block_id.id, 'stone_cut_from_id': slab.id,
                                                                     'stone_net_area': record.cut_area, 'stone_finish': slab.stone_finish, 'stone_thickness': slab.stone_thickness})
            record._ceramic_post_move(record.product_id, record.cut_area, production, record.location_id, record.cut_lot_id, {'price_unit': cost})
            if record.leftover_area:
                record.leftover_id = slab.copy({'name': f"{slab.name}-L", 'stone_cut_from_id': slab.id, 'stone_length': record.leftover_length, 'stone_width': record.leftover_width, 'stone_gross_area': record.leftover_area,
                                                'stone_net_area': record.leftover_area, 'stone_hold_partner_id': False, 'stone_hold_until': False, 'ceramic_quality': 'accepted'})
                record._ceramic_post_move(slab.product_id, record.leftover_area, production, record.location_id, record.leftover_id, {'price_unit': cost})
            record.state = 'done'


class CeramicStoneSizingLine(models.Model):
    _name = 'ceramic.stone.sizing.line'
    _description = 'Size List Line'

    sizing_id = fields.Many2one('ceramic.stone.sizing', required=True, ondelete='cascade')
    name = fields.Char('Piece', required=True)
    length = fields.Float('Length (mm)', required=True)
    width = fields.Float('Width (mm)', required=True)
    quantity = fields.Integer(default=1, required=True)
    edge = fields.Char('Edge Work')
    area = fields.Float('Area (m²)', compute='_compute_area', store=True, digits=(16, 3))

    @api.depends('length', 'width', 'quantity')
    def _compute_area(self):
        for line in self:
            line.area = line.length * line.width * line.quantity / 1_000_000
