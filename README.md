# ⚽ Veritabanı ve Makine Öğrenmesi Entegrasyonu: Futbol Maç Sonucu Tahmini

Avrupa'nın 11 liginde 2008–2016 arasında oynanmış **25.979 maç** PostgreSQL'de saklanır.
Takım formu (son 5 maç, sezon ortalaması) **SQL pencere fonksiyonlarıyla veritabanı içinde**
hesaplanır. Modeller bu özellikleri doğrudan SQL ile çeker ve maç sonucunu
(ev sahibi / beraberlik / deplasman) tahmin eder. Tahminler ve metrikler **tekrar veritabanına
yazılır**, sonuçlar REST API ve web arayüzü üzerinden sunulur. Model, bahis şirketi Bet365'in
favorisiyle karşılaştırılır. Ayrıca aynı verinin ilişkisel ve JSONB doküman yapısında
işlenme süreleri ölçülür.

## Bağlantılar

- 📝 **Medium yazısı:** [Veritabanı Sadece Bir Depo Değil: PostgreSQL ve Makine Öğrenmesiyle Futbol Maç Sonucu Tahmini](https://medium.com/@210404809/veritaban%C4%B1-sadece-bir-depo-de%C4%9Fil-postgresql-ve-makine-%C3%B6%C4%9Frenmesiyle-futbol-ma%C3%A7-sonucu-tahmini-20963601167d)
- 🎬 **Demo videosu:** [youtu.be/oqw0OhAx700](https://youtu.be/oqw0OhAx700)

*Veritabanı Yönetim Sistemleri dersi dönem projesi · Mert Yetim · 210404809*

## Mimari

![Sistem mimarisi](docs/architecture.png)

Özet görünüm:

```
                  ┌──────────────── Docker Compose (tek makine) ────────────────┐
                  │                                                              │
 Tarayıcı ──HTTP──┼─► app (Streamlit :8501) ──HTTP/JSON──► api (FastAPI :8000)  │
                  │        │  okuma (SQL)                    │  tahmin + kayıt   │
 Postman / curl ──┼────────┼─────────────HTTP/JSON───────────┘  (SQL + model)    │
                  │        ▼                                  ▼                  │
                  │   db (PostgreSQL 16 :5432) ◄──── TCP / PostgreSQL protokolü  │
                  │     ├─ ham tablolar: countries, leagues, teams, ...          │
                  │     ├─ view'lar: team_match_long, team_form                  │
                  │     ├─ materialized view: match_features                     │
                  │     ├─ doküman: matches_doc (JSONB)                          │
                  │     └─ sonuçlar: model_runs, predictions,                    │
                  │                  fixture_predictions, benchmark_results      │
                  │        ▲                                                     │
                  │   train.py / load_data.py / benchmark.py (app konteynerinde) │
                  └──────────────────────────────────────────────────────────────┘
```

## Gereksinimler
- Docker Desktop (Docker Compose dahil)
- Veri seti: [European Soccer Database (Kaggle)](https://www.kaggle.com/datasets/hugomathien/soccer), `database.sqlite`

Python'u bilgisayara kurmak gerekmez, tüm kod konteynerlerde çalışır.

## Kurulum ve çalıştırma

```bash
# 1. Kaggle'dan indirilen database.sqlite dosyasını data/ klasörüne koy

# 2. Tüm servisleri kur ve başlat (db, app, api)
docker compose up -d --build

# 3. Veriyi SQLite'tan PostgreSQL'e aktar ve özellik görünümlerini oluştur
docker compose exec app python src/load_data.py data/database.sqlite

# 4. Modelleri eğit (veri DB'den SQL ile çekilir, sonuçlar DB'ye yazılır)
docker compose exec app python src/train.py

# 5. İlişkisel ve JSONB veri yapılarını karşılaştır
docker compose exec app python src/benchmark.py
```

| Adres | İçerik |
|---|---|
| http://localhost:8501 | Streamlit arayüzü |
| http://localhost:8000/docs | API dokümantasyonu (Swagger) |
| `localhost:5434` | PostgreSQL (kullanıcı `football`, şifre `football123`) |

Sonuçları doğrudan veritabanında görmek için:
```bash
docker exec -it football_db psql -U football -d football -c "SELECT run_id, model_name, accuracy, f1_macro, bookmaker_accuracy FROM model_runs;"
```

Durdurmak için `docker compose down`, verilerle birlikte sıfırlamak için `docker compose down -v`.

## API uç noktaları

| Metot | Yol | Açıklama |
|---|---|---|
| GET | `/health` | API ve veritabanı durumu |
| GET | `/leagues` | Ligler |
| GET | `/teams?league_id=` | Takımlar |
| GET | `/models` | Eğitilmiş modeller ve metrikleri |
| POST | `/predict` | İki takım için tahmin yapar ve `fixture_predictions` tablosuna kaydeder |
| GET | `/predictions?limit=` | Son tahminler |
| GET | `/matches/{id}/prediction` | Bir maçın kayıtlı tahmini ve gerçek sonucu |
| GET | `/benchmark` | Son veri yapısı karşılaştırması |

```bash
curl -X POST http://localhost:8000/predict -H "Content-Type: application/json" \
     -d '{"home_team_id": 8634, "away_team_id": 8633, "model_name": "LogisticRegression"}'
```

## Proje yapısı
| Dosya | Görev |
|---|---|
| `docker-compose.yml` | `db`, `app`, `api` servisleri |
| `Dockerfile` | Python 3.14 uygulama imajı |
| `sql/schema.sql` | Tablolar, kısıtlar, indeksler, sonuç tabloları |
| `sql/features.sql` | View'lar, pencere fonksiyonları, LATERAL join, materialized view |
| `sql/documents.sql` | Aynı verinin JSONB doküman tablosu ve GIN indeksi |
| `src/load_data.py` | SQLite → PostgreSQL aktarımı |
| `src/train.py` | SQL ile veri çekme, eğitim, zamana göre test, sonuçları DB'ye yazma |
| `src/features.py` | Ortak özellik listesi, bir takımın güncel durumunu çeken SQL |
| `src/benchmark.py` | İlişkisel ve JSONB yapıların süre, disk ve çıktı karşılaştırması |
| `src/api.py` | FastAPI REST katmanı |
| `src/app.py` | Streamlit arayüzü |

## Veritabanı tasarımı

![ER diyagramı](docs/er_diagram.png)

![Özellik hattı](docs/feature_pipeline.png)

- **Ham veri (3NF):** `countries` → `leagues` → `matches` ← `teams` → `team_attributes`.
  `matches.result`, skordan türetilen bir *generated column*'dır (H/D/A).
- **Özellik katmanı:** `team_match_long` her maçı iki takım satırına açar. `team_form`, maçtan
  *önceki* son 5 maçın ortalamalarını `ROWS BETWEEN 5 PRECEDING AND 1 PRECEDING` ile hesaplar,
  böylece sonuç sızıntısı olmaz. `match_features`, maç tarihindeki en güncel takım özelliklerini
  `LATERAL` join ile ekleyen materialized view'dır.
- **Doküman yapısı:** `matches_doc` her maçı lig, takım ve özellik bilgileri gömülü tek bir JSONB
  doküman olarak saklar (MongoDB tarzı denormalizasyon).
- **Model çıktıları:** `model_runs`, `predictions`, `fixture_predictions`, `benchmark_results`.

## Sonuçlar (test sezonu 2015/2016, 3.288 maç)

| Model | Accuracy | Precision (macro) | Recall (macro) | F1 (macro) | Log loss |
|---|---|---|---|---|---|
| Her zaman ev sahibi | 0,440 | – | – | – | – |
| Logistic Regression | **0,486** | 0,322 | 0,407 | 0,347 | 1,024 |
| Logistic Regression (balanced) | 0,455 | **0,428** | **0,433** | **0,427** | 1,049 |
| Random Forest | 0,483 | 0,319 | 0,402 | 0,340 | **1,021** |
| Bet365 favorisi | 0,522 | – | – | – | – |

### Veri yapısının işleme süresine etkisi (25.979 maç, 19 özellik)

| Yöntem | DB süresi | Toplam süre | Disk | Aynı çıktı |
|---|---|---|---|---|
| İlişkisel + materialized view | 0,004 sn | 0,265 sn | 5,3 MB | ✔ |
| İlişkisel + normal view | 0,399 sn | 0,610 sn | 5,5 MB | ✔ |
| JSONB doküman | 0,251 sn | 0,496 sn | 25,1 MB | ✔ |
| İlişkisel ham veri + pandas | – | 0,906 sn | 5,5 MB | ✔ |

## Kullanılan sürümler
PostgreSQL 16, Python 3.14, pandas 3.1.2, NumPy 2.5.5, scikit-learn 1.10.0, SQLAlchemy 2.1.10,
psycopg2-binary 2.9.13, Streamlit 1.68.0, FastAPI 0.168.1, Uvicorn 0.58.0, Docker 29.5.

## Veri kaynağı ve lisans
European Soccer Database, Hugo Mathien, Kaggle. Lisans: ODbL 1.0.
