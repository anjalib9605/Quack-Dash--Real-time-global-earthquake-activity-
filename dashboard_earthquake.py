#dashboard_earthquake.py

import pandas as pd
import os
from dash import Dash, html, dcc, Input, Output, State, dash_table
import dash_bootstrap_components as dbc
from figure import create_figure
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
from update_data import update_dataset
from dash.exceptions import PreventUpdate
from zoneinfo import ZoneInfo

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

# ==========================================================
# Database engine
# ==========================================================

#pool_pre_ping=True tests a connection before using it, and replaces it if it's dead.
#pool_recycle=300 replaces any connection older than 300 seconds (5 minutes).

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_recycle=300
)


# ==========================================================
# Lightweight metadata queries (run once, at startup)
# ==========================================================
# These replace the old load_data() that pulled all 544k+ rows into
# memory. Layout only needs the date range and country list to build
# the filter dropdowns — not the full dataset.

def get_date_bounds():
    # text(...) wraps a raw SQL string so SQLAlchemy treats it as a
    # single executable statement rather than trying to interpret it
    # as a Python expression. .connect() opens a short-lived
    # connection that closes automatically when the "with" block ends.
    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT MIN(date) AS min_date, MAX(date) AS max_date FROM earthquakes")
        ).fetchone()

    return result.min_date, result.max_date


def get_country_list():
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT DISTINCT country FROM earthquakes ORDER BY country")
        ).fetchall()

    countries = []

    for row in rows:
        countries.append(row.country)

    return countries


def get_last_updated():

    with engine.connect() as conn:
        result = conn.execute(
            text("SELECT MAX(time) AS latest FROM earthquakes")
        ).fetchone()

    latest = result.latest

    print("Latest from DB:", latest)

    latest = (
        pd.to_datetime(latest)
        .tz_localize("UTC")
        .tz_convert(ZoneInfo("Asia/Kolkata"))
    )

    print("Converted:", latest)

    return latest.strftime("%d %b %Y • %I:%M %p IST")


# ==========================================================
# Filtered query — this is the function that replaces
# load_data() + filter_data(). It does the WHERE clause in
# Postgres instead of in pandas, so only matching rows ever
# get pulled into memory.
# ==========================================================

def query_filtered(start_date, end_date, min_mag, region):

    query = """
        SELECT
            time,
            date,
            latitude,
            longitude,
            depth,
            mag,
            place,
            country
        FROM earthquakes
        WHERE date >= :start_date
          AND date <= :end_date
          AND mag >= :min_mag
    """

    # Named params (:start_date, :min_mag, etc.) get substituted
    # safely by SQLAlchemy — this avoids string-formatting SQL
    # directly, which would open the door to SQL injection since
    # region/min_mag ultimately come from user-controlled dropdowns.
    params = {
        "start_date": start_date,
        "end_date": end_date,
        "min_mag": min_mag
    }

    if region != "ALL":
        query += " AND country = :region"
        params["region"] = region

    df = pd.read_sql(text(query), engine, params=params)

    df["time"] = pd.to_datetime(df["time"])
    df["date"] = pd.to_datetime(df["date"])

    return df


# ==========================================================
# Aggregated query for the graph only. create_figure() only
# ever needed a count of earthquakes per day — it never used
# latitude, longitude, place, or country. Pulling those columns
# for every one of 545k+ rows just to throw them away in a
# pandas .groupby() was the actual memory cost. This does the
# COUNT(*) and GROUP BY in Postgres instead, so for a broad
# filter (e.g. "All" magnitude, full date range) we get back
# roughly one row per calendar day since 1930 — tens of
# thousands of rows, not hundreds of thousands.
# ==========================================================

def query_daily_counts(start_date, end_date, min_mag, region):

    query = """
        SELECT
            date,
            COUNT(*) AS quake_count
        FROM earthquakes
        WHERE date >= :start_date
          AND date <= :end_date
          AND mag >= :min_mag
    """

    params = {
        "start_date": start_date,
        "end_date": end_date,
        "min_mag": min_mag
    }

    if region != "ALL":
        query += " AND country = :region"
        params["region"] = region

    # GROUP BY / ORDER BY go after the optional region clause is
    # appended, since the WHERE clause has to be complete first.
    query += " GROUP BY date ORDER BY date"

    daily = pd.read_sql(text(query), engine, params=params)

    daily["date"] = pd.to_datetime(daily["date"])

    # Match the column name create_figure() already expects, so
    # figure.py doesn't need to know whether the count came from
    # pandas or SQL.
    daily = daily.rename(columns={"quake_count": "Earthquake Count"})

    return daily


