"""
WEATHER ETL DASHBOARD
---------------------
Interactive Streamlit dashboard for visualizing weather pipeline data.
Run with: streamlit run dashboard.py

Author: Sarthak Gupta
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import sqlite3
from pathlib import Path

# -------------------------------------------------------------------
# Page Config
# -------------------------------------------------------------------
st.set_page_config(
    page_title="Weather ETL Pipeline Dashboard",
    page_icon="W",
    layout="wide",
)

DATABASE_PATH = "data/weather_warehouse.db"


@st.cache_data(ttl=60)
def load_data(query: str) -> pd.DataFrame:
    """Load data from warehouse with caching."""
    conn = sqlite3.connect(DATABASE_PATH)
    df = pd.read_sql_query(query, conn)
    conn.close()
    return df


def check_database():
    """Check if database exists and has data."""
    if not Path(DATABASE_PATH).exists():
        return False
    conn = sqlite3.connect(DATABASE_PATH)
    cursor = conn.execute("SELECT COUNT(*) FROM fact_weather")
    count = cursor.fetchone()[0]
    conn.close()
    return count > 0


# -------------------------------------------------------------------
# MAIN APP
# -------------------------------------------------------------------
st.title("India Weather ETL Pipeline")
st.caption("Real-time weather data pipeline: Extract > Transform > Load > Analyze")

if not check_database():
    st.error("No data found. Run the pipeline first: python pipeline.py")
    st.stop()

# -------------------------------------------------------------------
# SECTION 1: Key Metrics (Top Row)
# -------------------------------------------------------------------
st.markdown("---")

city_data = load_data("""
    SELECT
        dc.city_name, dc.region,
        fw.temperature_c, fw.feels_like_c, fw.humidity_pct,
        fw.wind_speed_ms, fw.comfort_index, fw.temp_category,
        fw.wind_category, fw.wind_compass, fw.clouds_pct,
        fw.daylight_hours, fw.is_raining, fw.pressure_hpa,
        dwc.weather_main, dwc.weather_desc,
        fw.extraction_timestamp
    FROM fact_weather fw
    JOIN dim_cities dc ON fw.city_id = dc.city_id
    LEFT JOIN dim_weather_conditions dwc ON fw.condition_id = dwc.condition_id
    WHERE fw.observation_id IN (
        SELECT MAX(observation_id) FROM fact_weather GROUP BY city_id
    )
    ORDER BY dc.city_name
