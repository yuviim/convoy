import importlib.util
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import plotly.graph_objects as go
from dash import Dash, Input, Output, dcc, html


_HELPER_SPEC = importlib.util.spec_from_file_location(
    "dash_server_generated_exasol_helper",
    Path(__file__).with_name("dash_server_exasol.py"),
)
assert _HELPER_SPEC is not None and _HELPER_SPEC.loader is not None
_HELPER_MODULE = importlib.util.module_from_spec(_HELPER_SPEC)
_HELPER_SPEC.loader.exec_module(_HELPER_MODULE)
load_row = _HELPER_MODULE.load_row
load_rows = _HELPER_MODULE.load_rows
has_error = _HELPER_MODULE.has_error
render_error_panel = _HELPER_MODULE.render_error_panel

# ---------------------------------------------------------------------
# Design tokens. "Business Analytics" is the tab this revision fills in;
# the font/background/card polish is applied app-wide since it's purely
# cosmetic and System Health / Query History share the same helpers.
# ---------------------------------------------------------------------
FONT_FAMILY = "'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif"
COLOR_BG = "#F6F7FB"
COLOR_CARD = "#FFFFFF"
COLOR_BORDER = "#E5E7EB"
COLOR_TEXT = "#0F172A"
COLOR_MUTED = "#64748B"
COLOR_ACCENT = "#4338CA"
COLOR_ACCENT_SOFT = "#EEF2FF"
COLOR_WARN = "#B45309"
COLOR_WARN_SOFT = "#FFFBEB"
COLOR_WARN_BORDER = "#FDE68A"
COLOR_GOOD = "#047857"

ZONE_PALETTE = ["#4338CA", "#0EA5E9", "#F97316", "#10B981", "#EC4899", "#F59E0B", "#8B5CF6", "#64748B"]
# Fixed per-zone colors (not just locally-scoped per chart) so the same zone
# reads as the same color everywhere on the tab -- disruptions, reroutes, and
# demand forecast alike.
ZONE_COLOR_MAP = {
    "Midtown": ZONE_PALETTE[0],
    "Financial Dist": ZONE_PALETTE[1],
    "Williamsburg": ZONE_PALETTE[2],
    "Astoria": ZONE_PALETTE[3],
    "Upper West Side": ZONE_PALETTE[4],
    "Chelsea": ZONE_PALETTE[5],
}

BUSINESS_CAPTION = (
    "Route-closure and rebalancing activity from CONVOY.DISRUPTIONS and CONVOY.ASSIGNMENTS, "
    "filtered to the current 5-vehicle fleet."
)

CARD_STYLE = {
    "background": COLOR_CARD,
    "border": f"1px solid {COLOR_BORDER}",
    "borderRadius": "14px",
    "padding": "1.1rem 1.3rem",
    "boxShadow": "0 1px 2px rgba(15, 23, 42, 0.04)",
}


def _zone_color(zone_name, palette_index=0):
    return ZONE_COLOR_MAP.get(zone_name, ZONE_PALETTE[palette_index % len(ZONE_PALETTE)])


def _metric_cards(row):
    """Grid of KPI cards. `row` maps label -> (value, sublabel_or_None)."""

    cards = []
    for label, payload in (row or {}).items():
        if isinstance(payload, tuple):
            value, sublabel = payload
        else:
            value, sublabel = payload, None
        muted = value in (None, "—")
        cards.append(
            html.Div(
                [
                    html.Div(
                        label,
                        style={
                            "fontSize": "12px",
                            "fontWeight": "600",
                            "letterSpacing": "0.04em",
                            "textTransform": "uppercase",
                            "color": COLOR_MUTED,
                        },
                    ),
                    html.Div(
                        "—" if value is None else str(value),
                        style={
                            "fontSize": "30px",
                            "fontWeight": "700",
                            "marginTop": "0.35rem",
                            "color": COLOR_MUTED if muted else COLOR_TEXT,
                        },
                    ),
                    html.Div(sublabel, style={"fontSize": "12px", "color": COLOR_MUTED, "marginTop": "0.2rem"})
                    if sublabel
                    else None,
                ],
                style=CARD_STYLE,
            )
        )
    return cards


