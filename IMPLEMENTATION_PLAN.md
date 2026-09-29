# HeatWatch India – Implementation Plan
**Academic Use Case**: K J Somaiya Institute of Technology (KJS-CES-01)  
**Status**: Planning Phase  
**Date**: 2026-09-29

---

## 1. PROJECT OVERVIEW

**Goal**: Build an end-to-end heatwave intelligence and early-warning platform for India with heavy focus on visualization and social media analytics. All data is synthetic, runs 100% locally, offline capable after setup.

**Key Principle**: No real integrations. Everything simulated locally with clean architectural boundaries so real data sources can be swapped in later.

---

## 2. TECH STACK SUMMARY

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **Frontend** | Next.js 14 (App Router) + TypeScript + Tailwind CSS + shadcn/ui | Web UI, real-time charts |
| **Charting** | Apache ECharts + Leaflet + MapLibre GL (vectorized offline) | Maps, time-series, geo data |
| **Backend** | FastAPI (Python) + SSE (Server-Sent Events) | REST API + live simulated data streams |
| **Database** | SQLite via SQLAlchemy | Persistent storage (single-file, zero setup) |
| **ML** | scikit-learn + XGBoost | Tmax forecast, heatwave classification, hotspot detection |
| **Social NLP** | VADER + rule-based extraction | Sentiment, keywords, misinformation flagging |
| **Advisory Gen** | Jinja2 templates (multi-language) + optional Ollama fallback | Generate structured advisories |
| **Auth** | JWT (local, no third-party) | Role-based access (Meteorologist, Admin, Viewer) |

---

## 3. DIRECTORY STRUCTURE

```
DV_mini_project/
├── frontend/                      # Next.js web app
│   ├── app/                       # App Router pages
│   ├── components/                # Reusable UI components
│   ├── hooks/                     # Custom React hooks
│   ├── lib/                       # Utilities, API client
│   ├── styles/                    # Tailwind + global CSS
│   ├── public/                    # Static assets (India GeoJSON, etc.)
│   └── package.json
├── backend/                       # FastAPI server
│   ├── app/
│   │   ├── main.py               # Entry point
│   │   ├── api/                  # Route handlers (stations, forecasts, social, advisory)
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── schemas/              # Pydantic request/response schemas
│   │   ├── services/             # Business logic (forecast, advisory generation)
│   │   ├── db.py                 # SQLAlchemy setup
│   │   ├── auth.py               # JWT auth
│   │   ├── config.py             # Settings
│   │   └── utils.py              # Helpers
│   ├── ml/                       # ML training and prediction
│   │   ├── train.py              # Train models, save to disk
│   │   ├── predict.py            # Load & inference
│   │   ├── models/               # Saved .pkl files
│   │   └── features.py           # Feature engineering
│   ├── simulators/               # Generators for fake data
│   │   ├── gridded_data.py       # IMD-style gridded Tmax dataset
│   │   ├── aws_simulator.py      # Live station stream (SSE)
│   │   ├── social_generator.py   # Generate fake posts corpus
│   │   └── seed_db.py            # Initialize DB with historic fake data
│   ├── data/                     # Data files
│   │   ├── india_states.geojson  # Political boundary GeoJSON
│   │   ├── imd_regions.geojson   # 7 IMD regions
│   │   └── historic_data.csv     # Pre-generated historic Tmax for seeding
│   ├── requirements.txt
│   └── README.md
├── ml/                           # Standalone ML module (optional, for complex training)
│   └── [Integrated into backend/ml for simplicity]
├── simulators/                   # Separate simulator module for clarity
│   └── [Integrated into backend/simulators for deployment]
├── data/                         # External data files
│   ├── india.geojson
│   └── seeds.json                # Configuration for synthetic data generation
├── docs/                         # Documentation
│   ├── ARCHITECTURE.md           # High-level system design
│   ├── ER_DIAGRAM.md             # Database schema
│   ├── DATA_FLOW.md              # How data moves through the system
│   ├── USER_GUIDE.md             # How to use the platform
│   └── SYNTHETIC_DATA.md         # Data generation methodology
├── tests/                        # Test suite
│   ├── test_backend.py           # API / service tests
│   ├── test_smoke.py             # Browser smoke tests (Playwright)
│   └── test_ml.py                # ML model tests
├── scripts/                      # Utility scripts
│   ├── setup.sh                  # macOS / Linux setup
│   ├── setup.bat                 # Windows setup
│   ├── run.sh                    # Start backend + frontend together
│   ├── run.bat                   # Windows run
│   └── generate_data.sh          # Standalone seed data generation
├── Makefile                      # Build shortcuts
├── README.md                     # Main project documentation
└── IMPLEMENTATION_PLAN.md        # This file
```

