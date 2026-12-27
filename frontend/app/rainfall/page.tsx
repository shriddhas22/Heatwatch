'use client';

import React, { useCallback, useEffect, useState } from 'react';
import dynamic from 'next/dynamic';
import {
  AlertTriangle,
  BarChart3,
  Calendar,
  CloudRain,
  Droplets,
  Flame,
  Layers,
  MapPin,
  RefreshCw,
} from 'lucide-react';
import {
  fetchHistoricalAnnual,
  fetchHistoricalCompare,
  fetchHistoricalDaily,
  fetchHistoricalDistricts,
  fetchHistoricalMonthly,
  fetchHistoricalSeasonal,
  fetchHistoricalSummary,
  type HistoricalAnnualResponse,
  type HistoricalCompareResponse,
  type HistoricalDailyResponse,
  type HistoricalDistrictListResponse,
  type HistoricalMonthlyResponse,
  type HistoricalSeasonalResponse,
  type HistoricalSummaryResponse,
} from '../../lib/historicalRainfallApi';
import DailyRainfallExplorer from '../../components/DailyRainfallExplorer';
import {
  AnnualRainfallSection,
  DistrictComparisonSection,
  formatMm,
  MonthlyRainfallChart,
  SeasonalRainfallSection,
} from '../../components/HistoricalRainfallCharts';
import { SpatialQualityCallout } from '../../components/SpatialQualityBadge';

const HistoricalDistrictMap = dynamic(
  () => import('../../components/HistoricalDistrictMap'),
  { ssr: false }
);

const DEFAULT_DISTRICT = 'Pune';
const DEFAULT_START = '2023-01-01';
const DEFAULT_END = '2025-12-31';
const DEFAULT_COMPARE_DISTRICTS = ['Pune', 'Nashik', 'Ratnagiri', 'Nandurbar', 'Mumbai City'];

