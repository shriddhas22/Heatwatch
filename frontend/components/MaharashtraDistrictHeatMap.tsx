'use client';

import { useEffect, useRef, useState } from 'react';
import type { GeoJsonObject } from 'geojson';
import type { Map as LeafletMap } from 'leaflet';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type DistrictWeather = {
  district: string;
  latitude: number;
  longitude: number;
  timestamp: string;
  temperature: number;
  apparent_temperature: number;
  humidity: number;
  wind_speed: number;
  pressure: number;
  category?: string;
};

type DistrictWeatherResponse = {
  districts: DistrictWeather[];
  failed_districts?: { district: string; error: string }[];
};

type LoadStatus = 'loading' | 'ready' | 'empty' | 'error';

const CATEGORY_COLORS: Record<string, string> = {
  Cool: '#4e7bb0',
  Moderate: '#4f9b78',
  Hot: '#e69538',
  'Very Hot': '#d9584f',
  'No Data': '#dfe6eb',
};

const DISTRICT_NAME_ALIASES: Record<string, string> = {
  'Mumbai City': 'Mumbai',
  'Greater Mumbai': 'Mumbai',
  'Beed': 'Bid',
  'BID': 'Bid',
};

function normalizeDistrictName(value: string): string {
  const trimmed = (value || '').trim();
  if (!trimmed) return '';
  const direct = DISTRICT_NAME_ALIASES[trimmed];
  if (direct) return direct;
  return trimmed;
}

function getTemperatureCategory(temperature: number): string {
  if (temperature < 25) return 'Cool';
  if (temperature < 30) return 'Moderate';
  if (temperature < 35) return 'Hot';
  return 'Very Hot';
}

function createPopupContent(name: string, weather?: DistrictWeather) {
  const wrapper = document.createElement('div');
  wrapper.style.minWidth = '220px';
  wrapper.style.fontFamily = 'Manrope, sans-serif';

  const heading = document.createElement('div');
  heading.style.fontWeight = '700';
  heading.style.marginBottom = '8px';
  heading.style.color = '#12202d';
  heading.textContent = name;
  wrapper.appendChild(heading);

  if (!weather) {
    const unavailable = document.createElement('div');
    unavailable.style.color = '#60727d';
    unavailable.textContent = 'Weather data unavailable';
    wrapper.appendChild(unavailable);
    return wrapper;
  }

  const rows: Array<[string, string]> = [
    ['Temperature', `${weather.temperature.toFixed(1)} °C`],
    ['Apparent temperature', `${weather.apparent_temperature.toFixed(1)} °C`],
    ['Humidity', `${weather.humidity}%`],
    ['Wind speed', `${weather.wind_speed.toFixed(1)} km/h`],
    ['Pressure', `${weather.pressure.toFixed(1)} hPa`],
    ['Timestamp', new Date(weather.timestamp).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })],
    ['Category', weather.category || getTemperatureCategory(weather.temperature)],
  ];

  rows.forEach(([label, value]) => {
    const row = document.createElement('div');
    row.style.display = 'flex';
    row.style.justifyContent = 'space-between';
    row.style.gap = '12px';
    row.style.marginBottom = '5px';
    row.style.fontSize = '12px';
    row.style.color = '#33515d';

    const key = document.createElement('span');
    key.textContent = label;
    const val = document.createElement('strong');
    val.textContent = value;
    val.style.color = '#12202d';

    row.appendChild(key);
    row.appendChild(val);
    wrapper.appendChild(row);
  });

  return wrapper;
}