---

## 4. BUILD SEQUENCE & MILESTONES

### **Phase 1: Foundation (Days 1–2)**
- [ ] **1.1** Initialize project structure, Git, frontend scaffolding (Next.js), backend scaffolding (FastAPI)
- [ ] **1.2** Set up SQLite database, SQLAlchemy ORM models (stations, observations, forecasts, social_posts, advisories, approvals, audit_log)
- [ ] **1.3** Create synthetic data generators (gridded Tmax, AWS stations, social posts corpus)
- [ ] **1.4** Seed historic data into DB (10 years of gridded data, 5 years of social posts, 1 year of AWS station data)
- [ ] **1.5** Build local authentication (JWT, role-based: Meteorologist, Admin, Viewer)
- **Success Criteria**: `sqlite3 backend/data/heatwatch.db ".tables"` shows all tables populated with fake data

### **Phase 2: Backend & ML (Days 2–3)**
- [ ] **2.1** Implement FastAPI routes: `/health`, `/stations`, `/forecasts`, `/observations`, `/social/posts`, `/advisories`
- [ ] **2.2** Train ML models locally: Tmax forecaster (XGBoost day+1 to day+7), heatwave classifier (SVM/RF), hotspot detector (KMeans)
- [ ] **2.3** Implement `/predict` endpoint that loads models and returns forecast + confidence
- [ ] **2.4** Build SSE endpoints for live AWS simulator streams (`/stream/stations`, `/stream/social`)
- [ ] **2.5** Social NLP module: sentiment analysis (VADER), keyword extraction, misinformation classifier
- [ ] **2.6** Advisory generation service: template-based, English/Hindi/Marathi, with Ollama fallback (optional)
- **Success Criteria**: `curl http://localhost:8000/docs` shows OpenAPI spec; `/predict` returns day+1 forecast with UQ bands

### **Phase 3: Core Watch Dashboard (Days 3–4)**
- [ ] **3.1** Frontend init: Next.js setup, Tailwind, shadcn/ui, layout templates
- [ ] **3.2** India map component (Leaflet + offline vector basemap, GeoJSON states + IMD regions)
- [ ] **3.3** Time slider + play/pause for past/future days
- [ ] **3.4** Layer toggles: Tmax forecast, departure from normal, hotspot density, severity classification
- [ ] **3.5** Region click drawer: forecast line chart + uncertainty band, severity gauge, historical comparison
- [ ] **3.6** Real-time map update via SSE (AWS station markers, pop-up with latest reading)
- **Success Criteria**: Map renders India states, overlay toggles work, live station data flows via SSE

### **Phase 4: Command Center & Dashboard (Day 4)**
- [ ] **4.1** KPI cards: Green/Yellow/Orange/Red region counts, hottest station, 7-day min/max outlook
- [ ] **4.2** Animated sparkline trend lines
- [ ] **4.3** Mini India map with region alert coloring
- [ ] **4.4** Last update timestamp badge
- [ ] **4.5** "Demo mode: simulated data" badge on all pages
- **Success Criteria**: Real-time KPIs update as simulator injects new data; colors match alert thresholds

### **Phase 5: Spatio-Temporal Analytics (Day 4–5)**
- [ ] **5.1** Calendar heatmap: days in each month colored by Tmax / severity
- [ ] **5.2** Region x month heatmap (pivot table view)
- [ ] **5.3** Seasonal box plots, violin plots (Winter/Pre-monsoon/Monsoon/Post-monsoon)
- [ ] **5.4** Time-series: heatwave days per year trend, duration/frequency/intensity histograms
- [ ] **5.5** Animated hotspot evolution (2D map over time)
- [ ] **5.6** Multi-region radar chart for comparison
- [ ] **5.7** Export to PNG + CSV capability
- **Success Criteria**: Charts render with real data; export downloads work

