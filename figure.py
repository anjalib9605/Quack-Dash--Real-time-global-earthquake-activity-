#figure.py
import plotly.express as px
import pandas as pd

# ==========================================================
# Figure Builder
# ==========================================================
# `data` is now expected to already be aggregated - one row per
# date, with an "Earthquake Count" column - since dashboard_earthquake.py's
# query_daily_counts() does the GROUP BY in SQL instead of pandas.
# The .groupby("date").size() step that used to happen here is gone,
# because it required the full, ungrouped, per-earthquake rows in
# memory to do that grouping - which was the actual memory cost.

def create_figure(daily):

    fig = px.line(
      daily,
      x="date",
      y="Earthquake Count",
      title="Daily Earthquake Count",
      markers=True
    )

    fig.update_traces(

      line=dict(
          color="royalblue",
          width=2
      ),

      hovertemplate=
      "<b>%{x|%d %b %Y}</b><br>"
      "Earthquakes: %{y}"
      "<extra></extra>"
    )

    fig.update_layout(

        template="plotly_dark",

        hovermode="x unified",

        title_x=0.5,

        autosize=True,

        margin=dict(
            l=40,
            r=30,
            t=60,
            b=40
        ),

        modebar=dict(
            orientation="h"
        )

    )

    fig.update_xaxes(
      rangeslider_visible=True
    )

    return fig