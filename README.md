# HeatWatch India

HeatWatch India is a local-first heatwave intelligence MVP for the KJS-CES-01 academic use case. It combines reproducible synthetic station observations, regional forecasts, local social-data analysis, advisory workflow, analytics, and a responsive Next.js operations dashboard. The current weather endpoint uses near-real-time data from Open-Meteo numerical weather models, not physical sensors.

## Quick start on Windows

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m simulators.seed_db
# Import the locally supplied heatwave Twitter workbook archive:
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.import_heatwave_twitter

# terminal 1
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# terminal 2
npm --prefix frontend install
npm --prefix frontend run dev
```

Open http://localhost:3000. API documentation is available at http://localhost:8000/docs.

The seed is deterministic and can be rerun safely. It creates the SQLite database at `backend/data/heatwatch.db`, 30 stations, 420 observations, 35 forecasts, and sample users/advisories/audit data. Run the social workbook importer after seeding; the importer replaces only its own `heatwave-twitter-search` rows and can be rerun without duplication. The seed script drops and recreates tables, so importing social data before rerunning the seed will remove it. Demo logins are `meteorologist@heatwatch.demo` / `password123`, `admin@heatwatch.demo` / `admin123`, and `viewer@heatwatch.demo` / `viewer123`.

## Social dataset and reproducibility

The Social page analyzes the locally supplied Twitter search-result workbooks under `data/social/Twitter/List/`, using the individual monthly files for “heat wave india” and “heatwave india”. The separate `Count/` workbooks are not imported as posts. Workbook fields are an export row index, a timestamp, and tweet text; no tweet ID, account, location, or engagement field is available. The archive covers 2010-01-03 through 2017-12-31 in source timestamps, whose timezone is undocumented.

The provided archive contains **192 List workbooks** (96 for each query), **141,606 source rows**, **207 rows with missing or blank tweet text**, and no invalid timestamps. After excluding missing-text rows and deduplicating on normalized timestamp plus case-folded, whitespace-normalized text, the local import contains **72,022 records** (69,377 duplicate rows removed). There are no platform tweet IDs; the composite deduplication key is an approximation and may collapse distinct identical posts. Per-record workbook paths are retained as provenance. The database key is a deterministic SHA-256 digest of timestamp and text, not a source tweet ID.

- **Provenance/rights:** no original collector, collection method, license, citation, or platform reuse terms were included with the extracted archive. Keyword relevance to India is not proof of post origin. Treat this as local academic analysis only; confirm rights before redistribution or public deployment. Tweet text and source keys are not returned by `/social/posts` or displayed in the UI.
- **Geography:** the workbooks provide no post-level location or coordinates. HeatWatch does not infer Maharashtra, India, or a district from search terms or text, and does not correlate these records with Maharashtra weather.
- **Sentiment:** application-calculated VADER 3.3.2 compound score (>= 0.05 positive, <= -0.05 negative, otherwise neutral). This is exploratory, English-oriented, not language-verified, and not evaluated against human labels for this dataset.
- **Terms:** the dashboard shows simple English token frequencies after URL, common stop-word, and query-term removal. These are not topics or a topic model.
- **Input data:** workbooks under `data/social/Twitter/` are intentionally excluded from Git. Place the supplied archive there before importing.

## API surface

- `GET /health`, `GET /stations`, `GET /observations`, `GET /forecasts`, `GET /weather/current`
- `GET /social/posts` (filters: `sentiment`, `start_date`, `end_date`; pagination: `limit`, `offset`; tweet text and source keys are redacted; `q` is disabled)
- `GET /social/overview`, `GET /analytics/summary`, `GET /advisories`
- `POST /auth/login`, `POST /advisories/generate`, `POST /advisories/{id}/review`
- `GET /stream/stations` and `GET /stream/social` (Server-Sent Events)

The backend path is resolved from the module location, so the same commands work from either the repository root or `backend` (with `PYTHONPATH` set to the appropriate directory). Authentication uses local PBKDF2 hashes and signed JWTs; this is intentionally a demo-only setup.

## Validation

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m pytest tests -q
npm --prefix frontend run build
```

The dashboard includes Command Center, Watch, Analytics, AI Models, AWS Network, Social, Advisory Studio, and Reports / About views. Model predictions and station telemetry remain demonstrations and should not be used for operational or medical decisions. Social archive provenance, analysis methodology, privacy handling, and limitations are disclosed on the Social page.

## Rainfall anomaly experiment

The separate historical-rainfall experiment uses the locally generated IMD RF25 grid-cell dataset. It trains and evaluates an Isolation Forest at grid-cell/day resolution; it does not change the rule-based drought assessment or produce district predictions. The dataset, model, and generated reports remain under ignored `data/drought/` paths.

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m scripts.train_rainfall_anomaly
```

See [the experiment methodology and interpretation](docs/RAINFALL_ANOMALY_EXPERIMENT.md) for feature definitions, temporal splits, baseline, artifacts, and limitations.