def _empty_figure(message):
    figure = go.Figure()
    figure.add_annotation(text=message, showarrow=False, font={"family": FONT_FAMILY, "color": COLOR_MUTED})
    figure.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font={"family": FONT_FAMILY},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    return figure


def _insight_panel(items, *, empty_message="No insights available yet."):
    if not items:
        return html.Div(empty_message, style={"color": COLOR_MUTED, **CARD_STYLE})
    return html.Div(
        [
            html.Ul(
                [
                    html.Li(item, style={"marginBottom": "0.5rem", "lineHeight": "1.5"})
                    for item in items
                ],
                style={"margin": 0, "paddingLeft": "1.2rem"},
            )
        ],
        style={**CARD_STYLE, "background": COLOR_ACCENT_SOFT, "borderColor": "#C7D2FE"},
    )


def _action_items_panel(items):
    if not items:
        return html.Div(
            "Nothing outstanding right now.",
            style={**CARD_STYLE, "color": COLOR_GOOD, "background": "#ECFDF5", "borderColor": "#A7F3D0"},
        )
    return html.Div(
        [
            html.Div(
                [
                    html.Span("!", style={
                        "display": "inline-flex", "alignItems": "center", "justifyContent": "center",
                        "width": "20px", "height": "20px", "borderRadius": "50%",
                        "background": COLOR_WARN, "color": "#fff", "fontSize": "13px", "fontWeight": "700",
                        "marginRight": "0.6rem", "flex": "0 0 auto",
                    }),
                    html.Span(item, style={"lineHeight": "1.5"}),
                ],
                style={"display": "flex", "alignItems": "flex-start", "marginBottom": "0.7rem"},
            )
            for item in items
        ],
        style={**CARD_STYLE, "background": COLOR_WARN_SOFT, "borderColor": COLOR_WARN_BORDER},
    )


def _demand_forecast_empty_state(message):
    return html.Div(
        [
            html.Div("Demand Forecast", style={"fontWeight": "700", "marginBottom": "0.4rem"}),
            html.P(message, style={"color": COLOR_MUTED, "lineHeight": "1.5"}),
        ],
        style={**CARD_STYLE, "display": "flex", "flexDirection": "column", "justifyContent": "center", "minHeight": "280px"},
    )


def _demand_forecast_panel(rows):
    """CONVOY.DEMAND_PREDICTIONS history, logged by GET /predictions on every
    genuine live poll (see main.py) -- one line per zone, most recent 6 hours."""

    if has_error(rows):
        return render_error_panel(rows[0]["_error"])
    if not rows:
        return _demand_forecast_empty_state(
            "No prediction history yet. CONVOY.DEMAND_PREDICTIONS is now being logged on every live "
            "/predictions poll (main.py) -- check back in a few minutes once some history accumulates."
        )

    by_zone = defaultdict(lambda: {"x": [], "y": []})
    latest_by_zone = {}
    for row in rows:
        zone = row.get("ZONE_NAME") or "Unknown"
        by_zone[zone]["x"].append(row.get("LOGGED_AT"))
        by_zone[zone]["y"].append(row.get("PREDICTED_RIDES"))
        latest_by_zone[zone] = row.get("PREDICTED_RIDES")

    figure = go.Figure()
    for zone in sorted(by_zone, key=lambda z: latest_by_zone.get(z, 0), reverse=True):
        series = by_zone[zone]
        figure.add_trace(
            go.Scatter(x=series["x"], y=series["y"], mode="lines", name=zone, line={"color": _zone_color(zone), "width": 2.5})
        )
    figure.update_layout(
        font={"family": FONT_FAMILY},
        margin={"t": 10, "r": 10, "l": 40, "b": 40},
        legend={"orientation": "h", "y": -0.2},
        yaxis_title="Predicted rides/hr",
    )

    top_zone = max(latest_by_zone, key=latest_by_zone.get)
    caption = f"Highest current forecast: {top_zone} ({latest_by_zone[top_zone]:.0f} rides/hr) · last 6 hours"

    return html.Div(
        [
            html.Div("Demand Forecast", style={"fontWeight": "700", "marginBottom": "0.2rem"}),
            html.Div(caption, style={"color": COLOR_MUTED, "fontSize": "12px", "marginBottom": "0.4rem"}),
            dcc.Graph(figure=figure),
        ],
        style=CARD_STYLE,
    )


