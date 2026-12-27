'use client';

import { useEffect, useRef, useState } from 'react';
import type { GeoJsonObject } from 'geojson';
import type { Map as LeafletMap } from 'leaflet';
import type { SpatialQualityMetadata } from '../lib/historicalRainfallApi';
import { QUALITY_STYLE } from './SpatialQualityBadge';

const GEOJSON_TO_CANONICAL: Record<string, string> = {
  Ahmadnagar: 'Ahmednagar',
  Amravati: 'Amaravati',
  Aurangabad: 'Chhatrapati Sambhajinagar',
  Bid: 'Beed',
  Buldana: 'Buldhana',
  Mumbai: 'Mumbai City',
  Osmanabad: 'Dharashiv',
  Raigarh: 'Raigad',
};

function toCanonicalDistrict(dtname: string): string {
  const trimmed = (dtname || '').trim();
  return GEOJSON_TO_CANONICAL[trimmed] || trimmed;
}

export default function HistoricalDistrictMap({
  districts,
  selectedDistrict,
  onSelectDistrict,
}: {
  districts: SpatialQualityMetadata[];
  selectedDistrict: string;
  onSelectDistrict: (district: string) => void;
}) {
  const mapEl = useRef<HTMLDivElement | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');

  useEffect(() => {
    const el = mapEl.current;
    if (!el || !districts.length) return;

    const controller = new AbortController();
    let cancelled = false;
    let map: LeafletMap | undefined;

    const metaByDistrict = new Map(districts.map((d) => [d.district, d]));

    async function initMap(target: HTMLDivElement) {
      try {
        const leaflet = await import('leaflet');
        const res = await fetch('/geo/maharashtra-districts.geojson', { signal: controller.signal });
        if (!res.ok) throw new Error('Unable to load district boundaries');
        const geojson = (await res.json()) as GeoJsonObject;
        if (cancelled) return;

        map = leaflet.map(target, {
          center: [19.4, 76.7],
          zoom: 6,
          minZoom: 5,
          maxZoom: 10,
          scrollWheelZoom: false,
        });

        leaflet
          .tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors',
            maxZoom: 18,
          })
          .addTo(map);

        const layer = leaflet
          .geoJSON(geojson, {
            style: (feature) => {
              const dtname = String((feature?.properties as { dtname?: string })?.dtname || '');
              const canonical = toCanonicalDistrict(dtname);
              const meta = metaByDistrict.get(canonical);
              const flag = meta?.spatial_quality_flag || 'full';
              const isSelected = canonical === selectedDistrict;
              const style = QUALITY_STYLE[flag];
              return {
                fillColor: style.mapColor,
                fillOpacity: isSelected ? 0.78 : 0.45,
                color: isSelected ? '#0f172a' : '#334155',
                weight: isSelected ? 2.5 : 1,
              };
            },
            onEachFeature: (feature, featureLayer) => {
              const dtname = String((feature?.properties as { dtname?: string })?.dtname || '');
              const canonical = toCanonicalDistrict(dtname);
              const meta = metaByDistrict.get(canonical);
              const flagLabel = meta ? QUALITY_STYLE[meta.spatial_quality_flag].label : 'UNKNOWN';
              const covText = meta ? `${meta.spatial_coverage_pct.toFixed(2)}%` : '—';
              featureLayer.bindTooltip(
                `<strong>${canonical}</strong><br/>Quality: ${flagLabel} (${covText})`,
                { sticky: true }
              );
              featureLayer.on('click', () => {
                if (canonical) onSelectDistrict(canonical);
              });
            },
          })
          .addTo(map);

        map.fitBounds(layer.getBounds(), { padding: [12, 12] });
        setStatus('ready');
      } catch (err) {
        if (!cancelled && (err as Error)?.name !== 'AbortError') {
          setStatus('error');
        }
      }
    }

    void initMap(el);
    return () => {
      cancelled = true;
      controller.abort();
      map?.remove();
    };
  }, [districts, selectedDistrict, onSelectDistrict]);

  return (
    <div style={{ display: 'grid', gap: '10px' }}>
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: '12px',
          fontSize: '12px',
          color: '#334155',
          alignItems: 'center',
        }}
      >
        <span style={{ fontWeight: 600 }}>Map Legend (Spatial Quality):</span>
        {(['full', 'high_partial', 'border_partial', 'coastal_grid_proxy'] as const).map((flag) => (
          <span key={flag} style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
            <span
              style={{
                width: '10px',
                height: '10px',
                borderRadius: '2px',
                background: QUALITY_STYLE[flag].mapColor,
                display: 'inline-block',
              }}
            />
            {QUALITY_STYLE[flag].label}
          </span>
        ))}
      </div>
      <div style={{ position: 'relative', height: '320px', borderRadius: '10px', overflow: 'hidden', border: '1px solid #e2e8f0' }}>
        <div ref={mapEl} style={{ height: '100%', width: '100%' }} />
        {status === 'loading' && (
          <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', background: 'rgba(248,250,252,0.85)', fontSize: '13px', color: '#475569' }}>
            Loading Maharashtra district boundaries...
          </div>
        )}
        {status === 'error' && (
          <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', background: '#fef2f2', fontSize: '13px', color: '#991b1b' }}>
            Unable to render district boundary map. Use the district selector above.
          </div>
        )}
      </div>
    </div>
  );
}

