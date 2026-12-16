-- Özellik mühendisliği tamamen PostgreSQL içinde yapılır.
-- load_data.py bu dosyayı veri aktarımından sonra çalıştırır.

DROP MATERIALIZED VIEW IF EXISTS match_features;
DROP VIEW IF EXISTS team_form;
DROP VIEW IF EXISTS team_match_long;

-- Her maçı iki satıra açar: biri ev sahibi, biri deplasman takımı açısından
CREATE VIEW team_match_long AS
SELECT match_api_id, match_date, season, league_id,
       home_team_api_id AS team_api_id, TRUE AS is_home,
       home_goals AS goals_for, away_goals AS goals_against,
       CASE WHEN home_goals > away_goals THEN 3
            WHEN home_goals = away_goals THEN 1 ELSE 0 END AS points
FROM matches
UNION ALL
SELECT match_api_id, match_date, season, league_id,
       away_team_api_id, FALSE,
       away_goals, home_goals,
       CASE WHEN away_goals > home_goals THEN 3
            WHEN away_goals = home_goals THEN 1 ELSE 0 END
FROM matches;

-- Pencere fonksiyonları: maçtan ÖNCEKİ son 5 maçın formu ve sezon ortalaması
-- (1 PRECEDING ile sınırlandığı için maçın kendi sonucu sızmaz)
CREATE VIEW team_form AS
SELECT match_api_id, team_api_id, is_home, season,
       AVG(points)        OVER last5 AS form_points,
       AVG(goals_for)     OVER last5 AS form_gf,
       AVG(goals_against) OVER last5 AS form_ga,
       COUNT(*)           OVER last5 AS form_n,
       AVG(points) OVER (PARTITION BY team_api_id, season
                         ORDER BY match_date, match_api_id
                         ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS season_ppg
FROM team_match_long
WINDOW last5 AS (PARTITION BY team_api_id ORDER BY match_date, match_api_id
                 ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING);

-- Model girdisi: her maç için ev ve deplasman özellikleri + maç tarihindeki
-- en güncel takım taktik özellikleri (LATERAL join ile)
CREATE MATERIALIZED VIEW match_features AS
SELECT m.match_api_id, m.season, m.league_id, m.match_date,
       m.home_team_api_id, m.away_team_api_id,
       h.form_points AS home_form_points, h.form_gf AS home_form_gf,
       h.form_ga AS home_form_ga, h.season_ppg AS home_season_ppg, h.form_n AS home_form_n,
       a.form_points AS away_form_points, a.form_gf AS away_form_gf,
       a.form_ga AS away_form_ga, a.season_ppg AS away_season_ppg, a.form_n AS away_form_n,
       ha.build_up_play_speed AS home_speed, ha.chance_creation_passing AS home_cc_passing,
       ha.chance_creation_shooting AS home_cc_shooting, ha.defence_pressure AS home_def_pressure,
       ha.defence_aggression AS home_def_aggression,
       aa.build_up_play_speed AS away_speed, aa.chance_creation_passing AS away_cc_passing,
       aa.chance_creation_shooting AS away_cc_shooting, aa.defence_pressure AS away_def_pressure,
       aa.defence_aggression AS away_def_aggression,
       m.b365_home, m.b365_draw, m.b365_away,
       m.result
FROM matches m
JOIN team_form h ON h.match_api_id = m.match_api_id AND h.is_home
JOIN team_form a ON a.match_api_id = m.match_api_id AND NOT a.is_home
LEFT JOIN LATERAL (
    SELECT * FROM team_attributes t
    WHERE t.team_api_id = m.home_team_api_id AND t.attr_date <= m.match_date
    ORDER BY t.attr_date DESC LIMIT 1) ha ON TRUE
LEFT JOIN LATERAL (
    SELECT * FROM team_attributes t
    WHERE t.team_api_id = m.away_team_api_id AND t.attr_date <= m.match_date
    ORDER BY t.attr_date DESC LIMIT 1) aa ON TRUE;

CREATE UNIQUE INDEX idx_match_features_id ON match_features(match_api_id);
CREATE INDEX idx_match_features_season ON match_features(season);
