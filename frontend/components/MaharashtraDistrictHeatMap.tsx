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
  source?: string;
  is_fallback?: boolean;
  success?: boolean;
};

type DistrictWeatherResponse = {
  districts: DistrictWeather[];
  failed_districts?: { district: string; error: string }[];
  source?: string;
  is_fallback?: boolean;
  has_fallback?: boolean;
};

type HeatwaveDistrictScreening = {
  district: string;
  region_type: 'coastal' | 'plains';
  tmax_c: number | null;
  normal_tmax_c: number | null;
  departure_c: number | null;
  classification: string;
  observation_source: string;
  baseline_source: string | null;
  is_provisional: boolean;
  is_fallback: boolean;
};

type HeatwaveDistrictResponse = {
  indicator_name: string;
  screening_disclaimer: string;
  baseline_source: string | null;
  is_provisional: boolean;
  official_imd_normal: boolean;
  districts: HeatwaveDistrictScreening[];
};

type LoadStatus = 'loading' | 'ready' | 'empty' | 'error';
type MapMode = 'temperature' | 'heatwave';

const CATEGORY_COLORS: Record<string, string> = {
  Cool: '#4e7bb0',
  Moderate: '#4f9b78',
  Hot: '#e69538',
  'Very Hot': '#d9584f',
  'No Data': '#dfe6eb',
};

