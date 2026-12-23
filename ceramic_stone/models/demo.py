import random

from odoo import Command, models
from odoo.tools.binary import BinaryBytes
from odoo.tools.misc import file_open


class CeramicDemo(models.AbstractModel):
    _inherit = 'ceramic.demo'

    def _parts(self):
        return super()._parts() + ['stone']

    def _demo_stone(self):
        self._make('wh_stone', 'stock.warehouse', name='Stone Yard', code='STN', company_id=self.env.company.id)
        stock = self._warehouse('stone').lot_stock_id
        saw = self._workcenter('gangsaw', 'Gang Saw 1', 'stone', 'cutting', 60, warehouse='stone')
        categ = self._category('stone', 'Stone')
        tax5 = self.env['account.tax'].search([('company_id', '=', self.env.company.id), ('type_tax_use', '=', 'purchase'), ('amount', '=', 5)], limit=1)
        block_product = self._make('stone_block', 'product.product', name='Raw Marble Block, White', type='consu', is_storable=True, tracking='lot', uom_id=self.env.ref('uom.product_uom_ton').id, sale_ok=False,
                                   standard_price=18000, ceramic_segment='stone', ceramic_is_raw=True, categ_id=categ.id, l10n_in_hsn_code='25151210', supplier_taxes_id=[Command.set(tax5.ids)])
        slab = self._make('stone_slab', 'product.product', name='Makrana White Slab 18 mm', type='consu', is_storable=True, tracking='lot', uom_id=self.env.ref('uom.product_uom_square_meter').id, list_price=2600, weight=49,
                          ceramic_segment='stone', categ_id=categ.id, l10n_in_hsn_code='68022110', taxes_id=[Command.set(self._tax('sgst_sale_18').ids)])
        cut = self._make('stone_cut', 'product.product', name='Makrana White, Cut to Size', type='consu', is_storable=True, tracking='lot', uom_id=self.env.ref('uom.product_uom_square_meter').id, list_price=3400, weight=49,
                         ceramic_segment='stone', categ_id=categ.id, l10n_in_hsn_code='68022110', taxes_id=[Command.set(self._tax('sgst_sale_18').ids)])
        vendor = self._make('partner_quarry', 'res.partner', name='Makrana Marble Quarry', is_company=True, country_id=self.env.ref('base.in').id, state_id=self.env.ref('base.state_in_rj').id)
        with file_open('ceramic_stone/static/description/slab.jpg', 'rb') as handle:
            photo = BinaryBytes(handle.read())
        blade = self._make('tool_blade', 'ceramic.tool', title='Gang Saw Blade Set 3', kind='blade', life_limit=2500, used=1900, cost=95000, location='Gang Saw 1', company_id=self.env.company.id)
        block = self._as(self.env['ceramic.stone.block'], 'store').sudo().create({
            'product_id': block_product.id, 'partner_id': vendor.id, 'quarry': 'Makrana Pit 7', 'colour': 'White, grey vein', 'location_id': stock.id, 'length': 2.8, 'width': 1.7, 'height': 1.2,
            'weight': 15.2, 'price_tonne': 18000, 'cracks': 'Small crack at the left corner', 'photo': photo})
        block.action_receive()
        spare = block.copy({'length': 2.6, 'width': 1.6, 'height': 1.3, 'weight': 14.4, 'cracks': False})
        spare.action_receive()
        cutting = self._as(self.env['ceramic.stone.cutting'], 'operator').create({
            'block_id': block.id, 'slab_product_id': slab.id, 'workcenter_id': saw.id, 'hours': 22, 'tool_ids': [Command.set(blade.ids)], 'slab_qty': 24, 'length': 2720, 'width': 1640,
            'process_cost': 62000, 'slurry_tonnes': 2.2, 'dest_id': stock.id})
        cutting.action_start()
        cutting.action_fill()
        pick = random.Random(7)
        for line in cutting.line_ids:
            line.write({'length': 2720 - pick.randrange(0, 90, 10), 'width': 1640 - pick.randrange(0, 60, 10), 'usable_pct': pick.choice((98, 97, 95, 92))})
        cutting.action_done()
        slabs = cutting.sudo().line_ids.lot_id
        slabs[6:9].write({'stone_hold_partner_id': self._get('partner_architect').id})
        slabs[6:9].action_stone_hold()
        chosen = slabs[:4]
        order = self._sale('stone', self._get('partner_builder'), [{'product_id': slab.id, 'product_uom_qty': sum(chosen.mapped('stone_net_area')), 'ceramic_lot_ids': [Command.set(chosen.ids)]}],
                           role='sales_manager', warehouse_id=self._warehouse('stone').id)
        self._deliver(order, 'RJ14GH2201')
        sizing = self._as(self.env['ceramic.stone.sizing'], 'operator').create({
            'slab_id': slabs[10].id, 'product_id': cut.id, 'location_id': stock.id, 'leftover_length': 1600, 'leftover_width': 700,
            'line_ids': [Command.create({'name': n, 'length': l, 'width': w, 'quantity': q, 'edge': e}) for n, l, w, q, e in (('Stair tread', 1200, 300, 5, 'Half round'), ('Window sill', 1500, 200, 2, 'Straight'))]})
        sizing.action_done()
