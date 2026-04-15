"""
ANALYTICAL QUERIES
------------------
Pre-built SQL queries for weather data analysis.
Demonstrates SQL proficiency: JOINs, window functions, CTEs, aggregations.

Author: Sarthak Gupta
"""

import sqlite3
import pandas as pd

DATABASE_PATH = "data/weather_warehouse.db"


def get_connection(db_path: str = DATABASE_PATH) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


# ============================================================
# QUERY 1: City Temperature Rankings (Window Functions)
# ============================================================
QUERY_TEMP_RANKING = """
WITH LatestObs AS (
    SELECT
        fw.*,
        dc.city_name,
        dc.region,
        ROW_NUMBER() OVER (
            PARTITION BY fw.city_id
            ORDER BY fw.extraction_timestamp DESC
        ) AS rn
    FROM fact_weather fw
    JOIN dim_cities dc ON fw.city_id = dc.city_id
    WHERE fw.data_quality_flag = 'VALID'
)
SELECT
    city_name,
    region,
    temperature_c,
    humidity_pct,
    comfort_index,
    RANK() OVER (ORDER BY temperature_c DESC) AS temp_rank_hottest,
    RANK() OVER (ORDER BY comfort_index DESC) AS comfort_rank_best
FROM LatestObs
WHERE rn = 1
ORDER BY temperature_c DESC;
"""


# ============================================================
# QUERY 2: Regional Weather Summary (GROUP BY + Aggregation)
# ============================================================
QUERY_REGIONAL_SUMMARY = """
SELECT
    dc.region,
    COUNT(DISTINCT dc.city_name) AS num_cities,
    ROUND(AVG(fw.temperature_c), 1) AS avg_temp_c,
    ROUND(MIN(fw.temperature_c), 1) AS min_temp_c,
    ROUND(MAX(fw.temperature_c), 1) AS max_temp_c,
    ROUND(AVG(fw.humidity_pct), 1) AS avg_humidity,
    ROUND(AVG(fw.comfort_index), 1) AS avg_comfort,
    ROUND(AVG(fw.wind_speed_ms), 1) AS avg_wind,
    SUM(fw.is_raining) AS rainy_observations
FROM fact_weather fw
JOIN dim_cities dc ON fw.city_id = dc.city_id
WHERE fw.data_quality_flag = 'VALID'
GROUP BY dc.region
ORDER BY avg_temp_c DESC;
"""


# ============================================================
# QUERY 3: Weather Condition Distribution (JOIN + GROUP BY)
# ============================================================
QUERY_CONDITION_DISTRIBUTION = """
SELECT
    dwc.weather_main AS condition,
    dwc.weather_desc AS description,
    COUNT(*) AS observation_count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fact_weather), 1) AS pct_of_total,
    ROUND(AVG(fw.temperature_c), 1) AS avg_temp,
    ROUND(AVG(fw.humidity_pct), 1) AS avg_humidity
FROM fact_weather fw
JOIN dim_weather_conditions dwc ON fw.condition_id = dwc.condition_id
GROUP BY dwc.weather_main, dwc.weather_desc
ORDER BY observation_count DESC;
"""


# ============================================================
# QUERY 4: Extreme Weather Detection (HAVING + Subqueries)
# ============================================================
QUERY_EXTREMES = """
SELECT
    dc.city_name,
    fw.temperature_c,
    fw.humidity_pct,
    fw.wind_speed_ms,
    fw.temp_category,
    fw.data_quality_flag,
    CASE
        WHEN fw.temperature_c > 40 THEN '🔴 Extreme Heat'
        WHEN fw.temperature_c < 10 THEN '🔵 Cold'
        WHEN fw.humidity_pct > 85 THEN '💧 Very Humid'
        WHEN fw.wind_speed_ms > 10 THEN '💨 High Wind'
        ELSE '✅ Normal'
    END AS alert_type
FROM fact_weather fw
JOIN dim_cities dc ON fw.city_id = dc.city_id
WHERE fw.temperature_c > (
    SELECT AVG(temperature_c) + 1.5 * (
        -- Approximate stddev using avg absolute deviation
        SELECT AVG(ABS(temperature_c - (SELECT AVG(temperature_c) FROM fact_weather)))
        FROM fact_weather
    )
    FROM fact_weather
)
OR fw.humidity_pct > 85
OR fw.wind_speed_ms > 10
ORDER BY fw.temperature_c DESC;
"""


