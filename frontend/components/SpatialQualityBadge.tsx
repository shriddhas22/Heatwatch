'use client';

import React from 'react';
import { AlertTriangle, CheckCircle2, Info } from 'lucide-react';
import type { SpatialQualityFlag, SpatialQualityMetadata } from '../lib/historicalRainfallApi';

export const QUALITY_STYLE: Record<
  SpatialQualityFlag,
  { label: string; bg: string; color: string; border: string; mapColor: string }
> = {
  full: {
    label: 'FULL',
    bg: '#ecfdf5',
    color: '#065f46',
    border: '#a7f3d0',
    mapColor: '#10b981',
  },
  high_partial: {
    label: 'HIGH PARTIAL',
    bg: '#eff6ff',
    color: '#1e40af',
    border: '#bfdbfe',
    mapColor: '#3b82f6',
  },
  border_partial: {
    label: 'BORDER PARTIAL',
    bg: '#fffbeb',
    color: '#92400e',
    border: '#fde68a',
    mapColor: '#f59e0b',
  },
  coastal_grid_proxy: {
    label: 'COASTAL GRID PROXY',
    bg: '#fef2f2',
    color: '#991b1b',
    border: '#fecaca',
    mapColor: '#ef4444',
  },
};

export function SpatialQualityBadge({
  flag,
  coveragePct,
}: {
  flag: SpatialQualityFlag;
  coveragePct?: number;
}) {
  const style = QUALITY_STYLE[flag] || QUALITY_STYLE.full;
  return (
    <span
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '6px',
        padding: '3px 10px',
        borderRadius: '999px',
        fontSize: '11px',
        fontWeight: 700,
        letterSpacing: '0.03em',
        background: style.bg,
        color: style.color,
        border: `1px solid ${style.border}`,
      }}
    >
      {flag === 'coastal_grid_proxy' || flag === 'border_partial' ? (
        <AlertTriangle size={12} />
      ) : (
        <CheckCircle2 size={12} />
      )}
      {style.label}
      {typeof coveragePct === 'number' ? ` · ${coveragePct.toFixed(2)}%` : ''}
    </span>
  );
}

export function SpatialQualityCallout({ quality }: { quality: SpatialQualityMetadata }) {
  const isProxy = quality.spatial_quality_flag === 'coastal_grid_proxy';
  const isBorderPartial = quality.spatial_quality_flag === 'border_partial';
  const style = QUALITY_STYLE[quality.spatial_quality_flag] || QUALITY_STYLE.full;

  return (
    <div
      role="status"
      style={{
        background: style.bg,
        border: `1px solid ${style.border}`,
        borderRadius: '10px',
        padding: '12px 16px',
        color: style.color,
        fontSize: '13px',
        display: 'flex',
        flexDirection: 'column',
        gap: '4px',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
        {isProxy || isBorderPartial ? <AlertTriangle size={16} /> : <Info size={16} />}
        <strong>
          {quality.district}: {style.label} ({quality.spatial_coverage_pct.toFixed(2)}% coverage ·{' '}
          {quality.grid_cells_intersected} RF25 grid{' '}
          {quality.grid_cells_intersected === 1 ? 'cell' : 'cells'})
        </strong>
      </div>
      <p style={{ margin: 0, lineHeight: 1.45 }}>
        {isProxy
          ? `Mumbai City rainfall (${quality.spatial_coverage_pct.toFixed(2)}% spatial coverage) is a single-cell 0.25-degree coastal-grid proxy and should NOT be interpreted as a representative district-wide urban gauge average.`
          : isBorderPartial
          ? `${quality.district} has partial spatial coverage (${quality.spatial_coverage_pct.toFixed(2)}%) because adjacent coastal or out-of-state RF25 grid cells are excluded from the Maharashtra grid extract. It does not represent complete district-wide coverage.`
          : quality.spatial_note}
      </p>
    </div>
  );
}

