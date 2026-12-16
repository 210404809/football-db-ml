"""REST API katmanı (FastAPI).

İstemciler (Streamlit arayüzü, Postman, curl ...) modele ve veritabanına bu API
üzerinden erişir. Tahmin uç noktası özellikleri SQL ile veritabanından çeker,
modeli çalıştırır ve sonucu fixture_predictions tablosuna geri yazar.

Çalıştırma:  uvicorn api:app --app-dir src --host 0.0.0.0 --port 8000
Dokümantasyon: http://localhost:8000/docs
"""
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from db import get_engine
from features import fixture_features

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "models"
DEFAULT_MODEL = "LogisticRegression"

app = FastAPI(
    title="Futbol Maç Sonucu Tahmin API",
    description="PostgreSQL + scikit-learn entegrasyonu. Veriler ve tahminler veritabanında saklanır.",
    version="1.0.0",
)
engine = get_engine()
_model_cache: dict[str, tuple[float, dict]] = {}


def load_model(name: str) -> dict:
    """Model dosyasını yükler; dosya değişmediyse bellekteki kopyayı kullanır."""
    path = MODELS_DIR / f"{name}.joblib"
    if not path.exists():
        raise HTTPException(404, f"'{name}' modeli bulunamadı. Önce train.py çalıştırılmalı.")
    mtime = path.stat().st_mtime
    cached = _model_cache.get(name)
    if cached is None or cached[0] != mtime:
        _model_cache[name] = (mtime, joblib.load(path))
    return _model_cache[name][1]


def rows(sql: str, **params) -> list[dict]:
    with engine.connect() as conn:
        df = pd.read_sql(text(sql), conn, params=params)
    return df.astype(object).where(df.notna(), None).to_dict(orient="records")


# ------------------------------------------------------------------ şemalar
class PredictRequest(BaseModel):
    home_team_id: int = Field(..., examples=[8634], description="Ev sahibi takım (team_api_id)")
    away_team_id: int = Field(..., examples=[8633], description="Deplasman takımı (team_api_id)")
    model_name: str = Field(DEFAULT_MODEL, examples=[DEFAULT_MODEL])


class PredictResponse(BaseModel):
    prediction_id: int
    run_id: int
    model_name: str
    home_team: str
    away_team: str
    prob_home: float
    prob_draw: float
    prob_away: float
    predicted_result: str


# ------------------------------------------------------------------ uç noktalar
@app.get("/health", tags=["Sistem"])
def health():
    """API ve veritabanı bağlantısının durumunu döndürür."""
    with engine.connect() as conn:
        n = conn.execute(text("SELECT COUNT(*) FROM matches")).scalar()
    return {"status": "ok", "database": "connected", "matches": n}


@app.get("/leagues", tags=["Veri"])
def leagues():
    return rows("""SELECT l.league_id, l.name, c.name AS country
                   FROM leagues l JOIN countries c ON c.country_id = l.country_id
                   ORDER BY l.name""")


@app.get("/teams", tags=["Veri"])
def teams(league_id: int | None = Query(None, description="Lige göre filtrele")):
    return rows("""
        SELECT DISTINCT t.team_api_id, t.team_long_name, t.team_short_name
        FROM teams t JOIN matches m ON m.home_team_api_id = t.team_api_id
        WHERE (CAST(:l AS INTEGER) IS NULL OR m.league_id = :l)
        ORDER BY t.team_long_name""", l=league_id)


@app.get("/models", tags=["Model"])
def models():
    """Eğitilmiş tüm model çalıştırmaları ve metrikleri."""
    return rows("""SELECT run_id, model_name, trained_at, test_season, train_rows, test_rows,
                          accuracy, precision_macro, recall_macro, f1_macro, log_loss,
                          bookmaker_accuracy
                   FROM model_runs ORDER BY run_id""")


