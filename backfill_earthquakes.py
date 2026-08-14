# # backfill_earthquakes.py
# #
# # One-time backfill script: recreates the `earthquakes` table on a NEW
# # Postgres database (e.g. Neon, Supabase) and repopulates it with full
# # USGS earthquake history, year by year, from 1930 to today.
# #
# # Use this because the old Render free Postgres DB is unreachable
# # (SSL connection closed / suspended) so we can't copy data from it —
# # we're re-fetching straight from USGS instead.
# #
# # Usage:
# #   1. Set DATABASE_URL in your .env to the NEW database's connection string
# #   2. Run:  python backfill_earthquakes.py
# #   3. Once it finishes, update DATABASE_URL on Render and redeploy

# import os
# import time
# import requests
# import pandas as pd
# import pycountry
# from sqlalchemy import create_engine, text
# from dotenv import load_dotenv

# load_dotenv()

# DATABASE_URL = os.getenv("DATABASE_URL")
# if not DATABASE_URL:
#     raise SystemExit("DATABASE_URL not set. Point it at your NEW database before running this.")

# print(f"Backfilling into: {DATABASE_URL[:40]}...")

# engine = create_engine(DATABASE_URL)

# START_YEAR = 1930
# END_YEAR = 2026  # inclusive
# MIN_MAGNITUDE = 4.0  # USGS FDSN query filter; lower this if you want smaller events too
# RETRY_LIMIT = 3
# RETRY_DELAY_SEC = 5

# # ==========================================================
# # Country tagging (same logic as your original update_data.py)
# # ==========================================================

# ALIASES = {
#     "United States": [
#         "Alaska", "California", "Nevada", "Hawaii",
#         "Oklahoma", "Puerto Rico", "Washington",
#         "Oregon", "Texas", "Montana", "Idaho"
#     ],
#     "Japan": [
#         "Honshu", "Hokkaido", "Kyushu",
#         "Ryukyu", "Bonin", "Izu", "Japan", "Kyoto"
#     ],
#     "Russia": [
#         "Kuril", "Kamchatka", "Russia"
#     ],
#     "Indonesia": [
#         "Java", "Sumatra", "Sulawesi",
#         "Banda Sea", "Flores",
#         "Indonesia", "Molucca"
#     ],
#     "New Zealand": [
#         "Kermadec", "New Zealand"
#     ],
#     "Papua New Guinea": [
#         "New Britain",
#         "New Ireland",
#         "Papua New Guinea"
#     ],
#     "Philippines": [
#         "Luzon",
#         "Mindanao",
#         "Philippines"
#     ]
# }

# COUNTRIES = sorted(
#     [c.name for c in pycountry.countries],
#     key=len,
#     reverse=True
# )


# def get_country(place):
#     if pd.isna(place):
#         return "Other"

#     place = place.lower()

#     for country, words in ALIASES.items():
#         for word in words:
#             if word.lower() in place:
#                 return country

#     for country in COUNTRIES:
#         if country.lower() in place:
#             return country

#     return "Other"


# # ==========================================================
# # Schema creation
# # ==========================================================

# CREATE_TABLE_SQL = """
# CREATE TABLE IF NOT EXISTS earthquakes (
#     id              TEXT PRIMARY KEY,
#     time            TIMESTAMP NOT NULL,
#     date            TIMESTAMP NOT NULL,
#     latitude        DOUBLE PRECISION,
#     longitude       DOUBLE PRECISION,
#     depth           DOUBLE PRECISION,
#     mag             DOUBLE PRECISION,
#     "magType"       TEXT,
#     nst             DOUBLE PRECISION,
#     gap             DOUBLE PRECISION,
#     dmin            DOUBLE PRECISION,
#     rms             DOUBLE PRECISION,
#     net             TEXT,
#     updated         TIMESTAMP,
#     place           TEXT,
#     type            TEXT,
#     "horizontalError" DOUBLE PRECISION,
#     "depthError"    DOUBLE PRECISION,
#     "magError"      DOUBLE PRECISION,
#     "magNst"        DOUBLE PRECISION,
#     status          TEXT,
#     "locationSource" TEXT,
#     "magSource"     TEXT,
#     country         TEXT
# );
# """


