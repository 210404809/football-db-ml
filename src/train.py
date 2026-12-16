"""Özellikleri PostgreSQL'deki match_features görünümünden SQL ile çeker,
Logistic Regression ve Random Forest modellerini eğitir, son sezonda test eder,
metrikleri (model_runs) ve tahminleri (predictions) veritabanına geri yazar.

Kullanım:  python src/train.py
"""
import json
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, classification_report, log_loss,
                             precision_recall_fscore_support)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import text

from db import get_engine
from features import CLASSES, FEATURES, add_diffs

ROOT = Path(__file__).resolve().parent.parent

# Modelin veriyi çektiği SQL sorgusu
FETCH_SQL = """
SELECT *
FROM match_features
WHERE home_form_n >= 3 AND away_form_n >= 3   -- en az 3 maçlık geçmişi olanlar
ORDER BY match_date
"""

MODELS = {
    "LogisticRegression": (LogisticRegression,
                           {"max_iter": 2000, "alpha": 2.0}),
    # Beraberlik azınlık sınıfı olduğu için ağırlıklandırılmış versiyon
    "LogisticRegression_Balanced": (LogisticRegression,
                                    {"max_iter": 2000, "alpha": 2.0,
                                     "class_weight": "balanced"}),
    "RandomForest": (RandomForestClassifier,
                     {"n_estimators": 400, "max_depth": 8, "min_samples_leaf": 20,
                      "random_state": 42, "n_jobs": -1}),
}


def bookmaker_accuracy(df: pd.DataFrame) -> float | None:
    """Bet365'in favorisi (en düşük oran) seçilseydi doğruluk ne olurdu?"""
    odds = df[["b365_home", "b365_draw", "b365_away"]].astype(float).dropna()
    if odds.empty:
        return None
    fav = np.array(CLASSES)[odds.values.argmin(axis=1)]
    return float((fav == df.loc[odds.index, "result"].values).mean())


def main():
    engine = get_engine()

    # --- 1) Veriyi veritabanından çek ---
    t0 = time.perf_counter()
    df = pd.read_sql(FETCH_SQL, engine)
    fetch_s = time.perf_counter() - t0
    print(f"{len(df)} maç veritabanından {fetch_s:.3f} sn'de çekildi.")

    # --- 2) Ön işleme ---
    df = add_diffs(df)
    X = df[FEATURES].astype(float)
    y = df["result"]

    # Zamana göre ayırma: son sezon test, öncekiler eğitim (geleceği görmemek için)
    test_season = df["season"].max()
    is_test = (df["season"] == test_season).values
    X_train, X_test = X[~is_test], X[is_test]
    y_train, y_test = y[~is_test], y[is_test]
    print(f"Eğitim: {len(X_train)} maç | Test ({test_season}): {len(X_test)} maç")
    print("Sınıf dağılımı (eğitim):", y_train.value_counts(normalize=True).round(3).to_dict())

    book_acc = bookmaker_accuracy(df[is_test])
    if book_acc is not None:
        print(f"Bet365 favorisi doğruluğu (test): {book_acc:.4f}")

    (ROOT / "models").mkdir(exist_ok=True)

    for name, (cls, params) in MODELS.items():
        model = Pipeline([
            ("impute", SimpleImputer(strategy="median")),
            ("scale", StandardScaler()),
            ("clf", cls(**params)),
        ])

        # --- 3) Eğitim ---
        t0 = time.perf_counter()
        model.fit(X_train, y_train)
        train_s = time.perf_counter() - t0

        # --- 4) Test ---
        order = [list(model.classes_).index(c) for c in CLASSES]
        prob_test = model.predict_proba(X_test)[:, order]
        y_pred = np.array(CLASSES)[prob_test.argmax(axis=1)]
        p, r, f, _ = precision_recall_fscore_support(
            y_test, y_pred, labels=CLASSES, average="macro", zero_division=0)
        report = classification_report(y_test, y_pred, labels=CLASSES,
                                       output_dict=True, zero_division=0)
        metrics = {
            "accuracy": accuracy_score(y_test, y_pred),
            "precision_macro": p, "recall_macro": r, "f1_macro": f,
            # log_loss sınıfları alfabetik sıralar, bu yüzden modelin kendi sırası kullanılır
            "log_loss": log_loss(y_test, model.predict_proba(X_test), labels=model.classes_),
        }

        print(f"\n=== {name} ===")
        print(classification_report(y_test, y_pred, labels=CLASSES, zero_division=0,
                                    target_names=["Ev (H)", "Beraberlik (D)", "Deplasman (A)"]))
        for k, v in metrics.items():
            print(f"{k:>16}: {v:.4f}")

        # --- 5) Sonuçları veritabanına geri yaz ---
        prob_all = model.predict_proba(X)[:, order]
        preds = pd.DataFrame({
            "match_api_id": df["match_api_id"],
            "prob_home": prob_all[:, 0].round(4),
            "prob_draw": prob_all[:, 1].round(4),
            "prob_away": prob_all[:, 2].round(4),
            "predicted_result": np.array(CLASSES)[prob_all.argmax(axis=1)],
            "is_test": is_test,
        })
        with engine.begin() as conn:
            run_id = conn.execute(text("""
                INSERT INTO model_runs (model_name, test_season, train_rows, test_rows,
                    accuracy, precision_macro, recall_macro, f1_macro, log_loss,
                    bookmaker_accuracy, fetch_seconds, train_seconds, params, class_report)
                VALUES (:name, :season, :tr, :te, :accuracy, :precision_macro,
                    :recall_macro, :f1_macro, :log_loss, :book, :fs, :ts,
                    CAST(:params AS JSONB), CAST(:report AS JSONB))
                RETURNING run_id"""),
                {"name": name, "season": test_season, "tr": len(X_train),
                 "te": len(X_test), "book": book_acc, "fs": fetch_s, "ts": train_s,
                 "params": json.dumps(params), "report": json.dumps(report),
                 **{k: float(v) for k, v in metrics.items()}}).scalar()
            preds["run_id"] = run_id
            preds.to_sql("predictions", conn, if_exists="append", index=False,
                         chunksize=5000)

        joblib.dump({"run_id": run_id, "model": model}, ROOT / "models" / f"{name}.joblib")
        print(f"Çalıştırma #{run_id}: {len(preds)} tahmin veritabanına yazıldı.")


if __name__ == "__main__":
    main()