const HEATWAVE_COLORS: Record<string, string> = {
  Normal: '#4f9b78',
  'Screening Watch (Day 1)': '#e69538',
  'Heatwave Screening': '#d9584f',
  'Severe Heatwave Screening': '#991b1b',
  'Insufficient Data': '#94a3b8',
  'Excluded (Fallback Data)': '#64748b',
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

function createPopupContent(name: string, weather?: DistrictWeather, heatwave?: HeatwaveDistrictScreening) {
  const wrapper = document.createElement('div');
  wrapper.style.minWidth = '240px';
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
    ['Current Temp (2m)', `${weather.temperature.toFixed(1)} °C`],
    ['Apparent temperature', `${weather.apparent_temperature.toFixed(1)} °C`],
    ['Humidity', `${weather.humidity}%`],
    ['Wind speed', `${weather.wind_speed.toFixed(1)} km/h`],
    ['Pressure', `${weather.pressure.toFixed(1)} hPa`],
    ['Timestamp', new Date(weather.timestamp).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata' })],
    ['Temp Category', weather.category || getTemperatureCategory(weather.temperature)],
  ];

  if (heatwave) {
    rows.push(
      ['Daily Tmax (Screening)', heatwave.tmax_c !== null ? `${heatwave.tmax_c.toFixed(1)} °C` : 'Unavailable'],
      ['Historical Normal Tmax', heatwave.normal_tmax_c !== null ? `${heatwave.normal_tmax_c.toFixed(1)} °C` : 'Unavailable'],
      ['Departure from Normal', heatwave.departure_c !== null ? `${heatwave.departure_c >= 0 ? '+' : ''}${heatwave.departure_c.toFixed(1)} °C` : 'Unavailable'],
      ['Screening Category', heatwave.classification],
      ['Region Type', heatwave.region_type === 'coastal' ? 'Coastal (>=37°C)' : 'Plains (>=40°C)'],
      ['Observation Source', heatwave.is_fallback ? 'Synthetic fallback (Open-Meteo unavailable)' : heatwave.observation_source],
      ['Baseline Source', heatwave.baseline_source ? 'Open-Meteo Archive (1991-2020, Provisional)' : 'None loaded'],
    );
  } else {
    rows.push(
      ['Observation Source', weather.is_fallback ? 'Synthetic fallback (Open-Meteo unavailable)' : 'Open-Meteo live model'],
    );
  }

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
  const [mapMode, setMapMode] = useState<MapMode>('temperature');
  const [matchCount, setMatchCount] = useState(0);
  const [unavailableCount, setUnavailableCount] = useState(0);
  const [fallbackCount, setFallbackCount] = useState(0);
  const [screeningDisclaimer, setScreeningDisclaimer] = useState<string>('');

  useEffect(() => {
    const element = mapElement.current;
    if (!element) return;

    const controller = new AbortController();
    let cancelled = false;
    let map: LeafletMap | undefined;

    async function loadDistrictMap(targetElement: HTMLDivElement) {
      try {
        const leaflet = await import('leaflet');
        const [districtResponse, mapResponse, heatwaveResponse] = await Promise.all([
          fetch(`${API}/weather/districts`, { signal: controller.signal }),
          fetch('/geo/maharashtra-districts.geojson', { signal: controller.signal }),
          fetch(`${API}/api/heatwave/districts`, { signal: controller.signal }).catch(() => null),
        ]);

        if (!districtResponse.ok || !mapResponse.ok) {
          throw new Error('District map data request failed');
        }

        const weatherData = (await districtResponse.json()) as DistrictWeatherResponse;
        const districtGeojson = (await mapResponse.json()) as GeoJsonObject;
        const heatwaveData = heatwaveResponse && heatwaveResponse.ok
          ? ((await heatwaveResponse.json()) as HeatwaveDistrictResponse)
          : null;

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

        const heatwaveByDistrict = new Map<string, HeatwaveDistrictScreening>();
        if (heatwaveData?.districts) {
          setScreeningDisclaimer(heatwaveData.screening_disclaimer || '');
          heatwaveData.districts.forEach((entry) => {
            const normalized = normalizeDistrictName(entry.district);
            if (normalized) {
              heatwaveByDistrict.set(normalized, entry);
            }
          });
        }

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
            const heatwave = heatwaveByDistrict.get(districtName);

            let fillColor = CATEGORY_COLORS['No Data'];
            if (mapMode === 'heatwave' && heatwave) {
              fillColor = HEATWAVE_COLORS[heatwave.classification] || HEATWAVE_COLORS['No Data'];
            } else if (weather) {
              if (weather.is_fallback) {
                fillColor = '#64748b';
              } else {
                const category = weather.category || getTemperatureCategory(weather.temperature);
                fillColor = CATEGORY_COLORS[category] || CATEGORY_COLORS['No Data'];
              }
            }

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
            const heatwave = heatwaveByDistrict.get(districtName);
            const depText = heatwave && heatwave.departure_c !== null
              ? ` · Tmax ${heatwave.tmax_c !== null ? heatwave.tmax_c.toFixed(1) : '?'}°C (${heatwave.departure_c >= 0 ? '+' : ''}${heatwave.departure_c.toFixed(1)}°C · ${heatwave.classification})`
              : '';
            const label = weather ? `${districtName}: ${weather.temperature.toFixed(1)}°C${depText}` : `${districtName}: Weather data unavailable`;

            layer.bindTooltip(label, { direction: 'top', sticky: true, opacity: 0.95 });
            layer.bindPopup(createPopupContent(districtName, weather, heatwave), { closeButton: true, minWidth: 240 });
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
        setFallbackCount(weatherData.districts.filter((d) => d.is_fallback).length);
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
  }, [mapMode]);

  return (
    <section className="maharashtra-map-card" aria-label="Maharashtra district temperature map">
      <header className="maharashtra-map-header">
        <div>
          <span className="section-kicker">DISTRICT WEATHER &amp; HEATWAVE SCREENING</span>
          <h3>Maharashtra District Heat Map</h3>
          <p>
            {mapMode === 'heatwave'
              ? 'District Heatwave Screening Indicator (IMD-criteria-based) · Provisional 1991–2020 Open-Meteo baseline'
              : 'Current weather — Open-Meteo (with provisional 1991–2020 departure in popup)'}
          </p>
        </div>
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
          <div
            role="group"
            aria-label="Map display mode"
            style={{
              display: 'inline-flex',
              background: '#e2e8f0',
              padding: '3px',
              borderRadius: '8px',
              gap: '2px',
            }}
          >
            <button
              type="button"
              aria-pressed={mapMode === 'temperature'}
              style={{
                cursor: 'pointer',
                padding: '5px 10px',
                fontSize: '12px',
                fontWeight: 600,
                borderRadius: '6px',
                border: 'none',
                background: mapMode === 'temperature' ? '#12202d' : 'transparent',
                color: mapMode === 'temperature' ? '#ffffff' : '#334155',
              }}
              onClick={() => setMapMode('temperature')}
            >
              Live Temperature
            </button>
            <button
              type="button"
              aria-pressed={mapMode === 'heatwave'}
              style={{
                cursor: 'pointer',
                padding: '5px 10px',
                fontSize: '12px',
                fontWeight: 600,
                borderRadius: '6px',
                border: 'none',
                background: mapMode === 'heatwave' ? '#991b1b' : 'transparent',
                color: mapMode === 'heatwave' ? '#ffffff' : '#334155',
              }}
              onClick={() => setMapMode('heatwave')}
            >
              Heatwave Screening (Provisional)
            </button>
          </div>
          {status === 'ready' && (
            <span className="maharashtra-map-count">
              {fallbackCount > 0
                ? `${matchCount} districts (${Math.max(matchCount - fallbackCount, 0)} live, ${fallbackCount} fallback)`
                : `${matchCount} of 36 districts live`}
            </span>
          )}
        </div>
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
        <aside className="maharashtra-map-legend" aria-label="Map categories">
          <strong>{mapMode === 'heatwave' ? 'Heatwave Screening' : 'Temperature'}</strong>
          {(mapMode === 'heatwave'
            ? [
                ['#4f9b78', 'Normal', 'No threshold met'],
                ['#e69538', 'Day 1', 'Watch'],
                ['#d9584f', 'Screening', 'Heatwave'],
                ['#991b1b', 'Severe', 'Severe'],
                ['#94a3b8', 'Missing', 'Insufficient'],
                ['#64748b', 'Excluded', 'Fallback'],
              ]
            : [
                ['#4e7bb0', '< 25°C', 'Cool'],
                ['#4f9b78', '25–30°C', 'Moderate'],
                ['#e69538', '30–35°C', 'Hot'],
                ['#d9584f', '> 35°C', 'Very Hot'],
                ...(fallbackCount > 0 ? [['#64748b', 'Fallback', 'Synthetic fallback']] : []),
                ['#dfe6eb', 'No data', 'No data'],
              ]
          ).map(([color, range, label]) => (
            <span key={label}>
              <i style={{ backgroundColor: color }} />
              <b>{range}</b> {label}
            </span>
          ))}
        </aside>
      </div>
      <footer className="maharashtra-map-attribution">
        Live weather: Open-Meteo numerical weather-model data (representative coordinate per district).
        {screeningDisclaimer ? ` ${screeningDisclaimer}` : ''}
      </footer>
      {status === 'ready' && unavailableCount > 0 && (
        <div className="maharashtra-map-notice">{unavailableCount} district{unavailableCount === 1 ? '' : 's'} have no weather data.</div>
      )}
      {status === 'ready' && fallbackCount > 0 && (
        <div className="maharashtra-map-notice">
          Open-Meteo was unreachable for {fallbackCount} district{fallbackCount === 1 ? '' : 's'}; displaying synthetic fallback values (not live observations).
        </div>
      )}
    </section>
  );
}