### **Phase 6: AI Model Center (Day 5)**
- [ ] **6.1** Forecast accuracy panel: Forecast vs Actual line chart, residual scatter
- [ ] **6.2** Feature importance bar chart (ECharts)
- [ ] **6.3** Confusion matrix heatmap (heatwave classification)
- [ ] **6.4** Metrics table: RMSE, MAE, F1, precision, recall, POD, FAR per region and season
- [ ] **6.5** Model versions and drift over time
- [ ] **6.6** "Retrain" button: retrains on latest data, shows progress, displays improved metrics
- [ ] **6.7** Probabilistic heatwave chance (%) with plain-language explanation
- **Success Criteria**: Retrain completes in <5 min; metrics refresh; explanations are clear

### **Phase 7: AWS Monitoring Network (Day 5–6)**
- [ ] **7.1** Station map: live temp, humidity, heat index, wind, pressure, battery, signal (map markers + sidebar list)
- [ ] **7.2** Real-time streaming line chart per selected station (temperature, humidity over 24 hrs)
- [ ] **7.3** Fault detection panel: offline, anomaly, low battery, comms gap (color-coded alerts)
- [ ] **7.4** Forecast validation: observed vs model forecast scatter (1:1 line), bias, per-region validation score
- [ ] **7.5** Coverage gap detection: compute Voronoi polygons, flag uncovered areas
- [ ] **7.6** Suggested new station locations (center of largest gaps)
- [ ] **7.7** Demo control panel: inject fault, trigger heat spike, simulate comms gap
- **Success Criteria**: Live stations update via SSE every 5 sec; faults visible and correctable

### **Phase 8: Social Media Analytics (Day 6–7) [MAJOR MODULE]**
- [ ] **8.1** Post volume vs temperature overlay (dual-axis: volume bars + Tmax line)
- [ ] **8.2** Geo map of post density and sentiment by state (choropleth for heatmaps)
- [ ] **8.3** Sentiment timeline (stacked area: positive/neutral/negative)
- [ ] **8.4** Emotion breakdown (bar/pie: anger, fear, joy, sadness, concern)
- [ ] **8.5** Topic breakdown (bar: health, water, power, transport, farming, school/work)
- [ ] **8.6** Trending keywords/hashtags word cloud + bubble chart + top-10 table
- [ ] **8.7** Topic flow (Sankey: platform → topic → sentiment)
- [ ] **8.8** Misinformation tracker: flagged claims, confidence, spread velocity, corrections linked to advisories
- [ ] **8.9** Advisory reach funnel: generated → approved → disseminated → engaged (by stakeholder)
- [ ] **8.10** Crowd-sensed impact layer: heat stroke, power cuts, crop damage mentions vs alert level
- [ ] **8.11** Under-warned detection: distress high, alert low → alert bell
- [ ] **8.12** Amplifier tracker: accounts boosting official advisories
- [ ] **8.13** Post drill-down table: searchable, filterable (date, region, platform, language, sentiment, topic)
- [ ] **8.14** "Simulate viral rumor" button: injects rumor wave, updates all charts live
- **Success Criteria**: All 12+ charts populate with real aggregated data; filters work end-to-end; rumor injection flows through

### **Phase 9: Advisory & Early Warning Studio (Day 7–8)**
- [ ] **9.1** Advisory generation form: select target stakeholder (Citizens, Farmers, Health, Municipal, DMA)
- [ ] **9.2** Generate advisories in English, Hindi, Marathi with reading-level toggle
- [ ] **9.3** Variants: SMS-length (160 chars), social post length (280 chars), full advisory
- [ ] **9.4** Include: severity, region, time window, uncertainty statement, actions
- [ ] **9.5** Approval workflow: Draft → Under Review → Approved/Rejected → Disseminated
- [ ] **9.6** Reviewer comments and audit trail (every change logged with timestamp, user, reason)
- [ ] **9.7** Factual consistency checker: compares numbers to source forecast, flags mismatches
- [ ] **9.8** Dissemination simulator: SMS, email, chat, social preview + fake delivery status
- [ ] **9.9** Reach analytics feedback: shows impressions/reaches per channel
- [ ] **9.10** Role-based access: Meteorologist (draft), Admin (approve), Viewer (read-only)
- **Success Criteria**: Full workflow from generation to dissemination; audit log shows all actions

