/** Typed API client for Historical IMD RF25 District Rainfall Analytics. */

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

export type SpatialQualityFlag =
  | 'full'
  | 'high_partial'
  | 'border_partial'
  | 'coastal_grid_proxy';

export interface SourceMetadata {
  source_name: string;
  processing_version: string;
  units: string;
  date_start: string;
  date_end: string;
  total_days: number;
  district_count: number;
  crs_definition: string;
  boundary_provenance_status: string;
  limitations: string[];
}

export interface SpatialQualityMetadata {
  district: string;
  grid_cells_intersected: number;
  spatial_coverage_pct: number;
  aggregation_method: string;
  spatial_quality_flag: SpatialQualityFlag;
  spatial_note: string;
}

export interface HistoricalDistrictListResponse {
  source: SourceMetadata;
  count: number;
  districts: SpatialQualityMetadata[];
}

export interface HistoricalSummaryResponse {
  district: string;
  date_start: string;
  date_end: string;
  observation_count: number;
  missing_count: number;
  total_rainfall_mm: number | null;
  mean_daily_rainfall_mm: number | null;
  max_daily_rainfall_mm: number | null;
  min_daily_rainfall_mm: number | null;
  wet_days: number;
  dry_days: number;
  heavy_rainfall_days: number;
  very_heavy_rainfall_days: number;
  spatial_quality: SpatialQualityMetadata;
  source: SourceMetadata;
}

export interface DailyObservation {
  date: string;
  district: string;
  rainfall_mm: number | null;
}

export interface HistoricalDailyResponse {
  district: string;
  date_start: string;
  date_end: string;
  observation_count: number;
  missing_count: number;
  spatial_quality: SpatialQualityMetadata;
  source: SourceMetadata;
  observations: DailyObservation[];
}

export interface MonthlyMetric {
  year: number;
  month: number;
  year_month: string;
  total_rainfall_mm: number | null;
  mean_daily_rainfall_mm: number | null;
  wet_days: number;
  max_daily_rainfall_mm: number | null;
  observation_count: number;
  missing_count: number;
}

export interface HistoricalMonthlyResponse {
  district: string;
  date_start: string;
  date_end: string;
  spatial_quality: SpatialQualityMetadata;
  source: SourceMetadata;
  months: MonthlyMetric[];
}

export interface SeasonalMetric {
  year: number;
  season: 'Winter' | 'Pre-Monsoon' | 'Southwest Monsoon' | 'Post-Monsoon' | string;
  months: string;
  total_rainfall_mm: number | null;
  mean_daily_rainfall_mm: number | null;
  wet_days: number;
  heavy_rainfall_days: number;
  observation_count: number;
  missing_count: number;
}

export interface HistoricalSeasonalResponse {
  district: string;
  date_start: string;
  date_end: string;
  spatial_quality: SpatialQualityMetadata;
  source: SourceMetadata;
  seasons: SeasonalMetric[];
}

export interface AnnualMetric {
  year: number;
  total_rainfall_mm: number | null;
  mean_daily_rainfall_mm: number | null;
  wet_days: number;
  max_daily_rainfall_mm: number | null;
  observation_count: number;
  missing_count: number;
  yoy_absolute_change_mm: number | null;
  yoy_pct_change: number | null;
  yoy_note: string | null;
}

export interface HistoricalAnnualResponse {
  district: string;
  date_start: string;
  date_end: string;
  comparison_note: string;
  spatial_quality: SpatialQualityMetadata;
  source: SourceMetadata;
  years: AnnualMetric[];
}

export interface DistrictComparisonItem {
  district: string;
  total_rainfall_mm: number | null;
  mean_daily_rainfall_mm: number | null;
  wet_days: number;
  heavy_rainfall_days: number;
  observation_count: number;
  missing_count: number;
  spatial_coverage_pct: number;
  spatial_quality_flag: SpatialQualityFlag;
  aggregation_method: string;
  spatial_note: string;
}

export interface HistoricalCompareResponse {
  date_start: string;
  date_end: string;
  district_count: number;
  source: SourceMetadata;
  districts: DistrictComparisonItem[];
}

async function fetchJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { signal });
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = (await response.json()) as { detail?: string };
      if (errBody?.detail) {
        detail = errBody.detail;
      }
    } catch {
      // keep default detail
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

function buildQuery(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value) search.set(key, value);
  });
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

export function fetchHistoricalDistricts(signal?: AbortSignal) {
  return fetchJson<HistoricalDistrictListResponse>('/api/rainfall/historical/districts', signal);
}

export function fetchHistoricalSummary(
  district: string,
  startDate?: string,
  endDate?: string,
  signal?: AbortSignal
) {
  const qs = buildQuery({ district, start_date: startDate, end_date: endDate });
  return fetchJson<HistoricalSummaryResponse>(`/api/rainfall/historical/summary${qs}`, signal);
}

export function fetchHistoricalDaily(
  district: string,
  startDate?: string,
  endDate?: string,
  signal?: AbortSignal
) {
  const qs = buildQuery({ district, start_date: startDate, end_date: endDate });
  return fetchJson<HistoricalDailyResponse>(`/api/rainfall/historical/daily${qs}`, signal);
}

export function fetchHistoricalMonthly(
  district: string,
  startDate?: string,
  endDate?: string,
  signal?: AbortSignal
) {
  const qs = buildQuery({ district, start_date: startDate, end_date: endDate });
  return fetchJson<HistoricalMonthlyResponse>(`/api/rainfall/historical/monthly${qs}`, signal);
}

export function fetchHistoricalSeasonal(
  district: string,
  startDate?: string,
  endDate?: string,
  signal?: AbortSignal
) {
  const qs = buildQuery({ district, start_date: startDate, end_date: endDate });
  return fetchJson<HistoricalSeasonalResponse>(`/api/rainfall/historical/seasonal${qs}`, signal);
}

export function fetchHistoricalAnnual(
  district: string,
  startDate?: string,
  endDate?: string,
  signal?: AbortSignal
) {
  const qs = buildQuery({ district, start_date: startDate, end_date: endDate });
  return fetchJson<HistoricalAnnualResponse>(`/api/rainfall/historical/annual${qs}`, signal);
}

export function fetchHistoricalCompare(
  districts: string[],
  startDate?: string,
  endDate?: string,
  signal?: AbortSignal
) {
  const qs = buildQuery({
    districts: districts.join(','),
    start_date: startDate,
    end_date: endDate,
  });
  return fetchJson<HistoricalCompareResponse>(`/api/rainfall/historical/compare${qs}`, signal);
}