# ==========================================================
# Dash App
# ==========================================================

app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.DARKLY]
)
server = app.server

# ==========================================================
# Layout
# ==========================================================

def serve_layout():

    min_date, max_date = get_date_bounds()
    countries = get_country_list()

    return dbc.Container(

        fluid=True,

        children=[

            dbc.Row(

                [

                    dbc.Col(

                        html.Div([

                            html.H2(
                                "Quack 🌍 Dash",
                                style={
                                    "marginTop": "15px",
                                    "marginBottom": "5px"
                                }
                            ),

                            html.P(
                                "Real-time global earthquake activity | USGS data",
                                style={
                                    "color": "#b0b0b0",
                                    "fontSize": "16px"
                                }
                            )

                        ]),

                        width=9

                    ),

                    dbc.Col(

                        [

                            dbc.Button(

                                "🔄 Fetch Latest Data",

                                id="refresh-data",

                                color="primary",

                                style={
                                    "marginTop": "20px",
                                    "width": "225px"
                                }

                            ),

                            html.Div(

                                f"🕒 Last Update: {get_last_updated()}",

                                id="last-updated",

                                style={
                                    "marginTop": "8px",
                                    "width": "225px",
                                    "textAlign": "right",
                                    "fontSize": "12px",
                                    "color": "#b0b0b0"
                                }

                            )

                        ],

                        width=3,

                        style={
                            "display": "flex",
                            "flexDirection": "column",
                            "alignItems": "flex-end"
                        }

                    )

                ],

                align="center"

            ),
            dbc.Row(

                dbc.Col(

                    html.Div(
                        id="refresh-message",
                        style={
                            "marginBottom": "15px",
                            "color": "#90ee90",
                            "fontWeight": "bold"
                        }
                    )

                )

            ),

            dbc.Card(

                dbc.CardBody(


                    dbc.Row([

                        dbc.Col(

                          [

                              html.Label("Date Range"),

                              dcc.DatePickerRange(

                                  id="date-range",

                                  start_date=min_date,

                                  end_date=max_date,

                                  display_format="DD MMM YYYY"

                              )

                          ],

                          width=5

                      ),

                        dbc.Col([

                            html.Label("Minimum Magnitude"),

                            dcc.Dropdown(

                                id="mag-filter",
                                className="filter-dropdown",

                                options=[

                                    {"label":"All","value":0},

                                    {"label":"4+","value":4},

                                    {"label":"5+","value":5},

                                    {"label":"6+","value":6},

                                    {"label":"7+","value":7},

                                    {"label":"8+","value":8}

                                ],

                                value=6,

                                clearable=False

                            )

                        ], width=3),

                        dbc.Col(

                          [

                              html.Label("Region"),

                              dcc.Dropdown(

                                  id="region-filter",
                                  className="filter-dropdown",

                                  options=[
                                    {"label":"All","value":"ALL"}
                                ] + [
                                    {"label":c,"value":c}
                                    for c in countries
                                ],

                                  value="ALL",

                                  clearable=False

                              )

                          ],

                          width=3

                      ), 

                    ])

                ),

                style={"marginBottom":"20px"}

            ),
            html.Div(

                id="record-count",

                style={
                    "marginBottom": "10px",
                    "marginLeft": "5px",
                    "fontSize": "15px",
                    "fontWeight": "600",
                    "color": "#d1d5db"
                }

            ),

            dbc.Card(

              dbc.CardBody(

                  dcc.Graph(
                      clickData=None,

                      id="earthquake-graph",

                      style={"height":"70vh"},

                      config={

                          "displaylogo":False,

                          "scrollZoom":True,

                          "responsive":True,

                          "doubleClick":"reset"

                      }

                  )

              ),

              style={"marginBottom":"15px"}

          ),
          dbc.Card(

            dbc.CardBody([

                html.H4("Selected Day"),

                html.H5(
                    "Click a point on the graph",
                    id="selected-date"
                ),

                html.H6(
                    "",
                    id="selected-summary"
                )

            ]),

            style={"marginBottom":"15px"}

        ),

        dbc.Card(

          dbc.CardBody([

              dash_table.DataTable(

                  id="earthquake-table",

                  columns=[

                      {"name":"Time","id":"time"},

                      {"name":"Place","id":"place"},

                      {"name":"Magnitude","id":"mag"},

                      {"name":"Depth (km)","id":"depth"},

                      {"name":"Latitude","id":"latitude"},

                      {"name":"Longitude","id":"longitude"}

                  ],

                  data=[],

                  page_size=12,

                  sort_action="native",

                  style_table={

                      "overflowX":"auto"

                  },

                  style_header={

                      "backgroundColor":"#2c2c2c",

                      "color":"white",

                      "fontWeight":"bold"

                  },

                  style_cell={

                      "backgroundColor":"#1e1e1e",

                      "color":"white",

                      "textAlign":"left"

                  }

              )

          ])

      )

        ]

    )