# ============================================================
# QUERY 5: Hourly Trends (Time-series analysis)
# ============================================================
QUERY_HOURLY_TRENDS = """
SELECT
    dd.extraction_hour,
    dd.extraction_date,
    COUNT(*) AS num_observations,
    ROUND(AVG(fw.temperature_c), 1) AS avg_temp,
    ROUND(AVG(fw.humidity_pct), 1) AS avg_humidity,
    ROUND(AVG(fw.comfort_index), 1) AS avg_comfort
FROM fact_weather fw
JOIN dim_datetime dd ON fw.datetime_id = dd.datetime_id
GROUP BY dd.extraction_date, dd.extraction_hour
ORDER BY dd.extraction_date, dd.extraction_hour;
"""


# ============================================================
# QUERY 6: Data Quality Report
# ============================================================
QUERY_DATA_QUALITY = """
SELECT
    data_quality_flag,
    COUNT(*) AS record_count,
    ROUND(COUNT(*) * 100.0 / (SELECT COUNT(*) FROM fact_weather), 1) AS pct
FROM fact_weather
GROUP BY data_quality_flag
ORDER BY record_count DESC;
"""


# ============================================================
# QUERY 7: City Comparison Dashboard Data
# ============================================================
QUERY_CITY_DASHBOARD = """
SELECT
    dc.city_name,
    dc.region,
    dc.latitude,
    dc.longitude,
    fw.temperature_c,
    fw.feels_like_c,
    fw.humidity_pct,
    fw.pressure_hpa,
    fw.wind_speed_ms,
    fw.wind_compass,
    fw.clouds_pct,
    fw.comfort_index,
    fw.temp_category,
    fw.wind_category,
    fw.daylight_hours,
    fw.is_raining,
    dwc.weather_main,
    dwc.weather_desc,
    fw.extraction_timestamp
FROM fact_weather fw
JOIN dim_cities dc ON fw.city_id = dc.city_id
LEFT JOIN dim_weather_conditions dwc ON fw.condition_id = dwc.condition_id
WHERE fw.observation_id IN (
    SELECT MAX(observation_id)
    FROM fact_weather
    GROUP BY city_id
)
ORDER BY dc.city_name;
"""


def run_query(query_name: str, db_path: str = DATABASE_PATH) -> pd.DataFrame:
    """Run a named query and return results as DataFrame."""
    queries = {
        "temp_ranking": QUERY_TEMP_RANKING,
        "regional_summary": QUERY_REGIONAL_SUMMARY,
        "conditions": QUERY_CONDITION_DISTRIBUTION,
        "extremes": QUERY_EXTREMES,
        "hourly_trends": QUERY_HOURLY_TRENDS,
        "data_quality": QUERY_DATA_QUALITY,
        "city_dashboard": QUERY_CITY_DASHBOARD,
    }

    if query_name not in queries:
        raise ValueError(f"Unknown query: {query_name}. Available: {list(queries.keys())}")

    conn = get_connection(db_path)
    df = pd.read_sql_query(queries[query_name], conn)
    conn.close()
    return df


def run_all_queries(db_path: str = DATABASE_PATH) -> dict[str, pd.DataFrame]:
    """Run all analytical queries and return results."""
    results = {}
    for name in ["temp_ranking", "regional_summary", "conditions",
                  "extremes", "hourly_trends", "data_quality", "city_dashboard"]:
        try:
            results[name] = run_query(name, db_path)
            print(f"✅ {name}: {len(results[name])} rows")
        except Exception as e:
            print(f"❌ {name}: {e}")
    return results


if __name__ == "__main__":
    print("📊 Running all analytical queries...\n")
    results = run_all_queries()

    for name, df in results.items():
        print(f"\n{'='*50}")
        print(f"📋 {name.upper()}")
        print(f"{'='*50}")
        print(df.to_string(index=False))
