import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { cookie } from "@web/core/browser/cookie";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useChart } from "@web/core/utils/chart_hook";
import { useService } from "@web/core/utils/hooks";
import { user } from "@web/core/user";
import { Layout } from "@web/search/layout";
import { formatFloat } from "@web/views/fields/formatters";

const LIGHT = { series: ["#257de0", "#f47230"], ink: "#666666", grid: "#e7e7e7", surface: "#ffffff" };
const DARK = { series: ["#338ced", "#e76624"], ink: "#9c9c9c", grid: "#303030", surface: "#191919" };

/** One bar or line chart, with a table view of the same numbers. */
export class CeramicChart extends Component {
    static template = "ceramic_base.Chart";
    props = useProps({ chart: t.object(), onOpen: t.function() });
    chart = useChart(() => this.config());

    setup() {
        this.state = proxy({ table: false });
        this.uiState = this.state;
    }

    get empty() {
        return !this.props.chart.series.some((serie) => serie.data.some((value) => value));
    }

    format(value) {
        return formatFloat(value || 0, { digits: [16, Math.abs(value) < 100 && value % 1 ? 2 : 0] });
    }

    config() {
        const colors = cookie.get("color_scheme") === "dark" ? DARK : LIGHT;
        const { chart } = this.props;
        const line = chart.type === "line";
        const horizontal = chart.type === "hbar" || (!line && chart.labels.length > 6);
        const short = (value) => {
            const label = String(value);
            return label.length > 24 ? `${label.slice(0, 23)}…` : label;
        };
        const valueAxis = {
            beginAtZero: true,
            border: { display: false },
            grid: { color: colors.grid },
            ticks: {
                color: colors.ink,
                maxTicksLimit: 6,
                callback: (value) =>
                    new Intl.NumberFormat(user.lang || "en-IN", { notation: "compact", maximumFractionDigits: 1 }).format(value),
            },
        };
        const labelAxis = {
            grid: { display: false },
            border: { color: colors.grid },
            ticks: {
                color: colors.ink,
                autoSkip: line,
                maxRotation: 0,
                callback: function (index) {
                    return short(this.getLabelForValue(index));
                },
            },
        };
        return {
            type: line ? "line" : "bar",
            data: {
                labels: chart.labels,
                datasets: chart.series.map((serie, index) => ({
                    label: serie.name,
                    data: serie.data,
                    backgroundColor: colors.series[index],
                    borderColor: line ? colors.series[index] : colors.surface,
                    borderWidth: line ? 2 : 0,
                    borderRadius: 4,
                    maxBarThickness: 28,
                    categoryPercentage: chart.series.length > 1 ? 0.2 : 0.8,
                    pointRadius: chart.labels.length > 12 ? 0 : 4,
                    pointHoverRadius: 6,
                    tension: 0,
                })),
            },
            options: {
                animation: false,
                maintainAspectRatio: false,
                indexAxis: horizontal ? "y" : "x",
                interaction: { mode: "index", intersect: false, axis: horizontal ? "y" : "x" },
                onClick: () => this.props.onOpen(chart),
                scales: horizontal ? { x: valueAxis, y: labelAxis } : { x: labelAxis, y: valueAxis },
                plugins: {
                    legend: { display: chart.series.length > 1, labels: { color: colors.ink, boxWidth: 12 } },
                    tooltip: {
                        callbacks: {
                            title: (items) => chart.labels[items[0].dataIndex],
                            label: (item) => `${item.dataset.label}: ${this.format(item.raw)}`,
                        },
                    },
                },
            },
        };
    }
}

export class CeramicDashboard extends Component {
    static template = "ceramic_base.Dashboard";
    static components = { Layout, CeramicChart };
    props = useProps();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.display = { controlPanel: {} };
        this.state = proxy({ data: null, filters: {}, version: 0 });
        onWillStart(() => this.load());
    }

    async load(board) {
        const data = await this.orm.call("ceramic.dashboard", "get_dashboard", [
            board || this.state.data?.board || false,
            { ...this.state.filters },
        ]);
        this.state.data = data;
        this.state.version++;
    }

    async setFilter(name, value) {
        this.state.filters[name] = value;
        await this.load();
    }

    format(kpi) {
        const { currency } = this.state.data;
        const digits = kpi.kind === "decimal" ? 2 : kpi.kind === "percent" ? 1 : kpi.kind === "money" && Math.abs(kpi.value) < 1000 ? 2 : 0;
        const text = formatFloat(kpi.value, { digits: [16, digits] });
        if (kpi.kind === "percent") {
            return `${text}%`;
        }
        if (kpi.kind === "money") {
            return currency.position === "after" ? `${text} ${currency.symbol}` : `${currency.symbol} ${text}`;
        }
        return text;
    }

    /** Open exactly the records behind a figure. */
    open(item) {
        if (!item.model) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: item.title,
            res_model: item.model,
            domain: item.domain,
            views: [[false, "list"], [false, "form"]],
            target: "current",
        });
    }

    get noAccess() {
        return _t("Your user has no ceramic dashboard. Ask the administrator for a job group.");
    }
}

registry.category("actions").add("ceramic_dashboard", CeramicDashboard);
