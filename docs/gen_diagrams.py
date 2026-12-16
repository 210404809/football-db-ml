"""docs/ altındaki Graphviz kaynaklarını (.dot) üretir. Düzenlemek için .dot dosyalarını
değiştirip şu komutla yeniden çizebilirsiniz:  dot -Tpng -Gdpi=150 dosya.dot -o dosya.png"""

BLUE, GREEN, ORANGE = "#2F5597", "#3B7D3B", "#B5651D"

def table(name, color, rows, subtitle=""):
    """rows: (alan, tip, port_in, port_out). port_in sol hücreye, port_out sağ hücreye konur."""
    h = (f'<TR><TD BGCOLOR="{color}" COLSPAN="2"><FONT COLOR="white"><B>{name}</B>'
         f'{" " + subtitle if subtitle else ""}</FONT></TD></TR>')
    body = ""
    for field, typ, pin, pout in rows:
        f = f"<B>{field}</B>" if "PK" in typ else field
        pi = f' PORT="{pin}"' if pin else ""
        po = f' PORT="{pout}"' if pout else ""
        body += f'<TR><TD ALIGN="LEFT"{pi}>{f}</TD><TD ALIGN="LEFT"{po}>{typ}</TD></TR>'
    return (f'<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="5" '
            f'BGCOLOR="white">{h}{body}</TABLE>>')

HEAD = '''  graph [rankdir=LR, fontname="Inter", fontsize=12, bgcolor="white", pad=0.4,
         nodesep=0.5, ranksep=1.3, splines=spline, labelloc=t];
  node  [shape=plaintext, fontname="Inter", fontsize=10];
  edge  [fontname="Inter", fontsize=9, color="#444444", arrowsize=0.8];
'''

# ------------------------------------------------------------------ ER
er = ['// ER diyagramı (tablolar ve ilişkiler). Çizim: dot -Tpng -Gdpi=150 er_diagram.dot -o er_diagram.png',
      'digraph ER {', HEAD,
      '  label=<<B>Veritabanı şeması: tablolar ve ilişkiler (PostgreSQL 16)</B><BR/>'
      '<FONT POINT-SIZE="10" COLOR="#555555">Mavi: ham veri (3NF) · Turuncu: modelin veritabanına geri yazdığı çıktılar · '
      'PK birincil anahtar · FK yabancı anahtar · IDX indeks · GEN türetilmiş sütun</FONT>>;']
nodes = {
 "countries": (BLUE, [("country_id","INTEGER · PK",None,"pk"),("name","VARCHAR(50)",None,None)]),
 "teams": (BLUE, [("team_api_id","INTEGER · PK",None,"pk"),("team_long_name","VARCHAR(80)",None,None),
                  ("team_short_name","VARCHAR(10)",None,None)]),
 "leagues": (BLUE, [("league_id","INTEGER · PK",None,"pk"),("country_id","INTEGER · FK","country",None),
                    ("name","VARCHAR(80)",None,None)]),
 "team_attributes": (BLUE, [("id","INTEGER · PK",None,None),("team_api_id","INTEGER · FK · IDX","team",None),
     ("attr_date","DATE · IDX",None,None),("build_up_play_speed","SMALLINT",None,None),
     ("build_up_play_passing","SMALLINT",None,None),("chance_creation_passing","SMALLINT",None,None),
     ("chance_creation_crossing","SMALLINT",None,None),("chance_creation_shooting","SMALLINT",None,None),
     ("defence_pressure","SMALLINT",None,None),("defence_aggression","SMALLINT",None,None),
     ("defence_team_width","SMALLINT",None,None)]),
 "matches": (BLUE, [("match_api_id","INTEGER · PK",None,"pk"),("league_id","INTEGER · FK","league",None),
     ("season","VARCHAR(9) · IDX",None,None),("stage","SMALLINT",None,None),("match_date","DATE",None,None),
     ("home_team_api_id","INTEGER · FK · IDX","home",None),("away_team_api_id","INTEGER · FK · IDX","away",None),
     ("home_goals","SMALLINT",None,None),("away_goals","SMALLINT",None,None),
     ("result","CHAR(1) · GEN (H/D/A)",None,None),("b365_home / draw / away","NUMERIC(6,2)",None,None)]),
 "model_runs": (ORANGE, [("run_id","SERIAL · PK",None,"pk"),("model_name","VARCHAR(50)",None,None),
     ("trained_at","TIMESTAMP",None,None),("test_season","VARCHAR(9)",None,None),
     ("train_rows, test_rows","INTEGER",None,None),
     ("accuracy, precision_macro,<BR ALIGN=\"LEFT\"/>recall_macro, f1_macro, log_loss<BR ALIGN=\"LEFT\"/>","NUMERIC(6,4)",None,None),
     ("bookmaker_accuracy","NUMERIC(6,4)",None,None),("fetch_seconds, train_seconds","NUMERIC(8,4)",None,None),
     ("params, class_report","JSONB",None,None)]),
 "predictions": (ORANGE, [("prediction_id","SERIAL · PK",None,None),("run_id","INTEGER · FK · IDX","run",None),
     ("match_api_id","INTEGER · FK","match",None),("prob_home / draw / away","NUMERIC(5,4)",None,None),
     ("predicted_result","CHAR(1)",None,None),("is_test","BOOLEAN",None,None),
     ("UNIQUE (run_id, match_api_id)","",None,None)]),
 "fixture_predictions": (ORANGE, [("id","SERIAL · PK",None,None),("run_id","INTEGER · FK","run",None),
     ("home_team_id","INTEGER · FK","home",None),("away_team_id","INTEGER · FK","away",None),
     ("prob_home / draw / away","NUMERIC(5,4)",None,None),("created_at","TIMESTAMP",None,None)]),
 "benchmark_results": (ORANGE, [("id","SERIAL · PK",None,None),("run_at","TIMESTAMP",None,None),
     ("method, structure","VARCHAR",None,None),("db_seconds, total_seconds","NUMERIC(8,4)",None,None),
     ("rows_out","INTEGER",None,None),("storage_mb","NUMERIC(8,2)",None,None),("same_output","BOOLEAN",None,None)]),
}
for n,(c,r) in nodes.items():
    er.append(f'  {n} [label={table(n,c,r)}];')
