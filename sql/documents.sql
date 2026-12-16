-- Aynı veriyi doküman (JSONB) yapısında saklama.
-- MongoDB tarzı tasarım: her maç tek bir dokümandır; lig, takım adları ve
-- maç tarihindeki takım özellikleri dokümanın içine gömülür (denormalizasyon).
-- benchmark.py bu dosyayı her çalıştırmada yeniden kurar ve süresini ölçer.

DROP TABLE IF EXISTS matches_doc;

CREATE TABLE matches_doc AS
SELECT m.match_api_id,
       jsonb_build_object(
           'match_id', m.match_api_id,
           'season',   m.season,
           'stage',    m.stage,
           'date',     m.match_date,
           'league',   jsonb_build_object('id', l.league_id, 'name', l.name,
                                          'country', c.name),
           'home',     jsonb_build_object('team_id', m.home_team_api_id,
                                          'name', ht.team_long_name,
                                          'goals', m.home_goals,
                                          'attributes', to_jsonb(ha)),
           'away',     jsonb_build_object('team_id', m.away_team_api_id,
                                          'name', at.team_long_name,
                                          'goals', m.away_goals,
                                          'attributes', to_jsonb(aa)),
           'odds',     jsonb_build_object('b365', jsonb_build_object(
                                          'home', m.b365_home,
                                          'draw', m.b365_draw,
                                          'away', m.b365_away))
       ) AS doc
FROM matches m
JOIN leagues   l  ON l.league_id  = m.league_id
JOIN countries c  ON c.country_id = l.country_id
JOIN teams     ht ON ht.team_api_id = m.home_team_api_id
JOIN teams     at ON at.team_api_id = m.away_team_api_id
LEFT JOIN LATERAL (
    SELECT attr_date, build_up_play_speed AS speed,
           chance_creation_passing AS cc_passing,
           chance_creation_shooting AS cc_shooting,
           defence_pressure AS def_pressure, defence_aggression AS def_aggression
    FROM team_attributes t
    WHERE t.team_api_id = m.home_team_api_id AND t.attr_date <= m.match_date
    ORDER BY t.attr_date DESC LIMIT 1) ha ON TRUE
LEFT JOIN LATERAL (
    SELECT attr_date, build_up_play_speed AS speed,
           chance_creation_passing AS cc_passing,
           chance_creation_shooting AS cc_shooting,
           defence_pressure AS def_pressure, defence_aggression AS def_aggression
    FROM team_attributes t
    WHERE t.team_api_id = m.away_team_api_id AND t.attr_date <= m.match_date
    ORDER BY t.attr_date DESC LIMIT 1) aa ON TRUE;

ALTER TABLE matches_doc ADD PRIMARY KEY (match_api_id);
-- Doküman içinde arama için GIN indeksi (ör. doc @> '{"season": "2015/2016"}')
CREATE INDEX idx_matches_doc_gin ON matches_doc USING GIN (doc jsonb_path_ops);
ANALYZE matches_doc;
