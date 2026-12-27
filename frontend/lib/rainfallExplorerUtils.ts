import type { DailyObservation, SpatialQualityMetadata } from './historicalRainfallApi';

export const DRY_DAY_MAX_MM = 1.0;
export const WET_DAY_MIN_MM = 2.5;
export const HEAVY_DAY_MIN_MM = 64.5;
export const VERY_HEAVY_DAY_MIN_MM = 115.6;

export type RainfallCategory =
  | 'missing'
  | 'zero'
  | 'dry'
  | 'light'
  | 'wet'
  | 'heavy'
  | 'very_heavy';

export interface DrySpellSpan {
  length: number;
  startDate: string;
  endDate: string;
}

export interface DrySpellSummary {
  dryDaysCount: number;
  missingDaysCount: number;
  zeroRainDaysCount: number;
  heavyDaysCount: number;
  veryHeavyDaysCount: number;
  longestDrySpell: DrySpellSpan | null;
  finalDrySpell: DrySpellSpan | null;
}

export function classifyDailyRainfall(rainfallMm: number | null): RainfallCategory {
  if (rainfallMm === null || rainfallMm === undefined || Number.isNaN(rainfallMm)) {
    return 'missing';
  }
  if (rainfallMm === 0) return 'zero';
  if (rainfallMm <= DRY_DAY_MAX_MM) return 'dry';
  if (rainfallMm <= WET_DAY_MIN_MM) return 'light';
  if (rainfallMm < HEAVY_DAY_MIN_MM) return 'wet';
  if (rainfallMm < VERY_HEAVY_DAY_MIN_MM) return 'heavy';
  return 'very_heavy';
}

function isConsecutiveDay(prevDate: string, currDate: string): boolean {
  const prevMs = Date.parse(`${prevDate}T00:00:00Z`);
  const currMs = Date.parse(`${currDate}T00:00:00Z`);
  if (Number.isNaN(prevMs) || Number.isNaN(currMs)) return false;
  return Math.round((currMs - prevMs) / 86_400_000) === 1;
}

/**
 * Compute consecutive dry-day spells (rainfall <= 1.0 mm) from chronological daily observations.
 * Missing observations (null) and calendar gaps strictly break any active dry spell.
 */
export function computeDrySpellSummary(observations: DailyObservation[]): DrySpellSummary {
  const sorted = [...observations].sort((a, b) => a.date.localeCompare(b.date));

  let dryDaysCount = 0;
  let missingDaysCount = 0;
  let zeroRainDaysCount = 0;
  let heavyDaysCount = 0;
  let veryHeavyDaysCount = 0;

  let longestDrySpell: DrySpellSpan | null = null;
  let activeSpell: DrySpellSpan | null = null;
  let prevDate: string | null = null;

  for (const obs of sorted) {
    const val = obs.rainfall_mm;
    const contiguous = prevDate !== null && isConsecutiveDay(prevDate, obs.date);

    if (val === null || val === undefined || Number.isNaN(val)) {
      missingDaysCount += 1;
      activeSpell = null;
      prevDate = obs.date;
      continue;
    }

    if (val === 0) zeroRainDaysCount += 1;
    if (val >= HEAVY_DAY_MIN_MM) heavyDaysCount += 1;
    if (val >= VERY_HEAVY_DAY_MIN_MM) veryHeavyDaysCount += 1;

    if (val <= DRY_DAY_MAX_MM) {
      dryDaysCount += 1;
      if (activeSpell && contiguous) {
        activeSpell = {
          length: activeSpell.length + 1,
          startDate: activeSpell.startDate,
          endDate: obs.date,
        };
      } else {
        activeSpell = {
          length: 1,
          startDate: obs.date,
          endDate: obs.date,
        };
      }
      if (!longestDrySpell || activeSpell.length > longestDrySpell.length) {
        longestDrySpell = activeSpell;
      }
    } else {
      activeSpell = null;
    }

    prevDate = obs.date;
  }

  return {
    dryDaysCount,
    missingDaysCount,
    zeroRainDaysCount,
    heavyDaysCount,
    veryHeavyDaysCount,
    longestDrySpell,
    finalDrySpell: activeSpell,
  };
}

export function escapeCsvCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '';
  const text = String(value);
  if (/[",\r\n]/.test(text)) {
    return `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

export function buildDailyRainfallCsv(
  observations: DailyObservation[],
  spatialQuality: SpatialQualityMetadata
): string {
  const header = [
    'Date',
    'District',
    'Daily Rainfall (mm)',
    'Spatial Coverage (%)',
    'Spatial Quality Flag',
  ].join(',');

  const lines = observations.map((obs) =>
    [
      escapeCsvCell(obs.date),
      escapeCsvCell(obs.district || spatialQuality.district),
      obs.rainfall_mm === null || obs.rainfall_mm === undefined
        ? ''
        : escapeCsvCell(obs.rainfall_mm),
      escapeCsvCell(spatialQuality.spatial_coverage_pct.toFixed(2)),
      escapeCsvCell(spatialQuality.spatial_quality_flag),
    ].join(',')
  );

  return [header, ...lines].join('\n');
}

export function makeDailyCsvFilename(district: string, startDate: string, endDate: string): string {
  const safeDistrict = district.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  return `heatwatch-rf25-daily-${safeDistrict}-${startDate}-to-${endDate}.csv`;
}

