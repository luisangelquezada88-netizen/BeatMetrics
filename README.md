# BeatMetrics

[![CI](https://github.com/luisangelquezada88-netizen/BeatMetrics/actions/workflows/ci.yml/badge.svg)](https://github.com/luisangelquezada88-netizen/BeatMetrics/actions/workflows/ci.yml)
[![Ingestion](https://github.com/luisangelquezada88-netizen/BeatMetrics/actions/workflows/ingestion.yml/badge.svg)](https://github.com/luisangelquezada88-netizen/BeatMetrics/actions/workflows/ingestion.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![LinkedIn](https://img.shields.io/badge/LinkedIn-Luis%20Angel%20Quezada-0A66C2?logo=linkedin&logoColor=white)](https://www.linkedin.com/in/luis-angel-quezada-aguirre-291333268)

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Spotify Web API](https://img.shields.io/badge/Spotify-Web%20API-1DB954?logo=spotify&logoColor=white)](https://developer.spotify.com/documentation/web-api)
[![MongoDB Atlas](https://img.shields.io/badge/MongoDB-Atlas%20M0-47A248?logo=mongodb&logoColor=white)](https://www.mongodb.com/atlas)
[![Streamlit](https://img.shields.io/badge/Streamlit-beatmetric.streamlit.app-FF4B4B?logo=streamlit&logoColor=white)](https://beatmetric.streamlit.app)
[![Plotly](https://img.shields.io/badge/Plotly-6.9-3F4F75?logo=plotly&logoColor=white)](https://plotly.com/python/)
[![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-CI%2FCD-2088FF?logo=githubactions&logoColor=white)](https://github.com/features/actions)

**App:** https://beatmetric.streamlit.app

*Nota*: Si la app se encuentra dormida por inactividad, presiona `Yes, get this app back up!`

**BeatMetrics** es un pipeline ELT end-to-end para recolectar, almacenar,
transformar y visualizar metadatos de música electrónica asociada al mercado
colombiano, usando la Spotify Web API como fuente y MongoDB como capa de
aterrizaje. Automatizado con GitHub Actions y desplegado a **costo cero**
(MongoDB Atlas M0 + Streamlit Community Cloud).

El dashboard es una lectura **descriptiva del corpus capturado**, no una medición
de consumo ni un ranking de popularidad. Se organiza en tres páginas
(**Panorama**, **Catálogo** y **Datos y método**), usa una paleta negro/morado
y muestra de forma explícita los límites de la muestra.

## Arquitectura de datos

```mermaid
flowchart LR
    A[Spotify Web API<br/>Search, market=CO] --> B[Ingesta Python<br/>token cache + retry + backoff]
    B --> C[(MongoDB Atlas M0<br/>curated_tracks)]
    B --> D[(ingestion_runs<br/>metadata + stats)]
    C --> E[build_analysis.py]
    E --> F[(analysis_tracks)]
    F --> G[Dashboard Streamlit<br/>URL pública]

    subgraph Automatización - GitHub Actions
        H[Cron diario 05:00 UTC<br/>1 job + cursor por query<br/>presupuesto 450 req]
    end
    H -. dispara .-> B
```

Flujo detallado en [`architecture/pipeline-flow.md`](architecture/pipeline-flow.md)
y diagrama general en [`architecture/general-architecture.mmd`](architecture/general-architecture.mmd).
Decisiones de diseño: [`docs/architecture.md`](docs/architecture.md) ·
fuente: [`docs/data-source.md`](docs/data-source.md) ·
metodología: [`docs/methodology.md`](docs/methodology.md).

Capas en MongoDB:

| Colección | Contenido |
|---|---|
| `curated_tracks` | Tracks aplanados y deduplicados (índice único `spotify_track_id`) |
| `analysis_tracks` | Dataset derivado para el dashboard (año, duración, contadores) |
| `query_cursors` | Cursor por query: próximo offset a pedir y si ya se agotó |
| `ingestion_runs` | Metadata por corrida: modo, requests, `http_429_count`, nuevos vs existentes, errores |

> La base consultada hoy **no contiene `raw_search_results`**: el lake operativo
> es `curated_tracks` → `analysis_tracks`. La capa raw sigue documentada como
> diseño, pero no está materializada en esta instancia.

## Opción A — Ver el dashboard (sin instalar nada)

Abre https://beatmetric.streamlit.app en cualquier navegador.
No requiere login. Si la app estuvo inactiva varios días, la primera carga
tarda 30–60 s (política del tier gratuito).

## Opción B — Correr el dashboard en local

```powershell
pip install -r requirements.txt
# .env con MONGO_URI y MONGO_DB_NAME (ver .env.example)
python -m streamlit run src/dashboard_app.py
```

El dashboard no necesita credenciales de Spotify: solo lee MongoDB. Para
notebooks o desarrollo local, instala también `requirements-dev.txt`.

### Qué incluye el dashboard

| Página | Contenido |
|---|---|
| **Panorama** | KPIs con contexto, cobertura por año, términos de búsqueda, actividad de captura y estado de corridas |
| **Catálogo** | Red de palabras que co-aparecen en títulos y álbumes, Sankey término → año, ranking y concentración de artistas, arc diagram de colaboraciones, duración, formatos y palabras |
| **Datos y método** | Explorador con búsqueda, columnas y descarga CSV; calidad del dato; corridas; límites y atribución |

La red une dos palabras cuando aparecen en el título o el álbum del mismo track.
Excluye términos de género y formato (trance, house, techno, mix, vol, essential,
etc.), nombres de artistas y números. Es una exploración de lenguaje, no una
relación musical ni una medida de popularidad. El Sankey muestra la composición
del corpus por término y año; no es una tendencia de mercado.

El **arc diagram** de colaboraciones pone a los artistas sobre una línea base y
dibuja un arco por cada par que comparte tracks; el grosor indica cuántos tracks
tienen en común. Es co-creditación, no una prueba de colaboración artística.

## Opción C — Pipeline completo con Docker

```powershell
cp .env.example .env   # completa SPOTIFY_CLIENT_ID/SECRET y MONGO_URI
docker build -t spotify-etl .
# Smoke test: 2 queries recientes
docker run --rm --env-file .env spotify-etl python run_ingestion.py --mode daily --limit-queries 2
# Corrida diaria real + rebuild analítico
docker run --rm --env-file .env spotify-etl python run_ingestion.py --mode daily
docker run --rm --env-file .env spotify-etl python scripts/build_analysis.py
```

## CLI de ingesta

```powershell
python run_ingestion.py --mode daily                    # refresh años recientes
python run_ingestion.py --mode full                     # matriz completa
python run_ingestion.py --mode full --min-popularity 20 # con umbral de popularidad
python run_ingestion.py --mode daily --limit-queries 2  # smoke test
python scripts/backfill_popularity.py --dry-run         # hidratar popularity faltante
python scripts/inspect_curated.py                       # ver un documento de ejemplo
```

## Automatización y despliegue

- **Scheduling:** GitHub Actions, cron diario 05:00 UTC (un solo job con
  cursor persistente por query: nunca relee lo ya capturado) + disparo manual.
  Detalle: [`docs/automation.md`](docs/automation.md).
- **Crecimiento:** cada corrida gasta su presupuesto de requests en
  páginas que nunca se pidieron (cursor por query), no en refrescar lo ya
  capturado. Medido: ~7–8,5 tracks nuevos por request.
- **Base de datos:** MongoDB Atlas M0 (tier gratuito permanente).
- **Dashboard:** Streamlit Community Cloud (URL pública).
  Paso a paso: [`docs/deployment.md`](docs/deployment.md).
- **Operación:** [`docs/runbook.md`](docs/runbook.md) (429, 401, backfill, rollback).

Secretos requeridos (`Settings → Secrets → Actions` y Secrets de Streamlit):

| Secreto | Origen |
|---|---|
| `SPOTIFY_CLIENT_ID` / `SPOTIFY_CLIENT_SECRET` | [Spotify Developer Dashboard](https://developer.spotify.com/dashboard) |
| `MONGO_URI` / `MONGO_DB_NAME` | MongoDB Atlas (cluster M0) |

## Límites conocidos

- La app de Spotify rechaza `limit > 10` en search (`400 Invalid limit`,
  verificado 2026-09-15): `config/settings.yaml` fija `limit: 10`.
- Spotify aplica rate limits agresivos en Development Mode (~600 requests/día;
  al pasarlo responde `429` con `Retry-After` de hasta 24 h). Por eso corre un
  solo job con presupuesto configurable (`request_budget`), backoff topado y
  aborto con progreso parcial (`status: quota_exhausted`).
- `popularity` llega **nulo en el 100% del catálogo actual** (verificado
  2026-12-01); `GET /v1/tracks` responde 403 con estas credenciales. El dashboard
  no muestra rankings de popularidad ni “éxitos”. `preview_url` también es nulo
  al 100%.
- **No hay historial por track**: el upsert reemplaza el documento y no guarda
  versiones. La fecha de captura del dashboard se deriva del `ObjectId` de
  `curated_tracks` y es una aproximación de primera inserción.
- **Cobertura 2018–2025**: no hay lanzamientos de 2026 porque `end_year: 2025`.
  Cada track conserva el último `search_query` que lo encontró; los términos no
  son géneros y no permiten reconstruir co-ocurrencias entre términos.
- **La base actual no tiene `raw_search_results`**; el lake operativo es
  `curated_tracks` → `analysis_tracks`.
- **La red de palabras es exploratoria**: una arista significa que dos palabras
  aparecen en el mismo título o álbum, no que exista una relación musical. Se
  excluyen términos de género/formato, nombres de artistas y números.
- **Entorno local**: si Windows Application Control bloquea los DLL de
  NumPy/pandas, el dashboard sigue funcionando porque no importa pandas ni usa
  `st.dataframe`; el explorador usa tablas HTML y descarga CSV.

## Estructura

```text
├── .github/workflows/      # ingestion.yml (diaria + semanal) y ci.yml
├── architecture/           # diagramas .mmd del pipeline
├── config/settings.yaml    # queries, paginación, min_popularity, recent_years
├── docs/                   # arquitectura, fuente, metodología, automation, deployment, runbook
│   └── images/pipeline.png # diagrama exportado del pipeline
├── scripts/                # build_analysis, backfill_popularity, inspect_curated
├── src/                    # auth, search, ingestion, transform, mongo
│   ├── dashboard/          # datos, figuras, componentes, tema y páginas
│   └── dashboard_app.py    # entrypoint Streamlit (router + filtros globales)
├── assets/favicon.svg      # favicon propio, sin marcas de terceros
├── .streamlit/config.toml  # tema negro/morado y colores de series
├── tests/diagnostics/      # checks manuales de conexión, conteos y agregaciones
├── tests/unit/             # pruebas puras del dashboard, con datos ficticios
├── requirements.txt        # dependencias de ejecución fijadas
├── requirements-dev.txt    # notebooks y desarrollo
├── Dockerfile
├── run_ingestion.py        # entrypoint CLI
└── LICENSE                 # MIT
```

## Licencia

Distribuido bajo licencia **MIT**. Ver [`LICENSE`](LICENSE).

Los metadatos musicales provienen de la Spotify Web API y siguen sujetos a
los [términos de uso de Spotify](https://developer.spotify.com/terms); este
repositorio solo distribuye el código de la infraestructura.
