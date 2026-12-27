# HeatWatch India · API Reference

The backend exposes a high-performance FastAPI service providing REST endpoints, machine learning inference, and Server-Sent Events (SSE) live telemetry streams.

Interactive Swagger/OpenAPI documentation is available at:
`http://127.0.0.1:8000/docs`

---

## 1. Core Weather & Station Endpoints

| Method | Endpoint | Description | Parameters / Payload |
|---|---|---|---|
| `GET` | `/health` | Service health status and database connectivity | None |
| `GET` | `/stations` | List all 30 automatic weather stations | Query: `state`, `status` |
| `GET` | `/stations/{station_id}` | Detailed metadata for a specific station | Path: `station_id` |
| `GET` | `/observations` | Station observations with calculated heat index | Query: `station_id`, `limit` (default 50) |
| `GET` | `/forecasts` | Multi-day regional heatwave forecasts | Query: `region` |
| `GET` | `/analytics/summary` | High-level operations summary metrics | None |

---

## 2. Near-Real-Time Weather Services (Open-Meteo)

Multi-threaded with a 5-minute thread-safe in-memory TTL cache to prevent upstream rate limiting.

| Method | Endpoint | Description | Parameters / Payload |
|---|---|---|---|
| `GET` | `/weather/current` | Numerical weather snapshot for specific coordinates | Query: `latitude`, `longitude` |
| `GET` | `/weather/historical` | Historical reanalysis records for a date range | Query: `latitude`, `longitude`, `start_date`, `end_date` |
| `GET` | `/weather/maharashtra` | Aggregate state weather overview | None |
| `GET` | `/weather/districts` | Live weather across all 36 Maharashtra districts | None |

---

## 3. Real-Time Telemetry Streams (Server-Sent Events)

| Method | Endpoint | Event Name | Payload Format |
|---|---|---|---|
| `GET` | `/stream/stations?station_id={id}` | `reading` | Optional `station_id` selects a station from `GET /stations`; JSON includes `{ type, status, source, timestamp, station, temperature, heat_index }`. Readings use Open-Meteo current weather-model data for that station's coordinates and are refreshed every 60 seconds. If the provider is unavailable, `status` is `unavailable` and no temperature is returned. Without an ID, the first station is used. |
| `GET` | `/stream/social` | `social_pulse` | JSON: `{ timestamp, query, post_count, sentiment_breakdown }` |

---

## 4. Early-Warning Advisory Studio

Role-based advisory generation, review, and dissemination system.

| Method | Endpoint | Description | Payload |
|---|---|---|---|
| `GET` | `/advisories` | List all generated advisories and drafts | None |
| `POST` | `/advisories/generate` | Generate rule-based or model-guided advisory | JSON: `{ region, target_stakeholder, language, severity }` |
| `POST` | `/advisories/{id}/review` | Transition advisory state (Approved / Disseminated / Rejected) | Path: `id`, JSON: `{ action, comment }` |

---

## 5. Social Sentiment & Public Perception

Analyzes historical social media records using VADER sentiment analysis and NLP keyword extraction.

| Method | Endpoint | Description | Parameters / Payload |
|---|---|---|---|
| `GET` | `/social/overview` | Total volume, sentiment breakdown, and top keywords | None |
| `GET` | `/social/posts` | Paginated records (text redacted for privacy) | Query: `sentiment`, `start_date`, `end_date`, `limit`, `offset` |
| `GET` | `/social/timeline` | Time-series post volume aggregated by period | Query: `interval` (daily/monthly) |

---

## 6. Authentication (Local Role-Based Access Control)

| Method | Endpoint | Description | Payload |
|---|---|---|---|
| `POST` | `/auth/login` | Authenticate and obtain JWT access token | Form: `username`, `password` |

**Preconfigured Demo Credentials:**
- Meteorologist: `meteorologist@heatwatch.demo` / `password123`
- Administrator: `admin@heatwatch.demo` / `admin123`
- Public Viewer: `viewer@heatwatch.demo` / `viewer123`

---

## 7. Drought Intelligence & ML Anomaly Service (`/api/drought`)

