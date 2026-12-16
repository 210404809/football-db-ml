"""Veri yapısının işleme süresine ve model girdisine etkisini ölçer.

Aynı 19 sütunluk özellik tablosu (her iki takım için son 5 maç formu, sezon
ortalaması ve maç tarihindeki takım özellikleri) dört farklı yolla üretilir:

  1) İlişkisel + materialized view : önceden hesaplanmış tablodan okuma
  2) İlişkisel + normal view       : her sorguda pencere fonksiyonları + LATERAL join
  3) JSONB doküman                 : matches_doc tablosundan, gömülü alanlarla
  4) İlişkisel ham veri + pandas   : ham tablolar çekilir, hesap Python'da yapılır

Her yöntem için ölçülenler:
  - db_seconds    : sorgunun veritabanında çalışma süresi (EXPLAIN ANALYZE)
  - total_seconds : sonucun Python'a (pandas DataFrame) gelmesine kadar geçen süre
Ayrıca ilişkisel tablolar ile JSONB tablonun disk kullanımı karşılaştırılır ve
dört yöntemin ürettiği özelliklerin birebir aynı olduğu kontrol edilir.
Sonuçlar benchmark_results tablosuna yazılır.

Kullanım:  python src/benchmark.py
"""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import text

from db import get_engine

ROOT = Path(__file__).resolve().parent.parent
REPEAT = 5

FORM = ["form_points", "form_gf", "form_ga", "season_ppg"]
ATTRS = ["speed", "cc_passing", "cc_shooting", "def_pressure", "def_aggression"]
COLS = ["match_api_id"] + [f"{s}_{c}" for s in ("home", "away") for c in FORM + ATTRS]

# ---------------------------------------------------------------- 1) Materialized view
SQL_MATVIEW = f"SELECT {', '.join(COLS)} FROM match_features"

# ---------------------------------------------------------------- 2) Normal view
SQL_VIEW = """
SELECT m.match_api_id,
       h.form_points AS home_form_points, h.form_gf AS home_form_gf,
       h.form_ga AS home_form_ga, h.season_ppg AS home_season_ppg,
       ha.build_up_play_speed AS home_speed, ha.chance_creation_passing AS home_cc_passing,
       ha.chance_creation_shooting AS home_cc_shooting, ha.defence_pressure AS home_def_pressure,
       ha.defence_aggression AS home_def_aggression,
       a.form_points AS away_form_points, a.form_gf AS away_form_gf,
       a.form_ga AS away_form_ga, a.season_ppg AS away_season_ppg,
       aa.build_up_play_speed AS away_speed, aa.chance_creation_passing AS away_cc_passing,
       aa.chance_creation_shooting AS away_cc_shooting, aa.defence_pressure AS away_def_pressure,
       aa.defence_aggression AS away_def_aggression
FROM matches m
JOIN team_form h ON h.match_api_id = m.match_api_id AND h.is_home
JOIN team_form a ON a.match_api_id = m.match_api_id AND NOT a.is_home
LEFT JOIN LATERAL (SELECT * FROM team_attributes t
    WHERE t.team_api_id = m.home_team_api_id AND t.attr_date <= m.match_date
    ORDER BY t.attr_date DESC LIMIT 1) ha ON TRUE
LEFT JOIN LATERAL (SELECT * FROM team_attributes t
    WHERE t.team_api_id = m.away_team_api_id AND t.attr_date <= m.match_date
    ORDER BY t.attr_date DESC LIMIT 1) aa ON TRUE
"""