### **Phase 10: Reports & Data Export (Day 8)**
- [ ] **10.1** Auto-generated daily bulletin: markdown-like summary, exportable as PDF
- [ ] **10.2** Data explorer: browse all tables (observations, forecasts, advisory, audit log) with filters/search
- [ ] **10.3** About/Methodology page: data description, model explanation, responsible AI statement, synthetic-data disclaimer
- [ ] **10.4** User guide: quick-start, feature walkthrough, FAQ
- **Success Criteria**: PDF exports render cleanly; table browser is fast even with 100k+ posts

### **Phase 11: Polish & Testing (Day 8–9)**
- [ ] **11.1** Dark/light mode toggle (persistent)
- [ ] **11.2** Comprehensive error handling and empty states
- [ ] **11.3** Skeleton loaders during data fetch
- [ ] **11.4** Tooltips with units on all KPIs
- [ ] **11.5** Global header: region selector, date range, language switch, theme toggle, alert bell
- [ ] **11.6** WCAG AA accessibility audit (color contrast, keyboard nav, screen reader)
- [ ] **11.7** Colorblind-safe palette option
- [ ] **11.8** Unit tests for critical paths (ML training, advisory generation, data aggregation)
- [ ] **11.9** Smoke tests: Playwright to visit every page, check for console errors
- [ ] **11.10** Screenshot artifacts for documentation
- **Success Criteria**: All pages accessible, no console errors, tests pass

### **Phase 12: Documentation & Deployment (Day 9)**
- [ ] **12.1** README: setup steps for Windows / macOS / Linux, run commands, troubleshooting
- [ ] **12.2** Architecture diagram (Mermaid): data flow, component interactions
- [ ] **12.3** ER diagram: database schema
- [ ] **12.4** Data flow diagram: simulators → backend → frontend, SSE streams
- [ ] **12.5** Synthetic data methodology: how Tmax, posts, stations are generated
- [ ] **12.6** Assumptions list: grid resolution, post count, station density, model limitations
- [ ] **12.7** Makefile: `make setup`, `make run`, `make test`, `make docs`
- [ ] **12.8** Windows .bat equivalents for setup/run
- **Success Criteria**: A new user can run `make setup && make run` and see the app in browser in < 5 mins

---

## 5. SYNTHETIC DATA SPECIFICATIONS

### **A. Gridded Temperature Dataset**
- **Spatial**: India land-only, ~1° grid (~40×40 cells, lat 8–35½°N, lon 68–97½°E)
- **Temporal**: 10 years of daily max temperature (Tmax)
- **Seasonality**: Winter (Dec–Feb), Pre-monsoon (Mar–May, hottest), Monsoon (Jun–Sep), Post-monsoon (Oct–Nov)
- **Climatology**: Regional baseline Tmax per IMD region, annual cycle with realistic month-to-month variation
- **Heatwaves**: Apr–Jun heatwave events (5–14 days), spatially coherent clusters, some severe (>42°C departure +2–3°C)
- **Trend**: Small warming trend (~0.3°C/decade) to simulate climate change
- **Format**: CSV with columns: timestamp, lat, lon, tmax, tmin, departure_from_normal, imd_region

### **B. AWS Simulator**
- **Stations**: ~30 fake stations across India with invented names, realistic geographic spread
- **Install dates**: Staggered (last 5 years)
- **Live stream** (via SSE): every 5 seconds, new reading with:
  - Temperature, humidity, heat index, wind speed, pressure, battery %, signal strength
  - Correlated with gridded data (±0.5°C noise) + diurnal cycle (~15°C range)
  - Timestamps with realistic latency and occasional gaps
- **Faults** (injected randomly):
  - Offline (no data for 30+ min)
  - Sensor spike (random outlier >±5°C)
  - Low battery (<20%, degrading signal)
  - Communication gap (data every 30 min instead of 5 sec)
  - Sudden recovery (fault clears)
- **Storage**: Readings logged to DB; UI detects and flags anomalies

### **C. Social Media Posts Corpus**
- **Volume**: ~50,000 posts over 5 years
- **Platforms**: Generic labels ("Platform A", "Platform B", "Forum", "Video Comments") – no real brand names
- **Accounts**: Invented handles, no real people or brands (e.g., "@user_42", "@rama_central")
- **Fields**: post_id, timestamp, platform, account_handle, text (English/Hindi/Marathi mix), region, language, sentiment (positive/neutral/negative), emotions (anger, fear, joy, sadness, concern), topic (health, water, power, transport, farming, school/work), engagement (likes, shares, replies), hashtags, flagged_as_misinformation
- **Seasonality**:
  - Low volume in winter / monsoon
  - Volume spikes 1–3 days before/during heatwaves
  - Viral rumor waves (fake cures, false alerts) with realistic spread velocity
  - Distress spikes in regions where alert level lags behind actual heat
