"""Mimari diyagramı SVG olarak üretir (docs/architecture.svg). Koordinatlar elle belirlenmiştir.
PNG için:  rsvg-convert -z 2 architecture.svg -o architecture.png"""
W, H = 1620, 1110
BLUE, GREEN, ORANGE, GRAY = "#2F5597", "#3B7D3B", "#B5651D", "#555555"
out = []
A = out.append

def esc(t): return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def box(x, y, w, h, title, lines=(), fill="white", stroke="#444", rx=8, tsize=14):
    A(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
    n = 1 + len(lines)
    total = 18 + 15 * len(lines)
    ty = y + h / 2 - total / 2 + 13
    A(f'<text x="{x+w/2}" y="{ty}" text-anchor="middle" font-size="{tsize}" font-weight="700" fill="#111">{esc(title)}</text>')
    for i, l in enumerate(lines):
        A(f'<text x="{x+w/2}" y="{ty+18+15*i}" text-anchor="middle" font-size="11.5" fill="#333">{esc(l)}</text>')

def group(x, y, w, h, label, fill, stroke, dash=None, bold_part=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    A(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="1.6"{d}/>')
    A(f'<text x="{x+14}" y="{y+22}" font-size="13" fill="#222" stroke="{fill if fill!='white' else 'white'}" stroke-width="5" paint-order="stroke">{label}</text>')

def folder(x, y, w, h, title, lines=()):
    A(f'<path d="M{x},{y+10} h{w*0.32} l8,-10 h{w*0.68-8} v{h} h{-w} z" fill="#F6F6F6" stroke="#444" stroke-width="1.3"/>')
    box(x, y + 4, w, h - 4, title, lines, fill="none", stroke="none")

def cylinder(x, y, w, h, title, lines=()):
    e = 10
    A(f'<path d="M{x},{y+e} a{w/2},{e} 0 0,1 {w},0 v{h-2*e} a{w/2},{e} 0 0,1 {-w},0 z" fill="#F6F6F6" stroke="#444" stroke-width="1.3"/>')
    A(f'<path d="M{x},{y+e} a{w/2},{e} 0 0,0 {w},0" fill="none" stroke="#444" stroke-width="1.3"/>')
    box(x, y + 8, w, h - 8, title, lines, fill="none", stroke="none")

def arrow(d, color=GRAY, dash=None, label=None, lx=0, ly=0, anchor="middle", lcolor=None):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    mid = {GRAY: "g", BLUE: "b", GREEN: "gr", ORANGE: "o"}[color]
    A(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.8"{da} marker-end="url(#m{mid})"/>')
    if label:
        for i, t in enumerate(label.split("\n")):
            A(f'<text x="{lx}" y="{ly+14*i}" text-anchor="{anchor}" font-size="11.5" font-weight="600" '
              f'fill="{lcolor or color}" stroke="white" stroke-width="4" paint-order="stroke">{esc(t)}</text>')

A(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Inter, DejaVu Sans, sans-serif">')
A('<defs>' + "".join(
    f'<marker id="m{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
    f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>'
    for k, c in {"g": GRAY, "b": BLUE, "gr": GREEN, "o": ORANGE}.items()) + '</defs>')
A(f'<rect width="{W}" height="{H}" fill="white"/>')
A(f'<text x="{W/2}" y="34" text-anchor="middle" font-size="22" font-weight="700" fill="#111">Sistem mimarisi: Futbol Maç Sonucu Tahmini</text>')
A(f'<text x="{W/2}" y="56" text-anchor="middle" font-size="13" fill="#555">Tek makine · Docker Compose ile 3 konteyner · ① → ⑦ veri akışı sırası</text>')

# İstemciler
group(300, 74, 930, 82, "<tspan font-weight='700'>İstemciler</tspan>", "white", "#999", dash="6 4")
box(450, 92, 280, 52, "Web tarayıcısı", ["localhost:8501"], fill="#EEF2F7")
box(910, 92, 280, 52, "Swagger / Postman / curl", ["localhost:8000/docs"], fill="#EEF2F7")

# Kaggle
folder(30, 300, 230, 82, "Kaggle veri seti", ["European Soccer Database", "data/database.sqlite (298 MB)"])

# Host
group(290, 178, 1300, 900, "<tspan font-weight='700'>Docker Compose: tek makine</tspan> (Windows 11 + Docker Desktop / WSL 2)", "white", BLUE)

# app
group(320, 220, 480, 320, "<tspan font-weight='700'>app</tspan> konteyneri · Python 3.14", "#F3F6FB", "#9DB2D6")
box(350, 258, 420, 62, "Streamlit arayüzü  :8501", ["metrikler, test maçları, tahmin formu", "metrik ve maçları SQL ile okur"])
box(350, 352, 200, 62, "load_data.py", ["SQLite → PostgreSQL"])
box(580, 352, 190, 62, "train.py", ["scikit-learn", "LR · LR-balanced · RF"])
box(350, 450, 200, 62, "benchmark.py", ["ilişkisel ve JSONB", "karşılaştırması"])

# api
group(840, 220, 400, 320, "<tspan font-weight='700'>api</tspan> konteyneri · FastAPI + Uvicorn", "#FDF5EC", "#E0B07A")
box(870, 258, 340, 112, "REST API  :8000", ["POST /predict", "GET /teams · /leagues · /models", "GET /predictions · /benchmark", "GET /matches/{id}/prediction"])
box(870, 440, 340, 62, "Model önbelleği", ["joblib modeli bellekte (mtime kontrolü)"])

folder(1300, 440, 250, 66, "models/", ["*.joblib · paylaşılan klasör"])

# db
group(320, 640, 920, 400, "<tspan font-weight='700'>db</tspan> konteyneri · PostgreSQL 16 (iç port 5432, bilgisayardan 5434)", "#F2F8F2", "#9CC49C")
box(350, 700, 260, 92, "Ham tablolar (3NF)", ["countries · leagues · teams", "team_attributes · matches", "25.979 maç"])
box(660, 700, 260, 92, "Özellik katmanı", ["team_form: pencere fonksiyonları", "match_features: materialized view", "LATERAL join"])
box(660, 900, 260, 80, "Doküman yapısı", ["matches_doc (JSONB)", "GIN indeksi"])
box(960, 700, 250, 120, "Model çıktıları", ["model_runs", "predictions", "fixture_predictions", "benchmark_results"], fill="#FFF8EE")

cylinder(1300, 880, 250, 92, "pgdata", ["Docker volume", "kalıcı veri"])

# ---------------- oklar ----------------
arrow("M590,144 V256", GRAY, label="HTTP + WebSocket", lx=600, ly=172, anchor="start")
arrow("M1050,144 V256", GRAY, label="HTTP / JSON (REST)", lx=1060, ly=172, anchor="start")
arrow("M770,289 H868", ORANGE, label="⑤ HTTP/JSON\nPOST /predict", lx=819, ly=310)
arrow("M260,368 H348", GRAY, label="① dosya", lx=304, ly=360)
arrow("M350,400 H336 V746 H348", BLUE, label="SQL INSERT", lx=342, ly=600, anchor="start")
arrow("M610,746 H658", GREEN, dash="6 4", label="②", lx=634, ly=738)
arrow("M480,792 V940 H658", GREEN, dash="6 4", label="jsonb_build_object", lx=490, ly=930, anchor="start")
arrow("M725,700 V416", BLUE, label="③ SELECT\nözellikler", lx=735, ly=600, anchor="start")
arrow("M770,395 H826 V620 H1085 V698", ORANGE, label="④ metrikler + tahminler", lx=1010, ly=612)
arrow("M870,350 H812 V676 H790 V698", BLUE, label="⑥ SQL:\ngüncel form", lx=818, ly=585, anchor="start")
arrow("M1210,300 H1226 V676 H1150 V698", ORANGE, label="⑦ INSERT\nfixture_predictions", lx=1236, ly=580, anchor="start")
arrow("M675,352 V211 H1425 V440", GRAY, label="joblib.dump", lx=1330, ly=206)
arrow("M1300,471 H1212", GRAY, label="joblib.load", lx=1256, ly=462)
arrow("M450,512 V676 H690 V698", GRAY, dash="2 4", label="benchmark sorguları", lx=460, ly=600, anchor="start")
arrow("M1240,926 H1298", GRAY, dash="2 4", label="disk", lx=1269, ly=918)

# Açıklama
lx, ly = 30, 540
A(f'<text x="{lx}" y="{ly-110}" font-size="13" font-weight="700" fill="#222">Açıklama</text>')
for i, (c, dash, t) in enumerate([(GRAY, None, "HTTP / dosya erişimi"), (BLUE, None, "SQL (psycopg2, TCP)"),
                                  (ORANGE, None, "model çıktısı / tahmin"), (GREEN, "6 4", "DB içi dönüşüm")]):
    y = ly - 88 + 22 * i
    d = f' stroke-dasharray="{dash}"' if dash else ""
    A(f'<line x1="{lx}" y1="{y}" x2="{lx+40}" y2="{y}" stroke="{c}" stroke-width="2"{d}/>')
    A(f'<text x="{lx+48}" y="{y+4}" font-size="11.5" fill="#333">{t}</text>')
A('</svg>')
open("architecture.svg", "w", encoding="utf-8").write("\n".join(out))
