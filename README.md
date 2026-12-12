# Convoy — fleet re-optimization demo on Exasol Personal

A fleet re-optimization demo built entirely on the local, no-cloud
[Exasol Personal Local Starter Kit](https://github.com/exasol-labs/exasol-personal-local-starterkit).
Closing a road triggers a real in-database re-optimization UDF; a trained
demand model predicts ride demand per zone and drives proactive rebalancing;
live vehicle telematics come from MongoDB through an Exasol Virtual Schema.

## How this was built

I built this with Claude Code as a pair programmer. The architecture, the design decisions and the trade-offs described here are my own, and I can walk through any part of the code.

## Architecture

- **Exasol Personal** (local, no cloud account, no BucketFS) — the database
  and the re-optimization UDF.
- **MongoDB** (`convoy.vehicles`) — the live source of truth for vehicle
  position, federated into Exasol via the
  [`exasol-mongodb-vs`](https://github.com/exasol-labs/exasol-mongodb-vs)
  Virtual Schema connector (Rust UDF, registered through
  [`language-container-rs`](https://github.com/exasol-labs/language-container-rs)).
- **FastAPI** (`main.py`) — the API layer between the frontend and Exasol.
- **XGBoost demand model** (`ml/`) — trained on NYC TLC trip data, predicts
  rides/hour per zone.
- **Leaflet frontend** (`frontend/index.html`) — live map with real
  OSRM road-following routes, a persistent event log, and two demo triggers.
- **dash-server dashboard** (`dashboard/convoy-analytics/`) — an
  agent-operated [`dash-server`](https://github.com/exasol-labs/dash-server)
  app with manager-facing KPIs, insights, and action items derived straight
  from `CONVOY.*` tables.

## 1. Database schema and seed data

```
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -c "print(open('01_schema.sql').read())"   # inspect first
# run 01_schema.sql against your local Exasol Personal instance
python seed_data.py
```

`seed_data.py` seeds `CONVOY.ZONES` (6 NYC zones) and `CONVOY.VEHICLES` (5
vehicles). Update `DSN`/`USER`/`PASSWORD` at the top of the script for your
deployment.

## 2. Re-optimization UDF

Run `02_udf_reoptimize.sql` — creates `CONVOY.REOPTIMIZE_FLEET`, a Python UDF
using `scipy.optimize.linear_sum_assignment` (a Hungarian-algorithm stand-in
for OR-Tools, since the stock `python-3.12` Script Language Container that
ships with Exasol Personal doesn't include OR-Tools and Personal has no
BucketFS to upload a custom one). Hand-test it directly in SQL before wiring
the API:

```sql
SELECT CONVOY.REOPTIMIZE_FLEET(GROUP_KEY, ROW_TYPE, ID, LAT, LON, DEMAND_SCORE, CLOSED_ZONE_ID)
FROM ( ... );  -- see main.py's /disrupt handler for the exact query shape
```

## 3. Demand model

```
cd ml
pip install -r requirements.txt
python train_demand_model.py   # downloads NYC TLC data, trains, prints MAE, writes model.json
```

`predict_demand.py` exposes `predict_current_demand(hour_of_day=None, day_of_week=None)`,
imported directly by `main.py`.

## 4. Live vehicle positions via MongoDB + Virtual Schema

```
cd mongo
python migrate_vehicles.py     # one-time copy from CONVOY.VEHICLES into convoy.vehicles
python telematics_feed.py      # continuously nudges lat/lon every few seconds
```

From this point Mongo is the source of truth for position, not
`CONVOY.VEHICLES`. Follow `exasol-mongodb-vs`'s own install docs to register
the Virtual Schema (`MONGO_CONVOY`) pointing at `convoy.vehicles` — on Exasol
Personal (local, no cloud account) this goes through
`language-container-rs`'s `scripts/install.sh --deployment <name>`, which
copies a prebuilt Rust language container over SSH straight onto the
deployment VM.

## 5. API

```
uvicorn main:app --reload --port 8010
```

- `GET /fleet` — live vehicle positions, read from the `MONGO_CONVOY` virtual table
- `GET /zones` — the 6 zones and their static demand scores
- `GET /predictions` — current (or `hour_of_day`/`day_of_week`) predicted demand per zone;
  a genuine "current" poll (no query params) also logs one row per zone to
  `CONVOY.DEMAND_PREDICTIONS`, powering the dashboard's demand-forecast trend
- `POST /disrupt {"closed_zone_id": 1}` — closes a zone, re-optimizes the whole
  fleet against live Mongo-backed positions, returns new assignments,
  recompute time, and vehicles-rerouted count; also writes the run's
  `recompute_seconds` to `CONVOY.RUNS` (the only place that number is
  persisted — the API response is otherwise the only place it ever existed)

## 6. Frontend

```
cd frontend
python -m http.server 5500
```

Open `http://127.0.0.1:5500/index.html`. Two demo triggers:

- **Predict demand** — snapshots `/predictions`, dispatches the nearest idle
  vehicle to the highest-demand zone with a real OSRM road-following route.
- **Simulate road closure** — calls `POST /disrupt`, animates every
  reassigned vehicle's reroute.

Both log to the persistent event log (Demand Prediction / Road Closures
columns); entries are clickable and fly the map to the relevant zone.

## 7. Business Analytics Dashboard (dash-server)

Source in `dashboard/convoy-analytics/` — see
[`dashboard/README.md`](dashboard/README.md) for what it shows and how to
redeploy it against [`dash-server`](https://github.com/exasol-labs/dash-server),
an agent-operated Dash host. The Business Analytics tab was generated by
`app_scaffold_from_schema` introspecting `CONVOY.ASSIGNMENTS`, then hand-written
from there: disruption/reroute KPIs, auto-generated insights and action items,
and a demand-forecast trend from `CONVOY.DEMAND_PREDICTIONS`.
