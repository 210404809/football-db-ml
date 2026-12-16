"""Model özellikleri: eğitimde ve arayüzdeki canlı tahminde aynı liste kullanılır."""
import pandas as pd
from sqlalchemy import text

FORM = ["form_points", "form_gf", "form_ga", "season_ppg"]
ATTRS = ["speed", "cc_passing", "cc_shooting", "def_pressure", "def_aggression"]

BASE_FEATURES = ([f"home_{c}" for c in FORM + ATTRS] +
                 [f"away_{c}" for c in FORM + ATTRS])
DIFF_FEATURES = ["form_points_diff", "goal_diff_diff", "season_ppg_diff"]
FEATURES = BASE_FEATURES + DIFF_FEATURES
CLASSES = ["H", "D", "A"]  # ev sahibi galibiyeti / beraberlik / deplasman galibiyeti


def add_diffs(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["form_points_diff"] = df["home_form_points"] - df["away_form_points"]
    df["goal_diff_diff"] = ((df["home_form_gf"] - df["home_form_ga"]) -
                            (df["away_form_gf"] - df["away_form_ga"]))
    df["season_ppg_diff"] = df["home_season_ppg"] - df["away_season_ppg"]
    return df


# Bir takımın EN GÜNCEL durumu (son 5 maç, son sezon ortalaması, son taktik özellikler)
SNAPSHOT_SQL = text("""
WITH last5 AS (
    SELECT points, goals_for, goals_against
    FROM team_match_long WHERE team_api_id = :t
    ORDER BY match_date DESC, match_api_id DESC LIMIT 5
), last_season AS (
    SELECT AVG(points) AS season_ppg FROM team_match_long
    WHERE team_api_id = :t
      AND season = (SELECT MAX(season) FROM team_match_long WHERE team_api_id = :t)
), attr AS (
    SELECT build_up_play_speed AS speed, chance_creation_passing AS cc_passing,
           chance_creation_shooting AS cc_shooting, defence_pressure AS def_pressure,
           defence_aggression AS def_aggression
    FROM team_attributes WHERE team_api_id = :t
    ORDER BY attr_date DESC LIMIT 1
)
SELECT (SELECT AVG(points) FROM last5)        AS form_points,
       (SELECT AVG(goals_for) FROM last5)     AS form_gf,
       (SELECT AVG(goals_against) FROM last5) AS form_ga,
       (SELECT season_ppg FROM last_season)   AS season_ppg,
       attr.*
FROM (SELECT 1) dummy LEFT JOIN attr ON TRUE
""")


def fixture_features(conn, home_id: int, away_id: int) -> pd.DataFrame:
    """İki takım için modelin beklediği tek satırlık özellik tablosunu üretir."""
    row = {}
    for side, team in (("home", home_id), ("away", away_id)):
        snap = conn.execute(SNAPSHOT_SQL, {"t": team}).mappings().one()
        for k, v in snap.items():
            row[f"{side}_{k}"] = float(v) if v is not None else None
    return add_diffs(pd.DataFrame([row]))[FEATURES].astype(float)
