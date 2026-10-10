# Phase 4A: Maharashtra district weather backend

## Why this exists
HeatWatch needs district-level weather data before a district view can be plotted on the Maharashtra map. This phase keeps the work backend-only and uses Open-Meteo current conditions as the source of model-based weather values.

## 36 districts
The backend defines 36 district records in `backend/app/services/weather_service.py`. Each entry contains a district name and one representative latitude/longitude point that stands in for a practical weather lookup location in that district.

## Representative coordinates
These are not every point in the district. They are deliberately simple representative coordinates used to fetch a current weather snapshot from Open-Meteo for that district headquarters or nearby reference point.

## Data flow
36 Maharashtra Districts
        ↓
Representative Coordinates
        ↓
Open-Meteo Current Weather
        ↓
FastAPI Weather Service
        ↓
/weather/districts
        ↓
Phase 4B District Heat Map

## Normalization
Each district record is normalized to the same HeatWatch weather conventions already used elsewhere in the project: `district`, `latitude`, `longitude`, `timestamp`, `temperature`, `apparent_temperature`, `humidity`, `wind_speed`, `pressure`, and a visualization `category`.

## API behavior
`GET /weather/districts` iterates through the 36 district entries, reuses the existing `get_current_weather()` helper, and returns the successful records in a `districts` array. If a district lookup fails, it is added to `failed_districts` and the request continues. If all requests fail, the endpoint returns HTTP 502.

## Temperature categories
The `category` field is a visualization helper only:
- `< 25°C` → `Cool`
- `25–30°C` → `Moderate`
- `30–35°C` → `Hot`
- `> 35°C` → `Very Hot`

These are not medical or official warning thresholds.

## Important note
Representative coordinates do not imply every point in a district has exactly the same weather. They are simply a practical backend data point for a district-level overview that will be consumed later in a choropleth-style map.
