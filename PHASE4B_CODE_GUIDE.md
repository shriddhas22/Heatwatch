# Phase 4B: Maharashtra district heat map

## Purpose
This phase adds a district-level temperature map for Maharashtra using the existing backend `/weather/districts` API. The goal is a simple geographic visualization for current district temperatures, without adding population, risk scoring, or new infrastructure.

## GeoJSON and district names
The project already had a state boundary GeoJSON, but that file is only a single Maharashtra outline. The district map uses the local district GeoJSON under `frontend/public/geo/maharashtra-districts.geojson`, which contains 36 district polygons. The property used to match district names is `dtname`.

## API-to-GeoJSON matching
The district weather endpoint returns each district name in the `district` field. The map component normalizes the district names and matches them against the GeoJSON `dtname` values. The mapping layer handles a few known naming differences such as `Mumbai City` to `Mumbai` and `Beed` to `Bid` so the weather records line up with the district polygons.

## Temperature categories
The district polygons are colored by a simple visualization-only temperature band:
- `< 25°C` → Cool
- `25–30°C` → Moderate
- `30–35°C` → Hot
- `> 35°C` → Very Hot

These are display categories only. They are not risk thresholds or medical warnings.

## Missing weather data
If a district does not have a valid weather record, the polygon is shown with a neutral no-data color and the tooltip/popup displays `Weather data unavailable`. The map never invents a temperature for missing values.

## Leaflet map behavior
The district map uses Leaflet in a client-only component, loads the local GeoJSON, overlays the district polygons, colors each district, and attaches hover tooltips and click popups. The map also includes a small temperature legend and loading/error states.

## Data source note
Weather data: Open-Meteo numerical weather-model data. Each district is represented using a representative coordinate.