- **Languages**: ~60% English, ~25% Hindi, ~15% Marathi (distributed by region)
- **Topics**: Correlate with season (farming in summer, water in post-monsoon, health year-round)
- **Hashtags**: Realistic regional + national trends, misspellings, duplicate tags
- **Misinformation**: ~2–3% of posts flagged; 5–10 major false claims with spread metrics
- **Seed**: Fixed random seed for reproducibility; ~10 sec to generate entire corpus

### **D. Forecast Data**
- **Frequency**: Daily forecasts for day+1 to day+7
- **Model**: Trained XGBoost on historic gridded data
- **Output**: Tmax forecast, uncertainty band (95% prediction interval), heatwave probability, severity class
- **Validation**: Store day+1 forecast from yesterday vs today's actual for accuracy tracking
- **History**: 1 year of forecast-vs-actual pairs for validation charts

### **E. Advisory Templates**
- **Stakeholders**: Citizens, Farmers, Health Agencies, Municipal Corporations, DMA
- **Languages**: English (default), Hindi, Marathi (pre-translated)
- **Format**: Structured fields: severity (Low/Moderate/High/Severe), region, date range, uncertainty, action items
- **Variants**: Full (500 chars), social (280 chars), SMS (160 chars)
- **Example (English, Citizens, High)**: "Heat Alert Level 3 for Karnataka, Sept 15–17. Max temp 40–42°C. Stay hydrated, limit outdoor activity, check on elderly neighbors."
- **Example (Hindi)**: "कर्नाटक के लिए तापमान सतर्कता स्तर 3, सितंबर 15–17। अधिकतम 40–42°C। हाइड्रेटेड रहें..."

---

## 6. DATABASE SCHEMA (SQLite)

### Tables
1. **stations** (id, name, latitude, longitude, region, install_date, status)
2. **observations** (id, station_id, timestamp, temperature, humidity, heat_index, wind_speed, pressure, battery_pct, signal_strength)
3. **gridded_data** (id, timestamp, latitude, longitude, tmax, tmin, departure_from_normal, imd_region)
4. **forecasts** (id, timestamp, region, day_ahead, tmax_mean, tmax_lower, tmax_upper, heatwave_prob, severity_class)
5. **social_posts** (id, timestamp, platform, account_handle, text, region, language, sentiment, emotion, topic, likes, shares, replies, hashtags, is_misinformation, flagged_reason)
6. **advisories** (id, timestamp, region, target_stakeholder, language, severity, date_from, date_to, actions, status: Draft/UnderReview/Approved/Rejected/Disseminated, created_by, updated_by)
7. **approvals** (id, advisory_id, reviewer_id, timestamp, action: Approved/Rejected, comment, reason)
8. **disseminations** (id, advisory_id, channel: SMS/Email/Social/Dashboard, sent_at, delivery_status, impressions, reach, engagement)
9. **audit_log** (id, timestamp, user_id, action, table_name, record_id, old_value, new_value, reason)
10. **model_runs** (id, timestamp, model_type: Forecast/HeatwaveClassifier/Hotspot, version, metrics_json, feature_importance_json, status: Success/Failed)
11. **users** (id, email, username, password_hash, role: Meteorologist/Admin/Viewer, created_at, last_login)
12. **misinformation_claims** (id, timestamp, claim_text, severity, confidence, region, spread_velocity, corrected_by_advisory_id)

---

## 7. ML MODELS (trained offline, inference at runtime)

### Model 1: Tmax Forecaster (XGBoost)
- **Input**: Historical Tmax, seasonality, trend, region, day-of-year
- **Output**: Day+1 to Day+7 point forecast + 95% prediction interval
- **CV Metric**: RMSE ~2–3°C, MAE ~1.5–2°C
- **Deployment**: Load trained model, run inference in `/predict` endpoint

### Model 2: Heatwave Classifier (SVM or Random Forest)
- **Input**: Tmax, departure from normal, duration, spatial extent
- **Output**: Class (Normal / Heatwave / Severe Heatwave)
- **Metric**: F1 ~0.85–0.90
- **Deployment**: Used in advisory generation and severity scoring

