"""
TRANSFORM MODULE
----------------
Cleans, validates, and enriches raw weather data.
Handles: null values, type casting, feature engineering, data quality checks.

Author: Sarthak Gupta
"""

import pandas as pd
import numpy as np
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


# -------------------------------------------------------------------
# Data Quality Thresholds
# -------------------------------------------------------------------
VALID_TEMP_RANGE = (-50, 60)       # Celsius
VALID_HUMIDITY_RANGE = (0, 100)    # Percentage
VALID_WIND_RANGE = (0, 200)        # m/s
VALID_PRESSURE_RANGE = (870, 1085) # hPa


def parse_raw_records(raw_records: list[dict]) -> pd.DataFrame:
    """
    Parse raw API responses into a structured DataFrame.
    Flattens nested JSON structure into tabular format.

    Args:
        raw_records: list of raw extraction records

    Returns:
        DataFrame with parsed fields
    """
    parsed_rows = []

    for record in raw_records:
        raw = record["raw_response"]

        row = {
            # Identifiers
            "city": record["city_name"],
            "country": raw.get("sys", {}).get("country"),
            "latitude": raw.get("coord", {}).get("lat"),
            "longitude": raw.get("coord", {}).get("lon"),

            # Weather metrics
            "temperature_c": raw.get("main", {}).get("temp"),
            "feels_like_c": raw.get("main", {}).get("feels_like"),
            "temp_min_c": raw.get("main", {}).get("temp_min"),
            "temp_max_c": raw.get("main", {}).get("temp_max"),
            "humidity_pct": raw.get("main", {}).get("humidity"),
            "pressure_hpa": raw.get("main", {}).get("pressure"),

            # Wind
            "wind_speed_ms": raw.get("wind", {}).get("speed"),
            "wind_deg": raw.get("wind", {}).get("deg"),
            "wind_gust_ms": raw.get("wind", {}).get("gust"),

            # Conditions
            "weather_main": raw.get("weather", [{}])[0].get("main"),
            "weather_desc": raw.get("weather", [{}])[0].get("description"),
            "clouds_pct": raw.get("clouds", {}).get("all"),
            "visibility_m": raw.get("visibility"),

            # Rain/Snow (last 1h and 3h if available)
            "rain_1h_mm": raw.get("rain", {}).get("1h", 0),
            "rain_3h_mm": raw.get("rain", {}).get("3h", 0),
            "snow_1h_mm": raw.get("snow", {}).get("1h", 0),

            # Timestamps
            "sunrise_utc": raw.get("sys", {}).get("sunrise"),
            "sunset_utc": raw.get("sys", {}).get("sunset"),
            "data_timestamp_utc": raw.get("dt"),

            # Metadata
            "extraction_timestamp": record["extraction_timestamp"],
            "source": record["source"],
        }
        parsed_rows.append(row)

    df = pd.DataFrame(parsed_rows)
    logger.info(f"📋 Parsed {len(df)} records into DataFrame")
    return df


def validate_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Validate data quality: check ranges, flag anomalies.
    Adds a 'data_quality_flag' column.

    Args:
        df: parsed DataFrame

    Returns:
        DataFrame with quality flags
    """
    df = df.copy()

    # Initialize quality flag
    df["data_quality_flag"] = "VALID"
    issues = []

    # Temperature range check
    temp_mask = ~df["temperature_c"].between(*VALID_TEMP_RANGE)
    if temp_mask.any():
        df.loc[temp_mask, "data_quality_flag"] = "SUSPECT_TEMP"
        issues.append(f"Temperature out of range: {temp_mask.sum()} records")

    # Humidity range check
    humid_mask = ~df["humidity_pct"].between(*VALID_HUMIDITY_RANGE)
    if humid_mask.any():
        df.loc[humid_mask, "data_quality_flag"] = "SUSPECT_HUMIDITY"
        issues.append(f"Humidity out of range: {humid_mask.sum()} records")

    # Wind speed check
    wind_mask = df["wind_speed_ms"].notna() & ~df["wind_speed_ms"].between(*VALID_WIND_RANGE)
    if wind_mask.any():
        df.loc[wind_mask, "data_quality_flag"] = "SUSPECT_WIND"
        issues.append(f"Wind speed out of range: {wind_mask.sum()} records")

    # Null checks for critical fields
    critical_cols = ["temperature_c", "humidity_pct", "city"]
    for col in critical_cols:
        null_count = df[col].isna().sum()
        if null_count > 0:
            issues.append(f"Null values in {col}: {null_count}")

    if issues:
        for issue in issues:
            logger.warning(f"⚠️  {issue}")
    else:
        logger.info("✅ All data quality checks passed")

    return df


def enrich_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Feature engineering & data enrichment.
    Adds derived columns for analytical value.

    Args:
        df: validated DataFrame

    Returns:
        Enriched DataFrame
    """
    df = df.copy()

    # ---- Temperature Features ----
    # Heat index category
    df["temp_category"] = pd.cut(
        df["temperature_c"],
        bins=[-np.inf, 10, 20, 30, 40, np.inf],
        labels=["Cold", "Cool", "Warm", "Hot", "Extreme Heat"],
    )

    # Temperature deviation (feels_like vs actual)
    df["temp_deviation_c"] = (df["feels_like_c"] - df["temperature_c"]).round(2)

    # Daily temperature range
    df["temp_range_c"] = (df["temp_max_c"] - df["temp_min_c"]).round(2)

    # ---- Wind Features ----
    # Beaufort scale classification
    df["wind_category"] = pd.cut(
        df["wind_speed_ms"],
        bins=[-np.inf, 0.5, 3.3, 7.9, 13.8, 20.7, np.inf],
        labels=["Calm", "Light", "Moderate", "Strong", "Gale", "Storm"],
    )

    # Wind direction compass
    df["wind_compass"] = df["wind_deg"].apply(_deg_to_compass)

    # ---- Comfort Index ----
    # Simple comfort score (0-100) based on temp + humidity + wind
    df["comfort_index"] = df.apply(_calc_comfort_index, axis=1).round(1)

    # ---- Time Features ----
    # Convert unix timestamps to readable datetime
    df["sunrise_local"] = pd.to_datetime(df["sunrise_utc"], unit="s", utc=True)
    df["sunset_local"] = pd.to_datetime(df["sunset_utc"], unit="s", utc=True)
    df["daylight_hours"] = (
        (df["sunset_utc"] - df["sunrise_utc"]) / 3600
    ).round(2)

    # Extraction date/hour for partitioning
    df["extraction_date"] = pd.to_datetime(
        df["extraction_timestamp"]
    ).dt.date
    df["extraction_hour"] = pd.to_datetime(
        df["extraction_timestamp"]
    ).dt.hour

    # ---- Is Raining Flag ----
    df["is_raining"] = (df["rain_1h_mm"] > 0).astype(int)

    # ---- Region Tagging ----
    region_map = {
        "Chennai": "South",
        "Bangalore": "South",
        "Hyderabad": "South",
        "Mumbai": "West",
        "Pune": "West",
        "Delhi": "North",
        "Jammu": "North",
        "Jaipur": "North",
        "Lucknow": "North",
        "Kolkata": "East",
    }
    df["region"] = df["city"].map(region_map).fillna("Unknown")

    logger.info(f"🔧 Enriched data with {len(df.columns)} total columns")
    return df


