'use client';

import { useEffect, useRef, useState } from 'react';
import type { GeoJsonObject } from 'geojson';
import type { Map as LeafletMap } from 'leaflet';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type WeatherLocation = {
  name: string;
  latitude: number;
  longitude: number;
  timestamp: string;
  temperature: number;
  apparent_temperature: number;
  humidity: number;
  wind_speed: number;
  pressure: number;
  source?: string;
  is_fallback?: boolean;
  success?: boolean;
};

type WeatherResponse = {
  locations: WeatherLocation[];
  failed_locations: { name: string; error: string }[];
  source?: string;
  is_fallback?: boolean;
  has_fallback?: boolean;
};

type LoadStatus = 'loading' | 'ready' | 'empty' | 'error';

function temperatureStyle(temperature: number) {
  if (temperature < 25) return { label: 'Cool', color: '#4e7bb0', radius: 8 };
  if (temperature < 30) return { label: 'Moderate', color: '#4f9b78', radius: 9 };
  if (temperature < 35) return { label: 'Hot', color: '#e69538', radius: 10 };
  return { label: 'Very hot', color: '#d9584f', radius: 12 };
}

function createWeatherPopup(location: WeatherLocation) {
  const popup = document.createElement('div');
  popup.className = 'weather-popup';

  const title = document.createElement('strong');
  title.textContent = location.name;
  popup.appendChild(title);

  const values: [string, string][] = [
    ['Temperature', `${location.temperature.toFixed(1)} °C`],
    ['Feels like', `${location.apparent_temperature.toFixed(1)} °C`],
    ['Humidity', `${location.humidity}%`],
    ['Wind', `${location.wind_speed.toFixed(1)} km/h`],
    ['Updated', `${location.timestamp.replace('T', ' ')} IST`],
    ['Source', location.is_fallback ? 'Synthetic fallback (Open-Meteo unavailable)' : 'Open-Meteo live model'],
  ];

  values.forEach(([label, value]) => {
    const row = document.createElement('div');
    const name = document.createElement('span');
    const reading = document.createElement('b');
    name.textContent = label;
    reading.textContent = value;
    row.append(name, reading);
    popup.appendChild(row);
  });

  return popup;
}

export default function MaharashtraWeatherMap() {
  const mapElement = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<LoadStatus>('loading');
  const [failedCount, setFailedCount] = useState(0);

  useEffect(() => {
    const element = mapElement.current;
    if (!element) return;

    const controller = new AbortController();
    let cancelled = false;
    let map: LeafletMap | undefined;

    async function loadMap(targetElement: HTMLDivElement) {
      try {
        const leaflet = await import('leaflet');
        const [weatherResponse, boundaryResponse] = await Promise.all([
          fetch(`${API}/weather/maharashtra`, { signal: controller.signal }),
          fetch('/geo/maharashtra.geojson', { signal: controller.signal }),
        ]);

        if (!weatherResponse.ok || !boundaryResponse.ok) {
          throw new Error('Map data request failed');
        }

        const weather = (await weatherResponse.json()) as WeatherResponse;
        const boundary = (await boundaryResponse.json()) as GeoJsonObject;
        if (!Array.isArray(weather.locations)) {
          throw new Error('Weather response is invalid');
        }
        if (cancelled) return;

        const leafletMap = leaflet.map(targetElement, { scrollWheelZoom: false, zoomControl: true });
        map = leafletMap;
        leaflet
          .tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            maxZoom: 18,
          })
          .addTo(leafletMap);

        const boundaryLayer = leaflet
          .geoJSON(boundary, {
            style: {
              color: '#147f73',
              weight: 3,
              opacity: 0.95,
              fillColor: '#a8d9c7',
              fillOpacity: 0.34,
            },
          })
          .addTo(leafletMap);
        const bounds = boundaryLayer.getBounds();
        if (bounds.isValid()) leafletMap.fitBounds(bounds, { padding: [28, 28] });

        weather.locations.forEach((location) => {
          const markerStyle = temperatureStyle(location.temperature);
          leaflet
            .circleMarker([location.latitude, location.longitude], {
              radius: markerStyle.radius,
              color: '#ffffff',
              weight: 2,
              fillColor: markerStyle.color,
              fillOpacity: 0.95,
            })
            .bindPopup(createWeatherPopup(location), { minWidth: 205 })
            .addTo(leafletMap);
        });

        setFailedCount(weather.failed_locations?.length ?? 0);
        setStatus(weather.locations.length ? 'ready' : 'empty');
      } catch {
        if (!cancelled) setStatus('error');
      }
    }

    void loadMap(element);
    return () => {
      cancelled = true;
      controller.abort();
      map?.remove();
    };
  }, []);

  return (
    <section className="maharashtra-map-card" aria-label="Maharashtra current weather map">
      <header className="maharashtra-map-header">
        <div>
          <span className="section-kicker">MAHARASHTRA / WEATHER LOCATIONS</span>
          <h3>Current weather — Open-Meteo</h3>
          <p>Current weather-model data across configured Maharashtra locations.</p>
        </div>
        {status === 'ready' && (
          <span className="maharashtra-map-count">
            {failedCount ? `${failedCount} location${failedCount === 1 ? '' : 's'} unavailable` : '8 locations'}
          </span>
        )}
      </header>
      <div className="maharashtra-map-stage">
        <div ref={mapElement} className="maharashtra-leaflet-map" aria-label="Map of Maharashtra with current weather markers" />
        {status !== 'ready' && (
          <div className="maharashtra-map-status" role={status === 'error' ? 'alert' : 'status'}>
            {status === 'loading' && 'Loading weather data...'}
            {status === 'error' && 'Unable to load current weather data.'}
            {status === 'empty' && 'No weather locations available.'}
          </div>
        )}
        <aside className="maharashtra-map-legend" aria-label="Temperature categories">
          <strong>Temperature</strong>
          {[
            ['#4e7bb0', '< 25°C', 'Cool'],
            ['#4f9b78', '25–30°C', 'Moderate'],
            ['#e69538', '30–35°C', 'Hot'],
            ['#d9584f', '> 35°C', 'Very hot'],
          ].map(([color, range, label]) => (
            <span key={label}>
              <i style={{ backgroundColor: color }} />
              <b>{range}</b> {label}
            </span>
          ))}
        </aside>
      </div>
      <footer className="maharashtra-map-attribution">
        Boundary: geoBoundaries / DataMeet India community and Election Commission of India (CC BY 2.5 IN).
        Map tiles: © OpenStreetMap contributors.
      </footer>
    </section>
  );
}
