"""Model sonuçlarını PostgreSQL'den okuyup gösteren Streamlit arayüzü.

Kullanım:  streamlit run src/app.py
"""
import os
from pathlib import Path

import altair as alt
import pandas as pd
import requests
import streamlit as st
from sqlalchemy import text

from db import get_engine

ROOT = Path(__file__).resolve().parent.parent
API_URL = os.getenv("API_URL", "http://localhost:8000")
LABELS = {"H": "Ev sahibi", "D": "Beraberlik", "A": "Deplasman"}

st.set_page_config(page_title="Maç Sonucu Tahmini", page_icon="⚽", layout="wide")
engine = get_engine()


@st.cache_data(ttl=60)
def sql(query: str, **params) -> pd.DataFrame:
    return pd.read_sql(text(query), engine, params=params)


st.title("⚽ Futbol Maç Sonucu Tahmini")
st.caption("Veriler, özellikler ve model sonuçları PostgreSQL'den okunur.")

runs = sql("SELECT * FROM model_runs ORDER BY run_id DESC")
if runs.empty:
    st.warning("Henüz model eğitilmedi. Önce `python src/train.py` çalıştırın.")
    st.stop()

run_id = st.sidebar.selectbox(
    "Model", runs["run_id"],
    format_func=lambda r: f"#{r} · {runs.set_index('run_id').loc[r, 'model_name']}")
run = runs.set_index("run_id").loc[run_id]

tab1, tab2, tab3 = st.tabs(["Model performansı", "Test sezonu maçları", "Maç tahmin et"])

# ---------------------------------------------------------------- Performans
with tab1:
    st.subheader(f"{run['model_name']} · test sezonu {run['test_season']}")
    c = st.columns(6)
    c[0].metric("Accuracy", f"{float(run['accuracy']):.3f}")
    c[1].metric("Precision (macro)", f"{float(run['precision_macro']):.3f}")
    c[2].metric("Recall (macro)", f"{float(run['recall_macro']):.3f}")
    c[3].metric("F1 (macro)", f"{float(run['f1_macro']):.3f}")
    c[4].metric("Log loss", f"{float(run['log_loss']):.3f}")
    if pd.notna(run["bookmaker_accuracy"]):
        c[5].metric("Bet365 favorisi", f"{float(run['bookmaker_accuracy']):.3f}",
                    delta=f"{float(run['accuracy']) - float(run['bookmaker_accuracy']):+.3f} model farkı",
                    delta_color="normal")
    st.caption(f"Eğitim {run['train_rows']} maç · Test {run['test_rows']} maç · "
               f"Veri çekme {float(run['fetch_seconds']):.2f} sn · "
               f"Eğitim {float(run['train_seconds']):.2f} sn")

    st.markdown("**Tüm modellerin karşılaştırması**")
    st.dataframe(runs[["run_id", "model_name", "accuracy", "precision_macro",
                       "recall_macro", "f1_macro", "log_loss", "bookmaker_accuracy"]],
                 hide_index=True, width="stretch")

    st.markdown("**Lig bazında doğruluk (test sezonu)**")
    by_league = sql("""
        SELECT l.name AS lig, COUNT(*) AS mac,
               ROUND(AVG((p.predicted_result = m.result)::int), 3) AS dogruluk
        FROM predictions p
        JOIN matches m ON m.match_api_id = p.match_api_id
        JOIN leagues l ON l.league_id = m.league_id
        WHERE p.run_id = :r AND p.is_test
        GROUP BY l.name ORDER BY dogruluk DESC""", r=int(run_id))
    st.altair_chart(
        alt.Chart(by_league).mark_bar().encode(
            x=alt.X("lig:N", sort="-y", title=None),
            y=alt.Y("dogruluk:Q", title="Doğruluk"),
            tooltip=["lig", "mac", "dogruluk"]),
        width="stretch")

    st.markdown("**Veri yapısı karşılaştırması (son benchmark)**")
    has_bench = sql("SELECT to_regclass('benchmark_results') IS NOT NULL AS ok")["ok"].iloc[0]
    bench = sql("""
        SELECT method AS yontem, structure AS yapi, db_seconds AS db_sn,
               total_seconds AS toplam_sn, storage_mb AS disk_mb, same_output AS ayni_cikti
        FROM benchmark_results
        WHERE run_at = (SELECT MAX(run_at) FROM benchmark_results)
        ORDER BY id""") if has_bench else pd.DataFrame()
    if bench.empty:
        st.info("Henüz benchmark çalıştırılmadı: `python src/benchmark.py`")
    else:
        st.dataframe(bench, hide_index=True, width="stretch")