def _deg_to_compass(deg) -> str:
    """Convert wind degrees to compass direction."""
    if pd.isna(deg):
        return "Unknown"
    directions = [
        "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
    ]
    idx = round(deg / 22.5) % 16
    return directions[idx]


def _calc_comfort_index(row) -> float:
    """
    Calculate a simple weather comfort index (0-100).
    100 = perfect comfort, 0 = extreme discomfort.
    Based on temperature (ideal: 22°C), humidity (ideal: 50%), wind.
    """
    temp = row.get("temperature_c", 22)
    humidity = row.get("humidity_pct", 50)
    wind = row.get("wind_speed_ms", 0)

    if pd.isna(temp) or pd.isna(humidity):
        return 50.0  # Default

    # Temperature score (peak at 22°C)
    temp_score = max(0, 100 - abs(temp - 22) * 5)

    # Humidity score (peak at 50%)
    humidity_score = max(0, 100 - abs(humidity - 50) * 2)

    # Wind penalty (high wind reduces comfort)
    wind_penalty = min(20, (wind or 0) * 2)

    comfort = (temp_score * 0.5 + humidity_score * 0.3) - wind_penalty + 20
    return max(0, min(100, comfort))


def transform(raw_records: list[dict]) -> pd.DataFrame:
    """
    Main transform function: parse → validate → enrich.

    Args:
        raw_records: list of raw extraction records

    Returns:
        Clean, enriched DataFrame ready for loading
    """
    logger.info("🔄 Starting transformation pipeline...")

    # Step 1: Parse
    df = parse_raw_records(raw_records)

    # Step 2: Validate
    df = validate_data(df)

    # Step 3: Enrich
    df = enrich_data(df)

    # Step 4: Final cleanup - ensure consistent types
    df["temperature_c"] = pd.to_numeric(df["temperature_c"], errors="coerce")
    df["humidity_pct"] = pd.to_numeric(df["humidity_pct"], errors="coerce")
    df["wind_speed_ms"] = pd.to_numeric(df["wind_speed_ms"], errors="coerce")

    # Drop fully empty rows (if any city completely failed)
    df = df.dropna(subset=["city", "temperature_c"])

    logger.info(f"✅ Transform complete: {len(df)} records, {len(df.columns)} columns")
    return df


# -------------------------------------------------------------------
# Standalone test
# -------------------------------------------------------------------
if __name__ == "__main__":
    # Test with sample data
    sample_records = [
        {
            "city_name": "Chennai",
            "extraction_timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "test",
            "raw_response": {
                "coord": {"lon": 80.27, "lat": 13.08},
                "weather": [{"main": "Clouds", "description": "scattered clouds"}],
                "main": {
                    "temp": 32.5, "feels_like": 36.1,
                    "temp_min": 30.0, "temp_max": 34.0,
                    "pressure": 1008, "humidity": 70,
                },
                "visibility": 6000,
                "wind": {"speed": 4.5, "deg": 220, "gust": 7.2},
                "clouds": {"all": 40},
                "rain": {},
                "dt": 1713200000,
                "sys": {"country": "IN", "sunrise": 1713145200, "sunset": 1713190800},
            },
        }
    ]

    df = transform(sample_records)
    print("\n📊 Sample Output:")
    print(df[["city", "temperature_c", "humidity_pct", "comfort_index", "temp_category", "region"]].to_string())