def _styled_table(rows, *, zone_colors):
    if not rows:
        return html.Div("No rows returned.", style={"color": COLOR_MUTED})
    if rows and rows[0].get("_error"):
        return render_error_panel(rows[0]["_error"])

    columns = list(rows[0].keys())
    header = html.Tr(
        [
            html.Th(
                col.replace("_", " ").title(),
                style={
                    "textAlign": "left",
                    "padding": "0.55rem 0.8rem",
                    "fontSize": "11px",
                    "textTransform": "uppercase",
                    "letterSpacing": "0.04em",
                    "color": COLOR_MUTED,
                    "borderBottom": f"1px solid {COLOR_BORDER}",
                },
            )
            for col in columns
        ]
    )

    body_rows = []
    for i, row in enumerate(rows):
        cells = []
        for col in columns:
            value = row.get(col, "")
            if col == "REROUTED_TO_ZONE" and value in zone_colors:
                cell_content = html.Span(
                    str(value),
                    style={
                        "background": zone_colors[value] + "22",
                        "color": zone_colors[value],
                        "padding": "0.15rem 0.55rem",
                        "borderRadius": "999px",
                        "fontSize": "12px",
                        "fontWeight": "600",
                    },
                )
            else:
                cell_content = str(value)
            cells.append(
                html.Td(
                    cell_content,
                    style={"padding": "0.5rem 0.8rem", "fontSize": "13px", "borderBottom": f"1px solid {COLOR_BORDER}"},
                )
            )
        body_rows.append(html.Tr(cells, style={"background": "#FAFAFC" if i % 2 else "transparent"}))

    return html.Table(
        [html.Thead(header), html.Tbody(body_rows)],
        style={"borderCollapse": "collapse", "width": "100%"},
    )


