"""
Seeds CONVOY.VEHICLES and CONVOY.ZONES with sample NYC-area data.
Run once after applying 01_schema.sql.
"""
import os
import random
import pyexasol

DSN = "127.0.0.1:8563"
USER = "sys"
PASSWORD = open(os.path.expanduser(
    "~/.exasol-starter-kit/credentials/personal_sys_password"
)).read().strip()

ZONES = [
    (1, "Midtown",       40.7549, -73.9840, 0.8),
    (2, "Financial Dist", 40.7075, -74.0113, 0.4),
    (3, "Williamsburg",  40.7081, -73.9571, 0.6),
    (4, "Astoria",       40.7644, -73.9235, 0.3),
    (5, "Upper West Side", 40.7870, -73.9754, 0.5),
    (6, "Chelsea",       40.7465, -74.0014, 0.7),
]

def random_point_near(lat, lon, spread=0.02):
    return lat + random.uniform(-spread, spread), lon + random.uniform(-spread, spread)

def main():
    conn = pyexasol.connect(
        dsn=DSN, user=USER, password=PASSWORD,
        websocket_sslopt={"cert_reqs": 0},
    )

    conn.execute("DELETE FROM CONVOY.VEHICLES")
    conn.execute("DELETE FROM CONVOY.ZONES")

    zone_rows = ZONES
    conn.import_from_iterable(
        zone_rows,
        ("CONVOY", "ZONES"),
        import_params={"columns": ["ZONE_ID", "ZONE_NAME", "CENTER_LAT", "CENTER_LON", "DEMAND_SCORE"]},
    )

    vehicle_rows = []
    for vid in range(1, 6):  # 5 vehicles -- small enough to track individually
        base_zone = random.choice(ZONES)
        lat, lon = random_point_near(base_zone[2], base_zone[3])
        vehicle_rows.append((vid, lat, lon, "ACTIVE"))

    conn.import_from_iterable(
        vehicle_rows,
        ("CONVOY", "VEHICLES"),
        import_params={"columns": ["VEHICLE_ID", "LAT", "LON", "STATUS"]},
    )

    print(f"Seeded {len(zone_rows)} zones and {len(vehicle_rows)} vehicles.")
    conn.close()

if __name__ == "__main__":
    main()