export default function HistoricalRainfallPage() {
  const [districtList, setDistrictList] = useState<HistoricalDistrictListResponse | null>(null);
  const [selectedDistrict, setSelectedDistrict] = useState<string>(DEFAULT_DISTRICT);
  const [startDate, setStartDate] = useState<string>(DEFAULT_START);
  const [endDate, setEndDate] = useState<string>(DEFAULT_END);
  const [compareDistricts, setCompareDistricts] = useState<string[]>(DEFAULT_COMPARE_DISTRICTS);

  const [summary, setSummary] = useState<HistoricalSummaryResponse | null>(null);
  const [daily, setDaily] = useState<HistoricalDailyResponse | null>(null);
  const [monthly, setMonthly] = useState<HistoricalMonthlyResponse | null>(null);
  const [seasonal, setSeasonal] = useState<HistoricalSeasonalResponse | null>(null);
  const [annual, setAnnual] = useState<HistoricalAnnualResponse | null>(null);
  const [comparison, setComparison] = useState<HistoricalCompareResponse | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [compareLoading, setCompareLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [compareError, setCompareError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchHistoricalDistricts(controller.signal)
      .then((res) => setDistrictList(res))
      .catch((err: Error) => {
        if (err.name !== 'AbortError') {
          setError(err.message || 'Unable to load historical RF25 district metadata.');
        }
      });
    return () => controller.abort();
  }, []);

  useEffect(() => {
    if (!selectedDistrict) return;
    if (startDate && endDate && startDate > endDate) {
      setError('Start date must be earlier than or equal to end date.');
      setLoading(false);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError(null);

    Promise.all([
      fetchHistoricalSummary(selectedDistrict, startDate, endDate, controller.signal),
      fetchHistoricalDaily(selectedDistrict, startDate, endDate, controller.signal),
      fetchHistoricalMonthly(selectedDistrict, startDate, endDate, controller.signal),
      fetchHistoricalSeasonal(selectedDistrict, startDate, endDate, controller.signal),
      fetchHistoricalAnnual(selectedDistrict, startDate, endDate, controller.signal),
    ])
      .then(([sumRes, dailyRes, monRes, seaRes, annRes]) => {
        setSummary(sumRes);
        setDaily(dailyRes);
        setMonthly(monRes);
        setSeasonal(seaRes);
        setAnnual(annRes);
      })
      .catch((err: Error) => {
        if (err.name !== 'AbortError') {
          setError(err.message || 'Unable to load historical rainfall analytics.');
          setSummary(null);
          setDaily(null);
          setMonthly(null);
          setSeasonal(null);
          setAnnual(null);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      });

    return () => controller.abort();
  }, [selectedDistrict, startDate, endDate]);

  useEffect(() => {
    if (!compareDistricts.length) {
      setComparison(null);
      return;
    }
    if (startDate && endDate && startDate > endDate) {
      return;
    }

    const controller = new AbortController();
    setCompareLoading(true);
    setCompareError(null);

    fetchHistoricalCompare(compareDistricts, startDate, endDate, controller.signal)
      .then((res) => setComparison(res))
      .catch((err: Error) => {
        if (err.name !== 'AbortError') {
          setCompareError(err.message || 'Unable to load district comparison.');
          setComparison(null);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setCompareLoading(false);
        }
      });

    return () => controller.abort();
  }, [compareDistricts, startDate, endDate]);

  const handleMapSelect = useCallback((district: string) => {
    setSelectedDistrict(district);
  }, []);

  const toggleCompareDistrict = (district: string) => {
    setCompareDistricts((prev) =>
      prev.includes(district) ? prev.filter((d) => d !== district) : [...prev, district]
    );
  };

  const resetFilters = () => {
    setSelectedDistrict(DEFAULT_DISTRICT);
    setStartDate(DEFAULT_START);
    setEndDate(DEFAULT_END);
  };

  const districts = districtList?.districts || [];

  return (
    <main className="hw-shell">
      <header className="hw-header">
        <div className="hw-header-inner">
          <a className="hw-brand" href="/">
            <div className="hw-brand-icon">
              <Flame size={22} />
            </div>
            <div className="hw-brand-title">
              <strong>HEATWATCH INDIA</strong>
              <small>HISTORICAL RAINFALL ANALYTICS · IMD RF25 (2023–2025)</small>
            </div>
          </a>
          <nav className="hw-nav-inner" style={{ padding: 0 }}>
            <a className="hw-tab-btn" href="/">
              Dashboard
            </a>
            <a className="hw-tab-btn active" href="/rainfall">
              Historical Rainfall
            </a>
            <a className="hw-tab-btn" href="/districts">
              Districts (36)
            </a>
            <a className="hw-tab-btn" href="/assessments">
              Risk Assessments
            </a>
            <a className="hw-tab-btn" href="/sources">
              Sources &amp; Models
            </a>
          </nav>
        </div>
      </header>

      <div style={{ padding: '0 24px 60px', maxWidth: '1400px', width: '100%', margin: '0 auto', display: 'grid', gap: '20px' }}>
        {/* Heading & Coverage Indicator */}
        <section className="subpage-heading" style={{ marginBottom: 0 }}>
          <div>
            <span className="drought-kicker">IMD RF25 GRIDDED RAINFALL · AREA-WEIGHTED DISTRICT ANALYTICS</span>
            <h1>Maharashtra Historical Rainfall Analytics</h1>
            <p>
              Three-year daily, monthly, seasonal, and annual rainfall analysis across 36 Maharashtra districts
              derived from IMD RF25 (0.25° × 0.25°) gridded observations.
            </p>
          </div>
          <div
            style={{
              background: '#f0f9ff',
              border: '1px solid #bae6fd',
              borderRadius: '10px',
              padding: '10px 14px',
              fontSize: '12px',
              color: '#0c4a6e',
              minWidth: '240px',
            }}
          >
            <div style={{ fontWeight: 700, display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Calendar size={14} /> Historical Data Coverage
            </div>
            <div>
              {districtList?.source.date_start || DEFAULT_START} to {districtList?.source.date_end || DEFAULT_END}
              {' · '}
              {districtList?.source.total_days || 1096} days · {districtList?.count || 36} districts
            </div>
            <div style={{ color: '#0369a1', marginTop: '2px' }}>
              3-year historical sample (not a 30-year climatology)
            </div>
          </div>
        </section>

        {/* Controls */}
        <section className="drought-panel" style={{ display: 'flex', flexWrap: 'wrap', gap: '14px', alignItems: 'flex-end' }}>
          <label style={{ display: 'grid', gap: '4px', fontSize: '12px', fontWeight: 600, color: '#334155', minWidth: '220px' }}>
            District
            <select
              aria-label="Select district"
              value={selectedDistrict}
              onChange={(e) => setSelectedDistrict(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: '8px', border: '1px solid #cbd5e1', background: '#fff', fontSize: '14px' }}
            >
              {districts.length ? (
                districts.map((d) => (
                  <option key={d.district} value={d.district}>
                    {d.district} ({d.spatial_coverage_pct.toFixed(1)}%)
                  </option>
                ))
              ) : (
                <option value={DEFAULT_DISTRICT}>{DEFAULT_DISTRICT}</option>
              )}
            </select>
          </label>

          <label style={{ display: 'grid', gap: '4px', fontSize: '12px', fontWeight: 600, color: '#334155' }}>
            Start Date
            <input
              aria-label="Start date"
              type="date"
              min={DEFAULT_START}
              max={DEFAULT_END}
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              style={{ padding: '7px 10px', borderRadius: '8px', border: '1px solid #cbd5e1', fontSize: '14px' }}
            />
          </label>

          <label style={{ display: 'grid', gap: '4px', fontSize: '12px', fontWeight: 600, color: '#334155' }}>
            End Date
            <input
              aria-label="End date"
              type="date"
              min={DEFAULT_START}
              max={DEFAULT_END}
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              style={{ padding: '7px 10px', borderRadius: '8px', border: '1px solid #cbd5e1', fontSize: '14px' }}
            />
          </label>

          <button
            type="button"
            onClick={resetFilters}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              padding: '8px 14px',
              borderRadius: '8px',
              border: '1px solid #cbd5e1',
              background: '#f8fafc',
              fontSize: '13px',
              fontWeight: 600,
              cursor: 'pointer',
            }}
          >
            <RefreshCw size={14} /> Reset (2023–2025)
          </button>
        </section>

        {/* Loading / Error State */}
        {loading && (
          <div className="drought-panel" role="status" style={{ textAlign: 'center', padding: '28px', color: '#475569' }}>
            Loading historical RF25 rainfall analytics for <strong>{selectedDistrict}</strong>...
          </div>
        )}

        {error && (
          <div
            role="alert"
            style={{
              background: '#fef2f2',
              border: '1px solid #fecaca',
              color: '#991b1b',
              borderRadius: '10px',
              padding: '14px 16px',
              display: 'flex',
              alignItems: 'center',
              gap: '10px',
              fontSize: '14px',
            }}
          >
            <AlertTriangle size={18} />
            <span>{error}</span>
          </div>
        )}

        {/* Spatial Quality Callout */}
        {summary?.spatial_quality && <SpatialQualityCallout quality={summary.spatial_quality} />}

        {/* Overview Summary Cards */}
        {summary && !loading && (
          <section className="drought-panel" style={{ display: 'grid', gap: '14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '10px', alignItems: 'center' }}>
              <div className="drought-panel-title" style={{ margin: 0 }}>
                <Droplets size={18} color="#0284c7" />
                <h2 style={{ margin: 0 }}>District Rainfall Overview — {summary.district}</h2>
              </div>
              <span style={{ fontSize: '12px', color: '#475569' }}>
                {summary.date_start} to {summary.date_end} · <strong>{summary.observation_count}</strong> observations
                {summary.missing_count > 0 ? ` (${summary.missing_count} missing)` : ''}
              </span>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '12px' }}>
              <SummaryCard label="Total Rainfall" value={formatMm(summary.total_rainfall_mm)} accent="#0284c7" />
              <SummaryCard label="Mean Daily Rainfall" value={formatMm(summary.mean_daily_rainfall_mm, 2)} accent="#0d9488" />
              <SummaryCard label="Wet Days (>2.5 mm)" value={`${summary.wet_days}`} accent="#2563eb" />
              <SummaryCard label="Dry Days (<=1.0 mm)" value={`${summary.dry_days}`} accent="#d97706" />
              <SummaryCard label="Heavy Days (>=64.5 mm)" value={`${summary.heavy_rainfall_days}`} accent="#ea580c" />
              <SummaryCard label="Very Heavy (>=115.6 mm)" value={`${summary.very_heavy_rainfall_days}`} accent="#dc2626" />
            </div>
          </section>
        )}

        {/* Interactive District Map + Spatial Quality Guide */}
        <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))', gap: '20px' }}>
          <div className="drought-panel" style={{ display: 'grid', gap: '12px' }}>
            <div className="drought-panel-title" style={{ margin: 0 }}>
              <MapPin size={18} color="#0d9488" />
              <h2 style={{ margin: 0 }}>District Spatial Coverage Map</h2>
            </div>
            <p style={{ margin: 0, fontSize: '12px', color: '#475569' }}>
              Click any district polygon to update the historical analytics view. Colors indicate RF25 spatial coverage quality.
            </p>
            <HistoricalDistrictMap
              districts={districts}
              selectedDistrict={selectedDistrict}
              onSelectDistrict={handleMapSelect}
            />
          </div>

          <div className="drought-panel" style={{ display: 'grid', gap: '10px', alignContent: 'start' }}>
            <div className="drought-panel-title" style={{ margin: 0 }}>
              <Layers size={18} color="#6366f1" />
              <h2 style={{ margin: 0 }}>Data &amp; Spatial Quality Guide</h2>
            </div>
            <ul style={{ margin: 0, paddingLeft: '18px', fontSize: '13px', color: '#334155', display: 'grid', gap: '8px', lineHeight: 1.5 }}>
              <li>
                <strong>FULL (&ge;95% coverage — 23 districts):</strong> Nearly complete or complete RF25 grid-box overlap.
              </li>
              <li>
                <strong>HIGH PARTIAL (80%–95% — 10 districts):</strong> High spatial overlap across intersecting 0.25° cells.
              </li>
              <li>
                <strong>BORDER PARTIAL (50%–80% — Mumbai Suburban 58.22%, Nandurbar 68.26%):</strong> Partial coverage due to excluded offshore or out-of-state cells; interpret with border-coverage caveat.
              </li>
              <li>
                <strong>COASTAL GRID PROXY (&lt;50% — Mumbai City 19.01%):</strong> Single 0.25° mainland-edge cell proxy (`19.00°N, 73.00°E`). Should not be interpreted as a representative urban gauge average.
              </li>
              <li>
                <strong>3-Year Limitation:</strong> 2023–2025 RF25 records support inter-annual and seasonal analysis only — not 30-year climatologies, SPI/SPEI, or drought prediction.
              </li>
            </ul>
          </div>
        </section>

        {/* Daily Time-Series & Dry-Spell Explorer */}
        {daily && !loading && <DailyRainfallExplorer daily={daily} />}

        {/* Monthly Analytics */}
        {monthly && !loading && (
          <section className="drought-panel" style={{ display: 'grid', gap: '12px' }}>
            <div className="drought-panel-title" style={{ margin: 0 }}>
              <BarChart3 size={18} color="#0284c7" />
              <h2 style={{ margin: 0 }}>Chronological Monthly Rainfall — {monthly.district}</h2>
            </div>
            <MonthlyRainfallChart district={monthly.district} months={monthly.months} />
          </section>
        )}

        {/* Seasonal Analytics */}
        {seasonal && !loading && (
          <section className="drought-panel" style={{ display: 'grid', gap: '12px' }}>
            <div className="drought-panel-title" style={{ margin: 0 }}>
              <CloudRain size={18} color="#0d9488" />
              <h2 style={{ margin: 0 }}>IMD Meteorological Seasons — {seasonal.district}</h2>
            </div>
            <SeasonalRainfallSection district={seasonal.district} seasons={seasonal.seasons} />
          </section>
        )}

        {/* Annual Analytics */}
        {annual && !loading && (
          <section className="drought-panel" style={{ display: 'grid', gap: '12px' }}>
            <div className="drought-panel-title" style={{ margin: 0 }}>
              <Calendar size={18} color="#2563eb" />
              <h2 style={{ margin: 0 }}>Annual Totals &amp; Year-over-Year Change — {annual.district}</h2>
            </div>
            <AnnualRainfallSection years={annual.years} comparisonNote={annual.comparison_note} />
          </section>
        )}

        {/* District Comparison */}
        <section className="drought-panel" style={{ display: 'grid', gap: '14px' }}>
          <div className="drought-panel-title" style={{ margin: 0 }}>
            <BarChart3 size={18} color="#0ea5e9" />
            <h2 style={{ margin: 0 }}>Multi-District Comparison (Common Date Range)</h2>
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
            {districts.map((d) => {
              const active = compareDistricts.includes(d.district);
              return (
                <button
                  key={d.district}
                  type="button"
                  onClick={() => toggleCompareDistrict(d.district)}
                  style={{
                    padding: '4px 10px',
                    borderRadius: '999px',
                    fontSize: '12px',
                    border: active ? '1px solid #0284c7' : '1px solid #cbd5e1',
                    background: active ? '#e0f2fe' : '#ffffff',
                    color: active ? '#0369a1' : '#475569',
                    fontWeight: active ? 700 : 500,
                    cursor: 'pointer',
                  }}
                >
                  {d.district}
                </button>
              );
            })}
          </div>

          {compareLoading && <p style={{ margin: 0, fontSize: '13px', color: '#475569' }}>Loading district comparison...</p>}
          {compareError && <p style={{ margin: 0, fontSize: '13px', color: '#991b1b' }}>{compareError}</p>}
          {comparison && !compareLoading && (
            <DistrictComparisonSection
              items={comparison.districts}
              dateStart={comparison.date_start}
              dateEnd={comparison.date_end}
            />
          )}
        </section>
      </div>
    </main>
  );
}

function SummaryCard({ label, value, accent }: { label: string; value: string; accent: string }) {
  return (
    <div
      style={{
        border: '1px solid #e2e8f0',
        borderTop: `3px solid ${accent}`,
        borderRadius: '10px',
        padding: '12px 14px',
        background: '#ffffff',
      }}
    >
      <div style={{ fontSize: '11px', fontWeight: 700, textTransform: 'uppercase', color: '#64748b', marginBottom: '4px' }}>
        {label}
      </div>
      <div style={{ fontSize: '20px', fontWeight: 800, color: '#0f172a' }}>{value}</div>
    </div>
  );
}