| Method | Endpoint | Description | Parameters / Payload |
|---|---|---|---|
| `GET` | `/api/drought/health` | Drought module health and loaded model statuses | None |
| `GET` | `/api/drought/regions` | List of 36 Maharashtra districts with observations | None |
| `GET` | `/api/drought/overview` | Aggregate dataset statistics and category counts | None |
| `GET` | `/api/drought/regions/{region_id}` | District rainfall observations and rule assessments | Path: `region_id` |
| `GET` | `/api/drought/model-comparison/overview` | Scored rows, anomaly counts, and model overlap | Query: `region_id` |
| `GET` | `/api/drought/model-comparison/timeline` | Daily average rainfall and dual-model anomaly flags | Query: `region_id` |
| `GET` | `/api/drought/model-comparison/observations`| Filterable table of flagged observation records | Query: `region_id`, `model`, `anomaly_only`, `limit` |
| `GET` | `/api/drought/forecast` | Next-day ML rainfall forecast and held-out MAE | Query: `region_id` |
| `POST` | `/api/drought/assess` | Validate and score a single custom observation | JSON: `ObservationInput` |
| `POST` | `/api/drought/explain` | Evidence-based explanation for a risk assessment | JSON: `{ assessment, question }` |
| `POST` | `/api/drought/assistant` | Grounded climate Q&A via TF-IDF/BM25 & Groq | JSON: `{ assessment, question }` |
| `GET` | `/api/drought/sources` | Environmental datasets, provenance, and readiness | None |


---

## 8. Historical Rainfall Analytics API (`/api/rainfall/historical`)

**Data Source & Coverage:** Historical IMD RF25 gridded rainfall (`0.25° × 0.25°`, `2023-01-01` to `2025-12-31`, `1,096` days) aggregated to `36` canonical Maharashtra districts (`39,456` records) using WGS 84 Albers Equal-Area Conic grid-box intersection (`district_rainfall_mm = sum(grid_rainfall_mm * intersection_area) / sum(intersection_area)`).

**Scientific Thresholds & IMD Seasons:**
- **Wet day:** `rainfall_mm > 2.5 mm/day` | **Dry day:** `rainfall_mm <= 1.0 mm/day`
- **Heavy rainfall:** `>= 64.5 mm/day` | **Very heavy rainfall:** `>= 115.6 mm/day`
- **IMD Seasons:** `Winter` (`Jan–Feb`), `Pre-Monsoon` (`Mar–May`), `Southwest Monsoon` (`Jun–Sep`), `Post-Monsoon` (`Oct–Dec`).

**Scientific & Spatial Limitations:**
- Covers **3 years only (`2023–2025`)**; not a 30-year climatological baseline, SPI/SPEI, or drought prediction.
- `Mumbai City` (`19.01%` coverage) is flagged `coastal_grid_proxy` (single `0.25°` cell proxy, not a district-wide urban gauge average).
- `Mumbai Suburban` (`58.22%`) and `Nandurbar` (`68.26%`) are flagged `border_partial` due to excluded offshore/out-of-state cells.

| Method | Endpoint | Description | Parameters |
|---|---|---|---|
| `GET` | `/api/rainfall/historical/districts` | List all 36 districts with spatial coverage & quality flags | None |
| `GET` | `/api/rainfall/historical/summary` | Summary totals, mean/min/max, and IMD threshold day counts | `district`, `start_date`, `end_date` |
| `GET` | `/api/rainfall/historical/daily` | Daily area-weighted rainfall series (`mm`) | `district`, `start_date`, `end_date` |
| `GET` | `/api/rainfall/historical/monthly` | Chronological monthly totals, means, wet days, and max daily | `district`, `start_date`, `end_date` |
| `GET` | `/api/rainfall/historical/seasonal` | IMD seasonal totals, means, wet days, and heavy-rain days | `district`, `start_date`, `end_date` |
| `GET` | `/api/rainfall/historical/annual` | Annual totals and inter-annual YoY changes (`null` for first year or 0 prior rain) | `district`, `start_date`, `end_date` |
| `GET` | `/api/rainfall/historical/compare` | Multi-district comparison over a common date range | `districts`, `start_date`, `end_date` |

**Example Response (`GET /api/rainfall/historical/summary?district=Pune&start_date=2024-06-01&end_date=2024-09-30`):**
```json
{
  "district": "Pune",
  "date_start": "2024-06-01",
  "date_end": "2024-09-30",
  "observation_count": 122,
  "missing_count": 0,
  "total_rainfall_mm": 1236.327,
  "mean_daily_rainfall_mm": 10.134,
  "max_daily_rainfall_mm": 64.961,
  "min_daily_rainfall_mm": 0.0,
  "wet_days": 88,
  "dry_days": 17,
  "heavy_rainfall_days": 1,
  "very_heavy_rainfall_days": 0,
  "spatial_quality": {
    "district": "Pune",
    "grid_cells_intersected": 38,
    "spatial_coverage_pct": 100.0,
    "aggregation_method": "area_weighted_intersection",
    "spatial_quality_flag": "full",
    "spatial_note": "Full spatial coverage (100.00%) across intersecting RF25 cells."
  }
}
```