### Model 3: Hotspot Detector (KMeans)
- **Input**: Station locations + current Tmax + observations
- **Output**: Cluster centroids, spatial density heatmap
- **Use**: Identify regions of highest concentration of heat stress

### Model 4: Probabilistic Warning (HMM or Bayesian)
- **Input**: Forecast, uncertainty, past heatwave events in region
- **Output**: P(heatwave | data) — plain-language probability and confidence
- **Deployment**: Shown on dashboard with explanation

---

## 8. AUTHENTICATION & SECURITY

- **Auth Method**: JWT tokens (local, no third-party service)
- **Storage**: In-memory token cache + SQLite user table
- **Roles**:
  - **Meteorologist**: View all, generate advisories, see model details
  - **Admin**: All + approve advisories, manage users, view audit log
  - **Viewer**: Read-only access to public dashboards (maps, charts, but no advisory generation)
- **Demo Users** (hard-coded in seed, credentials in README):
  - meteorologist@heatwatch.demo / password123
  - admin@heatwatch.demo / admin123
  - viewer@heatwatch.demo / viewer123
- **Security**: Password hashing (bcrypt), CORS headers, rate limiting, input validation, secure headers (HSTS, CSP)
- **No secrets in code**: DB path, JWT secret in `.env.local` (git-ignored)

---

## 9. KEY PAGES & ROUTES

### Frontend Routes (Next.js App Router)
- `/` → Command Center
- `/watch` → Heatwave Watch Dashboard
- `/analytics` → Spatio-Temporal Analytics Explorer
- `/models` → AI Model Center
- `/aws` → AWS Monitoring Network
- `/social` → Social Media Analytics
- `/advisory` → Advisory & Early Warning Studio
- `/reports` → Reports & Data Export
- `/about` → About / Methodology
- `/login` → Login page
- `/404` → Error page

### Backend API Endpoints

**Health & Meta**:
- `GET /health` → {"status": "ok", "version": "1.0", "fake_data_mode": true}
- `GET /openapi.json` → OpenAPI spec

**Auth**:
- `POST /auth/login` → {"access_token", "role"}
- `POST /auth/logout` → ""

**Stations & Observations**:
- `GET /api/stations` → [{id, name, lat, lon, region, status}]
- `GET /api/stations/{id}/latest` → {temperature, humidity, heat_index, ...}
- `GET /api/observations?station_id=X&from=YYYY-MM-DD&to=YYYY-MM-DD` → [{timestamp, temp, ...}]
- `GET /api/stations/coverage/gaps` → {uncovered_polygons, suggested_new_locations}

**Gridded Data & Forecasts**:
- `GET /api/gridded?date=YYYY-MM-DD` → {grid_data: [[lat, lon, tmax], ...]}
- `GET /api/forecasts?region=region_name&days=7` → [{day, tmax_mean, tmax_lower, tmax_upper, heatwave_prob}]
- `POST /api/predict?region=X&lead_days=7` → {forecasts: [...], model_version, uncertainty_explanation}

**Social Media**:
- `GET /api/social/posts?date_from=X&date_to=Y&region=Z` → [{post_id, text, sentiment, topic, ...}]
- `GET /api/social/sentiment/timeline?region=X` → {dates: [...], positive: [...], neutral: [...], negative: [...]}
- `GET /api/social/topics?region=X` → {topic: count}
- `GET /api/social/keywords?top_n=20` → {keyword, frequency, mention_count}
- `GET /api/social/misinformation` → {claims: [...]}
- `POST /api/social/rumor/inject?claim=X` → {rumor_id, injected_at, expected_spread_days}

**Advisories**:
- `POST /api/advisory/generate` → {text, variants: {sms, social, full}, html_preview}
- `POST /api/advisory/draft` → {advisory_id, status: Draft}
- `POST /api/advisory/submit-for-review` → {advisory_id, status: UnderReview}
- `POST /api/advisory/approve/{advisory_id}` → {advisory_id, status: Approved, audit_log_entry}
- `POST /api/advisory/reject/{advisory_id}?reason=X` → {advisory_id, status: Rejected}
- `POST /api/advisory/disseminate/{advisory_id}?channels=sms,email,social` → {dissemination_id, status, expected_reach}
- `GET /api/advisory/reach/{advisory_id}` → {impressions, reach, engagement, by_stakeholder}

