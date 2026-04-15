# 🌦️ India Weather ETL Pipeline

An end-to-end **Extract → Transform → Load** data pipeline that collects real-time weather data for 10 Indian cities, processes it through validation and feature engineering stages, loads it into a dimensional data warehouse (star schema), and visualizes insights through an interactive Streamlit dashboard.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![SQLite](https://img.shields.io/badge/Database-SQLite-green?logo=sqlite)
![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-red?logo=streamlit)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 📌 Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                     PIPELINE ORCHESTRATOR                       │
│                       (pipeline.py)                             │
└──────────┬──────────────────┬──────────────────┬────────────────┘
           │                  │                  │
     ┌─────▼─────┐    ┌──────▼──────┐    ┌──────▼──────┐
     │  EXTRACT   │    │  TRANSFORM  │    │    LOAD     │
     │            │    │             │    │             │
     │ • API calls│    │ • Parse JSON│    │ • Star      │
     │ • Rate     │    │ • Validate  │    │   schema    │
     │   limiting │    │ • Clean     │    │ • Fact +    │
     │ • Error    │    │ • Feature   │    │   dimension │
     │   handling │    │   engineer  │    │   tables    │
     │ • Raw JSON │    │ • Enrich    │    │ • Indexes   │
     │   logging  │    │ • Quality   │    │ • Views     │
     │            │    │   flags     │    │             │
     └────────────┘    └─────────────┘    └──────┬──────┘
                                                 │
                                          ┌──────▼──────┐
                                          │  WAREHOUSE  │
                                          │  (SQLite)   │
                                          └──────┬──────┘
                                                 │
                                    ┌────────────▼────────────┐
                                    │   ANALYTICS LAYER       │
                                    │                         │
                                    │  • SQL Queries (CTEs,   │
                                    │    window functions,    │
                                    │    aggregations)        │
                                    │  • Streamlit Dashboard  │
                                    └─────────────────────────┘
```

---

## 🏗️ Data Warehouse Schema (Star Schema)

```
          ┌──────────────────┐
          │   dim_cities     │
          │──────────────────│
          │ city_id (PK)     │
          │ city_name        │
          │ country          │
          │ latitude         │
          │ longitude        │
          │ region           │
          └────────┬─────────┘
                   │
┌──────────────────┼──────────────────────────────────┐
│                  │      fact_weather                 │
│                  │──────────────────────────────     │
│  dim_weather ────┤  observation_id (PK)              │
│  _conditions     │  city_id (FK)                     │
│                  │  condition_id (FK)                 │
│                  │  datetime_id (FK)                  │
│  dim_datetime ───┤  temperature_c, humidity_pct, ... │
│                  │  comfort_index, wind_category, ..│
│                  │  data_quality_flag                │
│                  │  extraction_timestamp             │
└──────────────────┴──────────────────────────────────┘
```

**Tables:**
- `dim_cities` — City dimension (name, coordinates, region)
- `dim_weather_conditions` — Weather condition types (Clear, Clouds, Rain, etc.)
- `dim_datetime` — Date/time dimension (date, hour, day of week, weekend flag)
- `fact_weather` — Fact table with all weather measures and derived metrics
- `vw_weather_latest` — Flattened view joining all tables for easy querying

---

## ✨ Key Features

### Extract
- Fetches real-time data from **OpenWeatherMap API** for 10 Indian cities
- Built-in **rate limiting** (1 req/sec) to respect free tier
- **Error handling**: HTTP errors, timeouts, connection failures
- **Raw data archival**: every extraction saved as timestamped JSON for audit trail

### Transform
- **JSON flattening**: nested API response → flat tabular structure
- **Data validation**: range checks on temperature (-50 to 60°C), humidity (0-100%), wind, pressure
- **Quality flagging**: every record tagged as VALID or SUSPECT_*
- **Feature engineering**:
  - `comfort_index` — composite score (0-100) based on temp, humidity, wind
  - `temp_category` — Cold / Cool / Warm / Hot / Extreme Heat
  - `wind_category` — Beaufort scale (Calm → Storm)
  - `wind_compass` — degree to 16-point compass conversion
  - `temp_deviation_c` — feels-like vs actual difference
  - `daylight_hours` — computed from sunrise/sunset
  - `region` — North/South/East/West tagging
  - `is_raining` — binary rain flag

### Load
- **Star schema** design with 3 dimension tables + 1 fact table
- **Upsert logic** for dimensions (no duplicates)
- **Indexed** for query performance (city, datetime, timestamp, quality)
- **SQL view** for flattened access

### Analytics
- 7 pre-built analytical SQL queries demonstrating:
  - Window functions (`ROW_NUMBER`, `RANK`, `PARTITION BY`)
  - CTEs (Common Table Expressions)
  - `GROUP BY` with `HAVING`
  - Subqueries for statistical thresholds
  - Multi-table JOINs
- Interactive **Streamlit dashboard** with Plotly visualizations

---

## 🚀 Quick Start

### 1. Clone & Setup
```bash
git clone https://github.com/Sarthakgupta785/weather-etl-pipeline.git
cd weather-etl-pipeline
pip install -r requirements.txt
```

### 2. Get API Key (Free)
1. Sign up at [openweathermap.org](https://openweathermap.org/api)
2. Copy your API key
3. Create `.env` file:
```bash
cp .env.example .env
# Edit .env and paste your key
```

### 3. Run Pipeline
```bash
# Single extraction
python pipeline.py

# Scheduled mode (every 30 min, 48 runs = 24 hours of data)
python pipeline.py --mode scheduled --interval 30 --max-runs 48
```

### 4. Explore Data
```bash
# Run analytical queries
python src/queries.py

# Launch dashboard
streamlit run dashboard.py
```

---

## 📊 Dashboard Preview

The Streamlit dashboard includes:
- **KPI cards**: Hottest/coolest city, most comfortable, humidity stats
- **Geo scatter map**: Temperature across India (color) + humidity (size)
- **Temperature bar chart**: Ranked by city with category coloring
- **Comfort index analysis**: City-wise comfort scores
- **Regional comparison**: Grouped bar chart (North vs South vs East vs West)
- **Wind vs Temperature scatter**: Multi-dimensional analysis
- **Weather condition pie chart**: Distribution of conditions
- **Pipeline health panel**: Data quality report + table counts

---

## 🗂️ Project Structure
```
weather-etl-pipeline/
├── pipeline.py              # Main orchestrator (run this)
├── dashboard.py             # Streamlit dashboard
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── src/
│   ├── __init__.py
│   ├── extract.py           # API extraction module
│   ├── transform.py         # Cleaning + feature engineering
│   ├── load.py              # Database schema + loading
│   └── queries.py           # Analytical SQL queries
├── data/
│   ├── raw/                 # Archived raw JSON extractions
│   └── weather_warehouse.db # SQLite data warehouse
└── docs/
    └── schema.md            # Detailed schema documentation
```

---

## 🛠️ Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Extract | Python `requests` | API calls with error handling |
| Transform | `pandas`, `numpy` | Data cleaning, validation, feature engineering |
| Load | `sqlite3` | Dimensional warehouse with star schema |
| Orchestration | Python `argparse`, `logging` | Pipeline control, scheduling, monitoring |
| Dashboard | `streamlit`, `plotly` | Interactive visualizations |
| Config | `python-dotenv` | Environment variable management |

---

## 📈 SQL Query Highlights

The project includes 7 analytical queries showcasing:

1. **Temperature Rankings** — `ROW_NUMBER()`, `RANK()`, `PARTITION BY`
2. **Regional Summary** — Multi-column `GROUP BY` with `AVG`, `MIN`, `MAX`
3. **Condition Distribution** — `JOIN` + percentage calculation with subquery
4. **Extreme Weather Detection** — Statistical outlier detection using `HAVING` + subqueries
5. **Hourly Trends** — Time-series aggregation
6. **Data Quality Report** — Quality flag distribution
7. **City Dashboard** — Complex multi-join with latest-record subquery

---

## 🔮 Future Enhancements

- [ ] Migrate to PostgreSQL for production scale
- [ ] Add Apache Airflow for orchestration
- [ ] Implement CDC (Change Data Capture) for incremental loads
- [ ] Add forecast data integration (5-day predictions)
- [ ] Deploy dashboard on Streamlit Cloud
- [ ] Add unit tests with pytest

---

## 👤 Author

**Sarthak Gupta**
- B.Tech CSE, SRM Institute of Science and Technology
- [LinkedIn](https://linkedin.com/in/sarthak-gupta-4aa010217) | [GitHub](https://github.com/Sarthakgupta785)

---

## 📄 License

This project is licensed under the MIT License.