# def ensure_schema():
#     with engine.begin() as conn:
#         conn.execute(text(CREATE_TABLE_SQL))
#     print("Schema ready (earthquakes table created if it didn't exist).")


# # ==========================================================
# # Year-by-year USGS fetch with retry logic
# # ==========================================================

# def fetch_year(year):
#     start = f"{year}-01-01T00:00:00"
#     end = f"{year + 1}-01-01T00:00:00"

#     url = (
#         "https://earthquake.usgs.gov/fdsnws/event/1/query"
#         f"?format=geojson&starttime={start}&endtime={end}"
#         f"&minmagnitude={MIN_MAGNITUDE}"
#     )

#     for attempt in range(1, RETRY_LIMIT + 1):
#         try:
#             response = requests.get(url, timeout=30)
#             response.raise_for_status()
#             data = response.json()
#             return data.get("features", [])
#         except Exception as e:
#             print(f"  Attempt {attempt}/{RETRY_LIMIT} failed for {year}: {e}")
#             if attempt < RETRY_LIMIT:
#                 time.sleep(RETRY_DELAY_SEC)
#             else:
#                 print(f"  Giving up on {year} after {RETRY_LIMIT} attempts.")
#                 return []


# def features_to_df(features):
#     rows = []

#     for feature in features:
#         p = feature["properties"]
#         g = feature["geometry"]

#         rows.append({
#             "time": pd.to_datetime(p["time"], unit="ms").tz_localize(None),
#             "latitude": g["coordinates"][1],
#             "longitude": g["coordinates"][0],
#             "depth": g["coordinates"][2],
#             "mag": p.get("mag"),
#             "magType": p.get("magType"),
#             "nst": p.get("nst"),
#             "gap": p.get("gap"),
#             "dmin": p.get("dmin"),
#             "rms": p.get("rms"),
#             "net": p.get("net"),
#             "id": feature.get("id"),
#             "updated": pd.to_datetime(p["updated"], unit="ms").tz_localize(None),
#             "place": p.get("place"),
#             "type": p.get("type"),
#             "horizontalError": p.get("horizontalError"),
#             "depthError": p.get("depthError"),
#             "magError": p.get("magError"),
#             "magNst": p.get("magNst"),
#             "status": p.get("status"),
#             "locationSource": p.get("net"),
#             "magSource": p.get("net"),
#         })

#     df = pd.DataFrame(rows)
#     if df.empty:
#         return df

#     df["date"] = df["time"].dt.normalize()
#     df["country"] = df["place"].apply(get_country)
#     return df


# def validate_file(df, year):
#     if df.empty:
#         print(f"  {year}: 0 records — skipping.")
#         return False
#     print(f"  {year}: {len(df)} records fetched.")
#     return True


# # ==========================================================
# # Main backfill loop
# # ==========================================================

# def run_backfill():
#     ensure_schema()

#     total_inserted = 0

#     for year in range(START_YEAR, END_YEAR + 1):
#         print(f"Fetching {year}...")
#         features = fetch_year(year)
#         df = features_to_df(features)

#         if not validate_file(df, year):
#             continue

#         try:
#             df.to_sql(
#                 "earthquakes",
#                 engine,
#                 if_exists="append",
#                 index=False,
#                 method="multi",
#                 chunksize=500,
#             )
#             total_inserted += len(df)
#             print(f"  Inserted {len(df)} rows for {year}. Running total: {total_inserted}")
#         except Exception as e:
#             # Likely duplicate primary key (id) on overlapping re-runs — safe to skip
#             print(f"  Insert error for {year}: {e}")

#         time.sleep(1)  # polite pause between years, avoids hammering USGS

#     print(f"\nBackfill complete. Total rows inserted: {total_inserted}")


# if __name__ == "__main__":
#     run_backfill()