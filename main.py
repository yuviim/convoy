"""
Convoy - trigger API.
POST /disrupt with a zone_id to close, get back the re-optimized fleet
assignments computed by CONVOY.REOPTIMIZE_FLEET (OR-Tools inside Exasol).
"""
import os
import sys
import time
import uuid
from datetime import datetime

import pyexasol
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ml/predict_demand.py loads the trained XGBoost demand model; imported
# directly (not shelled out to) so /predictions can reuse its cached model.
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "ml"))
from predict_demand import predict_current_demand  # noqa: E402

DSN = "127.0.0.1:8563"
USER = "sys"
PASSWORD = open(os.path.expanduser(
    "~/.exasol-starter-kit/credentials/personal_sys_password"
)).read().strip()

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)


class DisruptRequest(BaseModel):
    closed_zone_id: int


class VehicleAssignment(BaseModel):
    vehicle_id: int
    assigned_zone_id: int
    new_lat: float
    new_lon: float


class DisruptResponse(BaseModel):
    run_id: str
    vehicles_rerouted: int
    recompute_seconds: float
    assignments: list[VehicleAssignment]


def get_conn():
    return pyexasol.connect(
        dsn=DSN, user=USER, password=PASSWORD,
        websocket_sslopt={"cert_reqs": 0},
    )


@app.get("/fleet")
def get_fleet():
    # Vehicle position now lives in MongoDB (see mongo/telematics_feed.py) and
    # reaches Exasol only through the MONGO_CONVOY virtual schema -- CONVOY.VEHICLES
    # is no longer read.
    conn = get_conn()
    rows = conn.execute(
        'SELECT "vehicle_id", "lat", "lon", "status" FROM MONGO_CONVOY."VEHICLES"'
    ).fetchall()
    conn.close()
    return [{"vehicle_id": int(r[0]), "lat": r[1], "lon": r[2], "status": r[3]} for r in rows]


@app.get("/zones")
def get_zones():
    conn = get_conn()
    rows = conn.execute(
        "SELECT ZONE_ID, ZONE_NAME, CENTER_LAT, CENTER_LON, DEMAND_SCORE FROM CONVOY.ZONES"
    ).fetchall()
    conn.close()
    return [
        {"zone_id": r[0], "name": r[1], "lat": r[2], "lon": r[3], "demand_score": r[4]}
        for r in rows
    ]


@app.get("/predictions")
def get_predictions(
    hour_of_day: int | None = Query(None, ge=0, le=23),
    day_of_week: int | None = Query(None, ge=0, le=6),
):
    # Omit both to get predictions for right now (the original behavior);
    # pass both to get predictions for an arbitrary hour/day -- used by
    # the frontend to compare against a real past hour, since the model
    # itself doesn't vary within an hour.
    is_live_poll = hour_of_day is None and day_of_week is None
    predictions = predict_current_demand(hour_of_day=hour_of_day, day_of_week=day_of_week)

    if is_live_poll:
        # Only log genuine "right now" polls -- logging the frontend's
        # explicit past-hour comparison calls too would pollute the
        # dashboard's demand-forecast history with synthetic backfill.
        now = datetime.now()
        conn = get_conn()
        zone_ids = dict(conn.execute("SELECT ZONE_NAME, ZONE_ID FROM CONVOY.ZONES").fetchall())
        conn.import_from_iterable(
            [
                (zone_ids[zone], score, now.hour, now.weekday())
                for zone, score in predictions.items()
                if zone in zone_ids
            ],
            ("CONVOY", "DEMAND_PREDICTIONS"),
            import_params={"columns": ["ZONE_ID", "PREDICTED_RIDES", "HOUR_OF_DAY", "DAY_OF_WEEK"]},
        )
        conn.close()

    return predictions


@app.post("/disrupt", response_model=DisruptResponse)
def disrupt(req: DisruptRequest):
    conn = get_conn()
    run_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()

    conn.execute(
        "INSERT INTO CONVOY.DISRUPTIONS (ZONE_ID, DISRUPTION_TYPE) VALUES ({zone_id}, 'ROAD_CLOSURE')",
        {"zone_id": req.closed_zone_id},
    )

    rows = conn.execute(
        """
        SELECT CONVOY.REOPTIMIZE_FLEET(GROUP_KEY, ROW_TYPE, ID, LAT, LON, DEMAND_SCORE, CLOSED_ZONE_ID)
        FROM (
            SELECT 'FLEET' AS GROUP_KEY, 'VEHICLE' AS ROW_TYPE, "vehicle_id" AS ID, "lat" AS LAT, "lon" AS LON,
                   CAST(NULL AS DOUBLE) AS DEMAND_SCORE, {closed_zone_id} AS CLOSED_ZONE_ID
            FROM MONGO_CONVOY."VEHICLES"
            UNION ALL
            SELECT 'FLEET', 'ZONE', ZONE_ID, CENTER_LAT, CENTER_LON, DEMAND_SCORE, {closed_zone_id}
            FROM CONVOY.ZONES
        )
        GROUP BY GROUP_KEY
        """,
        {"closed_zone_id": req.closed_zone_id},
    ).fetchall()

    elapsed = round(time.perf_counter() - start, 2)

    assignments = [
        VehicleAssignment(vehicle_id=r[0], assigned_zone_id=r[1], new_lat=r[2], new_lon=r[3])
        for r in rows
    ]

    if assignments:
        conn.import_from_iterable(
            [(run_id, a.vehicle_id, a.assigned_zone_id, a.new_lat, a.new_lon) for a in assignments],
            ("CONVOY", "ASSIGNMENTS"),
            import_params={"columns": ["RUN_ID", "VEHICLE_ID", "ASSIGNED_ZONE_ID", "NEW_LAT", "NEW_LON"]},
        )

    conn.import_from_iterable(
        [(run_id, req.closed_zone_id, len(assignments), elapsed)],
        ("CONVOY", "RUNS"),
        import_params={"columns": ["RUN_ID", "CLOSED_ZONE_ID", "VEHICLES_REROUTED", "RECOMPUTE_SECONDS"]},
    )

    conn.close()

    return DisruptResponse(
        run_id=run_id,
        vehicles_rerouted=len(assignments),
        recompute_seconds=elapsed,
        assignments=assignments,
    )
