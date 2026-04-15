"""
LOAD MODULE
-----------
Loads transformed weather data into SQLite database.
Implements proper schema design with fact + dimension tables.

Author: Sarthak Gupta
"""

import sqlite3
import pandas as pd
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

DATABASE_PATH = "data/weather_warehouse.db"


# -------------------------------------------------------------------
# Schema DDL — Dimensional Model (Star Schema)
# -------------------------------------------------------------------
SCHEMA_DDL = """
-- ============================================================
-- DIMENSION: Cities
-- Stores static city information (slowly changing dimension)
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_cities (
    city_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    city_name   TEXT NOT NULL UNIQUE,
    country     TEXT,
    latitude    REAL,
    longitude   REAL,
    region      TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

-- ============================================================
-- DIMENSION: Weather Conditions
-- Categorical weather descriptions
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_weather_conditions (
    condition_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    weather_main    TEXT NOT NULL,
    weather_desc    TEXT,
    UNIQUE(weather_main, weather_desc)
);

-- ============================================================
-- DIMENSION: Date/Time
-- For time-based analysis and partitioning
-- ============================================================
CREATE TABLE IF NOT EXISTS dim_datetime (
    datetime_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    extraction_date     TEXT NOT NULL,
    extraction_hour     INTEGER,
    day_of_week         TEXT,
    is_weekend          INTEGER,
    UNIQUE(extraction_date, extraction_hour)
);

-- ============================================================
-- FACT: Weather Observations
-- Main fact table — one row per city per extraction
-- ============================================================
CREATE TABLE IF NOT EXISTS fact_weather (
    observation_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    city_id             INTEGER NOT NULL,
    condition_id        INTEGER,
    datetime_id         INTEGER,

    -- Measures
    temperature_c       REAL,
    feels_like_c        REAL,
    temp_min_c          REAL,
    temp_max_c          REAL,
    humidity_pct        REAL,
    pressure_hpa        REAL,
    wind_speed_ms       REAL,
    wind_deg            REAL,
    wind_gust_ms        REAL,
    clouds_pct          REAL,
    visibility_m        REAL,
    rain_1h_mm          REAL DEFAULT 0,
    rain_3h_mm          REAL DEFAULT 0,

    -- Derived measures
    temp_deviation_c    REAL,
    temp_range_c        REAL,
    comfort_index       REAL,
    daylight_hours      REAL,
    is_raining          INTEGER DEFAULT 0,

    -- Quality
    data_quality_flag   TEXT DEFAULT 'VALID',

    -- Categoricals (denormalized for query convenience)
    temp_category       TEXT,
    wind_category       TEXT,
    wind_compass        TEXT,

    -- Metadata
    extraction_timestamp TEXT,
    source              TEXT,
    loaded_at           TEXT DEFAULT (datetime('now')),

    -- Foreign keys
    FOREIGN KEY (city_id) REFERENCES dim_cities(city_id),
    FOREIGN KEY (condition_id) REFERENCES dim_weather_conditions(condition_id),
    FOREIGN KEY (datetime_id) REFERENCES dim_datetime(datetime_id)
);

-- ============================================================
-- INDEXES for query performance
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_fact_city ON fact_weather(city_id);
CREATE INDEX IF NOT EXISTS idx_fact_datetime ON fact_weather(datetime_id);
CREATE INDEX IF NOT EXISTS idx_fact_timestamp ON fact_weather(extraction_timestamp);
CREATE INDEX IF NOT EXISTS idx_fact_quality ON fact_weather(data_quality_flag);

-- ============================================================
-- VIEW: Flattened view for easy querying / dashboard
-- ============================================================
CREATE VIEW IF NOT EXISTS vw_weather_latest AS
SELECT
    fw.observation_id,
    dc.city_name,
    dc.region,
    dc.latitude,
    dc.longitude,
    dwc.weather_main,
    dwc.weather_desc,
    fw.temperature_c,
    fw.feels_like_c,
    fw.humidity_pct,
    fw.pressure_hpa,
    fw.wind_speed_ms,
    fw.wind_compass,
    fw.clouds_pct,
    fw.visibility_m,
    fw.rain_1h_mm,
    fw.comfort_index,
    fw.temp_category,
    fw.wind_category,
    fw.daylight_hours,
    fw.is_raining,
    fw.data_quality_flag,
    fw.extraction_timestamp
FROM fact_weather fw
JOIN dim_cities dc ON fw.city_id = dc.city_id
LEFT JOIN dim_weather_conditions dwc ON fw.condition_id = dwc.condition_id
ORDER BY fw.extraction_timestamp DESC, dc.city_name;
"""


def init_database(db_path: str = DATABASE_PATH) -> sqlite3.Connection:
    """
    Initialize the database with schema.

    Args:
        db_path: path to SQLite database file

    Returns:
        Database connection
    """
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA_DDL)
    conn.commit()
    logger.info(f"🗄️  Database initialized at {db_path}")
    return conn


def _upsert_city(conn: sqlite3.Connection, row: pd.Series) -> int:
    """Insert or get city_id from dim_cities."""
    cursor = conn.execute(
        "SELECT city_id FROM dim_cities WHERE city_name = ?",
        (row["city"],),
    )
    result = cursor.fetchone()
    if result:
        return result[0]

    cursor = conn.execute(
        """INSERT INTO dim_cities (city_name, country, latitude, longitude, region)
           VALUES (?, ?, ?, ?, ?)""",
        (row["city"], row.get("country"), row.get("latitude"),
         row.get("longitude"), row.get("region")),
    )
    return cursor.lastrowid


