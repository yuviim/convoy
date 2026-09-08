-- Runs on the stock PYTHON3 language container (flavor python-3.12,
-- installed via `exasol slc install PYTHON3`) that ships with Exasol
-- Personal Local -- no custom Script Language Container, BucketFS upload,
-- or cloud instance required. The assignment is solved exactly with
-- scipy's Hungarian algorithm (linear_sum_assignment) instead of an
-- OR-Tools MILP; see README.md for why.

OPEN SCHEMA CONVOY;

CREATE OR REPLACE PYTHON3 SET SCRIPT CONVOY.REOPTIMIZE_FLEET(
    GROUP_KEY       VARCHAR(10),
    ROW_TYPE        VARCHAR(10),
    ID              INT,
    LAT             DOUBLE,
    LON             DOUBLE,
    DEMAND_SCORE    DOUBLE,
    CLOSED_ZONE_ID  INT
)
EMITS (VEHICLE_ID INT, ASSIGNED_ZONE_ID INT, NEW_LAT DOUBLE, NEW_LON DOUBLE) AS

import math

def haversine(lat1, lon1, lat2, lon2):
    R = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

def run(ctx):
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    vehicles, zones, closed_zone_id = [], [], None
    while True:
        if ctx.ROW_TYPE == 'VEHICLE':
            vehicles.append({'id': ctx.ID, 'lat': ctx.LAT, 'lon': ctx.LON})
            closed_zone_id = ctx.CLOSED_ZONE_ID
        else:
            zones.append({'id': ctx.ID, 'lat': ctx.LAT, 'lon': ctx.LON, 'demand': ctx.DEMAND_SCORE or 0})
        if not ctx.next():
            break

    zones = [z for z in zones if z['id'] != closed_zone_id]
    n_v, n_z = len(vehicles), len(zones)
    if n_v == 0 or n_z == 0:
        return

    # soft capacity so vehicles don't all pile into one zone: give each
    # zone `cap` identical slots/columns so linear_sum_assignment (which
    # is strictly one-to-one) can still send several vehicles to one zone.
    cap = max(1, n_v // n_z + 1)
    cost = np.zeros((n_v, n_z * cap))
    for i in range(n_v):
        for j in range(n_z):
            dist = haversine(vehicles[i]['lat'], vehicles[i]['lon'], zones[j]['lat'], zones[j]['lon'])
            cost[i, j * cap:(j + 1) * cap] = dist - zones[j]['demand'] * 50

    row_ind, col_ind = linear_sum_assignment(cost)

    for i, col in zip(row_ind, col_ind):
        zone = zones[col // cap]
        ctx.emit(vehicles[i]['id'], zone['id'], zone['lat'], zone['lon'])
/
