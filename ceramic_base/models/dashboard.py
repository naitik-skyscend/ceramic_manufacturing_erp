from collections import OrderedDict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import format_date

from .common import GRADES, SEGMENTS


class CeramicDashboard(models.AbstractModel):
    """Figures of the ceramic dashboards.

    Every figure is returned with the model and domain it was counted from, so that
    clicking the figure opens exactly the records behind it.
    """
    _name = 'ceramic.dashboard'
    _description = 'Ceramic Dashboard'

    @api.model
    def _boards(self):
        """Board code, title, allowed groups."""
        return [
            ('owner', self.env._("Owner"), 'ceramic_base.group_owner,ceramic_base.group_admin'),
            ('sales', self.env._("Sales"), 'ceramic_base.group_salesperson,ceramic_base.group_export,ceramic_base.group_owner'),
            ('production', self.env._("Production"), 'ceramic_base.group_operator,ceramic_base.group_owner'),
            ('quality', self.env._("Quality"), 'ceramic_base.group_quality_user,ceramic_base.group_owner'),
            ('stock', self.env._("Stock"), 'ceramic_base.group_store,ceramic_base.group_dispatch,ceramic_base.group_owner'),
            ('purchase', self.env._("Purchase"), 'ceramic_base.group_purchase_user,ceramic_base.group_owner'),
            ('finance', self.env._("Finance"), 'ceramic_base.group_accounts,ceramic_base.group_owner'),
        ]

    @api.model
    def _allowed_boards(self):
        user = self.env.user
        return [(code, title) for code, title, groups in self._boards()
                if any(user.has_group(group) for group in groups.split(','))]

    @api.model
    def get_dashboard(self, board=False, filters=None):
        filters = filters or {}
        boards = self._allowed_boards()
        codes = [code for code, _title in boards]
        if not codes:
            return {'boards': [], 'kpis': [], 'charts': []}
        board = board if board in codes else codes[0]
        today = fields.Date.context_today(self)
        date_from = fields.Date.to_date(filters.get('date_from')) or today.replace(day=1)
        date_to = fields.Date.to_date(filters.get('date_to')) or today
        ctx = {
            'from': date_from, 'to': date_to, 'segment': filters.get('segment') or False,
            'warehouse': int(filters.get('warehouse_id') or 0), 'today': today,
        }
        data = getattr(self, f'_board_{board}')(ctx)
        warehouses = self.env['stock.warehouse'].sudo().search([('company_id', 'in', self.env.companies.ids)])
        return {
            'board': board, 'boards': [{'code': c, 'title': t} for c, t in boards],
            'segments': [{'code': c, 'title': t} for c, t in SEGMENTS],
            'warehouses': [{'id': w.id, 'name': w.name} for w in warehouses],
            'date_from': fields.Date.to_string(date_from), 'date_to': fields.Date.to_string(date_to),
            'currency': {'symbol': self.env.company.currency_id.symbol, 'position': self.env.company.currency_id.position},
            **data,
        }

    # -- helpers ----------------------------------------------------------

    def _utc_bounds(self, ctx):
        """Start and end of the selected local days, in UTC, as text."""
        tz = pytz.timezone(self.env.user.tz or 'Asia/Kolkata')
        def utc(day):
            return tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).strftime('%Y-%m-%d %H:%M:%S')
        return utc(ctx['from']), utc(ctx['to'] + timedelta(days=1))

    def _dt(self, field, ctx):
        start, end = self._utc_bounds(ctx)
        return [(field, '>=', start), (field, '<', end)]

    def _d(self, field, ctx):
        return [(field, '>=', fields.Date.to_string(ctx['from'])), (field, '<=', fields.Date.to_string(ctx['to']))]

    def _scope(self, model, domain, ctx, segment_field=None, warehouse_field=None):
        domain = Domain.AND([domain, [('company_id', 'in', self.env.companies.ids)]])
        if ctx['segment'] and segment_field:
            domain = Domain.AND([domain, [(segment_field, '=', ctx['segment'])]])
        if ctx['warehouse'] and warehouse_field:
            domain = Domain.AND([domain, [(warehouse_field, '=', ctx['warehouse'])]])
        return list(domain)

    def _sum(self, model, domain, aggregate):
        # Board access is checked by group. Company limits are applied in the domain.
        rows = self.env[model].sudo()._read_group(domain, aggregates=[aggregate])
        return rows[0][0] or 0.0

    def _kpi(self, title, model, domain, aggregate='__count', kind='number', hint='', bad=False):
        return {'title': title, 'value': self._sum(model, domain, aggregate), 'kind': kind, 'hint': hint, 'bad': bad,
                'model': model, 'domain': domain}

    def _group(self, model, domain, groupby, aggregate, limit=10, order=None):
        rows = self.env[model].sudo()._read_group(domain, [groupby], [aggregate])
        field = self.env[model]._fields[groupby.split(':')[0]]
        result = []
        for key, value in rows:
            if field.type == 'selection':
                label = dict(field._description_selection(self.env)).get(key, self.env._("Not set"))
            elif field.type in ('date', 'datetime'):
                label = format_date(self.env, key, date_format='d MMM') if key else ''
            elif field.relational:
                label = key.display_name or self.env._("Not set")
            else:
                label = str(key or self.env._("Not set"))
            result.append((label, value or 0.0))
        if field.type not in ('date', 'datetime'):
            result.sort(key=lambda item: -item[1])
        return result[:limit] if limit else result

    def _chart(self, title, rows, kind='bar', unit='', model=None, domain=None):
        return {'title': title, 'type': kind, 'unit': unit, 'labels': [r[0] for r in rows],
                'series': [{'name': unit or title, 'data': [r[1] for r in rows]}], 'model': model, 'domain': domain}

    # -- boards -----------------------------------------------------------

    def _domains(self, ctx):
        """The domains used by more than one board."""
        orders = self._scope('sale.order', [('state', '=', 'sale'), ('ceramic_segment', '!=', False)] + self._dt('date_order', ctx),
                             ctx, 'ceramic_segment', 'warehouse_id')
        good = self._scope('ceramic.sorting.line', [('sorting_id.state', '=', 'done'), ('result', '=', 'good')] + self._d('date', ctx),
                           ctx, 'segment', 'production_id.picking_type_id.warehouse_id')
        logs = self._scope('ceramic.stage.log', [('state', '=', 'done')] + self._d('date', ctx),
                           ctx, 'segment', 'production_id.picking_type_id.warehouse_id')
        kilns = self._scope('ceramic.kiln.run', [('state', '=', 'done')] + self._dt('date_start', ctx), ctx, 'segment')
        quants = self._scope('stock.quant', [('location_id.usage', '=', 'internal'), ('ceramic_segment', '!=', False)],
                             ctx, 'ceramic_segment', 'warehouse_id')
        overdue = self._scope('account.move', [
            ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'), ('payment_state', 'in', ('not_paid', 'partial')),
            ('invoice_date_due', '<', fields.Date.to_string(ctx['today']))], ctx)
        return {'orders': orders, 'good': good, 'logs': logs, 'kilns': kilns, 'quants': quants, 'overdue': overdue}

    def _premium_share(self, ctx, d):
        rows = self.env['ceramic.sorting.line'].sudo()
        base = [leaf for leaf in d['good']]
        premium = rows._read_group(Domain.AND([base, [('grade', '=', 'premium')]]), aggregates=['pieces:sum'])[0][0] or 0
        every = self._scope('ceramic.sorting.line', [('sorting_id.state', '=', 'done'), ('result', '!=', 'refire')] + self._d('date', ctx),
                            ctx, 'segment', 'production_id.picking_type_id.warehouse_id')
        total = rows._read_group(every, aggregates=['pieces:sum'])[0][0] or 0
        return {'title': self.env._("Premium share"), 'value': premium / total * 100 if total else 0, 'kind': 'percent', 'hint': '',
                'bad': False, 'model': 'ceramic.sorting.line', 'domain': every}

    def _fuel_per_area(self, d):
        used, area = self.env['ceramic.kiln.run'].sudo()._read_group(
            Domain.AND([d['kilns'], [('fired_area', '>', 0), ('fuel_type', '=', 'gas')]]), aggregates=['fuel_used:sum', 'fired_area:sum'])[0]
        return {'title': self.env._("Gas per m²"), 'value': used / area if area else 0, 'kind': 'decimal', 'hint': '',
                'bad': False, 'model': 'ceramic.kiln.run', 'domain': list(Domain.AND([d['kilns'], [('fired_area', '>', 0), ('fuel_type', '=', 'gas')]]))}

    def _stock_value(self, d):
        value = 0.0
        for quant in self.env['stock.quant'].sudo().search(d['quants']):
            value += quant.quantity * quant.product_id.with_company(quant.company_id).standard_price
        return {'title': self.env._("Stock value"), 'value': value, 'kind': 'money', 'hint': '', 'bad': False,
                'model': 'stock.quant', 'domain': d['quants']}

    def _board_owner(self, ctx):
        d = self._domains(ctx)
        received = self._scope('account.payment', [
            ('payment_type', '=', 'inbound'), ('partner_type', '=', 'customer'), ('state', 'not in', ('draft', 'canceled', 'rejected'))]
            + self._d('date', ctx), ctx)
        targets = self.env['ceramic.sales.target'].sudo().search([
            ('date_from', '<=', ctx['to']), ('date_to', '>=', ctx['from']), ('company_id', 'in', self.env.companies.ids)])
        area = self._group('ceramic.sorting.line', d['good'], 'date:day', 'area:sum', limit=31)
        return {
            'kpis': [
                self._kpi(self.env._("Sales orders"), 'sale.order', d['orders'], 'amount_untaxed:sum', 'money'),
                self._kpi(self.env._("Collection"), 'account.payment', received, 'amount_company_currency_signed:sum', 'money'),
                self._kpi(self.env._("Overdue"), 'account.move', d['overdue'], 'amount_residual_signed:sum', 'money', bad=True),
                self._kpi(self.env._("Saleable output (m²)"), 'ceramic.sorting.line', d['good'], 'area:sum'),
                self._premium_share(ctx, d), self._fuel_per_area(d), self._stock_value(d),
                self._kpi(self.env._("Open complaints"), 'ceramic.complaint', self._scope('ceramic.complaint', [
                    ('state', 'not in', ('settled', 'rejected'))], ctx, 'segment'), bad=True),
            ],
            'charts': [
                {'title': self.env._("Sales against target"), 'type': 'bar', 'unit': '', 'labels': [t.user_id.name or t.partner_id.name or t.name for t in targets],
                 'series': [{'name': self.env._("Target"), 'data': targets.mapped('target')},
                            {'name': self.env._("Achieved"), 'data': targets.mapped('achieved')}],
                 'model': 'ceramic.sales.target', 'domain': [('id', 'in', targets.ids)]},
                self._chart(self.env._("Saleable output by day"), area, 'line', 'm²', 'ceramic.sorting.line', d['good']),
                self._chart(self.env._("Sales by segment"), self._group('sale.order', d['orders'], 'ceramic_segment', 'amount_untaxed:sum'),
                            model='sale.order', domain=d['orders']),
                self._chart(self.env._("Expected margin by segment"), self._group(
                    'ceramic.cost.sheet', self._scope('ceramic.cost.sheet', self._d('date', ctx), ctx, 'segment'), 'segment', 'margin:sum'),
                    model='ceramic.cost.sheet', domain=self._scope('ceramic.cost.sheet', self._d('date', ctx), ctx, 'segment')),
            ],
        }

    def _own(self, domain, field='user_id'):
        """A plain salesperson sees only their own figures."""
        user = self.env.user
        if any(user.has_group(g) for g in ('ceramic_base.group_sales_manager', 'ceramic_base.group_owner', 'ceramic_base.group_export')):
            return domain
        return list(Domain.AND([domain, [(field, '=', user.id)]]))

    def _board_sales(self, ctx):
        d = self._domains(ctx)
        orders = self._own(d['orders'])
        waiting = self._own(self._scope('sale.order', [('ceramic_approval', '=', 'waiting'), ('state', 'in', ('draft', 'sent'))], ctx, 'ceramic_segment'))
        quotes = self._own(self._scope('sale.order', [('state', 'in', ('draft', 'sent')), ('ceramic_segment', '!=', False)] + self._dt('date_order', ctx), ctx, 'ceramic_segment'))
        lines = self._own(self._scope('sale.order.line', [('order_id.state', '=', 'sale'), ('product_id.ceramic_segment', '!=', False)]
                          + self._dt('order_id.date_order', ctx), ctx, 'product_id.ceramic_segment'), 'order_id.user_id')
        leads = self._own(self._scope('crm.lead', [('ceramic_source', '!=', False)] + self._dt('create_date', ctx), ctx, 'ceramic_segment'))
        samples = self._own(self._scope('ceramic.sample.request', [('state', '=', 'sent')], ctx))
        return {
            'kpis': [
                self._kpi(self.env._("Confirmed orders"), 'sale.order', orders, 'amount_untaxed:sum', 'money'),
                self._kpi(self.env._("Orders"), 'sale.order', orders),
                self._kpi(self.env._("Area sold (m²)"), 'sale.order', orders, 'ceramic_area:sum'),
                self._kpi(self.env._("Open quotations"), 'sale.order', quotes),
                self._kpi(self.env._("Waiting for approval"), 'sale.order', waiting, bad=True),
                self._kpi(self.env._("Enquiries"), 'crm.lead', leads),
                self._kpi(self.env._("Samples to follow up"), 'ceramic.sample.request', samples),
            ],
            'charts': [
                self._chart(self.env._("Top products"), self._group('sale.order.line', lines, 'product_id', 'price_subtotal:sum', 8), 'hbar',
                            model='sale.order.line', domain=lines),
                self._chart(self.env._("Sales by customer"), self._group('sale.order', orders, 'partner_id', 'amount_untaxed:sum', 8), 'hbar',
                            model='sale.order', domain=orders),
                self._chart(self.env._("Orders by day"), self._group('sale.order', orders, 'date_order:day', 'amount_untaxed:sum', 31), 'line',
                            model='sale.order', domain=orders),
                self._chart(self.env._("Enquiries by source"), self._group('crm.lead', leads, 'ceramic_source', '__count'),
                            model='crm.lead', domain=leads),
            ],
        }

    def _board_production(self, ctx):
        d = self._domains(ctx)
        stops = self._scope('ceramic.downtime', self._dt('date_start', ctx), ctx, 'workcenter_id.ceramic_segment')
        shifts = self._scope('ceramic.shift.report', self._d('date', ctx) + [('state', '=', 'done')], ctx)
        open_orders = self._scope('mrp.production', [('state', 'in', ('confirmed', 'progress', 'to_close')), ('ceramic_segment', '!=', False)],
                                  ctx, 'ceramic_segment', 'picking_type_id.warehouse_id')
        tools = self._scope('ceramic.tool', [('state', 'in', ('warning', 'blocked'))], ctx)
        return {
            'kpis': [
                self._kpi(self.env._("Orders in production"), 'mrp.production', open_orders),
                self._kpi(self.env._("Saleable pieces"), 'ceramic.sorting.line', d['good'], 'pieces:sum'),
                self._kpi(self.env._("Pieces lost"), 'ceramic.stage.log', d['logs'], 'loss_qty:sum', bad=True),
                self._premium_share(ctx, d), self._fuel_per_area(d),
                self._kpi(self.env._("Stopped minutes"), 'ceramic.downtime', stops, 'minutes:sum', bad=True),
                self._kpi(self.env._("Efficiency (OEE)"), 'ceramic.shift.report', shifts, 'oee:avg', 'percent'),
                self._kpi(self.env._("Tools near limit"), 'ceramic.tool', tools, bad=True),
            ],
            'charts': [
                self._chart(self.env._("Pieces lost by stage"), self._group('ceramic.stage.log', d['logs'], 'stage_id', 'loss_qty:sum'),
                            model='ceramic.stage.log', domain=d['logs']),
                self._chart(self.env._("Good pieces by kiln"), self._group('ceramic.kiln.run', d['kilns'], 'workcenter_id', 'good_pieces:sum'),
                            model='ceramic.kiln.run', domain=d['kilns']),
                self._chart(self.env._("Stopped minutes by reason"), self._group('ceramic.downtime', stops, 'reason', 'minutes:sum'),
                            model='ceramic.downtime', domain=stops),
                self._chart(self.env._("Output by grade"), self._group('ceramic.sorting.line', d['good'], 'grade', 'pieces:sum'),
                            model='ceramic.sorting.line', domain=d['good']),
            ],
        }

    def _board_quality(self, ctx):
        tests = self._scope('ceramic.quality.test', [('state', '!=', 'cancel')] + self._d('date', ctx), ctx, 'segment')
        failed = tests + [('state', 'in', ('failed', 'deviation'))]
        todo = self._scope('ceramic.quality.test', [('state', '=', 'draft')], ctx, 'segment')
        held = self._scope('stock.lot', [('ceramic_quality', 'in', ('pending', 'hold')), ('ceramic_segment', '!=', False)], ctx, 'ceramic_segment')
        orders = self._scope('mrp.production', [('state', '=', 'done'), ('ceramic_first_pass', '>', 0)] + self._dt('date_finished', ctx), ctx, 'ceramic_segment')
        complaints = self._scope('ceramic.complaint', self._d('date', ctx), ctx, 'segment')
        ncr = self._scope('ceramic.nonconformity', [('state', '!=', 'closed')], ctx)
        bad = self._scope('ceramic.sorting.line', [('sorting_id.state', '=', 'done'), ('result', '!=', 'good')] + self._d('date', ctx), ctx, 'segment')
        shades = self._scope('ceramic.sorting.line', [('sorting_id.state', '=', 'done'), ('result', '=', 'good'), ('shade_id', '!=', False)] + self._d('date', ctx), ctx, 'segment')
        return {
            'kpis': [
                self._kpi(self.env._("First-pass yield"), 'mrp.production', orders, 'ceramic_first_pass:avg', 'percent'),
                self._kpi(self.env._("Tests done"), 'ceramic.quality.test', tests + [('state', '!=', 'draft')]),
                self._kpi(self.env._("Failed tests"), 'ceramic.quality.test', failed, bad=True),
                self._kpi(self.env._("Tests to do"), 'ceramic.quality.test', todo),
                self._kpi(self.env._("Lots waiting or held"), 'stock.lot', held, bad=True),
                self._kpi(self.env._("Open failure reports"), 'ceramic.nonconformity', ncr, bad=True),
                self._kpi(self.env._("Complaints"), 'ceramic.complaint', complaints, bad=True),
            ],
            'charts': [
                self._chart(self.env._("Rejected and re-fired pieces by defect"), self._group('ceramic.sorting.line', bad, 'defect_id', 'pieces:sum'), 'hbar',
                            model='ceramic.sorting.line', domain=bad),
                self._chart(self.env._("Pieces by shade"), self._group('ceramic.sorting.line', shades, 'shade_id', 'pieces:sum'),
                            model='ceramic.sorting.line', domain=shades),
                self._chart(self.env._("Test results"), self._group('ceramic.quality.test', tests, 'state', '__count'),
                            model='ceramic.quality.test', domain=tests),
                self._chart(self.env._("Complaints by reason"), self._group('ceramic.complaint', complaints, 'kind', '__count'),
                            model='ceramic.complaint', domain=complaints),
            ],
        }

    def _board_stock(self, ctx):
        d = self._domains(ctx)
        finished = d['quants'] + [('product_id.sale_ok', '=', True)]
        limit = fields.Date.to_string(ctx['today'] - timedelta(days=self.env.company.ceramic_slow_days))
        slow = finished + [('in_date', '<', limit), ('quantity', '>', 0)]
        left = finished + [('ceramic_area', '>', 0), ('ceramic_area', '<', 30)]
        breakage = self._scope('ceramic.breakage', [('state', '=', 'done')] + self._d('date', ctx), ctx, 'product_id.ceramic_segment')
        gate = self._scope('ceramic.gate.pass', [('state', 'in', ('draft', 'loading', 'weighed')), ('kind', '=', 'dispatch')], ctx)
        return {
            'kpis': [
                self._kpi(self.env._("Free stock"), 'stock.quant', finished, 'ceramic_free:sum'),
                self._kpi(self.env._("Reserved"), 'stock.quant', finished, 'reserved_quantity:sum'),
                self._kpi(self.env._("Stock area (m²)"), 'stock.quant', finished, 'ceramic_area:sum'),
                self._kpi(self.env._("Slow stock"), 'stock.quant', slow, 'quantity:sum', bad=True),
                self._kpi(self.env._("Small leftover lots"), 'stock.quant', left),
                self._kpi(self.env._("Breakage"), 'ceramic.breakage', breakage, 'quantity:sum', bad=True),
                self._kpi(self.env._("Vehicles at the plant"), 'ceramic.gate.pass', gate),
            ],
            'charts': [
                self._chart(self.env._("Stock by grade (m²)"), self._group('stock.quant', finished, 'ceramic_grade', 'ceramic_area:sum'),
                            model='stock.quant', domain=finished),
                self._chart(self.env._("Stock by design (m²)"), self._group('stock.quant', finished + [('ceramic_area', '>', 0)], 'ceramic_design_id', 'ceramic_area:sum', 8), 'hbar',
                            model='stock.quant', domain=finished),
                self._chart(self.env._("Stock by quality status"), self._group('stock.quant', d['quants'], 'ceramic_quality', '__count'),
                            model='stock.quant', domain=d['quants']),
                self._chart(self.env._("Breakage by cause"), self._group('ceramic.breakage', breakage, 'cause', 'quantity:sum'),
                            model='ceramic.breakage', domain=breakage),
            ],
        }

    def _board_purchase(self, ctx):
        orders = self._scope('purchase.order', [('state', '=', 'purchase')] + self._dt('date_order', ctx), ctx)
        tickets = self._scope('ceramic.weighbridge', [('state', '=', 'accepted')] + self._dt('date_in', ctx), ctx, 'product_id.ceramic_segment')
        lab = self._scope('ceramic.weighbridge', [('state', 'in', ('draft', 'lab'))], ctx, 'product_id.ceramic_segment')
        rejected = self._scope('ceramic.weighbridge', [('state', '=', 'rejected')] + self._dt('date_in', ctx), ctx, 'product_id.ceramic_segment')
        requests = self._scope('ceramic.purchase.request', [('state', '=', 'submitted')], ctx)
        receipts = self._scope('stock.picking', [('picking_type_code', '=', 'incoming'), ('state', 'in', ('confirmed', 'assigned', 'waiting'))], ctx)
        rating = self._scope('ceramic.vendor.rating', [], ctx)
        return {
            'kpis': [
                self._kpi(self.env._("Purchase orders"), 'purchase.order', orders, 'amount_untaxed:sum', 'money'),
                self._kpi(self.env._("Requests to approve"), 'ceramic.purchase.request', requests, bad=True),
                self._kpi(self.env._("Receipts expected"), 'stock.picking', receipts),
                self._kpi(self.env._("Received weight (t)"), 'ceramic.weighbridge', tickets, 'net_weight:sum', 'decimal'),
                self._kpi(self.env._("Weight not paid (t)"), 'ceramic.weighbridge', tickets, 'water_deduction:sum', 'decimal'),
                self._kpi(self.env._("Trucks waiting for lab"), 'ceramic.weighbridge', lab),
                self._kpi(self.env._("Trucks rejected"), 'ceramic.weighbridge', rejected, bad=True),
            ],
            'charts': [
                self._chart(self.env._("Purchase by vendor"), self._group('purchase.order', orders, 'partner_id', 'amount_untaxed:sum', 8), 'hbar',
                            model='purchase.order', domain=orders),
                self._chart(self.env._("Weight not paid by vendor (t)"), self._group('ceramic.weighbridge', tickets, 'partner_id', 'water_deduction:sum', 8), 'hbar',
                            model='ceramic.weighbridge', domain=tickets),
                self._chart(self.env._("Moisture by material (%)"), self._group('ceramic.weighbridge', tickets, 'product_id', 'tested_moisture:avg', 8),
                            model='ceramic.weighbridge', domain=tickets),
                self._chart(self.env._("Vendor score"), self._group('ceramic.vendor.rating', rating, 'partner_id', 'score:avg', 8), 'hbar',
                            model='ceramic.vendor.rating', domain=rating),
            ],
        }

    def _board_finance(self, ctx):
        d = self._domains(ctx)
        receivable = self._scope('account.move.line', [
            ('account_id.account_type', '=', 'asset_receivable'), ('parent_state', '=', 'posted'), ('reconciled', '=', False)], ctx)
        payable = self._scope('account.move.line', [
            ('account_id.account_type', '=', 'liability_payable'), ('parent_state', '=', 'posted'), ('reconciled', '=', False)], ctx)
        cash = self._scope('account.move.line', [('account_id.account_type', '=', 'asset_cash'), ('parent_state', '=', 'posted')], ctx)
        sheets = self._scope('ceramic.cost.sheet', [('cost_area', '>', 0)] + self._d('date', ctx), ctx, 'segment')
        cost_lines = self._scope('ceramic.cost.sheet.line', self._d('date', ctx), ctx, 'product_id.ceramic_segment')
        cheques = self._scope('ceramic.cheque', [('state', 'in', ('draft', 'deposited'))], ctx)
        today = ctx['today']
        ages = OrderedDict((label, 0.0) for label in (
            self.env._("Not due"), self.env._("1 to 30 days"), self.env._("31 to 60 days"), self.env._("61 to 90 days"), self.env._("Over 90 days")))
        for line in self.env['account.move.line'].sudo().search(receivable):
            days = (today - (line.date_maturity or line.date)).days
            index = 0 if days <= 0 else 1 if days <= 30 else 2 if days <= 60 else 3 if days <= 90 else 4
            ages[list(ages)[index]] += line.amount_residual
        weeks = []
        for week in range(13):
            start = today + timedelta(weeks=week)
            end = start + timedelta(days=6)
            limits = [('date_maturity', '<=', fields.Date.to_string(end))] + ([('date_maturity', '>=', fields.Date.to_string(start))] if week else [])
            net = self._sum('account.move.line', receivable + limits, 'amount_residual:sum') + self._sum('account.move.line', payable + limits, 'amount_residual:sum')
            weeks.append((format_date(self.env, start, date_format='d MMM'), net))
        return {
            'kpis': [
                self._kpi(self.env._("Receivable"), 'account.move.line', receivable, 'amount_residual:sum', 'money'),
                self._kpi(self.env._("Overdue"), 'account.move', d['overdue'], 'amount_residual_signed:sum', 'money', bad=True),
                self._kpi(self.env._("Payable"), 'account.move.line', payable, 'amount_residual:sum', 'money'),
                self._kpi(self.env._("Cash and bank"), 'account.move.line', cash, 'balance:sum', 'money'),
                self._kpi(self.env._("Cheques in hand"), 'ceramic.cheque', cheques, 'amount:sum', 'money'),
                self._kpi(self.env._("Cost per m²"), 'ceramic.cost.sheet', sheets, 'cost_area:avg', 'money'),
                self._kpi(self.env._("Cost above standard"), 'ceramic.cost.sheet', self._scope('ceramic.cost.sheet', self._d('date', ctx), ctx, 'segment'),
                          'difference:sum', 'money'),
            ],
            'charts': [
                self._chart(self.env._("Receivable by age"), list(ages.items()), model='account.move.line', domain=receivable),
                self._chart(self.env._("Cost by type"), self._group('ceramic.cost.sheet.line', cost_lines, 'cost_type', 'actual:sum'),
                            model='ceramic.cost.sheet.line', domain=cost_lines),
                self._chart(self.env._("Net cash expected by week"), weeks, 'line', model='account.move.line',
                            domain=self._scope('account.move.line', [('account_id.account_type', 'in', ('asset_receivable', 'liability_payable')),
                                                                     ('parent_state', '=', 'posted'), ('reconciled', '=', False)], ctx)),
                self._chart(self.env._("Fuel and power cost"), self._group('ceramic.meter.reading', self._scope(
                    'ceramic.meter.reading', self._d('date', ctx), ctx, 'segment'), 'fuel_type', 'cost:sum'),
                    model='ceramic.meter.reading', domain=self._scope('ceramic.meter.reading', self._d('date', ctx), ctx, 'segment')),
            ],
        }

    @api.model
    def _cron_daily_summary(self):
        """Email yesterday's main figures to owners."""
        yesterday = fields.Date.context_today(self) - timedelta(days=1)
        ctx = {'from': yesterday, 'to': yesterday, 'today': yesterday + timedelta(days=1), 'segment': False, 'warehouse': 0}
        for user in self.env.ref('ceramic_base.group_owner').sudo().user_ids.filtered('email'):
            board = self.with_user(user).with_company(user.company_id).with_context(allowed_company_ids=user.company_ids.ids)._board_owner(ctx)
            rows = ''.join(f"<tr><td>{kpi['title']}</td><td style='text-align:right'>{kpi['value']:,.2f}</td></tr>" for kpi in board['kpis'])
            self.env['mail.mail'].sudo().create({
                'subject': self.env._("Ceramic daily summary, %s", format_date(self.env, yesterday)),
                'email_to': user.email_formatted, 'body_html': f"<table cellpadding='6'>{rows}</table>"}).send()