def _upsert_condition(conn: sqlite3.Connection, row: pd.Series) -> int | None:
    """Insert or get condition_id from dim_weather_conditions."""
    main = row.get("weather_main")
    desc = row.get("weather_desc")
    if pd.isna(main):
        return None

    cursor = conn.execute(
        "SELECT condition_id FROM dim_weather_conditions WHERE weather_main = ? AND weather_desc = ?",
        (main, desc),
    )
    result = cursor.fetchone()
    if result:
        return result[0]

    cursor = conn.execute(
        "INSERT INTO dim_weather_conditions (weather_main, weather_desc) VALUES (?, ?)",
        (main, desc),
    )
    return cursor.lastrowid


def _upsert_datetime(conn: sqlite3.Connection, row: pd.Series) -> int:
    """Insert or get datetime_id from dim_datetime."""
    ext_date = str(row.get("extraction_date", ""))
    ext_hour = row.get("extraction_hour", 0)

    cursor = conn.execute(
        "SELECT datetime_id FROM dim_datetime WHERE extraction_date = ? AND extraction_hour = ?",
        (ext_date, ext_hour),
    )
    result = cursor.fetchone()
    if result:
        return result[0]

    # Derive day of week
    try:
        dt = pd.to_datetime(ext_date)
        day_of_week = dt.strftime("%A")
        is_weekend = 1 if dt.weekday() >= 5 else 0
    except Exception:
        day_of_week = "Unknown"
        is_weekend = 0

    cursor = conn.execute(
        """INSERT INTO dim_datetime (extraction_date, extraction_hour, day_of_week, is_weekend)
           VALUES (?, ?, ?, ?)""",
        (ext_date, ext_hour, day_of_week, is_weekend),
    )
    return cursor.lastrowid


def load_to_database(df: pd.DataFrame, db_path: str = DATABASE_PATH) -> int:
    """
    Load transformed DataFrame into the warehouse.

    Args:
        df: transformed DataFrame from transform module
        db_path: database file path

    Returns:
        Number of records loaded
    """
    conn = init_database(db_path)
    loaded_count = 0

    try:
        for _, row in df.iterrows():
            # Upsert dimensions
            city_id = _upsert_city(conn, row)
            condition_id = _upsert_condition(conn, row)
            datetime_id = _upsert_datetime(conn, row)

            # Insert fact record
            conn.execute(
                """INSERT INTO fact_weather (
                    city_id, condition_id, datetime_id,
                    temperature_c, feels_like_c, temp_min_c, temp_max_c,
                    humidity_pct, pressure_hpa, wind_speed_ms, wind_deg,
                    wind_gust_ms, clouds_pct, visibility_m,
                    rain_1h_mm, rain_3h_mm,
                    temp_deviation_c, temp_range_c, comfort_index,
                    daylight_hours, is_raining,
                    data_quality_flag, temp_category, wind_category,
                    wind_compass, extraction_timestamp, source
                ) VALUES (
                    ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?,
                    ?, ?,
                    ?, ?, ?,
                    ?, ?, ?
                )""",
                (
                    city_id, condition_id, datetime_id,
                    _safe_float(row.get("temperature_c")),
                    _safe_float(row.get("feels_like_c")),
                    _safe_float(row.get("temp_min_c")),
                    _safe_float(row.get("temp_max_c")),
                    _safe_float(row.get("humidity_pct")),
                    _safe_float(row.get("pressure_hpa")),
                    _safe_float(row.get("wind_speed_ms")),
                    _safe_float(row.get("wind_deg")),
                    _safe_float(row.get("wind_gust_ms")),
                    _safe_float(row.get("clouds_pct")),
                    _safe_float(row.get("visibility_m")),
                    _safe_float(row.get("rain_1h_mm")),
                    _safe_float(row.get("rain_3h_mm")),
                    _safe_float(row.get("temp_deviation_c")),
                    _safe_float(row.get("temp_range_c")),
                    _safe_float(row.get("comfort_index")),
                    _safe_float(row.get("daylight_hours")),
                    int(row.get("is_raining", 0)),
                    str(row.get("data_quality_flag", "VALID")),
                    str(row.get("temp_category", "")),
                    str(row.get("wind_category", "")),
                    str(row.get("wind_compass", "")),
                    str(row.get("extraction_timestamp", "")),
                    str(row.get("source", "")),
                ),
            )
            loaded_count += 1

        conn.commit()
        logger.info(f"✅ Loaded {loaded_count} records into warehouse")

    except Exception as e:
        conn.rollback()
        logger.error(f"❌ Load failed: {e}")
        raise
    finally:
        conn.close()

    return loaded_count


def _safe_float(val) -> float | None:
    """Convert value to float safely, return None for NaN/None."""
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def get_record_count(db_path: str = DATABASE_PATH) -> dict:
    """Get record counts from all tables for verification."""
    conn = sqlite3.connect(db_path)
    counts = {}
    for table in ["dim_cities", "dim_weather_conditions", "dim_datetime", "fact_weather"]:
        cursor = conn.execute(f"SELECT COUNT(*) FROM {table}")
        counts[table] = cursor.fetchone()[0]
    conn.close()
    return counts


# -------------------------------------------------------------------
# Standalone test
# -------------------------------------------------------------------
if __name__ == "__main__":
    print("🗄️  Testing database initialization...")
    conn = init_database("data/test_warehouse.db")
    conn.close()
    print("✅ Database schema created successfully!")