er.append('  edge [arrowhead=crow, arrowtail=tee, dir=both, label="1 : N"];')
for e in ["countries:pk:e -> leagues:country:w", "leagues:pk:e -> matches:league:w",
          'teams:pk:e -> matches:home:w [label="1 : N (ev)"]', 'teams:pk:e -> matches:away:w [label="1 : N (dep.)"]',
          "teams:pk:e -> team_attributes:team:w", "matches:pk:e -> predictions:match:w",
          "model_runs:pk:e -> predictions:run:w", "model_runs:pk:e -> fixture_predictions:run:w",
          'teams:pk:e -> fixture_predictions:home:w [label="1 : N (ev)"]',
          'teams:pk:e -> fixture_predictions:away:w [label="1 : N (dep.)"]']:
    er.append(f"  {e};")
er.append('  // yerleşim: sütunlar')
er.append('  edge [style=invis, dir=none, label=""];')
er.append('  countries:e -> teams:w; teams -> team_attributes; leagues -> model_runs; model_runs -> benchmark_results;')
er.append('  {rank=same; countries; teams;}')
er.append('  {rank=same; leagues; team_attributes;}')
er.append('  {rank=same; matches; model_runs;}')
er.append('  {rank=same; predictions; fixture_predictions; benchmark_results;}')
er.append('}')
open("er_diagram.dot","w",encoding="utf-8").write("\n".join(er)+"\n")

# ------------------------------------------------------------------ Özellik hattı
fp = ['// Özellik hattı: ham tablolardan model girdisine ve JSONB dokümana. Çizim: dot -Tpng -Gdpi=150 feature_pipeline.dot -o feature_pipeline.png',
      'digraph FP {', HEAD,
      '  label=<<B>Özellik hattı: SQL view\'ları, materialized view ve JSONB doküman</B><BR/>'
      '<FONT POINT-SIZE="10" COLOR="#555555">Tüm dönüşümler PostgreSQL içinde çalışır (sql/features.sql, sql/documents.sql)</FONT>>;']
def box(name, color, kind, lines):
    t = "".join(f'{l}<BR ALIGN="LEFT"/>' for l in lines)
    return (f'<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="6" BGCOLOR="white">'
            f'<TR><TD BGCOLOR="{color}"><FONT COLOR="white"><B>{name}</B> {kind}</FONT></TD></TR>'
            f'<TR><TD ALIGN="LEFT">{t}</TD></TR></TABLE>>')
fp += [
 f'  matches [label={box("matches", BLUE, "(TABLE)", ["25.979 maç", "skor, takımlar, tarih, oranlar"])}];',
 f'  team_attributes [label={box("team_attributes", BLUE, "(TABLE)", ["1.458 kayıt", "FIFA taktik özellikleri (tarihli)"])}];',
 f'  teams_leagues [label={box("teams · leagues · countries", BLUE, "(TABLE)", ["takım ve lig adları"])}];',
 f'  tml [label={box("team_match_long", GREEN, "(VIEW)", ["her maç → 2 satır (ev / deplasman)", "UNION ALL", "goals_for, goals_against, points"])}];',
 f'  tf [label={box("team_form", GREEN, "(VIEW)", ["AVG(points) OVER (PARTITION BY team", "  ORDER BY match_date", "  ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING)", "→ form_points, form_gf, form_ga, season_ppg", "(maçın kendi sonucu dahil edilmez)"])}];',
 f'  mf [label={box("match_features", GREEN, "(MATERIALIZED VIEW)", ["maç başına 1 satır, 31 sütun", "ev + deplasman formu", "LATERAL join: maç tarihindeki son özellikler", "UNIQUE IDX (match_api_id)"])}];',
 f'  doc [label={box("matches_doc", GREEN, "(JSONB)", ["maç başına 1 doküman", "lig, takım adları ve özellikler gömülü", "GIN IDX (doc jsonb_path_ops)"])}];',
 f'  train [label={box("train.py", ORANGE, "(scikit-learn)", ["SELECT * FROM match_features", "→ model_runs, predictions"])}];',
 f'  bench [label={box("benchmark.py", ORANGE, "", ["aynı 19 özelliği 4 yöntemle üretir", "→ benchmark_results"])}];',
 '  edge [color="#3B7D3B", fontcolor="#3B7D3B", style=dashed, arrowhead=vee];',
 '  matches -> tml [label="UNION ALL"];',
 '  tml -> tf [label="pencere fonksiyonları"];',
 '  tf -> mf [label="JOIN (ev, deplasman)"];',
 '  matches -> mf;',
 '  team_attributes -> mf [label="LATERAL ... LIMIT 1"];',
 '  matches -> doc [label="jsonb_build_object"];',
 '  team_attributes -> doc [label="gömülü kopya"];',
 '  teams_leagues -> doc;',
 '  edge [color="#B5651D", fontcolor="#B5651D", style=solid];',
 '  mf -> train [label="SQL"];',
 '  mf -> bench; doc -> bench; tf -> bench [label="normal view"];',
 '  {rank=same; matches; team_attributes; teams_leagues;}',
 '}']
open("feature_pipeline.dot","w",encoding="utf-8").write("\n".join(fp)+"\n")