# ---------------------------------------------------------------- 3) JSONB doküman
_attr = lambda side, k: f"(d.doc->'{side}'->'attributes'->>'{k}')::int AS {side}_{k}"
SQL_JSONB = f"""
WITH long AS (
    SELECT match_api_id, (doc->>'date')::date AS match_date, doc->>'season' AS season,
           (doc->'home'->>'team_id')::int AS team_api_id, TRUE AS is_home,
           (doc->'home'->>'goals')::int AS gf, (doc->'away'->>'goals')::int AS ga
    FROM matches_doc
    UNION ALL
    SELECT match_api_id, (doc->>'date')::date, doc->>'season',
           (doc->'away'->>'team_id')::int, FALSE,
           (doc->'away'->>'goals')::int, (doc->'home'->>'goals')::int
    FROM matches_doc
), form AS (
    SELECT match_api_id, is_home,
           AVG(pts) OVER w AS form_points, AVG(gf) OVER w AS form_gf, AVG(ga) OVER w AS form_ga,
           AVG(pts) OVER (PARTITION BY team_api_id, season ORDER BY match_date, match_api_id
                          ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS season_ppg
    FROM (SELECT *, CASE WHEN gf > ga THEN 3 WHEN gf = ga THEN 1 ELSE 0 END AS pts
          FROM long) x
    WINDOW w AS (PARTITION BY team_api_id ORDER BY match_date, match_api_id
                 ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING)
)
SELECT d.match_api_id,
       h.form_points AS home_form_points, h.form_gf AS home_form_gf,
       h.form_ga AS home_form_ga, h.season_ppg AS home_season_ppg,
       {', '.join(_attr('home', k) for k in ATTRS)},
       a.form_points AS away_form_points, a.form_gf AS away_form_gf,
       a.form_ga AS away_form_ga, a.season_ppg AS away_season_ppg,
       {', '.join(_attr('away', k) for k in ATTRS)}
FROM matches_doc d
JOIN form h ON h.match_api_id = d.match_api_id AND h.is_home
JOIN form a ON a.match_api_id = d.match_api_id AND NOT a.is_home
"""


# ---------------------------------------------------------------- 4) pandas
def pandas_features(engine) -> pd.DataFrame:
    m = pd.read_sql("SELECT match_api_id, match_date, season, home_team_api_id, "
                    "away_team_api_id, home_goals, away_goals FROM matches", engine)
    attrs = pd.read_sql("""SELECT team_api_id, attr_date,
            build_up_play_speed AS speed, chance_creation_passing AS cc_passing,
            chance_creation_shooting AS cc_shooting, defence_pressure AS def_pressure,
            defence_aggression AS def_aggression FROM team_attributes""", engine)

    rows = []
    for side, gf, ga in (("home", "home_goals", "away_goals"),
                         ("away", "away_goals", "home_goals")):
        part = m[["match_api_id", "match_date", "season"]].copy()
        part["team"] = m[f"{side}_team_api_id"]
        part["side"] = side
        part["gf"], part["ga"] = m[gf], m[ga]
        rows.append(part)
    long = pd.concat(rows).sort_values(["team", "match_date", "match_api_id"])
    long["pts"] = np.select([long.gf > long.ga, long.gf == long.ga], [3, 1], 0)

    by_team = long.groupby("team")
    for src, dst in (("pts", "form_points"), ("gf", "form_gf"), ("ga", "form_ga")):
        long[dst] = by_team[src].transform(lambda s: s.shift(1).rolling(5, min_periods=1).mean())
    long["season_ppg"] = long.groupby(["team", "season"])["pts"].transform(
        lambda s: s.shift(1).expanding().mean())

    # Maç tarihindeki en güncel takım özellikleri (LATERAL join'in pandas karşılığı)
    long["match_date"] = pd.to_datetime(long["match_date"])
    attrs["attr_date"] = pd.to_datetime(attrs["attr_date"])
    long = pd.merge_asof(long.sort_values("match_date"),
                         attrs.sort_values("attr_date").rename(columns={"team_api_id": "team"}),
                         left_on="match_date", right_on="attr_date", by="team",
                         direction="backward")

    out = None
    for side in ("home", "away"):
        part = long[long.side == side][["match_api_id"] + FORM + ATTRS]
        part = part.rename(columns={c: f"{side}_{c}" for c in FORM + ATTRS})
        out = part if out is None else out.merge(part, on="match_api_id")
    return out[COLS]


# ---------------------------------------------------------------- ölçüm araçları
def db_time(conn, sql: str) -> float:
    plan = conn.execute(text(f"EXPLAIN (ANALYZE, FORMAT JSON) {sql}")).scalar()
    if isinstance(plan, str):
        plan = json.loads(plan)
    return plan[0]["Execution Time"] / 1000.0


def best_of(fn, repeat=REPEAT):
    times, result = [], None
    for _ in range(repeat):
        t0 = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - t0)
    return min(times), result


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    return df[COLS].astype(float).sort_values("match_api_id").reset_index(drop=True)


