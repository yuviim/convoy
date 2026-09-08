# Convoy Fleet Analytics — dash-server dashboard

Source for the `convoy-analytics` dashboard hosted by
[`dash-server`](https://github.com/exasol-labs/dash-server), an agent-operated
Dash host for Exasol-backed apps. This mirrors what's actually deployed —
dash-server owns the live copy (with GitOps revision history) in its own
instance directory; these files are checked in here so the dashboard's
source lives alongside the rest of Convoy instead of only inside a
dash-server instance nobody else has.

Three tabs:

- **System Health** — live Exasol version/CPU/RAM/query-mix, from the stock
  `exasol-analytics` scaffold (`queries/system/*.sql`, unmodified).
- **Query History** — recent `EXA_SQL_LAST_DAY` activity (stock scaffold).
- **Business Analytics** — hand-written for Convoy (`app.py`'s business
  section, `queries/business/*.sql`): disruption/reroute KPIs, insights and
  action items generated from the query results, a stacked "Route Changes
  Over Time" chart from `CONVOY.DISRUPTIONS`, a "Demand Forecast" trend from
  `CONVOY.DEMAND_PREDICTIONS`, and a color-coded vehicle→zone reroute table
  from `CONVOY.ASSIGNMENTS`.

## Redeploying

1. Install and start `dash-server` with an Exasol profile named `convoy`
   pointing at this project's Exasol instance (`DASH_SERVER_EXASOL_DSN`,
   `DASH_SERVER_EXASOL_USER`, `EXA_PASSWORD` — see `dash-server`'s own
   README). Exasol Personal needs `DASH_SERVER_EXASOL_TLS_VERIFY=false`
   (self-signed cert).
2. Through an MCP client connected to `dash-server`, call
   `app_create_from_files` with `template=exasol-analytics`, `name`,
   `dash-app.json`, `app.py`, `requirements.txt`, and every file under
   `queries/` from this directory. The server injects
   `dash_server_exasol.py` for you, but it's also checked in here verbatim
   (it's the stock scaffold helper, unmodified) in case you want to read it
   without a running server.
3. `app_deploy_draft` with `deployment_target=live`.

`SCHEMA_NOTES.md` documents the schema `app_scaffold_from_schema` originally
introspected to seed this app (`CONVOY.ASSIGNMENTS`) before the Business
Analytics tab was rewritten by hand.