**ML & Models**:
- `GET /api/models/current` → {model_type, version, trained_at, metrics}
- `POST /api/models/retrain` → {job_id, status: InProgress} → SSE stream progress
- `GET /api/models/{model_type}/validation` → {forecast_vs_actual: [...], residuals: [...], metrics: {...}}
- `GET /api/models/{model_type}/feature-importance` → {features: [{name, importance_score}]}

**Reports**:
- `GET /api/reports/daily-bulletin?date=YYYY-MM-DD` → {markdown_content}
- `GET /api/reports/daily-bulletin/pdf?date=YYYY-MM-DD` → PDF binary
- `GET /api/data/table/{table_name}?limit=1000&offset=0` →rows

**Real-Time Streams (Server-Sent Events)**:
- `GET /stream/stations` → SSE: {type: "station_update", data: {station_id, temperature, ...}}
- `GET /stream/social` → SSE: {type: "new_post", data: {post_id, text, sentiment, topic}}
- `GET /stream/alert` → SSE: {type: "alert", data: {region, severity, message}} on severity change

---

## 10. SUCCESS CRITERIA

### Technical
- [ ] App runs locally after `make setup && make run`
- [ ] All 8 pages load without console errors
- [ ] Real-time data flows via SSE (stations, social posts, alerts)
- [ ] ML models train in <5 min; inference <500 ms
- [ ] Database populates with ~50k posts, 10 yrs gridded data, 1 yr AWS data
- [ ] OpenAPI docs complete and functional
- [ ] Unit + smoke tests pass
- [ ] Dark/light mode toggles without issues
- [ ] Responsive on mobile + tablet + desktop

### UX
- [ ] All charts render with real data (not mock)
- [ ] Color scheme follows IMD alert legend (Green/Yellow/Orange/Red)
- [ ] Every page has skeleton loader and empty state
- [ ] Tooltips display units and explanations
- [ ] Advisory approval workflow is intuitive (Draft → Approved → Disseminated)
- [ ] Social analytics filters work end-to-end
- [ ] Export (PNG, CSV, PDF) works for all charts
- [ ] Keyboard navigation compliant (Tab, Enter, Esc)
- [ ] Color-blind palette option tested

### Data
- [ ] 10-year Tmax history with realistic seasonality and heatwaves
- [ ] ~30 AWS stations with realistic diurnal cycles and faults
- [ ] ~50k social posts with realistic volume, sentiment, topics, misinformation
- [ ] 1-year forecast history with uncertainty bands
- [ ] Regional advisory templates translated to English, Hindi, Marathi
- [ ] Audit log captures all user actions

### Documentation
- [ ] README with setup and run commands (Windows, macOS, Linux)
- [ ] Architecture, ER, and data flow diagrams
- [ ] Synthetic data methodology explained
- [ ] User guide with screenshots
- [ ] Assumptions list at the end
- [ ] ~15 page screenshots (one per major feature)

---

## 11. DEPENDENCIES & SETUP CHECKLIST

### Python Dependencies (backend)
- `fastapi`, `uvicorn` → API server
- `sqlalchemy`, `sqlite3` → Database
- `pydantic` → Request validation
- `numpy`, `pandas` → Data processing
- `scikit-learn`, `xgboost` → ML models
- `python-jose`, `bcrypt` → JWT auth
- `vaderSentiment` → NLP sentiment
- `jinja2` → Template rendering
- `numpy`, `scipy` → Statistics
- `pytest`, `httpx` → Testing
- `python-dateutil`, `pytz` → Datetime utilities
- `reportlab` → PDF generation (optional, can use html2pdf service)

### Node.js Dependencies (frontend)
- `next`, `react`, `react-dom` → Framework
- `typescript` → Type safety
- `tailwindcss`, `shadcn/ui` → Styling
- `echarts`, `echarts-for-react` → Charts
- `leaflet`, `maplibre-gl` → Maps
- `axios` → HTTP client
- `zustand` → State management
- `date-fns` → Date utilities
- `next-themes` → Dark mode
- `react-hot-toast` → Notifications
- `playwright` → Browser testing

### System Dependencies
- Python 3.10+
- Node.js 18+
- SQLite3 (usually bundled)
- Make (optional, for Makefile shortcuts)

---

## 12. ASSUMPTIONS & OPEN QUESTIONS