app.layout = serve_layout


@app.callback(

    Output("earthquake-graph", "figure"),
    Output("record-count", "children"),

    Input("date-range", "start_date"),
    Input("date-range", "end_date"),
    Input("mag-filter", "value"),
    Input("region-filter", "value")

)

def update_graph(start_date, end_date, min_mag, region):

    if start_date is None or end_date is None:
        raise PreventUpdate

    daily = query_daily_counts(start_date, end_date, min_mag, region)

    # Total earthquake count is just the sum of the per-day counts —
    # this avoids running a second, separate COUNT(*) query.
    total_count = daily["Earthquake Count"].sum()

    count_text = f"📊 Showing {total_count:,} earthquakes"

    return create_figure(daily), count_text


@app.callback(

    Output("selected-date","children"),
    Output("selected-summary","children"),
    Output("earthquake-table","data"),

    Input("date-range","start_date"),
    Input("date-range","end_date"),
    Input("mag-filter","value"),
    Input("region-filter","value"),
    Input("earthquake-graph","clickData")

)

def update_table(start_date, end_date, min_mag, region, clickData):
    if start_date is None or end_date is None:
        raise PreventUpdate
    
    if clickData is None:
        return (
            "Click a point on the graph",
            "",
            []
        )

    selected_date = pd.to_datetime(
        clickData["points"][0]["x"]
    ).floor("D")

    # Instead of loading the whole filtered set and then slicing out
    # one day in pandas, narrow start_date/end_date to that single day
    # up front — Postgres only ever returns rows for that one date.
    selected = query_filtered(
        selected_date.strftime("%Y-%m-%d"),
        selected_date.strftime("%Y-%m-%d"),
        min_mag,
        region
    )

    if selected.empty:
        return (
            selected_date.strftime("%d %b %Y"),
            "No earthquakes found.",
            []
        )

    selected["time"] = selected["time"].dt.strftime("%H:%M:%S")

    max_mag = selected["mag"].max()

    summary = (

        f"{len(selected)} earthquakes | "

        f"Maximum Magnitude: {max_mag:.1f}"

    )

    return (

        selected_date.strftime("%d %b %Y"),

        summary,

        selected[

            [
                "time",
                "place",
                "mag",
                "depth",
                "latitude",
                "longitude"
            ]

        ].to_dict("records")

    )

@app.callback(
    Output("refresh-message", "children"),
    Output("last-updated", "children"),
    Input("refresh-data", "n_clicks"),
    prevent_initial_call=True
)
def refresh_database(n):

    try:

        inserted = update_dataset()

        if inserted == 0:
            return (
                "ℹ No new earthquakes found.",
                f"🕒Last Update: {get_last_updated()}"
            )

        return (
            f"✔ Added {inserted} new earthquake(s). Refresh the page to view them.",
            f"🕒Last Update: {get_last_updated()}"
        )

    except Exception as e:
        return (
            f"❌ Update failed: {e}",
            f"🕒Last Update: {get_last_updated()}"
        )

# ==========================================================
# Run
# ==========================================================

if __name__ == "__main__":
    app.run(debug=False)