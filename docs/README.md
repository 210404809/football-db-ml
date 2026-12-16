# Diyagramlar

| Dosya | İçerik |
|---|---|
| `architecture.png` / `.svg` | Sistem mimarisi: konteynerler, bileşenler, protokoller, ① → ⑦ veri akışı |
| `er_diagram.png` / `.svg` | Veritabanı şeması: tablolar, alan tipleri, anahtarlar, indeksler, 1:N ilişkiler |
| `feature_pipeline.png` / `.svg` | SQL view'ları, materialized view ve JSONB doküman katmanı |

## Düzenleme
- Mimari: `gen_architecture.py` dosyasındaki koordinatları değiştirip `python gen_architecture.py` çalıştırın. PNG için `rsvg-convert -z 2 architecture.svg -o architecture.png`. SVG dosyası Inkscape veya draw.io ile de açılabilir.
- ER ve özellik hattı: Graphviz kaynakları `er_diagram.dot` ve `feature_pipeline.dot` (`gen_diagrams.py` ile üretilir). Çizmek için `dot -Tpng -Gdpi=150 er_diagram.dot -o er_diagram.png`.