""")

# Top KPIs
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Hottest City", f"{city_data.loc[city_data['temperature_c'].idxmax(), 'city_name']}", f"{city_data['temperature_c'].max():.1f} C")
col2.metric("Coolest City", f"{city_data.loc[city_data['temperature_c'].idxmin(), 'city_name']}", f"{city_data['temperature_c'].min():.1f} C")
col3.metric("Most Comfortable", f"{city_data.loc[city_data['comfort_index'].idxmax(), 'city_name']}", f"{city_data['comfort_index'].max():.0f}/100")
col4.metric("Most Humid", f"{city_data.loc[city_data['humidity_pct'].idxmax(), 'city_name']}", f"{city_data['humidity_pct'].max():.0f}%")
col5.metric("Cities Tracked", f"{len(city_data)}", f"{city_data['is_raining'].sum()} with rain")


# -------------------------------------------------------------------
# SECTION 2: Temperature Map + Bar Chart
# -------------------------------------------------------------------
st.markdown("---")
st.subheader("Temperature Across India")

col_map, col_bar = st.columns([3, 2])

with col_map:
    map_data = load_data("""
        SELECT dc.city_name, dc.latitude, dc.longitude,
               fw.temperature_c, fw.humidity_pct, fw.comfort_index,
               dwc.weather_desc
        FROM fact_weather fw
        JOIN dim_cities dc ON fw.city_id = dc.city_id
        LEFT JOIN dim_weather_conditions dwc ON fw.condition_id = dwc.condition_id
        WHERE fw.observation_id IN (
            SELECT MAX(observation_id) FROM fact_weather GROUP BY city_id
        )
    """)

    fig_map = px.scatter_geo(
        map_data,
        lat="latitude",
        lon="longitude",
        color="temperature_c",
        size="humidity_pct",
        hover_name="city_name",
        hover_data=["temperature_c", "humidity_pct", "weather_desc", "comfort_index"],
        color_continuous_scale="RdYlBu_r",
        scope="asia",
        title="City Temperatures (size = humidity)",
    )
    fig_map.update_geos(
        fitbounds="locations",
        showcountries=True,
        countrycolor="gray",
    )
    fig_map.update_layout(height=450, margin=dict(l=0, r=0, t=40, b=0))
    st.plotly_chart(fig_map, use_container_width=True)

with col_bar:
    fig_bar = px.bar(
        city_data.sort_values("temperature_c", ascending=True),
        x="temperature_c",
        y="city_name",
        color="temp_category",
        orientation="h",
        title="Temperature by City",
        labels={"temperature_c": "Temperature (C)", "city_name": "City"},
        color_discrete_map={
            "Cold": "#3498db", "Cool": "#2ecc71", "Warm": "#f39c12",
            "Hot": "#e74c3c", "Extreme Heat": "#8e44ad",
        },
    )
    fig_bar.update_layout(height=450, showlegend=True)
    st.plotly_chart(fig_bar, use_container_width=True)


# -------------------------------------------------------------------
# SECTION 3: Comfort Index + Regional Analysis
# -------------------------------------------------------------------
st.markdown("---")
st.subheader("Comfort and Regional Analysis")

col_comfort, col_region = st.columns(2)

with col_comfort:
    fig_comfort = px.bar(
        city_data.sort_values("comfort_index", ascending=False),
        x="city_name",
        y="comfort_index",
        color="comfort_index",
        color_continuous_scale="Greens",
        title="Comfort Index by City (0-100)",
        labels={"comfort_index": "Comfort Index", "city_name": "City"},
    )
    fig_comfort.update_layout(height=400)
    st.plotly_chart(fig_comfort, use_container_width=True)

with col_region:
    regional = load_data("""
        SELECT dc.region,
            ROUND(AVG(fw.temperature_c), 1) AS avg_temp,
            ROUND(AVG(fw.humidity_pct), 1) AS avg_humidity,
            ROUND(AVG(fw.comfort_index), 1) AS avg_comfort,
            COUNT(DISTINCT dc.city_name) AS cities
        FROM fact_weather fw
        JOIN dim_cities dc ON fw.city_id = dc.city_id
        GROUP BY dc.region
    """)

    fig_region = go.Figure(data=[
        go.Bar(name="Avg Temp (C)", x=regional["region"], y=regional["avg_temp"], marker_color="#e74c3c"),
        go.Bar(name="Avg Humidity (%)", x=regional["region"], y=regional["avg_humidity"], marker_color="#3498db"),
        go.Bar(name="Avg Comfort", x=regional["region"], y=regional["avg_comfort"], marker_color="#2ecc71"),
    ])
    fig_region.update_layout(
        barmode="group", title="Regional Averages",
        height=400, legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig_region, use_container_width=True)


# -------------------------------------------------------------------
# SECTION 4: Wind & Conditions
# -------------------------------------------------------------------
st.markdown("---")
st.subheader("Wind and Weather Conditions")

col_wind, col_weather = st.columns(2)

with col_wind:
    fig_wind = px.scatter(
        city_data,
        x="wind_speed_ms",
        y="temperature_c",
        size="humidity_pct",
        color="region",
        hover_name="city_name",
        title="Wind Speed vs Temperature",
        labels={"wind_speed_ms": "Wind Speed (m/s)", "temperature_c": "Temp (C)"},
    )
    fig_wind.update_layout(height=400)
    st.plotly_chart(fig_wind, use_container_width=True)

with col_weather:
    conditions = load_data("""
        SELECT dwc.weather_main, COUNT(*) AS count
        FROM fact_weather fw
        JOIN dim_weather_conditions dwc ON fw.condition_id = dwc.condition_id
        GROUP BY dwc.weather_main
        ORDER BY count DESC
    """)
    if not conditions.empty:
        fig_pie = px.pie(
            conditions, values="count", names="weather_main",
            title="Weather Condition Distribution",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig_pie.update_layout(height=400)
        st.plotly_chart(fig_pie, use_container_width=True)


# -------------------------------------------------------------------
# SECTION 5: Detailed Data Table
# -------------------------------------------------------------------
st.markdown("---")
st.subheader("Detailed City Data")

display_cols = [
    "city_name", "region", "temperature_c", "feels_like_c",
    "humidity_pct", "wind_speed_ms", "wind_compass",
    "weather_desc", "comfort_index", "temp_category",
]
st.dataframe(
    city_data[display_cols].rename(columns={
        "city_name": "City", "region": "Region",
        "temperature_c": "Temp (C)", "feels_like_c": "Feels Like (C)",
        "humidity_pct": "Humidity (%)", "wind_speed_ms": "Wind (m/s)",
        "wind_compass": "Wind Dir", "weather_desc": "Conditions",
        "comfort_index": "Comfort", "temp_category": "Category",
    }),
    use_container_width=True,
    hide_index=True,
)


# -------------------------------------------------------------------
# SECTION 6: Pipeline Health
# -------------------------------------------------------------------
st.markdown("---")
st.subheader("Pipeline Health")

col_h1, col_h2, col_h3 = st.columns(3)

with col_h1:
    quality = load_data("""
        SELECT data_quality_flag AS "Quality Flag", COUNT(*) AS "Records"
        FROM fact_weather GROUP BY data_quality_flag
    """)
    st.markdown("**Data Quality**")
    st.dataframe(quality, hide_index=True)

with col_h2:
    counts = load_data("""
        SELECT 'fact_weather' AS "Table", COUNT(*) AS "Records" FROM fact_weather
        UNION ALL
        SELECT 'dim_cities', COUNT(*) FROM dim_cities
        UNION ALL
        SELECT 'dim_weather_conditions', COUNT(*) FROM dim_weather_conditions
        UNION ALL
        SELECT 'dim_datetime', COUNT(*) FROM dim_datetime
    """)
    st.markdown("**Table Record Counts**")
    st.dataframe(counts, hide_index=True)

with col_h3:
    latest = load_data("SELECT MAX(extraction_timestamp) AS ts FROM fact_weather")
    st.markdown("**Last Pipeline Run**")
    st.info(f"{latest['ts'].iloc[0]}")
    total = load_data("SELECT COUNT(*) AS n FROM fact_weather")
    st.info(f"Total observations: {total['n'].iloc[0]}")


# -------------------------------------------------------------------
# FOOTER
# -------------------------------------------------------------------
st.markdown("---")
st.markdown(
    "*Built by **Sarthak Gupta** | Weather ETL Pipeline Project | "
    "Data Source: [OpenWeatherMap API](https://openweathermap.org/api)*"
)