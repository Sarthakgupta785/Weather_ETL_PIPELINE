"""
ETL PIPELINE ORCHESTRATOR
-------------------------
Runs the complete Extract → Transform → Load pipeline.
Supports single run and scheduled (recurring) execution.

Author: Sarthak Gupta
"""

import os
import sys
import time
import logging
import argparse
from datetime import datetime
from dotenv import load_dotenv

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.extract import extract_all_cities, save_raw_data
from src.transform import transform
from src.load import load_to_database, get_record_count

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("data/pipeline.log", mode="a"),
    ],
)
logger = logging.getLogger("pipeline")


def run_pipeline(api_key: str) -> dict:
    """
    Execute one full ETL cycle.

    Args:
        api_key: OpenWeatherMap API key

    Returns:
        dict with pipeline execution metadata
    """
    start_time = time.time()
    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    logger.info(f"{'='*60}")
    logger.info(f"🚀 Pipeline Run: {run_id}")
    logger.info(f"{'='*60}")

    result = {
        "run_id": run_id,
        "status": "STARTED",
        "records_extracted": 0,
        "records_loaded": 0,
        "errors": [],
    }

    try:
        # ---- EXTRACT ----
        logger.info("📥 STEP 1/3: EXTRACT")
        raw_records = extract_all_cities(api_key)
        result["records_extracted"] = len(raw_records)

        if not raw_records:
            raise ValueError("No records extracted — check API key and network")

        # Save raw data for audit trail
        save_raw_data(raw_records)

        # ---- TRANSFORM ----
        logger.info("🔄 STEP 2/3: TRANSFORM")
        df = transform(raw_records)
        logger.info(f"   Shape: {df.shape[0]} rows × {df.shape[1]} columns")

        # ---- LOAD ----
        logger.info("📤 STEP 3/3: LOAD")
        loaded = load_to_database(df)
        result["records_loaded"] = loaded

        # ---- VERIFY ----
        counts = get_record_count()
        logger.info(f"📊 Database state: {counts}")

        result["status"] = "SUCCESS"

    except Exception as e:
        result["status"] = "FAILED"
        result["errors"].append(str(e))
        logger.error(f"❌ Pipeline failed: {e}")

    elapsed = round(time.time() - start_time, 2)
    result["duration_seconds"] = elapsed
    logger.info(f"⏱️  Pipeline completed in {elapsed}s — Status: {result['status']}")
    logger.info(f"{'='*60}\n")

    return result


def run_scheduled(api_key: str, interval_minutes: int = 30, max_runs: int = 48):
    """
    Run the pipeline on a schedule (for collecting historical data).

    Args:
        api_key: OpenWeatherMap API key
        interval_minutes: minutes between runs
        max_runs: maximum number of runs before stopping
    """
    logger.info(f"📅 Scheduled mode: every {interval_minutes} min, max {max_runs} runs")

    for i in range(max_runs):
        logger.info(f"\n--- Scheduled Run {i+1}/{max_runs} ---")
        run_pipeline(api_key)

        if i < max_runs - 1:
            logger.info(f"💤 Sleeping for {interval_minutes} minutes...")
            time.sleep(interval_minutes * 60)

    logger.info("✅ Scheduled runs complete!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Weather ETL Pipeline")
    parser.add_argument(
        "--mode",
        choices=["single", "scheduled"],
        default="single",
        help="Run mode: 'single' for one-time, 'scheduled' for recurring",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=30,
        help="Interval in minutes for scheduled mode (default: 30)",
    )
    parser.add_argument(
        "--max-runs",
        type=int,
        default=48,
        help="Max runs for scheduled mode (default: 48)",
    )

    args = parser.parse_args()

    # Load environment
    load_dotenv()
    API_KEY = os.getenv("OPENWEATHER_API_KEY")

    if not API_KEY:
        print("\n❌ ERROR: OPENWEATHER_API_KEY not found!")
        print("   1. Get a free key at: https://openweathermap.org/api")
        print("   2. Create a .env file with: OPENWEATHER_API_KEY=your_key_here")
        sys.exit(1)

    if args.mode == "single":
        run_pipeline(API_KEY)
    else:
        run_scheduled(API_KEY, args.interval, args.max_runs)
