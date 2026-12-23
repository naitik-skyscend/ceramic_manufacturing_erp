from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .common import GRADES, SEGMENTS, SQFT_PER_SQM


class CeramicCollection(models.Model):
    _name = 'ceramic.collection'
    _description = 'Brand and Collection'
    _order = 'name'

    name = fields.Char(required=True)
    brand = fields.Char(help="Own brand, or the customer's brand for contract packing.")
    partner_id = fields.Many2one('res.partner', 'Brand Owner', help="Set this for a customer's own brand.")
    segment = fields.Selection(SEGMENTS)
    active = fields.Boolean(default=True)


class CeramicSize(models.Model):
    _name = 'ceramic.size'
    _description = 'Product Size'
    _order = 'length, width, thickness'

    name = fields.Char(compute='_compute_name', store=True)
    length = fields.Float('Length (mm)', required=True)
    width = fields.Float('Width (mm)', required=True)
    thickness = fields.Float('Thickness (mm)')
    active = fields.Boolean(default=True)

    _size_positive = models.Constraint('CHECK(length > 0 AND width > 0)', 'Length and width must be more than zero.')

    @api.depends('length', 'width', 'thickness')
    def _compute_name(self):
        for size in self:
            size.name = f"{size.length:g} x {size.width:g}" + (f" x {size.thickness:g}" if size.thickness else "") + " mm"


class CeramicSurface(models.Model):
    _name = 'ceramic.surface'
    _description = 'Surface Finish'
    _order = 'name'

    name = fields.Char(required=True, translate=True)
    segment = fields.Selection(SEGMENTS)


class CeramicShade(models.Model):
    _name = 'ceramic.shade'
    _description = 'Shade'
    _order = 'name'

    name = fields.Char('Shade Code', required=True, index=True)
    note = fields.Char('Description')
    color = fields.Integer()

    _name_unique = models.Constraint('UNIQUE(name)', 'This shade code already exists.')


class CeramicCaliber(models.Model):
    _name = 'ceramic.caliber'
    _description = 'Caliber'
    _order = 'name'

    name = fields.Char('Caliber Code', required=True)
    size_from = fields.Float('Actual Size From (mm)', digits=(16, 2))
    size_to = fields.Float('Actual Size To (mm)', digits=(16, 2))

    _name_unique = models.Constraint('UNIQUE(name)', 'This caliber code already exists.')


class CeramicDesign(models.Model):
    _name = 'ceramic.design'
    _description = 'Design'
    _inherit = ['ceramic.document', 'image.mixin']
    _ceramic_prefix = 'DSN'
    _rec_name = 'title'
    _order = 'title'

    title = fields.Char('Design Name', required=True, tracking=True)
    segment = fields.Selection(SEGMENTS, required=True, default='tile')
    collection_id = fields.Many2one('ceramic.collection', 'Collection')
    designer_id = fields.Many2one('res.users', 'Designer', default=lambda self: self.env.user)
    state = fields.Selection([
        ('draft', 'Idea'), ('sample', 'Sampling'), ('approved', 'Approved'), ('launched', 'Launched'),
        ('slow', 'Slow Moving'), ('discontinued', 'Discontinued')],
        'Stage', default='draft', required=True, tracking=True, group_expand=True)
    print_file = fields.Char('Print File', help="File name or path of the digital print file.")
    print_version = fields.Char('Print File Version')
    printer_profile = fields.Char('Printer Profile')
    ink_use = fields.Float('Ink Use (g per m²)')
    master_location = fields.Char('Master Tile Location')
    master_approved_on = fields.Date('Master Approved On')
    master_expiry = fields.Date('Master Expiry')
    approved_by_id = fields.Many2one('res.users', 'Approved By', readonly=True, copy=False)
    launch_date = fields.Date('Launch Date')
    similar_ids = fields.Many2many(
        'ceramic.design', 'ceramic_design_similar_rel', 'design_id', 'similar_id', 'Similar Designs',
        help="Offered when this design is out of stock.")
    product_ids = fields.One2many('product.template', 'ceramic_design_id', 'Products')

    def action_sample(self):
        self._ceramic_expect('draft')
        self.state = 'sample'

    def action_approve(self):
        self._ceramic_expect('sample')
        self.write({'state': 'approved', 'approved_by_id': self.env.uid})

    def action_launch(self):
        self._ceramic_expect('approved', 'slow')
        for design in self:
            design.write({'state': 'launched', 'launch_date': design.launch_date or fields.Date.context_today(self)})

    def action_slow(self):
        self._ceramic_expect('launched')
        self.state = 'slow'

    def action_discontinue(self):
        self._ceramic_expect('approved', 'launched', 'slow')
        self.state = 'discontinued'