### Assumptions Made (to be validated with user)
1. **Grid Resolution**: Using 1°×1° grid (~40×40 cells) for speed; can increase to 0.5° if needed
2. **Post Count**: 50,000 posts over 5 years; scales as O(n) but still queryable
3. **Station Count**: ~30 fake AWS stations sufficient for demonstration; real systems have ~500+
4. **Forecast Lead Time**: Focus on day+1 to day+7; beyond day+7 uncertainty too high
5. **Model Training**: XGBoost trained on 10-year history; retraining via UI uses all available data
6. **Language Translations**: Pre-written templates in English, Hindi, Marathi; not dynamically translated
7. **PDF Export**: Using Python's `reportlab`; if unavailable, fallback to markdown export
8. **Ollama Integration**: Advisory generation defaults to templates; Ollama optional, tested at runtime
9. **Offline Map Tiles**: Using GeoJSON vector basemap only; no online tile layer to ensure offline capability
10. **Social Media Platforms**: Generic labels ("Platform A/B", "Forum", "Comments") to avoid brand/account violations
11. **Performance Target**: Dashboard interactive rendering <2 sec; chart updates <500 ms
12. **Auth Persistence**: Tokens expire after 24 hrs; session stored in browser localStorage
13. **Fake Account Names**: All handles invented (e.g., @user_42_heat) with no resemblance to real accounts

### Questions to Clarify (if blocked)
- Should advisory approval require specific numeric thresholds (e.g., RMSE < 2.5 to auto-approve)?
- Should the social media module include a chatbot for answering heat-health FAQs?
- Should model retraining use only the last N days or the entire 10-year history?
- Is a Makefile sufficient or prefer npm/pip scripts?
- Should the app support exporting raw dataset (gridded Tmax, posts, stations) as CSVs?

---

## 13. BUILD ARTIFACTS TO DELIVER

1. ✅ **This Implementation Plan** (IMPLEMENTATION_PLAN.md)
2. **Frontend**: Complete Next.js app with 8 pages, real-time charts, fully styled
3. **Backend**: FastAPI with all endpoints, ML models, simulators, SSE streams
4. **Database**: SQLite with 12 tables, populated with 10-year synthetic data
5. **ML Models**: Trained XGBoost, classifier, hotspot detector, saved as `.pkl` files
6. **README.md**: Setup + run commands for all platforms, troubleshooting guide
7. **Architecture Docs**: ARCHITECTURE.md, ER_DIAGRAM.md, DATA_FLOW.md, SYNTHETIC_DATA.md
8. **Screenshots**: ~15 full-page screenshots showing all features
9. **Tests**: Unit tests (ML, core services), smoke tests (all pages), passing locally
10. **User Guide**: USER_GUIDE.md with feature walkthrough and FAQs

---

## 14. TIMELINE ESTIMATE

| Phase | Tasks | Duration | Cumulative |
|-------|-------|----------|------------|
| 1 | Foundation (init, DB, data gen) | 1 day | 1 day |
| 2 | Backend + ML | 1.5 days | 2.5 days |
| 3–4 | Watch Dashboard + Command Center | 1 day | 3.5 days |
| 5 | Analytics Explorer | 0.5 days | 4 days |
| 6 | Model Center | 0.5 days | 4.5 days |
| 7 | AWS Network | 0.75 days | 5.25 days |
| 8 | Social Analytics (MAJOR) | 1.25 days | 6.5 days |
| 9 | Advisory Studio | 0.75 days | 7.25 days |
| 10 | Reports + Data Export | 0.5 days | 7.75 days |
| 11 | Polish + Testing | 0.75 days | 8.5 days |
| 12 | Docs + Final Deploy | 0.5 days | 9 days |

**Target Completion**: ~9 working days of continuous, autonomous work.

---

## 15. NEXT STEPS

1. ✅ **Approve Implementation Plan** (this document)
2. **Initialize Project** (Phase 1.1): Create folder structure, init Git, Next.js scaffold, FastAPI scaffold
3. **Run sequentially** through Phases 1–12, with browser testing after each major module
4. **Collect artifacts** and compile README + screenshots
5. **Final handoff**: Working app, all docs, ~15 screenshots, verified to run locally on macOS/Windows/Linux

---

**Prepared by**: AI Engineer  
**Created**: 2026-09-29  
**Status**: Ready for Build  
**Autonomy Mode**: ON (proceeding unless blocked)

