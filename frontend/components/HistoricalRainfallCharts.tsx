'use client';

import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import type {
  AnnualMetric,
  DistrictComparisonItem,
  MonthlyMetric,
  SeasonalMetric,
} from '../lib/historicalRainfallApi';
import { SpatialQualityBadge } from './SpatialQualityBadge';

export function formatMm(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—';
  return `${value.toLocaleString('en-IN', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })} mm`;
}

export function MonthlyRainfallChart({
  district,
  months,
}: {
  district: string;
  months: MonthlyMetric[];
}) {
  const option = useMemo(() => {
    if (!months.length) return {};
    const labels = months.map((m) => m.year_month);
    const totals = months.map((m) => m.total_rainfall_mm);
    const means = months.map((m) => m.mean_daily_rainfall_mm);
    const wetDays = months.map((m) => m.wet_days);

    return {
      aria: { enabled: true },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#0f172a',
        textStyle: { color: '#f8fafc', fontSize: 12 },
      },
      legend: {
        bottom: 0,
        textStyle: { color: '#475569', fontSize: 12 },
      },
      grid: { left: 56, right: 56, top: 24, bottom: 48 },
      xAxis: {
        type: 'category',
        data: labels,
        axisLabel: { color: '#475569', fontSize: 10, rotate: 35 },
      },
      yAxis: [
        {
          type: 'value',
          name: 'Monthly Total (mm)',
          nameTextStyle: { color: '#475569', fontSize: 11 },
          axisLabel: { color: '#475569', fontSize: 11 },
          splitLine: { lineStyle: { color: '#e2e8f0' } },
        },
        {
          type: 'value',
          name: 'Wet Days / Mean (mm/d)',
          nameTextStyle: { color: '#475569', fontSize: 11 },
          axisLabel: { color: '#475569', fontSize: 11 },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: 'Monthly Total (mm)',
          type: 'bar',
          data: totals,
          itemStyle: { color: '#0284c7', borderRadius: [3, 3, 0, 0] },
        },
        {
          name: 'Mean Daily (mm/d)',
          type: 'line',
          yAxisIndex: 1,
          smooth: false,
          data: means,
          lineStyle: { color: '#0d9488', width: 2 },
          itemStyle: { color: '#0d9488' },
        },
        {
          name: 'Wet Days (>2.5 mm)',
          type: 'line',
          yAxisIndex: 1,
          smooth: false,
          data: wetDays,
          lineStyle: { color: '#f59e0b', width: 2, type: 'dashed' },
          itemStyle: { color: '#f59e0b' },
        },
      ],
    };
  }, [months]);

  if (!months.length) {
    return <p className="text-sm text-slate-500">No monthly rainfall records available for this selection.</p>;
  }

  return (
    <div>
      <div style={{ height: '320px', width: '100%' }} aria-label={`Monthly rainfall chart for ${district}`}>
        <ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge />
      </div>
    </div>
  );
}

const SEASON_ORDER = ['Winter', 'Pre-Monsoon', 'Southwest Monsoon', 'Post-Monsoon'];