export default function MaharashtraDistrictHeatMap() {
  const mapElement = useRef<HTMLDivElement>(null);
  const [status, setStatus] = useState<LoadStatus>('loading');
  const [matchCount, setMatchCount] = useState(0);
  const [unavailableCount, setUnavailableCount] = useState(0);

  useEffect(() => {
    const element = mapElement.current;
    if (!element) return;

    const controller = new AbortController();
    let cancelled = false;
    let map: LeafletMap | undefined;

    async function loadDistrictMap(targetElement: HTMLDivElement) {
      try {
        const leaflet = await import('leaflet');
        const [districtResponse, mapResponse] = await Promise.all([
          fetch(`${API}/weather/districts`, { signal: controller.signal }),
          fetch('/geo/maharashtra-districts.geojson', { signal: controller.signal }),
        ]);

        if (!districtResponse.ok || !mapResponse.ok) {
          throw new Error('District map data request failed');
        }

        const weatherData = (await districtResponse.json()) as DistrictWeatherResponse;
        const districtGeojson = (await mapResponse.json()) as GeoJsonObject;

        if (!Array.isArray(weatherData.districts) || !districtGeojson) {
          throw new Error('District weather data is invalid');
        }

        if (cancelled) return;

        const weatherByDistrict = new Map<string, DistrictWeather>();
        weatherData.districts.forEach((entry) => {
          const normalized = normalizeDistrictName(entry.district);
          if (normalized) {
            weatherByDistrict.set(normalized, entry);
          }
        });

        const leafletMap = leaflet.map(targetElement, { scrollWheelZoom: false, zoomControl: true });
        map = leafletMap;
        leaflet
          .tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
            maxZoom: 18,
          })
          .addTo(leafletMap);

        const districtLayer = (leaflet as any).geoJSON(districtGeojson, {
          style: (feature: any) => {
            const value = feature?.properties?.dtname || feature?.properties?.DISTRICT || feature?.properties?.name || '';
            const districtName = normalizeDistrictName(value);
            const weather = weatherByDistrict.get(districtName);
            const category = weather ? (weather.category || getTemperatureCategory(weather.temperature)) : 'No Data';
            const fillColor = weather ? CATEGORY_COLORS[category] || CATEGORY_COLORS['No Data'] : CATEGORY_COLORS['No Data'];

            return {
              color: '#ffffff',
              weight: 1.4,
              opacity: 0.9,
              fillColor,
              fillOpacity: weather ? 0.82 : 0.45,
            };
          },
          onEachFeature: (feature: any, layer: any) => {
            const districtName = normalizeDistrictName(feature?.properties?.dtname || feature?.properties?.DISTRICT || feature?.properties?.name || '');
            const weather = weatherByDistrict.get(districtName);
            const label = weather ? `${districtName}: ${weather.temperature.toFixed(1)}°C` : `${districtName}: Weather data unavailable`;

            layer.bindTooltip(label, { direction: 'top', sticky: true, opacity: 0.95 });
            layer.bindPopup(createPopupContent(districtName, weather), { closeButton: true, minWidth: 220 });
          },
        }).addTo(leafletMap);

        const bounds = districtLayer.getBounds();
        if (bounds && bounds.isValid()) {
          leafletMap.fitBounds(bounds, { padding: [18, 18] });
        }

        const totalDistricts = ((districtGeojson as any)?.features ?? []).length;
        const uniqueMatches = new Set(
          weatherData.districts.map((district) => normalizeDistrictName(district.district))
        );

        setMatchCount(Math.min(uniqueMatches.size, totalDistricts));
        setUnavailableCount(Math.max(totalDistricts - uniqueMatches.size, 0));
        setStatus(weatherData.districts.length ? 'ready' : 'empty');

        if ((weatherData.failed_districts?.length ?? 0) && weatherData.districts.length === 0) {
          setStatus('error');
        }
      } catch {
        if (!cancelled) setStatus('error');
      }
    }

    void loadDistrictMap(element);

    return () => {
      cancelled = true;
      controller.abort();
      map?.remove();
    };
  }, []);

  return (
    <section className="maharashtra-map-card" aria-label="Maharashtra district temperature map">
      <header className="maharashtra-map-header">
        <div>
          <span className="section-kicker">DISTRICT WEATHER</span>
          <h3>Maharashtra District Heat Map</h3>
          <p>Current weather — Open-Meteo</p>
        </div>
        {status === 'ready' && (
          <span className="maharashtra-map-count">
            {matchCount} of 36 districts matched
          </span>
        )}
      </header>
      <div className="maharashtra-map-stage">
        <div ref={mapElement} className="maharashtra-leaflet-map" aria-label="Map of Maharashtra district temperatures" />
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
            ['#d9584f', '> 35°C', 'Very Hot'],
            ['#dfe6eb', 'No data', 'No data'],
          ].map(([color, range, label]) => (
            <span key={label}>
              <i style={{ backgroundColor: color }} />
              <b>{range}</b> {label}
            </span>
          ))}
        </aside>
      </div>
      <footer className="maharashtra-map-attribution">
        Weather data: Open-Meteo numerical weather-model data. Each district is represented using a representative coordinate.
      </footer>
      {status === 'ready' && unavailableCount > 0 && (
        <div className="maharashtra-map-notice">{unavailableCount} district{unavailableCount === 1 ? '' : 's'} have no weather data.</div>
      )}
    </section>
  );
}
