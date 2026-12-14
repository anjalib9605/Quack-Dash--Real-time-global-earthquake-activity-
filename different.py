"""
Convert Debrecen gDPD*.txt yearly sunspot group files into one combined CSV.

USAGE:
1. Download gDPD1974.txt ... gDPD2018.txt from:
   http://fenyi.solarobs.epss.hun-ren.hu/ftp/pub/DPD/data/
2. Put them all in one folder, e.g. ./gdpd_raw/
3. Run: python convert_gdpd.py

This script first PRINTS the raw structure of one file so you can confirm
the column layout before we trust the parsed output — same pattern as the
SILSO cleaning we did earlier.
"""

import pandas as pd
import glob
import os

RAW_DIR = "./gdpd_raw"      # folder where you saved the downloaded txt files
OUT_CSV = "./gdpd_combined.csv"

# --- STEP 1: inspect one file's raw structure first ---
sample_files = sorted(glob.glob(os.path.join(RAW_DIR, "gDPD*.txt")))
if not sample_files:
    raise FileNotFoundError(f"No gDPD*.txt files found in {RAW_DIR} — check the path.")

print(f"Found {len(sample_files)} files. Inspecting first file: {sample_files[0]}\n")

with open(sample_files[0], "r", errors="replace") as f:
    lines = f.readlines()

print("First 10 raw lines:")
for line in lines[:10]:
    print(repr(line))  # repr() shows exact spacing/delimiters

# --- STEP 2: try whitespace-delimited parsing (most likely format) ---
print("\nAttempting whitespace-delimited parse of first 5 data lines...")
for line in lines[:5]:
    fields = line.split()
    print(f"{len(fields)} fields -> {fields}")

# --- STEP 3: once the structure above looks right, uncomment and adjust ---
# Based on Debrecen documentation, typical gDPD columns are (CONFIRM against
# the printed output above before trusting this):
# NOAA_number, Year, Month, Day, Hour, Minute, Debrecen_group_number,
# Carrington_lon, Stonyhurst_lon, latitude, area_corrected, area_observed,
# length, pos_angle, distance_from_center, Zurich_class, ... (varies by era)

# COLUMN_NAMES = [
#     "NOAA_num", "year", "month", "day", "hour", "minute",
#     "group_num", "carr_lon", "lat", "area_corr", "area_obs",
#     "length", "pos_angle", "distance", "zurich_class"
# ]  # <-- adjust count/order to match the actual field count printed above

# def parse_year_file(path):
#     df = pd.read_csv(path, delim_whitespace=True, header=None,
#                       names=COLUMN_NAMES, comment="#")
#     df["source_file"] = os.path.basename(path)
#     return df

# all_years = []
# for fpath in sample_files:
#     try:
#         all_years.append(parse_year_file(fpath))
#         print(f"Parsed {fpath}: {len(all_years[-1])} rows")
#     except Exception as e:
#         print(f"FAILED on {fpath}: {e}")

# combined = pd.concat(all_years, ignore_index=True)
# combined.to_csv(OUT_CSV, index=False)
# print(f"\nSaved combined CSV: {OUT_CSV} ({len(combined)} rows)")

print("\n--- Next step ---")
print("Look at the printed raw lines and field counts above.")
print("Once the field count is consistent, uncomment STEP 3, fix COLUMN_NAMES")
print("to match, and re-run.")