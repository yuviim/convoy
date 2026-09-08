-- Convoy - schema
-- Run against a fresh Exasol Personal Local / SaaS instance.
-- Note: avoid reserved words as bare column names (TIMESTAMP, OPEN, etc).

CREATE SCHEMA IF NOT EXISTS CONVOY;
OPEN SCHEMA CONVOY;

CREATE OR REPLACE TABLE CONVOY.VEHICLES (
    VEHICLE_ID       INT             NOT NULL,
    LAT              DOUBLE          NOT NULL,
    LON              DOUBLE          NOT NULL,
    STATUS           VARCHAR(20)     DEFAULT 'ACTIVE',
    LAST_UPDATED_AT  TIMESTAMP       DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (VEHICLE_ID)
);

CREATE OR REPLACE TABLE CONVOY.ZONES (
    ZONE_ID          INT             NOT NULL,
    ZONE_NAME        VARCHAR(60),
    CENTER_LAT       DOUBLE          NOT NULL,
    CENTER_LON       DOUBLE          NOT NULL,
    DEMAND_SCORE     DOUBLE          DEFAULT 0,
    PRIMARY KEY (ZONE_ID)
);

CREATE OR REPLACE TABLE CONVOY.DISRUPTIONS (
    DISRUPTION_ID    INT IDENTITY,
    ZONE_ID          INT,
    DISRUPTION_TYPE  VARCHAR(30),
    CREATED_AT       TIMESTAMP       DEFAULT CURRENT_TIMESTAMP
);

CREATE OR REPLACE TABLE CONVOY.ASSIGNMENTS (
    RUN_ID           VARCHAR(40)     NOT NULL,
    VEHICLE_ID       INT             NOT NULL,
    ASSIGNED_ZONE_ID INT,
    NEW_LAT          DOUBLE,
    NEW_LON          DOUBLE,
    COMPUTED_AT      TIMESTAMP       DEFAULT CURRENT_TIMESTAMP
);

-- One row per POST /disrupt call, holding what CONVOY.ASSIGNMENTS never
-- captured -- recompute_seconds -- since main.py logged it in the JSON
-- response only, never to Exasol. Powers the Business Analytics
-- dashboard's "Avg. Recompute Time" KPI.
CREATE OR REPLACE TABLE CONVOY.RUNS (
    RUN_ID             VARCHAR(40)  NOT NULL,
    CLOSED_ZONE_ID     INT,
    VEHICLES_REROUTED  INT,
    RECOMPUTE_SECONDS  DOUBLE,
    CREATED_AT         TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

-- One row per zone per genuine "current" GET /predictions poll (not the
-- explicit hour_of_day/day_of_week lookups the frontend uses for its
-- hour-over-hour comparison) -- see main.py. Powers the Business Analytics
-- dashboard's demand-forecast trend, which has no history without this.
CREATE OR REPLACE TABLE CONVOY.DEMAND_PREDICTIONS (
    PREDICTION_ID    INT IDENTITY,
    ZONE_ID          INT             NOT NULL,
    PREDICTED_RIDES  DOUBLE          NOT NULL,
    HOUR_OF_DAY      INT             NOT NULL,
    DAY_OF_WEEK      INT             NOT NULL,
    LOGGED_AT        TIMESTAMP       DEFAULT CURRENT_TIMESTAMP
);
