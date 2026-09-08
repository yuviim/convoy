"""
One-time migration: copies the current rows in CONVOY.VEHICLES (Exasol)
into MongoDB's convoy.vehicles collection as flat documents.

After this runs, telematics_feed.py treats Mongo as the source of truth
for vehicle position -- Exasol's CONVOY.VEHICLES is left untouched and is
not read again by anything in this mongo/ directory.

Usage:
    ../.venv/bin/python migrate_vehicles.py
"""
import os
from datetime import datetime, timezone

import pyexasol
from pymongo import MongoClient

EXASOL_DSN = "127.0.0.1:8563"
EXASOL_USER = "sys"
EXASOL_PASSWORD = open(os.path.expanduser(
    "~/.exasol-starter-kit/credentials/personal_sys_password"
)).read().strip()

MONGO_URI = "mongodb://127.0.0.1:27017"
MONGO_DB = "convoy"
MONGO_COLLECTION = "vehicles"


def fetch_vehicles_from_exasol():
    conn = pyexasol.connect(
        dsn=EXASOL_DSN, user=EXASOL_USER, password=EXASOL_PASSWORD,
        websocket_sslopt={"cert_reqs": 0},
    )
    rows = conn.execute(
        "SELECT VEHICLE_ID, LAT, LON, STATUS FROM CONVOY.VEHICLES ORDER BY VEHICLE_ID"
    ).fetchall()
    conn.close()
    return rows


def main():
    rows = fetch_vehicles_from_exasol()
    if not rows:
        print("No rows found in CONVOY.VEHICLES -- nothing to migrate.")
        return

    now = datetime.now(timezone.utc)
    documents = [
        {
            "vehicle_id": vehicle_id,
            "lat": lat,
            "lon": lon,
            "status": status,
            "updated_at": now,
        }
        for vehicle_id, lat, lon, status in rows
    ]

    client = MongoClient(MONGO_URI)
    collection = client[MONGO_DB][MONGO_COLLECTION]

    # Re-runnable: replace by vehicle_id rather than blindly inserting,
    # so migrating twice doesn't duplicate documents.
    for doc in documents:
        collection.replace_one({"vehicle_id": doc["vehicle_id"]}, doc, upsert=True)

    print(f"Migrated {len(documents)} vehicles from CONVOY.VEHICLES into "
          f"{MONGO_DB}.{MONGO_COLLECTION}.")
    client.close()


if __name__ == "__main__":
    main()