# ---------------------------------------------------------------- Maçlar
with tab2:
    leagues = sql("SELECT league_id, name FROM leagues ORDER BY name")
    league = st.selectbox("Lig", leagues["league_id"],
                          format_func=lambda i: leagues.set_index("league_id").loc[i, "name"])
    games = sql("""
        SELECT m.match_date AS tarih, ht.team_long_name AS ev_sahibi,
               m.home_goals || ' - ' || m.away_goals AS skor,
               at.team_long_name AS deplasman,
               p.prob_home AS p_ev, p.prob_draw AS p_beraberlik, p.prob_away AS p_deplasman,
               p.predicted_result AS tahmin, m.result AS gercek,
               (p.predicted_result = m.result) AS dogru
        FROM predictions p
        JOIN matches m  ON m.match_api_id = p.match_api_id
        JOIN teams ht   ON ht.team_api_id = m.home_team_api_id
        JOIN teams at   ON at.team_api_id = m.away_team_api_id
        WHERE p.run_id = :r AND p.is_test AND m.league_id = :l
        ORDER BY m.match_date DESC""", r=int(run_id), l=int(league))
    if games.empty:
        st.info("Bu lig için test sezonunda maç yok.")
    else:
        st.metric("Bu ligde doğruluk", f"{games['dogru'].mean():.3f}")
        st.dataframe(games, hide_index=True, width="stretch")

# ---------------------------------------------------------------- Canlı tahmin (API üzerinden)
with tab3:
    st.caption(f"Tahminler REST API üzerinden yapılır: `POST {API_URL}/predict`. "
               "API özellikleri veritabanından çeker, modeli çalıştırır ve sonucu kaydeder.")
    try:
        teams = pd.DataFrame(requests.get(f"{API_URL}/teams", timeout=10).json())
    except requests.RequestException:
        st.error(f"API'ye ulaşılamıyor ({API_URL}). `api` servisinin çalıştığından emin olun.")
        st.stop()

    names = teams.set_index("team_api_id")["team_long_name"]
    col1, col2 = st.columns(2)
    home = col1.selectbox("Ev sahibi", names.index, format_func=names.get, index=0)
    away = col2.selectbox("Deplasman", names.index, format_func=names.get,
                          index=min(1, len(names) - 1))

    if st.button("Tahmin et", type="primary", disabled=(home == away)):
        resp = requests.post(f"{API_URL}/predict", timeout=30, json={
            "home_team_id": int(home), "away_team_id": int(away),
            "model_name": run["model_name"]})
        if resp.ok:
            res = resp.json()
            c = st.columns(3)
            for col, (k, key) in zip(c, [("H", "prob_home"), ("D", "prob_draw"),
                                         ("A", "prob_away")]):
                col.metric(LABELS[k], f"%{res[key] * 100:.1f}")
            st.success(f"Tahmin #{res['prediction_id']} API tarafından "
                       "`fixture_predictions` tablosuna kaydedildi.")
        else:
            st.error(f"API hatası ({resp.status_code}): {resp.json().get('detail')}")

    st.markdown("**Son kaydedilen tahminler** (`GET /predictions`)")
    recent = requests.get(f"{API_URL}/predictions", params={"limit": 10}, timeout=10).json()
    st.dataframe(pd.DataFrame(recent), hide_index=True, width="stretch")
