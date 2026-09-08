"""
Train an XGBoost regression model that predicts pickup demand (trip count)
for each of Convoy's 6 zones, given hour-of-day and day-of-week.

Data source: NYC TLC Yellow Taxi trip records (public, no auth), one month
-- see README.md in this directory for the download command. TLC's 263
taxi zones are folded down to Convoy's 6 zones via zones.py.

Usage:
    .venv/bin/python train_demand_model.py
"""
import pandas as pd
import xgboost as xgb
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import train_test_split

from zones import CONVOY_ZONES, ZONE_TO_ID, tlc_zone_to_convoy_zone

TRIP_DATA_PATH = "data/yellow_tripdata_2026-05.parquet"
ZONE_LOOKUP_PATH = "data/taxi_zone_lookup.csv"
MODEL_PATH = "model.json"


def load_location_to_convoy_zone():
    lookup = pd.read_csv(ZONE_LOOKUP_PATH)
    lookup["convoy_zone"] = lookup["Zone"].apply(tlc_zone_to_convoy_zone)
    matched = lookup.dropna(subset=["convoy_zone"])
    print("TLC LocationIDs matched per Convoy zone:")
    for zone in CONVOY_ZONES:
        ids = matched.loc[matched["convoy_zone"] == zone, "LocationID"].tolist()
        print(f"  {zone}: {ids}")
    return dict(zip(matched["LocationID"], matched["convoy_zone"]))


def build_training_table():
    location_to_zone = load_location_to_convoy_zone()

    trips = pd.read_parquet(
        TRIP_DATA_PATH, columns=["tpep_pickup_datetime", "PULocationID"]
    )
    total_trips = len(trips)
    trips["zone"] = trips["PULocationID"].map(location_to_zone)
    trips = trips.dropna(subset=["zone"])
    print(f"\nTrips in one of Convoy's 6 zones: {len(trips):,} (of {total_trips:,} loaded)")

    trips["pickup_date"] = trips["tpep_pickup_datetime"].dt.date
    trips["hour_of_day"] = trips["tpep_pickup_datetime"].dt.hour

    # One row per (zone, date, hour) -- the actual training example --
    # with day_of_week derived from the date as a separate feature.
    counts = (
        trips.groupby(["zone", "pickup_date", "hour_of_day"])
        .size()
        .reset_index(name="pickup_count")
    )
    counts["day_of_week"] = pd.to_datetime(counts["pickup_date"]).dt.weekday
    counts["zone_id"] = counts["zone"].map(ZONE_TO_ID)
    return counts


def main():
    table = build_training_table()
    print(f"Training rows (zone x date x hour): {len(table):,}")

    features = table[["zone_id", "hour_of_day", "day_of_week"]]
    target = table["pickup_count"]

    X_train, X_test, y_train, y_test = train_test_split(
        features, target, test_size=0.2, random_state=42
    )

    model = xgb.XGBRegressor(
        n_estimators=200,
        max_depth=5,
        learning_rate=0.1,
        random_state=42,
    )
    model.fit(X_train, y_train)

    preds = model.predict(X_test)
    mae = mean_absolute_error(y_test, preds)
    print(f"\nTest MAE: {mae:.2f} pickups (mean actual count: {y_test.mean():.2f})")

    model.save_model(MODEL_PATH)
    print(f"Saved model to {MODEL_PATH}")


if __name__ == "__main__":
    main()