def size_mb(conn, tables) -> float:
    total = sum(conn.execute(text("SELECT pg_total_relation_size(:t)"), {"t": t}).scalar()
                for t in tables)
    return total / 1024 / 1024


# ---------------------------------------------------------------- ana akış
def main():
    engine = get_engine()

    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS benchmark_results (
                id            SERIAL PRIMARY KEY,
                run_at        TIMESTAMP NOT NULL DEFAULT NOW(),
                method        VARCHAR(60) NOT NULL,
                structure     VARCHAR(20) NOT NULL,
                db_seconds    NUMERIC(8,4),
                total_seconds NUMERIC(8,4) NOT NULL,
                rows_out      INTEGER NOT NULL,
                storage_mb    NUMERIC(8,2),
                same_output   BOOLEAN
            )"""))

    # JSONB doküman tablosunu kur ve süresini ölç
    t0 = time.perf_counter()
    with engine.begin() as conn:
        conn.exec_driver_sql((ROOT / "sql" / "documents.sql").read_text(encoding="utf-8"))
    build_s = time.perf_counter() - t0

    with engine.connect() as conn:
        rel_mb = size_mb(conn, ["matches", "teams", "leagues", "countries", "team_attributes"])
        mat_mb = size_mb(conn, ["match_features"])
        doc_mb = size_mb(conn, ["matches_doc"])
        n_docs = conn.execute(text("SELECT COUNT(*) FROM matches_doc")).scalar()
        sample = conn.execute(text(
            "SELECT jsonb_pretty(doc) FROM matches_doc ORDER BY match_api_id DESC LIMIT 1")).scalar()

    print(f"JSONB doküman tablosu kuruldu: {n_docs} doküman, {build_s:.2f} sn\n")
    print("Örnek doküman:\n" + sample + "\n")

    methods = [
        ("İlişkisel + materialized view", "ilişkisel", SQL_MATVIEW, mat_mb),
        ("İlişkisel + normal view",       "ilişkisel", SQL_VIEW,    rel_mb),
        ("JSONB doküman",                 "doküman",   SQL_JSONB,   doc_mb),
    ]

    results, frames = [], {}
    with engine.connect() as conn:
        for name, structure, sql, mb in methods:
            db_s = min(db_time(conn, sql) for _ in range(REPEAT))
            total_s, df = best_of(lambda: pd.read_sql(text(sql), conn))
            frames[name] = normalize(df)
            results.append([name, structure, db_s, total_s, len(df), mb])

    total_s, df = best_of(lambda: pandas_features(engine))
    frames["İlişkisel ham veri + pandas"] = normalize(df)
    results.append(["İlişkisel ham veri + pandas", "ilişkisel", None, total_s, len(df), rel_mb])

    # Dört yöntem aynı özellikleri üretiyor mu?
    ref = frames["İlişkisel + materialized view"]
    for r in results:
        other = frames[r[0]]
        r.append(bool(other.shape == ref.shape and
                      np.allclose(other.values, ref.values, equal_nan=True)))

    table = pd.DataFrame(results, columns=["Yöntem", "Yapı", "DB süresi (sn)",
                                           "Toplam süre (sn)", "Satır", "Disk (MB)",
                                           "Aynı çıktı"])
    pd.set_option("display.width", 140)
    print(table.to_string(index=False, float_format=lambda v: f"{v:.3f}"))
    print(f"\nDisk: ilişkisel tablolar {rel_mb:.1f} MB | materialized view {mat_mb:.1f} MB"
          f" | JSONB doküman {doc_mb:.1f} MB")

    with engine.begin() as conn:
        for name, structure, db_s, tot, rows, mb, same in results:
            conn.execute(text("""
                INSERT INTO benchmark_results
                    (method, structure, db_seconds, total_seconds, rows_out, storage_mb, same_output)
                VALUES (:m, :s, :d, :t, :r, :mb, :same)"""),
                {"m": name, "s": structure, "d": db_s, "t": tot, "r": rows,
                 "mb": round(mb, 2), "same": same})
    print("\nSonuçlar benchmark_results tablosuna yazıldı.")


if __name__ == "__main__":
    main()