class ProductAttributeValue(models.Model):
    _inherit = 'product.attribute.value'

    ceramic_grade = fields.Selection(GRADES, 'Ceramic Grade', help="Links this attribute value to a sorting grade.")


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    ceramic_segment = fields.Selection(SEGMENTS, 'Ceramic Segment', index=True)
    ceramic_is_raw = fields.Boolean('Ceramic Raw Material', help="Clay, mineral, frit, glaze, stain or ink.")
    ceramic_design_id = fields.Many2one('ceramic.design', 'Design', index='btree_not_null')
    ceramic_collection_id = fields.Many2one(related='ceramic_design_id.collection_id', store=True)
    ceramic_size_id = fields.Many2one('ceramic.size', 'Size')
    ceramic_surface_id = fields.Many2one('ceramic.surface', 'Surface')
    ceramic_body = fields.Selection([
        ('ceramic', 'Ceramic'), ('vitrified', 'Vitrified'), ('gvt', 'Glazed Vitrified'),
        ('pgvt', 'Polished Glazed Vitrified'), ('porcelain', 'Porcelain'), ('full', 'Full Body'),
        ('vitreous', 'Vitreous China'), ('fireclay', 'Fire Clay'), ('red', 'Red Clay'),
        ('alumina', 'Alumina'), ('zirconia', 'Zirconia'), ('sic', 'Silicon Carbide')], 'Body Type')
    ceramic_use = fields.Selection([
        ('wall', 'Wall'), ('floor', 'Floor'), ('both', 'Wall and Floor'),
        ('parking', 'Parking'), ('outdoor', 'Outdoor')], 'Use')
    ceramic_absorption_group = fields.Selection([
        ('b1a', 'BIa'), ('b1b', 'BIb'), ('b2a', 'BIIa'), ('b2b', 'BIIb'), ('b3', 'BIII')],
        'Water Absorption Group')
    ceramic_pieces_per_box = fields.Integer('Pieces per Box', default=1)
    ceramic_boxes_per_pallet = fields.Integer('Boxes per Pallet')
    ceramic_pallets_per_container = fields.Integer('Pallets per Container')
    ceramic_area_per_box = fields.Float(
        'Area per Box (m²)', compute='_compute_ceramic_area_per_box', store=True, digits=(16, 4))
    ceramic_firing_temp = fields.Float('Firing Temperature (°C)')
    ceramic_expected_loss = fields.Float('Expected Loss (%)', help="Used to start enough unfired pieces.")
    ceramic_qc_required = fields.Boolean(
        'Test Before Use', help="New lots wait for a quality test and cannot be used or sold until accepted.")
    ceramic_weighbridge = fields.Boolean('Weighbridge Needed', help="Receipts need an accepted weighbridge ticket.")
    ceramic_agreed_moisture = fields.Float('Agreed Moisture (%)')
    ceramic_customer_code = fields.Char('Customer Code')
    ceramic_matching_ids = fields.Many2many(
        'product.template', 'ceramic_product_matching_rel', 'product_id', 'matching_id', 'Matching Products',
        help="Base, highlighter, border, step tile, seat cover and similar.")

    @api.depends('ceramic_size_id.length', 'ceramic_size_id.width', 'ceramic_pieces_per_box', 'uom_id', 'ceramic_segment')
    def _compute_ceramic_area_per_box(self):
        sqm = self.env.ref('uom.product_uom_square_meter', raise_if_not_found=False)
        for product in self:
            if product.uom_id == sqm and sqm:
                product.ceramic_area_per_box = 1.0  # slabs are stocked in m² directly
                continue
            size = product.ceramic_size_id if product.ceramic_segment in ('tile', False) else self.env['ceramic.size']
            product.ceramic_area_per_box = size.length * size.width * product.ceramic_pieces_per_box / 1_000_000

    @api.constrains('ceramic_pieces_per_box')
    def _check_pieces(self):
        if any(p.ceramic_pieces_per_box < 1 for p in self):
            raise ValidationError(self.env._("Pieces per box must be at least 1."))


class ProductProduct(models.Model):
    _inherit = 'product.product'

    ceramic_grade = fields.Selection(GRADES, 'Grade', compute='_compute_ceramic_grade', store=True)

    @api.depends('product_template_attribute_value_ids.product_attribute_value_id.ceramic_grade')
    def _compute_ceramic_grade(self):
        for product in self:
            values = product.product_template_attribute_value_ids.product_attribute_value_id
            product.ceramic_grade = next((v.ceramic_grade for v in values if v.ceramic_grade), False)

    def _ceramic_grade_variant(self, grade):
        """Return the variant of the same product in another grade."""
        self.ensure_one()
        if not grade or self.ceramic_grade == grade:
            return self
        return self.product_tmpl_id.product_variant_ids.filtered(lambda p: p.ceramic_grade == grade)[:1]

    def _ceramic_price_from_basis(self, basis, price):
        """Convert a price per m², sq ft or piece into a price per stock unit (box)."""
        self.ensure_one()
        area = self.ceramic_area_per_box
        if basis == 'sqm' and area:
            return price * area
        if basis == 'sqft' and area:
            return price * area * SQFT_PER_SQM
        if basis == 'piece':
            return price * self.ceramic_pieces_per_box
        return price

    def action_ceramic_shade_stock(self):
        """Show stock of this product by shade and caliber."""
        action = self.env['ir.actions.act_window']._for_xml_id('ceramic_base.action_ceramic_shade_stock')
        action['domain'] = [('product_id', 'in', self.ids), ('location_id.usage', '=', 'internal')]
        action['context'] = {}
        return action