@app.get("/matches/{match_api_id}/prediction", tags=["Model"])
def match_prediction(match_api_id: int, run_id: int | None = None):
    """Veritabanına kaydedilmiş bir maç tahminini gerçek sonuçla birlikte döndürür."""
    result = rows("""
        SELECT p.run_id, r.model_name, m.match_api_id, m.match_date, m.season,
               ht.team_long_name AS home_team, at.team_long_name AS away_team,
               m.home_goals, m.away_goals, m.result AS actual_result,
               p.prob_home, p.prob_draw, p.prob_away, p.predicted_result, p.is_test
        FROM predictions p
        JOIN model_runs r ON r.run_id = p.run_id
        JOIN matches m    ON m.match_api_id = p.match_api_id
        JOIN teams ht     ON ht.team_api_id = m.home_team_api_id
        JOIN teams at     ON at.team_api_id = m.away_team_api_id
        WHERE p.match_api_id = :m
          AND (CAST(:r AS INTEGER) IS NULL OR p.run_id = :r)
        ORDER BY p.run_id""", m=match_api_id, r=run_id)
    if not result:
        raise HTTPException(404, "Bu maç için tahmin bulunamadı.")
    return result


@app.post("/predict", response_model=PredictResponse, tags=["Model"])
def predict(req: PredictRequest):
    """İki takım için maç sonucu tahmini yapar ve sonucu veritabanına kaydeder.

    1. Takımların güncel formu ve özellikleri SQL ile veritabanından çekilir.
    2. Model olasılıkları hesaplar.
    3. Sonuç fixture_predictions tablosuna yazılır.
    """
    if req.home_team_id == req.away_team_id:
        raise HTTPException(400, "Ev sahibi ve deplasman takımı aynı olamaz.")
    bundle = load_model(req.model_name)
    model = bundle["model"]

    with engine.begin() as conn:
        names = dict(conn.execute(
            text("SELECT team_api_id, team_long_name FROM teams WHERE team_api_id IN (:h, :a)"),
            {"h": req.home_team_id, "a": req.away_team_id}).all())
        missing = {req.home_team_id, req.away_team_id} - names.keys()
        if missing:
            raise HTTPException(404, f"Takım bulunamadı: {sorted(missing)}")

        X = fixture_features(conn, req.home_team_id, req.away_team_id)
        proba = dict(zip(model.classes_, model.predict_proba(X)[0]))
        probs = {k: round(float(proba[k]), 4) for k in ("H", "D", "A")}

        pred_id = conn.execute(text("""
            INSERT INTO fixture_predictions
                (run_id, home_team_id, away_team_id, prob_home, prob_draw, prob_away)
            VALUES (:r, :h, :a, :ph, :pd, :pa) RETURNING id"""),
            {"r": bundle["run_id"], "h": req.home_team_id, "a": req.away_team_id,
             "ph": probs["H"], "pd": probs["D"], "pa": probs["A"]}).scalar()

    return PredictResponse(
        prediction_id=pred_id, run_id=bundle["run_id"], model_name=req.model_name,
        home_team=names[req.home_team_id], away_team=names[req.away_team_id],
        prob_home=probs["H"], prob_draw=probs["D"], prob_away=probs["A"],
        predicted_result=max(probs, key=probs.get))


@app.get("/predictions", tags=["Model"])
def recent_predictions(limit: int = Query(10, ge=1, le=100)):
    """API üzerinden yapılmış son tahminler (fixture_predictions)."""
    return rows("""
        SELECT f.id AS prediction_id, f.created_at, r.model_name,
               h.team_long_name AS home_team, a.team_long_name AS away_team,
               f.prob_home, f.prob_draw, f.prob_away
        FROM fixture_predictions f
        JOIN model_runs r ON r.run_id = f.run_id
        JOIN teams h ON h.team_api_id = f.home_team_id
        JOIN teams a ON a.team_api_id = f.away_team_id
        ORDER BY f.id DESC LIMIT :n""", n=limit)


@app.get("/benchmark", tags=["Veri yapısı"])
def benchmark():
    """Son veri yapısı karşılaştırmasının sonuçları (benchmark_results)."""
    return rows("""SELECT method, structure, db_seconds, total_seconds, rows_out,
                          storage_mb, same_output, run_at
                   FROM benchmark_results
                   WHERE run_at = (SELECT MAX(run_at) FROM benchmark_results)
                   ORDER BY id""")