def create_dash_app(server, url_base_pathname, metadata):
    app = Dash(
        __name__,
        server=server,
        routes_pathname_prefix="/",
        requests_pathname_prefix=url_base_pathname.rstrip("/") + "/",
        title=metadata.get("title", "Convoy Fleet Analytics"),
    )

    app.index_string = """<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <title>{%title%}</title>
        {%favicon%}
        {%css%}
        <link rel="preconnect" href="https://fonts.googleapis.com">
        <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
        <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet">
        <style>
            body { font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
        </style>
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>"""

    app.layout = html.Div(
        [
            dcc.Interval(id="refresh", interval=15000, n_intervals=0),
            html.Div(
                [
                    html.H1(
                        metadata.get("title", "Convoy Fleet Analytics"),
                        style={"margin": 0, "fontSize": "26px", "fontWeight": "800", "color": COLOR_TEXT},
                    ),
                    html.P(
                        metadata.get("description", "Live Exasol analytics workspace."),
                        style={"margin": "0.3rem 0 0", "color": COLOR_MUTED},
                    ),
                ],
                style={"marginBottom": "1.3rem"},
            ),
            dcc.Tabs(
                [
                    dcc.Tab(
                        label="System Health",
                        children=[
                            html.Div(id="health-caption", style={"color": COLOR_MUTED, "margin": "1rem 0"}),
                            html.Div(
                                id="health-summary",
                                style={"display": "grid", "gridTemplateColumns": "repeat(4, minmax(0, 1fr))", "gap": "1rem"},
                            ),
                            html.Div(
                                [
                                    dcc.Graph(id="monitor-chart", style={"flex": "1"}),
                                    dcc.Graph(id="usage-chart", style={"flex": "1"}),
                                ],
                                style={"display": "flex", "gap": "1rem", "marginTop": "1rem"},
                            ),
                        ],
                    ),
                    dcc.Tab(
                        label="Query History",
                        children=[
                            html.P(
                                "Recent activity from EXA_SQL_LAST_DAY for live review before promotion.",
                                style={"color": COLOR_MUTED, "marginTop": "1rem"},
                            ),
                            html.Div(id="sql-history-table"),
                        ],
                    ),
                    dcc.Tab(
                        label="Business Analytics",
                        children=[
                            html.P(BUSINESS_CAPTION, id="business-caption", style={"color": COLOR_MUTED, "margin": "1rem 0 1.3rem"}),

                            html.Div(
                                id="business-summary",
                                style={"display": "grid", "gridTemplateColumns": "repeat(3, minmax(0, 1fr))", "gap": "1rem"},
                            ),

                            html.H3("Insights", style={"marginTop": "1.6rem", "marginBottom": "0.6rem", "fontSize": "16px"}),
                            html.Div(id="business-insights"),

                            html.Div(
                                [
                                    html.Div(
                                        [
                                            html.H3("Route Changes Over Time", style={"marginTop": 0, "marginBottom": "0.6rem", "fontSize": "16px"}),
                                            dcc.Graph(id="business-chart"),
                                        ],
                                        style={"flex": "1.4", "minWidth": 0},
                                    ),
                                    html.Div(
                                        [
                                            html.H3("Demand Forecast", style={"marginTop": 0, "marginBottom": "0.6rem", "fontSize": "16px"}),
                                            html.Div(id="business-demand-panel"),
                                        ],
                                        style={"flex": "1", "minWidth": "280px"},
                                    ),
                                ],
                                style={"display": "flex", "gap": "1.2rem", "marginTop": "1.6rem", "alignItems": "stretch", "flexWrap": "wrap"},
                            ),

                            html.H3("Action Items", style={"marginTop": "1.6rem", "marginBottom": "0.6rem", "fontSize": "16px"}),
                            html.Div(id="business-actions"),

                            html.H3(
                                "Reroute Detail — Vehicle → Zone by Run",
                                style={"marginTop": "1.6rem", "marginBottom": "0.6rem", "fontSize": "16px"},
                            ),
                            html.Div(id="business-table", style={**CARD_STYLE, "padding": 0, "overflowX": "auto"}),
                        ],
                    ),
                ]
            ),
        ],
        style={
            "fontFamily": FONT_FAMILY,
            "margin": "2rem auto",
            "maxWidth": "1280px",
            "padding": "0 1.5rem",
            "color": COLOR_TEXT,
        },
    )

    @app.callback(
        Output("health-caption", "children"),
        Output("health-summary", "children"),
        Output("monitor-chart", "figure"),
        Output("usage-chart", "figure"),
        Output("sql-history-table", "children"),
        Output("business-summary", "children"),
        Output("business-insights", "children"),
        Output("business-chart", "figure"),
        Output("business-demand-panel", "children"),
        Output("business-actions", "children"),
        Output("business-table", "children"),
        Input("refresh", "n_intervals"),
    )
    def refresh_dashboard(_n_intervals):
        meta_rows = load_rows(server, metadata, __file__, "queries/system/meta.sql")
        monitor_rows = load_rows(server, metadata, __file__, "queries/system/monitor.sql")
        usage_rows = load_rows(server, metadata, __file__, "queries/system/usage.sql")
        sql_rows = load_rows(server, metadata, __file__, "queries/system/sql_hist.sql")
        business_summary = load_row(server, metadata, __file__, "queries/business/summary.sql")
        business_trend = load_rows(server, metadata, __file__, "queries/business/trend.sql")
        business_detail = load_rows(server, metadata, __file__, "queries/business/detail.sql")
        business_demand = load_rows(server, metadata, __file__, "queries/business/demand.sql")

        if has_error(meta_rows):
            error = meta_rows[0]["_error"]
            error_panel = render_error_panel(error)
            return (
                error, error_panel, _empty_figure(error), _empty_figure(error), error_panel,
                error_panel, error_panel, _empty_figure(error), error_panel, error_panel, error_panel,
            )

        # ---- System Health (unchanged from the schema scaffold) ----
        version = next((row.get("PARAM_VALUE") for row in meta_rows if row.get("PARAM_NAME") == "databaseProductVersion"), "?")
        caption = (
            f"Exasol system view · version {version} · "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}"
        )
        health_cards = _metric_cards(
            {
                "Version": (version, None),
                "Monitor Samples": (len([row for row in monitor_rows if "_error" not in row]), None),
                "Usage Samples": (len([row for row in usage_rows if "_error" not in row]), None),
                "SQL History Rows": (len([row for row in sql_rows if "_error" not in row]), None),
            }
        )

        monitor_figure = go.Figure()
        if monitor_rows and not has_error(monitor_rows):
            monitor_figure.add_trace(go.Scatter(x=[r.get("T") for r in monitor_rows], y=[r.get("CPU") for r in monitor_rows], mode="lines", name="CPU"))
            monitor_figure.add_trace(go.Scatter(x=[r.get("T") for r in monitor_rows], y=[r.get("RAM") for r in monitor_rows], mode="lines", name="RAM"))
            monitor_figure.update_layout(font={"family": FONT_FAMILY})
        elif has_error(monitor_rows):
            monitor_figure = _empty_figure(f"Exasol query failed for queries/system/monitor.sql: {monitor_rows[0]['_error']}")
        else:
            monitor_figure = _empty_figure("No monitor data available.")

        usage_figure = go.Figure()
        if usage_rows and not has_error(usage_rows):
            usage_figure.add_trace(go.Bar(x=[r.get("T") for r in usage_rows], y=[r.get("QUERIES") for r in usage_rows], name="Queries"))
            usage_figure.add_trace(go.Scatter(x=[r.get("T") for r in usage_rows], y=[r.get("USERS") for r in usage_rows], name="Users", yaxis="y2"))
            usage_figure.update_layout(yaxis2={"overlaying": "y", "side": "right"}, font={"family": FONT_FAMILY})
        elif has_error(usage_rows):
            usage_figure = _empty_figure(f"Exasol query failed for queries/system/usage.sql: {usage_rows[0]['_error']}")
        else:
            usage_figure = _empty_figure("No usage data available.")

        if sql_rows and not has_error(sql_rows):
            counts = Counter(row.get("COMMAND_CLASS", "Unknown") or "Unknown" for row in sql_rows)
            if counts:
                usage_figure.add_trace(
                    go.Pie(labels=list(counts.keys()), values=list(counts.values()), hole=0.55,
                           domain={"x": [0.72, 1.0], "y": [0.52, 1.0]}, name="SQL Mix")
                )

        # ---- Business Analytics ----
        if has_error(business_summary):
            business_summary_cards = render_error_panel(business_summary["_error"])
            total_disruptions = total_rerouted = total_runs = None
            runs_with_recompute = avg_recompute = None
        else:
            total_disruptions = business_summary.get("TOTAL_DISRUPTIONS") or 0
            total_rerouted = business_summary.get("TOTAL_VEHICLES_REROUTED") or 0
            total_runs = business_summary.get("TOTAL_RUNS") or 0
            runs_with_recompute = business_summary.get("RUNS_WITH_RECOMPUTE_TIME") or 0
            avg_recompute = business_summary.get("AVG_RECOMPUTE_SECONDS")

            if runs_with_recompute > 0 and avg_recompute is not None:
                recompute_value = f"{avg_recompute:.2f}s"
                recompute_sublabel = (
                    f"From CONVOY.RUNS — {runs_with_recompute} run"
                    f"{'s' if runs_with_recompute != 1 else ''} tracked so far"
                )
            else:
                recompute_value = None
                recompute_sublabel = "No runs logged yet since CONVOY.RUNS was added — trigger a disruption to start tracking"

            business_summary_cards = _metric_cards(
                {
                    "Disruptions Triggered": (total_disruptions, "Road-closure events simulated to date"),
                    "Vehicles Rerouted (All-Time)": (total_rerouted, "Across the current 5-vehicle fleet"),
                    "Avg. Recompute Time": (recompute_value, recompute_sublabel),
                }
            )

        if has_error(business_trend):
            business_figure = _empty_figure(f"Exasol query failed for queries/business/trend.sql: {business_trend[0]['_error']}")
            zone_totals = {}
        elif not business_trend:
            business_figure = _empty_figure("No disruption events recorded yet. Click \"Simulate road closure\" on the map to generate activity.")
            zone_totals = {}
        else:
            zone_totals = defaultdict(int)
            by_zone = defaultdict(lambda: {"x": [], "y": []})
            for row in business_trend:
                zone = row.get("ZONE_NAME") or "Unknown"
                by_zone[zone]["x"].append(row.get("EVENT_HOUR"))
                by_zone[zone]["y"].append(row.get("DISRUPTION_COUNT"))
                zone_totals[zone] += row.get("DISRUPTION_COUNT") or 0

            zone_names_sorted = sorted(zone_totals, key=zone_totals.get, reverse=True)
            zone_colors = {zone: _zone_color(zone, i) for i, zone in enumerate(zone_names_sorted)}

            business_figure = go.Figure()
            for zone in zone_names_sorted:
                series = by_zone[zone]
                business_figure.add_trace(go.Bar(x=series["x"], y=series["y"], name=zone, marker_color=zone_colors[zone]))
            business_figure.update_layout(
                barmode="stack",
                font={"family": FONT_FAMILY},
                margin={"t": 10, "r": 10, "l": 40, "b": 40},
                legend={"orientation": "h", "y": -0.2},
                yaxis_title="Disruptions",
            )

        # Separate palette for the detail table: it colors REROUTED_TO_ZONE, a
        # different zone set than "which zone was closed" (zone_colors above,
        # scoped to the trend chart) -- reusing that map left every
        # non-Midtown destination uncolored.
        reroute_zone_names = sorted({row.get("REROUTED_TO_ZONE") for row in business_detail if row.get("REROUTED_TO_ZONE")})
        reroute_zone_colors = {zone: _zone_color(zone, i) for i, zone in enumerate(reroute_zone_names)}

        # ---- Insights (derived from the same query results, no extra round trips) ----
        insights = []
        if total_disruptions:
            insights.append(f"{total_disruptions} road-closure disruptions have been triggered, reoptimizing the fleet {total_runs} times.")
        if total_rerouted and total_runs:
            avg_per_run = total_rerouted / total_runs
            insights.append(
                f"Every disruption reroutes the full fleet — an average of {avg_per_run:.1f} vehicles per run."
            )
        if zone_totals:
            top_zone = max(zone_totals, key=zone_totals.get)
            top_share = zone_totals[top_zone] / sum(zone_totals.values()) * 100
            insights.append(f"“{top_zone}” accounts for {top_share:.0f}% of all disruptions tested so far.")
            if len(zone_totals) == 1:
                insights.append(
                    f"All disruption testing has targeted {top_zone} only — other zones' reroute behavior is unverified."
                )
        if runs_with_recompute and avg_recompute is not None:
            speed_note = "fast enough to feel instant in a live demo" if avg_recompute < 1 else "worth watching as fleet size grows"
            insights.append(f"The fleet re-optimizes in {avg_recompute:.2f}s on average — {speed_note}.")
        if not insights:
            insights.append("No disruption activity recorded yet — insights will populate once the demo has been run.")

        # ---- Action items ----
        actions = []
        if not runs_with_recompute:
            actions.append(
                "CONVOY.RUNS is now being logged, but has no runs yet — trigger a disruption to start "
                "tracking recompute time."
            )
        if not business_demand:
            actions.append(
                "CONVOY.DEMAND_PREDICTIONS is now being logged, but has no history yet — check back once "
                "a few /predictions polls have landed."
            )

        return (
            caption,
            health_cards,
            monitor_figure,
            usage_figure,
            _styled_table(sql_rows[:25], zone_colors={}),
            business_summary_cards,
            _insight_panel(insights),
            business_figure,
            _demand_forecast_panel(business_demand),
            _action_items_panel(actions),
            _styled_table(business_detail[:100], zone_colors=reroute_zone_colors),
        )

    return app



