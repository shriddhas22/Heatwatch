'use client';

import React, { useMemo } from 'react';
import ReactECharts from 'echarts-for-react';
import { CloudRain, Download, Sun } from 'lucide-react';
import type { HistoricalDailyResponse } from '../lib/historicalRainfallApi';
import {
  buildDailyRainfallCsv,
  classifyDailyRainfall,
  computeDrySpellSummary,
  HEAVY_DAY_MIN_MM,
  makeDailyCsvFilename,
  VERY_HEAVY_DAY_MIN_MM,
} from '../lib/rainfallExplorerUtils';
import { SpatialQualityBadge } from './SpatialQualityBadge';

export default function DailyRainfallExplorer({
  daily,
}: {
  daily: HistoricalDailyResponse;
}) {
  const { district, date_start, date_end, observations, spatial_quality } = daily;

  const drySummary = useMemo(
    () => computeDrySpellSummary(observations),
    [observations]
  );

  const option = useMemo(() => {
    if (!observations.length) return {};

    const dates = observations.map((o) => o.date);
    const barData = observations.map((o) => {
      if (o.rainfall_mm === null || o.rainfall_mm === undefined) {
        return null;
      }
      const cat = classifyDailyRainfall(o.rainfall_mm);
      let color = '#0284c7';
      if (cat === 'very_heavy') color = '#dc2626';
      else if (cat === 'heavy') color = '#ea580c';
      else if (cat === 'dry' || cat === 'light') color = '#64748b';

      return {
        value: o.rainfall_mm,
        itemStyle: { color },
      };
    });

    const extremeMarkers = observations
      .map((o, idx) => {
        if (o.rainfall_mm === null || o.rainfall_mm < HEAVY_DAY_MIN_MM) return null;
        const isVeryHeavy = o.rainfall_mm >= VERY_HEAVY_DAY_MIN_MM;
        return {
          name: isVeryHeavy ? 'Very Heavy (>=115.6 mm)' : 'Heavy (>=64.5 mm)',
          coord: [idx, o.rainfall_mm],
          value: o.rainfall_mm.toFixed(1),
          itemStyle: { color: isVeryHeavy ? '#dc2626' : '#ea580c' },
        };
      })
      .filter(Boolean);

    return {
      aria: { enabled: true },
      tooltip: {
        trigger: 'axis',
        backgroundColor: '#0f172a',
        textStyle: { color: '#f8fafc', fontSize: 12 },
        formatter: (params: Array<{ dataIndex: number; axisValue: string }>) => {
          const item = params?.[0];
          if (!item) return '';
          const obs = observations[item.dataIndex];
          if (!obs) return item.axisValue;
          if (obs.rainfall_mm === null || obs.rainfall_mm === undefined) {
            return `<strong>${obs.date}</strong><br/>Rainfall: <em>Missing (not recorded)</em>`;
          }
          const cat = classifyDailyRainfall(obs.rainfall_mm);
          const tag =
            cat === 'very_heavy'
              ? 'Very Heavy (>=115.6 mm)'
              : cat === 'heavy'
              ? 'Heavy (>=64.5 mm)'
              : cat === 'zero'
              ? 'Zero Rainfall (0.0 mm · Dry)'
              : cat === 'dry'
              ? 'Dry Day (<=1.0 mm)'
              : cat === 'wet'
              ? 'Wet Day (>2.5 mm)'
              : 'Light Rain (1.0–2.5 mm)';
          return `<strong>${obs.date}</strong><br/>Rainfall: <b>${obs.rainfall_mm.toFixed(2)} mm</b><br/>Status: ${tag}`;
        },
      },
      grid: { left: 56, right: 20, top: 28, bottom: 68 },
      xAxis: {
        type: 'category',
        data: dates,
        axisLabel: { color: '#475569', fontSize: 10 },
      },
      yAxis: {
        type: 'value',
        name: 'Daily Rainfall (mm)',
        nameTextStyle: { color: '#475569', fontSize: 11 },
        axisLabel: { color: '#475569', fontSize: 11 },
        splitLine: { lineStyle: { color: '#e2e8f0' } },
      },
      dataZoom: [
        { type: 'inside', start: 0, end: 100 },
        { type: 'slider', start: 0, end: 100, height: 22, bottom: 10 },
      ],
      series: [
        {
          name: 'Daily Rainfall (mm)',
          type: 'bar',
          data: barData,
          barMaxWidth: 10,
          markLine: {
            silent: true,
            symbol: 'none',
            data: [
              {
                yAxis: HEAVY_DAY_MIN_MM,
                lineStyle: { color: '#ea580c', type: 'dashed', width: 1.5 },
                label: { formatter: 'Heavy (64.5 mm)', position: 'insideEndTop', color: '#ea580c', fontSize: 10 },
              },
              {
                yAxis: VERY_HEAVY_DAY_MIN_MM,
                lineStyle: { color: '#dc2626', type: 'dashed', width: 1.5 },
                label: { formatter: 'Very Heavy (115.6 mm)', position: 'insideEndTop', color: '#dc2626', fontSize: 10 },
              },
            ],
          },
          markPoint: {
            symbolSize: 34,
            label: { fontSize: 9, color: '#fff' },
            data: extremeMarkers,
          },
        },
      ],
    };
  }, [observations]);

  const handleExportCsv = () => {
    const csv = buildDailyRainfallCsv(observations, spatial_quality);
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = makeDailyCsvFilename(district, date_start, date_end);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  if (!observations.length) {
    return (
      <section className="drought-panel">
        <p style={{ margin: 0, fontSize: '13px', color: '#64748b' }}>
          No daily rainfall observations available for {district} in this range.
        </p>
      </section>
    );
  }

  return (
    <section className="drought-panel" style={{ display: 'grid', gap: '16px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
          <div className="drought-panel-title" style={{ margin: 0 }}>
            <CloudRain size={18} color="#0284c7" />
            <h2 style={{ margin: 0 }}>Daily Rainfall Time-Series &amp; Dry-Spell Explorer — {district}</h2>
          </div>
          <SpatialQualityBadge
            flag={spatial_quality.spatial_quality_flag}
            coveragePct={spatial_quality.spatial_coverage_pct}
          />
        </div>

        <button
          type="button"
          onClick={handleExportCsv}
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '6px',
            padding: '7px 14px',
            borderRadius: '8px',
            border: '1px solid #0284c7',
            background: '#e0f2fe',
            color: '#0369a1',
            fontSize: '13px',
            fontWeight: 700,
            cursor: 'pointer',
          }}
        >
          <Download size={14} /> Export Daily CSV
        </button>
      </div>

      {/* IMD Threshold Legend */}
      <div
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: '14px',
          fontSize: '12px',
          color: '#334155',
          background: '#f8fafc',
          padding: '8px 12px',
          borderRadius: '8px',
          border: '1px solid #e2e8f0',
        }}
      >
        <span style={{ fontWeight: 700 }}>IMD Thresholds:</span>
        <span><LegendDot color="#64748b" /> Dry Day (&le; 1.0 mm)</span>
        <span><LegendDot color="#0284c7" /> Wet Day (&gt; 2.5 mm)</span>
        <span><LegendDot color="#ea580c" /> Heavy (&ge; 64.5 mm)</span>
        <span><LegendDot color="#dc2626" /> Very Heavy (&ge; 115.6 mm)</span>
        <span style={{ color: '#64748b' }}>Missing values remain gaps (never zero).</span>
      </div>

      {/* Daily Time-Series Chart */}
      <div style={{ height: '340px', width: '100%' }} aria-label={`Daily rainfall time series for ${district}`}>
        <ReactECharts option={option} style={{ height: '100%', width: '100%' }} notMerge />
      </div>

      {/* Dry-Spell Explorer Cards */}
      <div style={{ display: 'grid', gap: '10px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '14px', fontWeight: 700, color: '#0f172a' }}>
          <Sun size={16} color="#d97706" />
          Dry-Spell Explorer (Consecutive Days &le; 1.0 mm)
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '12px' }}>
          <ExplorerCard
            label="Total Dry Days (<=1 mm)"
            value={`${drySummary.dryDaysCount} days`}
            sub={`${drySummary.zeroRainDaysCount} zero-rain days (0.0 mm)`}
          />
          <ExplorerCard
            label="Longest Consecutive Dry Spell"
            value={
              drySummary.longestDrySpell
                ? `${drySummary.longestDrySpell.length} days`
                : '0 days'
            }
            sub={
              drySummary.longestDrySpell
                ? `${drySummary.longestDrySpell.startDate} to ${drySummary.longestDrySpell.endDate}`
                : 'No dry spell in range'
            }
          />
          <ExplorerCard
            label="Final / Current Dry Spell in Range"
            value={
              drySummary.finalDrySpell
                ? `${drySummary.finalDrySpell.length} days`
                : 'None (ended wet/missing)'
            }
            sub={
              drySummary.finalDrySpell
                ? `${drySummary.finalDrySpell.startDate} to ${drySummary.finalDrySpell.endDate}`
                : 'Last valid day was > 1.0 mm or missing'
            }
          />
          <ExplorerCard
            label="Heavy / Very Heavy Days"
            value={`${drySummary.heavyDaysCount} heavy · ${drySummary.veryHeavyDaysCount} very heavy`}
            sub={`${drySummary.missingDaysCount} missing observation${drySummary.missingDaysCount === 1 ? '' : 's'}`}
          />
        </div>

        <p style={{ margin: 0, fontSize: '12px', color: '#475569' }}>
          <strong>Note:</strong> Dry spells identify consecutive meteorological dry days (&le; 1.0 mm) broken by wet days or missing observations. They are descriptive rainfall metrics and do <strong>not</strong> constitute an official drought declaration.
        </p>
      </div>
    </section>
  );
}

function LegendDot({ color }: { color: string }) {
  return (
    <span
      style={{
        display: 'inline-block',
        width: '9px',
        height: '9px',
        borderRadius: '2px',
        background: color,
        marginRight: '4px',
      }}
    />
  );
}

function ExplorerCard({ label, value, sub }: { label: string; value: string; sub: string }) {
  return (
    <div style={{ border: '1px solid #e2e8f0', borderRadius: '10px', padding: '12px 14px', background: '#ffffff' }}>
      <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: '#64748b', marginBottom: '4px' }}>
        {label}
      </div>
      <div style={{ fontSize: '18px', fontWeight: 800, color: '#0f172a', marginBottom: '2px' }}>{value}</div>
      <div style={{ fontSize: '12px', color: '#475569' }}>{sub}</div>
    </div>
  );
}

