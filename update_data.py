#update_data.py

import truststore
truststore.inject_into_ssl()

import requests, os
import pandas as pd
from datetime import datetime, timedelta, timezone
import pycountry
from sqlalchemy import create_engine, text, bindparam
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
# ==========================================================
# Load & Update Dataset
# ==========================================================

# Extra aliases for USGS place names
ALIASES = {
    "United States": [
        "Alaska", "California", "Nevada", "Hawaii",
        "Oklahoma", "Puerto Rico", "Washington",
        "Oregon", "Texas", "Montana", "Idaho"
    ],

    "Japan": [
        "Honshu", "Hokkaido", "Kyushu",
        "Ryukyu", "Bonin", "Izu", "Japan", "Kyoto"
    ],

    "Russia": [
        "Kuril", "Kamchatka", "Russia"
    ],

    "Indonesia": [
        "Java", "Sumatra", "Sulawesi",
        "Banda Sea", "Flores",
        "Indonesia", "Molucca"
    ],

    "New Zealand": [
        "Kermadec", "New Zealand"
    ],

    "Papua New Guinea": [
        "New Britain",
        "New Ireland",
        "Papua New Guinea"
    ],

    "Philippines": [
        "Luzon",
        "Mindanao",
        "Philippines"
    ]
}

# Official country names
COUNTRIES = sorted(
    [c.name for c in pycountry.countries],
    key=len,
    reverse=True
)

def get_country(place):

      if pd.isna(place):
          return "Other"

      place = place.lower()

      # Check aliases first
      for country, words in ALIASES.items():

          for word in words:

              if word.lower() in place:
                  return country

      # Then check official country names
      for country in COUNTRIES:

          if country.lower() in place:
              return country

      return "Other"


def fetch_window(window_start, window_end):
    """Download every event between two times and return the raw list."""

    params = {
        "format": "geojson",
        "starttime": window_start.isoformat(timespec="milliseconds"),
        "endtime": window_end.isoformat(timespec="milliseconds"),
        "orderby": "time-asc"
    }

    response = requests.get(
        "https://earthquake.usgs.gov/fdsnws/event/1/query",
        params=params,
        timeout=60
    )

    print("  HTTP status:", response.status_code)

    if response.status_code != 200:
        print("  USGS says:", response.text[:500])

    response.raise_for_status()

    return response.json()["features"]


def build_dataframe(features):
    """Turn USGS features into rows that match the earthquakes table."""

    rows = []

    for feature in features:

        p = feature["properties"]
        g = feature["geometry"]

        rows.append({
            "time": pd.to_datetime(p["time"], unit="ms"),
            "latitude": g["coordinates"][1],
            "longitude": g["coordinates"][0],
            "depth": g["coordinates"][2],
            "mag": p.get("mag"),
            "magType": p.get("magType"),
            "nst": p.get("nst"),
            "gap": p.get("gap"),
            "dmin": p.get("dmin"),
            "rms": p.get("rms"),
            "net": p.get("net"),
            "id": feature.get("id"),
            "updated": pd.to_datetime(p["updated"], unit="ms"),
            "place": p.get("place"),
            "type": p.get("type"),
            "horizontalError": p.get("horizontalError"),
            "depthError": p.get("depthError"),
            "magError": p.get("magError"),
            "magNst": p.get("magNst"),
            "status": p.get("status"),
            "locationSource": p.get("net"),
            "magSource": p.get("net")
        })

    new_df = pd.DataFrame(rows)

    # Extra columns
    new_df["date"] = new_df["time"].dt.normalize()

    countries = []

    for place in new_df["place"]:
        countries.append(get_country(place))

    new_df["country"] = countries

    return new_df


def update_dataset():

    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=300)

    # Get latest earthquake time from PostgreSQL
    latest_time = pd.read_sql(
        "SELECT MAX(time) AS latest_time FROM earthquakes",
        engine
    )["latest_time"][0]

    latest_time = pd.to_datetime(latest_time).tz_localize(None)

    # USGS times are UTC, so "now" must be UTC too
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    window_start = latest_time + timedelta(milliseconds=1)
    total_inserted = 0

    print(f"Checking for earthquakes after {latest_time}")

    # One request per 2 weeks, oldest first
    while window_start < now:

        next_start = min(window_start + timedelta(days=14), now)

        # End 1 ms early so two windows never share an event
        window_end = next_start - timedelta(milliseconds=1)

        print(f"Window: {window_start} -> {window_end}")

        features = fetch_window(window_start, window_end)

        print("  Events downloaded:", len(features))

        if features:

            new_df = build_dataframe(features)

            # Which of these IDs are already in the database?
            id_query = text(
                "SELECT id FROM earthquakes WHERE id IN :ids"
            ).bindparams(bindparam("ids", expanding=True))

            existing = pd.read_sql(
                id_query,
                engine,
                params={"ids": new_df["id"].tolist()}
            )

            print("  Already saved:", len(existing))

            # Keep only the rows whose ID is NOT already saved
            new_df = new_df[~new_df["id"].isin(existing["id"])]

            print("  New rows to insert:", len(new_df))

            if not new_df.empty:

                new_df.to_sql(
                    "earthquakes",
                    engine,
                    if_exists="append",
                    index=False
                )

                total_inserted += len(new_df)

            print("  Total inserted so far:", total_inserted)

        window_start = next_start

    print(f"Done. Inserted {total_inserted} new earthquakes.")

    return total_inserted


if __name__ == "__main__":
    update_dataset()