export function SeasonalRainfallSection({
  district,
  seasons,
}: {
  district: string;
  seasons: SeasonalMetric[];
}) {
  const years = useMemo(
    () => Array.from(new Set(seasons.map((s) => s.year))).sort((a, b) => a - b),
    [seasons]
  );

  const option = useMemo(() => {
    if (!seasons.length) return {};
    const yearColors: Record<number, string> = {
      2023: '#64748b',
      2024: '#0284c7',
      2025: '#0d9488',
    };
    const series = years.map((yr) => ({
      name: String(yr),
      type: 'bar',
      data: SEASON_ORDER.map((seasonName) => {
        const match = seasons.find((s) => s.year === yr && s.season === seasonName);
        return match?.total_rainfall_mm ?? null;
      }),
      itemStyle: { color: yearColors[yr] || '#3b82f6', borderRadius: [3, 3, 0, 0] },
    }));

    return {
      aria: { enabled: true },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#0f172a',
        textStyle: { color: '#f8fafc', fontSize: 12 },
      },
      legend: { bottom: 0, textStyle: { color: '#475569', fontSize: 12 } },
      grid: { left: 56, right: 20, top: 24, bottom: 44 },
      xAxis: {
        type: 'category',
        data: ['Winter (Jan-Feb)', 'Pre-Monsoon (Mar-May)', 'SW Monsoon (Jun-Sep)', 'Post-Monsoon (Oct-Dec)'],
        axisLabel: { color: '#475569', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        name: 'Seasonal Total (mm)',
        nameTextStyle: { color: '#475569', fontSize: 11 },
        axisLabel: { color: '#475569', fontSize: 11 },
        splitLine: { lineStyle: { color: '#e2e8f0' } },
      },
      series,
    };
  }, [seasons, years]);

  if (!seasons.length) {
    return <p className="text-sm text-slate-500">No seasonal rainfall records available for this selection.</p>;
  }

  return (
    <div style={{ display: 'grid', gap: '16px' }}>
      <div style={{ height: '290px', width: '100%' }} aria-label={`Seasonal rainfall chart for ${district}`}>
        <ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge />
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
          <thead>
            <tr style={{ borderBottom: '2px solid #e2e8f0', textAlign: 'left', color: '#475569' }}>
              <th style={{ padding: '8px 10px' }}>Year</th>
              <th style={{ padding: '8px 10px' }}>IMD Season</th>
              <th style={{ padding: '8px 10px' }}>Total</th>
              <th style={{ padding: '8px 10px' }}>Mean Daily</th>
              <th style={{ padding: '8px 10px' }}>Wet Days</th>
              <th style={{ padding: '8px 10px' }}>Heavy Days</th>
              <th style={{ padding: '8px 10px' }}>Obs</th>
            </tr>
          </thead>
          <tbody>
            {seasons.map((row) => (
              <tr key={`${row.year}-${row.season}`} style={{ borderBottom: '1px solid #f1f5f9' }}>
                <td style={{ padding: '8px 10px', fontWeight: 600 }}>{row.year}</td>
                <td style={{ padding: '8px 10px' }}>
                  {row.season} <span style={{ color: '#64748b', fontSize: '11px' }}>({row.months})</span>
                </td>
                <td style={{ padding: '8px 10px', fontWeight: 600 }}>{formatMm(row.total_rainfall_mm)}</td>
                <td style={{ padding: '8px 10px' }}>{formatMm(row.mean_daily_rainfall_mm, 2)}</td>
                <td style={{ padding: '8px 10px' }}>{row.wet_days}</td>
                <td style={{ padding: '8px 10px' }}>{row.heavy_rainfall_days}</td>
                <td style={{ padding: '8px 10px', color: '#64748b' }}>{row.observation_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function AnnualRainfallSection({
  years,
  comparisonNote,
}: {
  years: AnnualMetric[];
  comparisonNote: string;
}) {
  if (!years.length) {
    return <p className="text-sm text-slate-500">No annual rainfall records available for this selection.</p>;
  }

  return (
    <div style={{ display: 'grid', gap: '14px' }}>
      <p style={{ margin: 0, fontSize: '12px', color: '#475569', background: '#f8fafc', padding: '8px 12px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
        <strong>Three-Year Historical Comparison (2023–2025):</strong> {comparisonNote}
      </p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
        {years.map((yr) => {
          const pctLabel =
            yr.yoy_pct_change === null
              ? 'N/A'
              : `${yr.yoy_pct_change >= 0 ? '+' : ''}${yr.yoy_pct_change.toFixed(1)}%`;
          const absLabel =
            yr.yoy_absolute_change_mm === null
              ? 'No prior year'
              : `${yr.yoy_absolute_change_mm >= 0 ? '+' : ''}${yr.yoy_absolute_change_mm.toFixed(1)} mm`;

          return (
            <div
              key={yr.year}
              style={{
                border: '1px solid #e2e8f0',
                borderRadius: '10px',
                padding: '14px',
                background: '#ffffff',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: '6px' }}>
                <span style={{ fontSize: '16px', fontWeight: 700, color: '#0f172a' }}>{yr.year}</span>
                <span style={{ fontSize: '12px', color: '#64748b' }}>{yr.observation_count} obs</span>
              </div>
              <div style={{ fontSize: '22px', fontWeight: 800, color: '#0284c7', marginBottom: '8px' }}>
                {formatMm(yr.total_rainfall_mm)}
              </div>
              <div style={{ fontSize: '12px', color: '#475569', display: 'grid', gap: '3px' }}>
                <span>Mean daily: <b>{formatMm(yr.mean_daily_rainfall_mm, 2)}</b></span>
                <span>Wet days (&gt;2.5 mm): <b>{yr.wet_days}</b></span>
                <span>Max daily: <b>{formatMm(yr.max_daily_rainfall_mm)}</b></span>
                <span>
                  YoY change: <b>{absLabel}</b> ({pctLabel})
                </span>
                {yr.yoy_note && <span style={{ color: '#64748b', fontSize: '11px' }}>{yr.yoy_note}</span>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function DistrictComparisonSection({
  items,
  dateStart,
  dateEnd,
}: {
  items: DistrictComparisonItem[];
  dateStart: string;
  dateEnd: string;
}) {
  const chartItems = items.slice(0, 12);
  const option = useMemo(() => {
    if (!chartItems.length) return {};
    return {
      aria: { enabled: true },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#0f172a',
        textStyle: { color: '#f8fafc', fontSize: 12 },
      },
      grid: { left: 60, right: 20, top: 20, bottom: 52 },
      xAxis: {
        type: 'category',
        data: chartItems.map((i) => i.district),
        axisLabel: { color: '#475569', fontSize: 11, rotate: 20 },
      },
      yAxis: {
        type: 'value',
        name: 'Total Rainfall (mm)',
        nameTextStyle: { color: '#475569', fontSize: 11 },
        axisLabel: { color: '#475569', fontSize: 11 },
        splitLine: { lineStyle: { color: '#e2e8f0' } },
      },
      series: [
        {
          name: 'Total Rainfall (mm)',
          type: 'bar',
          data: chartItems.map((i) => i.total_rainfall_mm),
          itemStyle: { color: '#0ea5e9', borderRadius: [4, 4, 0, 0] },
        },
      ],
    };
  }, [chartItems]);

  if (!items.length) {
    return <p className="text-sm text-slate-500">Select one or more districts above to compare.</p>;
  }

  return (
    <div style={{ display: 'grid', gap: '16px' }}>
      <div style={{ fontSize: '12px', color: '#475569' }}>
        Common comparison window: <strong>{dateStart}</strong> to <strong>{dateEnd}</strong>
        {items.length > 12 && ' (chart shows first 12 selected districts; full list in table below)'}
      </div>
      <div style={{ height: '260px', width: '100%' }} aria-label="District rainfall comparison chart">
        <ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge />
      </div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px' }}>
          <thead>
            <tr style={{ borderBottom: '2px solid #e2e8f0', textAlign: 'left', color: '#475569' }}>
              <th style={{ padding: '8px 10px' }}>District</th>
              <th style={{ padding: '8px 10px' }}>Total</th>
              <th style={{ padding: '8px 10px' }}>Mean Daily</th>
              <th style={{ padding: '8px 10px' }}>Wet Days</th>
              <th style={{ padding: '8px 10px' }}>Heavy Days</th>
              <th style={{ padding: '8px 10px' }}>Spatial Coverage & Quality</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.district} style={{ borderBottom: '1px solid #f1f5f9' }}>
                <td style={{ padding: '8px 10px', fontWeight: 600 }}>{item.district}</td>
                <td style={{ padding: '8px 10px', fontWeight: 600 }}>{formatMm(item.total_rainfall_mm)}</td>
                <td style={{ padding: '8px 10px' }}>{formatMm(item.mean_daily_rainfall_mm, 2)}</td>
                <td style={{ padding: '8px 10px' }}>{item.wet_days}</td>
                <td style={{ padding: '8px 10px' }}>{item.heavy_rainfall_days}</td>
                <td style={{ padding: '8px 10px' }}>
                  <SpatialQualityBadge
                    flag={item.spatial_quality_flag}
                    coveragePct={item.spatial_coverage_pct}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

