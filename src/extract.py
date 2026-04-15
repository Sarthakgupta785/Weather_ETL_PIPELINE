"""
EXTRACT MODULE
--------------
Extracts weather data from OpenWeatherMap API for multiple Indian cities.
Handles API calls, error handling, rate limiting, and raw data logging.

Author: Sarthak Gupta
"""

import requests
import json
import time
import logging
from datetime import datetime, timezone
from pathlib import Path

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


# -------------------------------------------------------------------
# Target cities: mix of metros + tier-2 for interesting analysis
# -------------------------------------------------------------------
CITIES = [
    {"name": "Chennai", "lat": 13.0827, "lon": 80.2707},
    {"name": "Mumbai", "lat": 19.0760, "lon": 72.8777},
    {"name": "Delhi", "lat": 28.6139, "lon": 77.2090},
    {"name": "Bangalore", "lat": 12.9716, "lon": 77.5946},
    {"name": "Kolkata", "lat": 22.5726, "lon": 88.3639},
    {"name": "Hyderabad", "lat": 17.3850, "lon": 78.4867},
    {"name": "Jammu", "lat": 32.7266, "lon": 74.8570},
    {"name": "Jaipur", "lat": 26.9124, "lon": 75.7873},
    {"name": "Pune", "lat": 18.5204, "lon": 73.8567},
    {"name": "Lucknow", "lat": 26.8467, "lon": 80.9462},
]


def extract_current_weather(api_key: str, city: dict) -> dict | None:
    """
    Extract current weather data for a single city from OpenWeatherMap API.

    Args:
        api_key: OpenWeatherMap API key
        city: dict with 'name', 'lat', 'lon'

    Returns:
        Raw API response as dict, or None on failure
    """
    base_url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        "lat": city["lat"],
        "lon": city["lon"],
        "appid": api_key,
        "units": "metric",  # Celsius
    }

    try:
        response = requests.get(base_url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        logger.info(f"✅ Extracted data for {city['name']}")
        return data

    except requests.exceptions.HTTPError as e:
        logger.error(f"❌ HTTP error for {city['name']}: {e}")
    except requests.exceptions.ConnectionError:
        logger.error(f"❌ Connection error for {city['name']}")
    except requests.exceptions.Timeout:
        logger.error(f"❌ Timeout for {city['name']}")
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ Request error for {city['name']}: {e}")

    return None


def extract_all_cities(api_key: str, cities: list = None) -> list[dict]:
    """
    Extract weather data for all target cities.
    Includes rate limiting (1 sec between calls) to respect free tier limits.

    Args:
        api_key: OpenWeatherMap API key
        cities: list of city dicts (defaults to CITIES)

    Returns:
        List of raw API response dicts with extraction metadata
    """
    if cities is None:
        cities = CITIES

    raw_records = []
    extraction_timestamp = datetime.now(timezone.utc).isoformat()

    for i, city in enumerate(cities):
        data = extract_current_weather(api_key, city)

        if data:
            # Attach extraction metadata
            record = {
                "raw_response": data,
                "city_name": city["name"],
                "extraction_timestamp": extraction_timestamp,
                "source": "openweathermap_api",
                "api_version": "2.5",
            }
            raw_records.append(record)

        # Rate limiting: sleep between calls (skip after last)
        if i < len(cities) - 1:
            time.sleep(1)

    logger.info(
        f"📊 Extraction complete: {len(raw_records)}/{len(cities)} cities successful"
    )
    return raw_records


def save_raw_data(records: list[dict], output_dir: str = "data/raw") -> str:
    """
    Save raw extracted data to JSON for audit trail / reproducibility.

    Args:
        records: list of raw records
        output_dir: directory to save to

    Returns:
        Path to saved file
    """
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filepath = f"{output_dir}/weather_raw_{timestamp}.json"

    with open(filepath, "w") as f:
        json.dump(records, f, indent=2, default=str)

    logger.info(f"💾 Raw data saved to {filepath}")
    return filepath


# -------------------------------------------------------------------
# Standalone execution for testing
# -------------------------------------------------------------------
if __name__ == "__main__":
    import os
    from dotenv import load_dotenv

    load_dotenv()
    API_KEY = os.getenv("OPENWEATHER_API_KEY")

    if not API_KEY:
        print("❌ Set OPENWEATHER_API_KEY in your .env file")
        print("   Get a free key at: https://openweathermap.org/api")
    else:
        records = extract_all_cities(API_KEY)
        if records:
            save_raw_data(records)
            print(f"\n✅ Extracted {len(records)} records successfully!")
