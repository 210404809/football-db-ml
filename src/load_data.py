"""Kaggle European Soccer Database (database.sqlite) verisini PostgreSQL'e taşır,
ardından sql/features.sql ile özellik görünümlerini oluşturur.

Kullanım:  python src/load_data.py data/database.sqlite
"""
import sqlite3
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import text

from db import get_engine

ROOT = Path(__file__).resolve().parent.parent


def main(sqlite_path: str):
    src = sqlite3.connect(sqlite_path)
    q = lambda sql: pd.read_sql(sql, src)

    countries = q("SELECT id AS country_id, name FROM Country")
    leagues = q("SELECT id AS league_id, country_id, name FROM League")
    teams = q("SELECT DISTINCT team_api_id, team_long_name, team_short_name FROM Team")
    teams = teams.drop_duplicates("team_api_id")

    attrs = q("""
        SELECT id, team_api_id, date AS attr_date,
               buildUpPlaySpeed       AS build_up_play_speed,
               buildUpPlayPassing     AS build_up_play_passing,
               chanceCreationPassing  AS chance_creation_passing,
               chanceCreationCrossing AS chance_creation_crossing,
               chanceCreationShooting AS chance_creation_shooting,
               defencePressure        AS defence_pressure,
               defenceAggression      AS defence_aggression,
               defenceTeamWidth       AS defence_team_width
        FROM Team_Attributes""")
    attrs["attr_date"] = pd.to_datetime(attrs["attr_date"]).dt.date
    attrs = attrs[attrs["team_api_id"].isin(teams["team_api_id"])]

    matches = q("""
        SELECT match_api_id, league_id, season, stage, date AS match_date,
               home_team_api_id, away_team_api_id,
               home_team_goal AS home_goals, away_team_goal AS away_goals,
               B365H AS b365_home, B365D AS b365_draw, B365A AS b365_away
        FROM Match""")
    matches["match_date"] = pd.to_datetime(matches["match_date"]).dt.date
    known = set(teams["team_api_id"])
    matches = matches[matches["home_team_api_id"].isin(known) &
                      matches["away_team_api_id"].isin(known)]
    src.close()

    engine = get_engine()
    t0 = time.perf_counter()
    with engine.begin() as conn:
        conn.execute(text("DROP MATERIALIZED VIEW IF EXISTS match_features"))
        conn.execute(text("TRUNCATE countries, leagues, teams, team_attributes, "
                          "matches, model_runs, predictions, fixture_predictions CASCADE"))
        for name, df in [("countries", countries), ("leagues", leagues),
                         ("teams", teams), ("team_attributes", attrs),
                         ("matches", matches)]:
            df.to_sql(name, conn, if_exists="append", index=False, chunksize=5000)
            print(f"  {name:<16} {len(df):>7} satır")
    print(f"Ham veri {time.perf_counter() - t0:.1f} sn'de aktarıldı.")

    t0 = time.perf_counter()
    features_sql = (ROOT / "sql" / "features.sql").read_text(encoding="utf-8")
    with engine.begin() as conn:
        conn.exec_driver_sql(features_sql)
        n = conn.execute(text("SELECT COUNT(*) FROM match_features")).scalar()
    print(f"match_features görünümü oluşturuldu ({n} maç, "
          f"{time.perf_counter() - t0:.1f} sn).")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Kullanım: python src/load_data.py <database.sqlite yolu>")
    main(sys.argv[1])
