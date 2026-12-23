"""Acceptance tests of the ceramic suite. They run the demo stories and check the agreed results.

Run on a test database:  odoo-bin -d TESTDB -i ceramic_suite --test-tags /ceramic_suite --stop-after-init
"""
from lxml import etree

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

ROLES = ['sales', 'sales_manager', 'export', 'purchase', 'purchase_manager', 'store', 'gate', 'operator', 'production_manager', 'quality', 'quality_manager',
         'maintenance', 'accounts', 'finance_manager', 'owner', 'hr', 'hr_manager']


@tagged('post_install', '-at_install', 'ceramic')
class TestCeramicAcceptance(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['ceramic.demo']._load_all()
        cls.company = cls.env.ref('ceramic_base.demo_company')
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=cls.company.ids, tracking_disable=True))
        cls.demo = cls.env['ceramic.demo'].with_company(cls.company)

    def get(self, name):
        return self.env.ref(f'ceramic_base.demo_{name}')

    def as_role(self, record, role):
        return record.with_user(self.get(f'user_{role}'))

    def premium(self):
        return self.get('tmpl_statuario').product_variant_ids.filtered(lambda p: p.ceramic_grade == 'premium')

    # -- users -------------------------------------------------------------

    def test_01_every_menu_opens_for_its_users(self):
        """Every visible menu opens: views load, records can be read, buttons are allowed."""
        root = self.env.ref('ceramic_base.menu_ceramic_root')
        for role in ROLES:
            user = self.get(f'user_{role}')
            menus = self.env['ir.ui.menu'].with_user(user)
            visible = menus.browse(menus._visible_menu_ids())
            mine = visible.filtered(lambda m: root in (m | m.parent_id | m.parent_id.parent_id | m.parent_id.parent_id.parent_id))
            self.assertTrue(mine, f'{role} sees no ceramic menu')
            for menu in mine.filtered('action'):
                action = menu.sudo().action
                if action._name != 'ir.actions.act_window':
                    continue
                with self.subTest(role=role, menu=menu.sudo().complete_name):
                    model = self.env[action.res_model].with_user(user).with_context(allowed_company_ids=self.company.ids)
                    modes = [('kanban' if m == 'tree' else m) for m in action.view_mode.split(',')]
                    fixed = {v.view_mode: v.view_id.id for v in action.view_ids}
                    views = model.get_views([(fixed.get(m, False), m) for m in modes] + [(action.search_view_id.id, 'search')])
                    if model._abstract or model._transient:
                        continue
                    domain = safe_eval(action.domain or '[]', {'uid': user.id, 'allowed_company_ids': self.company.ids})
                    records = model.with_context(active_test=False).search(domain, limit=3)
                    for mode in modes:
                        # Only the fields that this user's screen really shows
                        arch = etree.fromstring(views['views'][mode]['arch'])
                        names = {node.get('name') for node in arch.iter('field') if not any(a.tag == 'field' for a in node.iterancestors())}
                        records.read([n for n in names if n in model._fields])

    def test_02_sensitive_data_is_hidden(self):
        sales = self.get('user_sales')
        for model in ('ceramic.salary', 'ceramic.payslip', 'ceramic.cost.sheet'):
            with self.assertRaises(AccessError, msg=f'Salesperson can read {model}'):
                self.env[model].with_user(sales).search([]).read(['id'])
        recipe = self.env['mrp.bom.line'].with_user(sales).search([('bom_id', '=', self.get('bom_statuario').id)])
        self.assertFalse(recipe, 'Salesperson can read a recipe')
        for role in ('owner', 'finance_manager', 'production_manager'):
            with self.assertRaises(AccessError):
                self.as_role(self.env['ceramic.payslip'], role).search([]).read(['id'])
        self.assertNotIn(self.get('partner_builder'), self.env['res.partner'].with_user(sales).search([('ceramic_type', '!=', False)]))
        self.assertIn(self.get('partner_dealer'), self.env['res.partner'].with_user(sales).search([('ceramic_type', '!=', False)]))
        self.assertNotIn('value', self.as_role(self.env['ceramic.breakage'], 'store').fields_get())

    # -- sales -------------------------------------------------------------

    def test_03_credit_limit_needs_another_user(self):
        order = self.get('so_credit')
        self.assertEqual((order.state, order.ceramic_approval), ('draft', 'waiting'))
        order.with_user(self.get('user_sales')).action_confirm()
        self.assertEqual(order.state, 'draft')
        with self.assertRaises(UserError):
            order.with_user(self.get('user_sales')).action_ceramic_approve()
        order.with_user(self.get('user_sales_manager')).action_ceramic_approve()
        order.with_user(self.get('user_sales')).action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_04_approval_covers_only_the_approved_amount(self):
        order = self.get('so_credit')
        order.with_user(self.get('user_sales_manager')).action_ceramic_approve()
        order.order_line.product_uom_qty *= 3
        order.with_user(self.get('user_sales')).action_confirm()
        self.assertEqual((order.state, order.ceramic_approval), ('draft', 'waiting'))

    def test_05_area_is_rounded_to_boxes(self):
        order = self.get('so_area')
        self.assertEqual(order.order_line.product_uom_qty, 73)
        self.assertAlmostEqual(order.order_line.product_id.ceramic_area_per_box, 1.44, 4)
        self.assertAlmostEqual(order.ceramic_area, 105.12, 2)

    # -- purchase ----------------------------------------------------------

    def test_06_clay_is_paid_on_dry_weight(self):
        ticket = self.get('ticket_clay')
        self.assertAlmostEqual(ticket.net_weight, 30.0, 3)
        self.assertAlmostEqual(ticket.dry_weight, 25.8, 3)
        self.assertAlmostEqual(ticket.payable_weight, 28.667, 3)
        self.assertEqual(ticket.picking_id.state, 'done')

    def test_07_drier_material_is_not_paid_extra(self):
        ticket = self.get('ticket_clay')
        copy = self.env['ceramic.weighbridge'].new({'gross_weight': 42.5, 'tare_weight': 12.5, 'agreed_moisture': 10, 'tested_moisture': 6, 'company_id': ticket.company_id.id})
        self.assertAlmostEqual(copy.payable_weight, 30.0, 3)

    # -- production --------------------------------------------------------

    def test_08_tile_story(self):
        order = self.get('mo_statuario')
        self.assertEqual(order.state, 'done')
        self.assertEqual((order.ceramic_input, order.ceramic_saleable), (10000, 9450))
        self.assertAlmostEqual(order.ceramic_yield, 94.5, 2)
        self.assertAlmostEqual(order.ceramic_premium_share, 90.05, 2)
        self.assertAlmostEqual(order.ceramic_area_done, 6804, 2)
        boxes = {m.product_id.ceramic_grade: m.quantity for m in order.move_finished_ids.filtered(lambda m: m.state == 'done')}
        self.assertEqual(boxes, {'premium': 4300, 'standard': 325, 'commercial': 100})
        run = order.ceramic_kiln_line_ids.run_id
        self.assertAlmostEqual(run.fuel_per_area, 2.0, 3)
        for line in order.ceramic_sorting_ids.line_ids.filtered(lambda l: l.result == 'good'):
            self.assertEqual((line.lot_id.ceramic_shade_id, line.lot_id.ceramic_caliber_id), (line.shade_id, line.caliber_id))

    def test_09_stage_cannot_pass_more_than_it_received(self):
        order = self.get('mo_ivory')
        with self.assertRaises(UserError):
            self.demo._log(order, self.env.ref('ceramic_tiles.stage_glaze'), 9500, 9500)

    def test_10_refired_pieces_are_counted_once(self):
        order = self.get('mo_closet')
        self.assertEqual(order.ceramic_saleable, 88)
        self.assertEqual(sum(order.move_finished_ids.filtered(lambda m: m.state == 'done').mapped('quantity')), 88)
        self.assertAlmostEqual(order.ceramic_first_pass, 77 / 91 * 100, 2)

    def test_11_tool_over_limit_is_blocked(self):
        tool = self.get('tool_die_old')
        self.assertEqual(tool.state, 'blocked')
        with self.assertRaises(UserError):
            tool._ceramic_use(10, self.get('mo_ivory'))

    def test_12_approved_recipe_is_locked(self):
        with self.assertRaises(UserError):
            self.get('bom_statuario').bom_line_ids[0].product_qty = 5

    # -- quality, shade and dispatch ---------------------------------------

    def _block(self, lots):
        lots._ceramic_set_quality('hold', 'Test')

    def test_13_failed_lot_cannot_be_reserved_or_sent(self):
        product = self.get('tmpl_rustic').product_variant_ids.filtered(lambda p: p.ceramic_grade == 'premium')
        lots = self.env['stock.lot'].search([('product_id', '=', product.id)])
        self._block(lots)
        order = self.demo._sale('test_block', self.get('partner_dealer'), [{'product_id': product.id, 'product_uom_qty': 5}])
        move = order.picking_ids.move_ids
        self.assertEqual(move.quantity, 0)
        move.move_line_ids = [Command.create({'product_id': product.id, 'lot_id': lots[0].id, 'quantity': 5, 'uom_id': product.uom_id.id, 'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id})]
        move.picked = True
        with self.assertRaises(UserError):
            order.picking_ids.with_context(skip_backorder=True).button_validate()

    def _two_shades(self, consent):
        product = self.get('tmpl_onyx').product_variant_ids.filtered(lambda p: p.ceramic_grade == 'premium')
        order = self.demo._sale(f'test_shade_{consent}', self.get('partner_dealer'), [{
            'product_id': product.id, 'product_uom_qty': 20, 'ceramic_mix_allowed': consent, 'ceramic_mix_consent': consent and 'Mr Patel by email'}])
        move = order.picking_ids.move_ids
        lots = self.env['stock.lot'].search([('product_id', '=', product.id)])
        a, b = lots.filtered(lambda l: l.ceramic_shade_id.name == 'S-31')[:1], lots.filtered(lambda l: l.ceramic_shade_id.name == 'S-32')[:1]
        move.move_line_ids.unlink()
        move.move_line_ids = [Command.create({'product_id': product.id, 'lot_id': lot.id, 'quantity': 10, 'uom_id': product.uom_id.id, 'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id}) for lot in (a, b)]
        move.picked = True
        return order.picking_ids

    def test_14_second_shade_needs_consent(self):
        with self.assertRaises(UserError):
            self._two_shades(False).button_validate()
        picking = self._two_shades(True)
        picking.with_context(skip_backorder=True).button_validate()
        self.assertEqual(picking.state, 'done')

    def test_15_truck_cannot_leave_without_papers(self):
        gate = self.env['ceramic.gate.pass'].search([('state', '=', 'loading')], limit=1)
        gate.loaded_weight = gate.empty_weight + gate.calculated_weight
        gate.action_weigh()
        self.assertFalse(gate.papers_ready)
        with self.assertRaises(UserError):
            gate.action_gate_out()

    def test_16_box_traces_to_kiln_and_clay(self):
        lot = self.get('mo_statuario').ceramic_sorting_ids.line_ids.lot_id[:1]
        trace = lot._ceramic_trace()
        self.assertTrue(lot.ceramic_kiln_run_id)
        self.assertIn(self.get('raw_clay'), trace['raw'].product_id)
        delivered = self.get('so_stock').picking_ids.move_ids.move_line_ids.lot_id.filtered(lambda l: l.product_id == self.premium())
        self.assertIn(self.get('partner_dealer'), delivered[:1]._ceramic_trace()['deliveries'].picking_id.partner_id)

    # -- segments ----------------------------------------------------------

    def test_17_block_becomes_slabs(self):
        block = self.env['ceramic.stone.block'].search([('state', '=', 'done')], limit=1)
        self.assertEqual(block.slab_count, 24)
        self.assertGreater(len(set(block.slab_ids.mapped('stone_length'))), 1)
        self.assertEqual(len(set(block.slab_ids.mapped('name'))), len(block.slab_ids))
        self.assertAlmostEqual(block.lot_id.product_qty, 0)

    def test_18_held_slab_is_refused_to_others(self):
        slab = self.env['stock.lot'].search([('stone_hold_partner_id', '!=', False)], limit=1)
        order = self.demo._sale('test_slab', self.get('partner_dealer'), [{'product_id': slab.product_id.id, 'product_uom_qty': slab.stone_net_area, 'ceramic_lot_ids': [Command.set(slab.ids)]}], confirm=False)
        with self.assertRaises(UserError):
            order.action_confirm()

    def test_19_first_piece_before_bulk(self):
        bom, product = self.get('bom_tech'), self.get('tech_sleeve')
        order = self.demo._mo('test_tech', product, 10, 'tech', bom=bom)
        with self.assertRaises(UserError):
            self.demo._log(order, self.env.ref('ceramic_technical.stage_sinter'), 10, 10)
        green = self.env['ceramic.drawing'].new({'shrinkage': 8, 'line_ids': [Command.create({'name': 'A', 'nominal': 600})]}).line_ids.green
        self.assertAlmostEqual(green, 652.174, 3)

    def test_20_blend_respects_iron_limit(self):
        blend = self.env['ceramic.blend'].search([('state', '=', 'done')], limit=1)
        self.assertLessEqual(blend.lot_id.raw_fe2o3, 0.55)
        self.assertAlmostEqual(sum(blend.line_ids.mapped('share')), 100)

    # -- accounts, payroll, dashboard --------------------------------------

    def test_21_stock_value_matches_accounts(self):
        self.company.action_close_stock_valuation(auto_post=True)
        booked = sum(self.company.get_inventory_accounting_value().values())
        real = sum(self.env['stock.quant'].search([('location_id.usage', '=', 'internal'), ('company_id', '=', self.company.id)]).mapped('value'))
        self.assertAlmostEqual(booked, real, delta=1.0)

    def test_22_grade_costs_add_up(self):
        sheet = self.get('mo_statuario').ceramic_cost_sheet_ids
        self.assertAlmostEqual(sum(sheet.grade_ids.mapped('cost')), sheet.actual_total, 0)
        share = {g.product_id.ceramic_grade: g.cost / g.quantity for g in sheet.grade_ids}
        self.assertLess(share['commercial'], share['premium'])

    def test_23_statutory_wage(self):
        slip = self.env['ceramic.payslip'].search([('employee_id', '=', self.get('employee_1').id)], limit=1)
        self.assertEqual((slip.gross, slip.statutory_wage), (30000, 15000))
        rate = self.env['ceramic.statutory.rate']
        self.assertEqual(rate._value('pf_ceiling', fields.Date.to_date('2026-08-31')), 15000)
        self.assertEqual(rate._value('pf_ceiling', fields.Date.to_date('2026-09-30')), 25000)

    def test_24_piece_worker_gets_minimum_wage(self):
        slip = self.env['ceramic.payslip'].search([('employee_id', '=', self.get('employee_10').id)], limit=1)
        lines = {l.name: l.amount for l in slip.line_ids}
        self.assertEqual(lines['Piece Work'] + lines['Minimum Wage Top-up'], 510 * slip.present_days)

    def test_25_payroll_needs_another_approver_and_locks(self):
        run = self.env['ceramic.payroll.run'].search([('state', '=', 'approved')], limit=1)
        self.assertEqual(run.move_id.state, 'posted')
        run.action_paid()
        run.action_lock()
        with self.assertRaises(UserError):
            run.slip_ids[0].worked_hours = 1

    def test_26_dashboard_figures_match_their_records(self):
        for role in ROLES:
            board = self.as_role(self.env['ceramic.dashboard'], role)
            for code, _title in board._allowed_boards():
                data = board.get_dashboard(code)
                self.assertTrue(data['kpis'])
                for kpi in data['kpis']:
                    with self.subTest(role=role, board=code, kpi=kpi['title']):
                        records = self.env[kpi['model']].with_user(self.get(f'user_{role}')).with_context(allowed_company_ids=self.company.ids)
                        found = records.search(kpi['domain'])
                        everything = self.env[kpi['model']].sudo().search(kpi['domain'])
                        self.assertEqual(len(found), len(everything), 'The user cannot open all records behind this figure')
                for chart in data['charts']:
                    for serie in chart['series']:
                        self.assertEqual(len(serie['data']), len(chart['labels']))

    def test_27_confirmed_documents_cannot_be_deleted(self):
        with self.assertRaises(UserError):
            self.get('ticket_clay').unlink()

    def test_28_low_yield_alert_and_item_name(self):
        order = self.env['mrp.production'].search([('company_id', '=', self.company.id), ('ceramic_yield', '>', 0), ('ceramic_is_trial', '=', False)], limit=1)
        self.company.ceramic_yield_alert = 1
        order._ceramic_low_yield_alert()
        self.assertFalse(order.activity_ids.filtered(lambda a: 'Low yield' in (a.summary or '')))
        self.company.ceramic_yield_alert = 100
        order._ceramic_low_yield_alert()
        self.assertTrue(order.sudo().activity_ids.filtered(lambda a: 'Low yield' in (a.summary or '')))
        ticket = self.env['ceramic.weighbridge'].search([('purchase_line_id', '!=', False)], limit=1)
        self.assertTrue(ticket.purchase_line_id.display_name)

    def test_29_every_document_prints(self):
        for report in self.env['ir.actions.report'].search([('report_name', '=like', 'ceramic\\_%')]):
            model = self.env[report.model]
            domain = [('company_id', 'in', self.company.ids)] if 'company_id' in model._fields else []
            record = model.search(domain, limit=1, order='id')
            with self.subTest(report=report.report_name):
                self.assertTrue(record, "No demo record to print")
                html = self.env['ir.actions.report']._render_qweb_html(report.report_name, record.ids)[0]
                self.assertIn(b'<', html)
