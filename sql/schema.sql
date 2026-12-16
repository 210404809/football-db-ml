-- Futbol Maç Sonucu Tahmini - PostgreSQL şeması
-- Kaynak: Kaggle "European Soccer Database" (SQLite) -> PostgreSQL

-- =========================================================
-- 1) Ham veri tabloları
-- =========================================================
CREATE TABLE IF NOT EXISTS countries (
    country_id  INTEGER PRIMARY KEY,
    name        VARCHAR(50) NOT NULL
);

CREATE TABLE IF NOT EXISTS leagues (
    league_id   INTEGER PRIMARY KEY,
    country_id  INTEGER NOT NULL REFERENCES countries(country_id),
    name        VARCHAR(80) NOT NULL
);

CREATE TABLE IF NOT EXISTS teams (
    team_api_id     INTEGER PRIMARY KEY,
    team_long_name  VARCHAR(80) NOT NULL,
    team_short_name VARCHAR(10)
);

-- FIFA oyunundan gelen, zamanla değişen takım taktik özellikleri
CREATE TABLE IF NOT EXISTS team_attributes (
    id                       INTEGER PRIMARY KEY,
    team_api_id              INTEGER NOT NULL REFERENCES teams(team_api_id),
    attr_date                DATE    NOT NULL,
    build_up_play_speed      SMALLINT,
    build_up_play_passing    SMALLINT,
    chance_creation_passing  SMALLINT,
    chance_creation_crossing SMALLINT,
    chance_creation_shooting SMALLINT,
    defence_pressure         SMALLINT,
    defence_aggression       SMALLINT,
    defence_team_width       SMALLINT
);

CREATE TABLE IF NOT EXISTS matches (
    match_api_id      INTEGER PRIMARY KEY,
    league_id         INTEGER  NOT NULL REFERENCES leagues(league_id),
    season            VARCHAR(9) NOT NULL,          -- örn. 2015/2016
    stage             SMALLINT NOT NULL,            -- hafta
    match_date        DATE     NOT NULL,
    home_team_api_id  INTEGER  NOT NULL REFERENCES teams(team_api_id),
    away_team_api_id  INTEGER  NOT NULL REFERENCES teams(team_api_id),
    home_goals        SMALLINT NOT NULL,
    away_goals        SMALLINT NOT NULL,
    -- H: ev sahibi kazandı, D: beraberlik, A: deplasman kazandı
    result            CHAR(1) GENERATED ALWAYS AS (
                          CASE WHEN home_goals > away_goals THEN 'H'
                               WHEN home_goals < away_goals THEN 'A'
                               ELSE 'D' END) STORED,
    b365_home         NUMERIC(6,2),                 -- Bet365 oranları (kıyas için)
    b365_draw         NUMERIC(6,2),
    b365_away         NUMERIC(6,2)
);

CREATE INDEX IF NOT EXISTS idx_matches_home   ON matches(home_team_api_id, match_date);
CREATE INDEX IF NOT EXISTS idx_matches_away   ON matches(away_team_api_id, match_date);
CREATE INDEX IF NOT EXISTS idx_matches_season ON matches(season);
CREATE INDEX IF NOT EXISTS idx_team_attr      ON team_attributes(team_api_id, attr_date DESC);

-- =========================================================
-- 2) Model çıktıları (veritabanına geri yazılan sonuçlar)
-- =========================================================
CREATE TABLE IF NOT EXISTS model_runs (
    run_id              SERIAL PRIMARY KEY,
    model_name          VARCHAR(50) NOT NULL,
    trained_at          TIMESTAMP   NOT NULL DEFAULT NOW(),
    test_season         VARCHAR(9)  NOT NULL,
    train_rows          INTEGER     NOT NULL,
    test_rows           INTEGER     NOT NULL,
    accuracy            NUMERIC(6,4),
    precision_macro     NUMERIC(6,4),
    recall_macro        NUMERIC(6,4),
    f1_macro            NUMERIC(6,4),
    log_loss            NUMERIC(6,4),
    bookmaker_accuracy  NUMERIC(6,4),    -- Bet365 favorisi seçilseydi doğruluk
    fetch_seconds       NUMERIC(8,4),
    train_seconds       NUMERIC(8,4),
    params              JSONB,
    class_report        JSONB             -- sınıf bazında precision/recall/F1
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id     SERIAL PRIMARY KEY,
    run_id            INTEGER NOT NULL REFERENCES model_runs(run_id) ON DELETE CASCADE,
    match_api_id      INTEGER NOT NULL REFERENCES matches(match_api_id),
    prob_home         NUMERIC(5,4) NOT NULL,
    prob_draw         NUMERIC(5,4) NOT NULL,
    prob_away         NUMERIC(5,4) NOT NULL,
    predicted_result  CHAR(1)      NOT NULL,
    is_test           BOOLEAN      NOT NULL,
    UNIQUE (run_id, match_api_id)
);
CREATE INDEX IF NOT EXISTS idx_pred_run ON predictions(run_id, is_test);

-- Arayüzden yapılan "iki takımı seç, tahmin et" sorguları da kaydedilir
CREATE TABLE IF NOT EXISTS fixture_predictions (
    id            SERIAL PRIMARY KEY,
    run_id        INTEGER NOT NULL REFERENCES model_runs(run_id) ON DELETE CASCADE,
    home_team_id  INTEGER NOT NULL REFERENCES teams(team_api_id),
    away_team_id  INTEGER NOT NULL REFERENCES teams(team_api_id),
    prob_home     NUMERIC(5,4) NOT NULL,
    prob_draw     NUMERIC(5,4) NOT NULL,
    prob_away     NUMERIC(5,4) NOT NULL,
    created_at    TIMESTAMP NOT NULL DEFAULT NOW()
);

-- Veri yapısı karşılaştırması sonuçları (src/benchmark.py yazar)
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
);
