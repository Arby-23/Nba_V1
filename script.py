import os
import requests
import pandas as pd
import numpy as np
from supabase import create_client

# =====================
# CONFIG
# =====================
ODDS_API_KEY = os.environ["ODDS_API_KEY"]
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

BOOKMAKERS = ["fanduel", "draftkings", "betrivers"]
MIN_EDGE = 1.0

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# =====================
# MAIN
# =====================
def main():
    df = fetch_odds()
    df = compute_probs(df)
    best_picks = build_best_picks(df)
    save_to_supabase(best_picks)

# =====================
# FUNCTIONS
# =====================
def fetch_odds():
    url = "https://api.the-odds-api.com/v4/sports/basketball_nba/odds"
    params = {
        "apiKey": ODDS_API_KEY,
        "regions": "us",
        "markets": "h2h,spreads,totals",
        "oddsFormat": "decimal",
        "dateFormat": "iso",
        "bookmakers": ",".join(BOOKMAKERS)
    }

    r = requests.get(url, params=params)
    r.raise_for_status()
    data = r.json()

    rows = []
    for game in data:
        event = f"{game['home_team']} vs {game['away_team']}"
        start_time = game["commence_time"]

        for book in game["bookmakers"]:
            bookmaker = book["title"]

            for market in book["markets"]:
                for outcome in market["outcomes"]:
                    rows.append({
                        "event": event,
                        "market": market["key"],
                        "team": outcome["name"],
                        "line": outcome.get("point"),
                        "odds": outcome["price"],
                        "bookmaker": bookmaker,
                        "start_time": start_time
                    })

    return pd.DataFrame(rows)

def compute_probs(df):
    df["implied_prob"] = 1 / df["odds"]

    fair = (
        df.groupby(["event", "market"])
          .implied_prob
          .transform(lambda x: x / x.sum())
    )

    df["fair_prob"] = fair
    df["edge_pct"] = (df["fair_prob"] - df["implied_prob"]) * 100
    return df

def build_best_picks(df):
    df = df.dropna(subset=["edge_pct"])
    df = df[df["edge_pct"] >= MIN_EDGE]

    best = (
        df.sort_values("edge_pct", ascending=False)
          .groupby("event", as_index=False)
          .head(1)
          .reset_index(drop=True)
    )

    return best

def save_to_supabase(df):
    records = df.assign(sport="NBA").to_dict(orient="records")

    supabase.table("picks").upsert(
        records,
        on_conflict="event,market,team,line,bookmaker"
    ).execute()

# =====================
if __name__ == "__main__":
    main()
