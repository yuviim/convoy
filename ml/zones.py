"""
Shared zone definitions for the Convoy demand model.

Convoy's 6 zones (see ../01_schema.sql / ../seed_data.py) don't exist as a
concept in NYC TLC's trip data, which uses its own 263 "taxi zones"
(LocationID -> Zone name, see data/taxi_zone_lookup.csv). Each Convoy zone
name happens to match one or more real TLC zone names by keyword, so we
fold TLC's LocationIDs down to Convoy's 6 zones for training and
prediction, and simply drop pickups outside all 6.
"""

CONVOY_ZONES = [
    "Midtown",
    "Financial Dist",
    "Williamsburg",
    "Astoria",
    "Upper West Side",
    "Chelsea",
]

ZONE_TO_ID = {name: i for i, name in enumerate(CONVOY_ZONES)}

# Substring (case-insensitive) to match against TLC's "Zone" column.
_ZONE_KEYWORDS = {
    "Midtown": "midtown",
    "Financial Dist": "financial district",
    "Williamsburg": "williamsburg",
    "Astoria": "astoria",
    "Upper West Side": "upper west side",
    "Chelsea": "chelsea",
}


def tlc_zone_to_convoy_zone(tlc_zone_name):
    """Map a TLC 'Zone' name to one of CONVOY_ZONES, or None if no match."""
    if not isinstance(tlc_zone_name, str):
        return None
    lower = tlc_zone_name.lower()
    for convoy_zone, keyword in _ZONE_KEYWORDS.items():
        if keyword in lower:
            return convoy_zone
    return None
