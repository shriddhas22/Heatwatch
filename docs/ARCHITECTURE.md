# HeatWatch India · System Architecture

HeatWatch India is an end-to-end climate intelligence and early-warning decision support system designed for high availability, reproducibility, and local-first execution.

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Data Sources & Ingestion
        OM[Open-Meteo NWP Models<br/>Near-Real-Time Weather]
        IMD[IMD RF25 Gridded<br/>Rainfall & Historical Data]
        TW[Historical Social Media<br/>Archive 72K+ Records]
        SYN[Deterministic Seed Engine<br/>30 Stations / 420 Obs]
    end

    subgraph Backend Core [FastAPI Service · Port 8000]
        CACHE[(5-Min In-Memory TTL Cache<br/>ThreadPoolExecutor)]
        DB[(SQLite Persistent Storage<br/>backend/data/heatwatch.db)]
        
        API_W[Weather Service<br/>/weather/*]
        API_ST[Station & Telemetry API<br/>/stations, /observations]
        API_ADV[Advisory Engine<br/>Jinja2 Multilingual Templates]
        API_SOC[Social NLP Engine<br/>VADER Sentiment & Tokens]
        SSE[SSE Stream Emitters<br/>/stream/stations, /stream/social]
    end

    subgraph Machine Learning & Anomaly Lab
        IF[Isolation Forest<br/>Spatial-Temporal Outliers]
        AE[Deep MLP Autoencoder<br/>Reconstruction Error Loss]
        REG[Next-Day Rainfall Forecaster<br/>Lag Features · MAE 2.64mm]
        RAG[Grounded Climate QA<br/>TF-IDF / BM25 + Groq LLM]
    end

    subgraph Frontend Application [Next.js 14 · Port 3000]
        CC[Command Center & KPI Triage]
        MAP1[Interactive Leaflet Choropleth<br/>36 Maharashtra Districts]
        MAP2[AWS Station Geo-Map<br/>Live Readings & Heat Index]
        LAB[Unsupervised Anomaly Lab<br/>60-Day Timeline & Overlap Matrix]
        ADV[Advisory Studio Console<br/>Draft / Review / Disseminate]
        SOC[Social Sentiment Radar]
        ASSIST[Grounded Climate AI Assistant]
    end

    OM --> CACHE --> API_W
    IMD --> IF & AE & REG
    SYN --> DB --> API_ST & API_ADV
    TW --> API_SOC

    API_W & API_ST & API_ADV & API_SOC & SSE --> Frontend Application
    IF & AE & REG & RAG --> Frontend Application
```

---

## 2. Architectural Layers

### Data Layer
- **Local SQLite DB** (`backend/data/heatwatch.db`): Zero-setup, single-file relational storage managing stations, observations, forecasts, advisories, users, and audit logs.
- **Gridded IMD Rainfall**: Historical NetCDF RF25 dataset covering Maharashtra coordinates across 36 administrative districts.
- **Social Media Corpus**: 72,000+ deduplicated Twitter records analyzing historical heatwave discussions.
- **Live Weather Cache**: Thread-safe in-memory cache with 5-minute TTL reducing upstream latency to <50ms.

### Intelligence & Machine Learning Layer
- **Isolation Forest**: Scikit-Learn tree ensemble identifying anomalous precipitation patterns without ground-truth labels.
- **Deep MLP Autoencoder**: Multi-layer neural network detecting structural anomalies via reconstruction error thresholding.
- **Rainfall Forecaster**: Lagged temporal regressor with cyclical month/day encoders for next-day rain prediction.
- **RAG Knowledge Engine**: Context-grounded retrieval using TF-IDF token matching with fallback to deterministic evidence citations and optional Groq LLM.

### Application & API Layer (FastAPI)
- **Asynchronous REST endpoints** with strict Pydantic validation schemas.
- **Server-Sent Events (SSE)** broadcasting simulated live station telemetry and social activity pulses.
- **PBKDF2 Password Hashing** and stateless signed JWT authentication for role-based access control.

### Presentation Layer (Next.js 14)
- **App Router Architecture** with React Server and Client Components.
- **Executive Dark Operations Theme** (`dashboard.css`) with real-time pulsing indicators and reactive tab navigation.
- **Leaflet & OpenStreetMap** client-rendered geospatial visualizations with district GeoJSON polygon matching.
