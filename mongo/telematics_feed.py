"""
Simulates a live telematics feed: every few seconds, nudges each
vehicle's lat/lon by a small random amount and bumps updated_at.

From this point on, MongoDB's convoy.vehicles collection -- not Exasol's
CONVOY.VEHICLES -- is the source of truth for vehicle position. Run
migrate_vehicles.py once first to seed it.

Usage:
    ../.venv/bin/python telematics_feed.py
    (Ctrl+C to stop)
"""
import random
import time
from datetime import datetime, timezone

from pymongo import MongoClient

MONGO_URI = "mongodb://127.0.0.1:27017"
MONGO_DB = "convoy"
MONGO_COLLECTION = "vehicles"

TICK_SECONDS = 4
NUDGE_DEGREES = 0.0004  # roughly +/-30-40m per tick, small GPS-jitter-like moves


def nudge(value):
    return value + random.uniform(-NUDGE_DEGREES, NUDGE_DEGREES)


def main():
    client = MongoClient(MONGO_URI)
    collection = client[MONGO_DB][MONGO_COLLECTION]

    if collection.count_documents({}) == 0:
        print("convoy.vehicles is empty -- run migrate_vehicles.py first.")
        return

    print(f"Nudging vehicle positions every {TICK_SECONDS}s. Ctrl+C to stop.")
    try:
        while True:
            now = datetime.now(timezone.utc)
            for doc in collection.find({}, {"vehicle_id": 1, "lat": 1, "lon": 1}):
                collection.update_one(
                    {"_id": doc["_id"]},
                    {"$set": {
                        "lat": nudge(doc["lat"]),
                        "lon": nudge(doc["lon"]),
                        "updated_at": now,
                    }},
                )
            print(f"[{now.isoformat(timespec='seconds')}] nudged "
                  f"{collection.count_documents({})} vehicles")
            time.sleep(TICK_SECONDS)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
