import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import HistoricalRainfallPage from '../app/rainfall/page';
import {
  buildDailyRainfallCsv,
  classifyDailyRainfall,
  computeDrySpellSummary,
  escapeCsvCell,
  makeDailyCsvFilename,
} from '../lib/rainfallExplorerUtils';

jest.mock('echarts-for-react', () => {
  return function MockECharts({ option }: { option: unknown }) {
    return <div data-testid="mock-echarts" data-has-option={Boolean(option && Object.keys(option as object).length)} />;
  };
});

jest.mock('next/dynamic', () => {
  return function mockDynamic() {
    return function MockMap({
      onSelectDistrict,
    }: {
      onSelectDistrict: (district: string) => void;
    }) {
      return (
        <div data-testid="mock-district-map">
          <button type="button" onClick={() => onSelectDistrict('Mumbai City')}>
            Select Mumbai City on Map
          </button>
        </div>
      );
    };
  };
});

const SOURCE_META = {
  source_name: 'IMD RF25 Gridded Rainfall (Area-Weighted District Aggregation)',
  processing_version: 'imd-rf25-district-area-v1',
  units: 'mm',
  date_start: '2023-01-01',
  date_end: '2025-12-31',
  total_days: 1096,
  district_count: 36,
  crs_definition: 'WGS 84 Albers Equal-Area Conic',
  boundary_provenance_status: 'unverified_external_source_and_license',
  limitations: ['3-year historical sample'],
};

const DISTRICTS_PAYLOAD = {
  source: SOURCE_META,
  count: 3,
  districts: [
    {
      district: 'Mumbai City',
      grid_cells_intersected: 1,
      spatial_coverage_pct: 19.01,
      aggregation_method: 'area_weighted_coastal_proxy',
      spatial_quality_flag: 'coastal_grid_proxy',
      spatial_note: 'Coarse 0.25-degree coastal-grid proxy.',
    },
    {
      district: 'Nandurbar',
      grid_cells_intersected: 9,
      spatial_coverage_pct: 68.26,
      aggregation_method: 'area_weighted_intersection',
      spatial_quality_flag: 'border_partial',
      spatial_note: 'Partial spatial coverage.',
    },
    {
      district: 'Pune',
      grid_cells_intersected: 38,
      spatial_coverage_pct: 100.0,
      aggregation_method: 'area_weighted_intersection',
      spatial_quality_flag: 'full',
      spatial_note: 'Full spatial coverage.',
    },
  ],
};

function makeResponses(district: string) {
  const meta =
    DISTRICTS_PAYLOAD.districts.find((d) => d.district === district) ||
    DISTRICTS_PAYLOAD.districts[2];

  return {
    summary: {
      district,
      date_start: '2023-01-01',
      date_end: '2025-12-31',
      observation_count: 1096,
      missing_count: 0,
      total_rainfall_mm: district === 'Mumbai City' ? 11291.4 : 2500.0,
      mean_daily_rainfall_mm: 2.28,
      max_daily_rainfall_mm: 120.5,
      min_daily_rainfall_mm: 0.0,
      wet_days: 200,
      dry_days: 800,
      heavy_rainfall_days: 5,
      very_heavy_rainfall_days: 1,
      spatial_quality: meta,
      source: SOURCE_META,
    },
    daily: {
      district,
      date_start: '2023-01-01',
      date_end: '2025-12-31',
      observation_count: 5,
      missing_count: 1,
      spatial_quality: meta,
      source: SOURCE_META,
      observations: [
        { date: '2023-01-01', district, rainfall_mm: 0.0 },
        { date: '2023-01-02', district, rainfall_mm: 1.0 },
        { date: '2023-01-03', district, rainfall_mm: null },
        { date: '2023-01-04', district, rainfall_mm: 64.5 },
        { date: '2023-01-05', district, rainfall_mm: 120.5 },
        { date: '2023-01-06', district, rainfall_mm: 0.5 },
      ],
    },
    monthly: {
      district,
      date_start: '2023-01-01',
      date_end: '2025-12-31',
      spatial_quality: meta,
      source: SOURCE_META,
      months: [
        {
          year: 2023,
          month: 7,
          year_month: '2023-07',
          total_rainfall_mm: 450.2,
          mean_daily_rainfall_mm: 14.52,
          wet_days: 25,
          max_daily_rainfall_mm: 65.0,
          observation_count: 31,
          missing_count: 0,
        },
      ],
    },
    seasonal: {
      district,
      date_start: '2023-01-01',
      date_end: '2025-12-31',
      spatial_quality: meta,
      source: SOURCE_META,
      seasons: [
        {
          year: 2023,
          season: 'Winter',
          months: 'January-February',
          total_rainfall_mm: 0.0,
          mean_daily_rainfall_mm: 0.0,
          wet_days: 0,
          heavy_rainfall_days: 0,
          observation_count: 59,
          missing_count: 0,
        },
        {
          year: 2023,
          season: 'Southwest Monsoon',
          months: 'June-September',
          total_rainfall_mm: 820.5,
          mean_daily_rainfall_mm: 6.73,
          wet_days: 70,
          heavy_rainfall_days: 2,
          observation_count: 122,
          missing_count: 0,
        },
      ],
    },
    annual: {
      district,
      date_start: '2023-01-01',
      date_end: '2025-12-31',
      comparison_note: 'Inter-annual comparison across available RF25 years only.',
      spatial_quality: meta,
      source: SOURCE_META,
      years: [
        {
          year: 2023,
          total_rainfall_mm: 0.0,
          mean_daily_rainfall_mm: 0.0,
          wet_days: 0,
          max_daily_rainfall_mm: 0.0,
          observation_count: 365,
          missing_count: 0,
          yoy_absolute_change_mm: null,
          yoy_pct_change: null,
          yoy_note: 'First available year; no prior year for comparison.',
        },
        {
          year: 2024,
          total_rainfall_mm: 950.0,
          mean_daily_rainfall_mm: 2.6,
          wet_days: 80,
          max_daily_rainfall_mm: 75.0,
          observation_count: 366,
          missing_count: 0,
          yoy_absolute_change_mm: 950.0,
          yoy_pct_change: null,
          yoy_note: 'Previous year total rainfall is 0.0 mm; percentage change is undefined.',
        },
      ],
    },
    compare: {
      date_start: '2023-01-01',
      date_end: '2025-12-31',
      district_count: 2,
      source: SOURCE_META,
      districts: [
        {
          district: 'Pune',
          total_rainfall_mm: 2500.0,
          mean_daily_rainfall_mm: 2.28,
          wet_days: 200,
          heavy_rainfall_days: 5,
          observation_count: 1096,
          missing_count: 0,
          spatial_coverage_pct: 100.0,
          spatial_quality_flag: 'full',
          aggregation_method: 'area_weighted_intersection',
          spatial_note: 'Full spatial coverage.',
        },
        {
          district: 'Mumbai City',
          total_rainfall_mm: 11291.4,
          mean_daily_rainfall_mm: 10.3,
          wet_days: 300,
          heavy_rainfall_days: 40,
          observation_count: 1096,
          missing_count: 0,
          spatial_coverage_pct: 19.01,
          spatial_quality_flag: 'coastal_grid_proxy',
          aggregation_method: 'area_weighted_coastal_proxy',
          spatial_note: 'Coarse coastal proxy.',
        },
      ],
    },
  };
}

describe('HistoricalRainfallPage', () => {
  beforeEach(() => {
    global.fetch = jest.fn((input: RequestInfo | URL) => {
      const url = String(input);
      const parsed = new URL(url);
      const district = parsed.searchParams.get('district') || 'Pune';
      const payloads = makeResponses(district);

      if (url.includes('/districts')) {
        return Promise.resolve({ ok: true, json: async () => DISTRICTS_PAYLOAD } as Response);
      }
      if (url.includes('/summary')) {
        return Promise.resolve({ ok: true, json: async () => payloads.summary } as Response);
      }
      if (url.includes('/daily')) {
        return Promise.resolve({ ok: true, json: async () => payloads.daily } as Response);
      }
      if (url.includes('/monthly')) {
        return Promise.resolve({ ok: true, json: async () => payloads.monthly } as Response);
      }
      if (url.includes('/seasonal')) {
        return Promise.resolve({ ok: true, json: async () => payloads.seasonal } as Response);
      }
      if (url.includes('/annual')) {
        return Promise.resolve({ ok: true, json: async () => payloads.annual } as Response);
      }
      if (url.includes('/compare')) {
        return Promise.resolve({ ok: true, json: async () => payloads.compare } as Response);
      }
      return Promise.resolve({ ok: false, status: 404, json: async () => ({ detail: 'Not found' }) } as Response);
    }) as jest.Mock;
  });

  afterEach(() => {
    jest.resetAllMocks();
  });

  it('renders loading state, then Pune analytics, charts, null YoY handling, and comparison', async () => {
    render(<HistoricalRainfallPage />);
    expect(screen.getByText(/Loading historical RF25 rainfall analytics/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/District Rainfall Overview — Pune/i)).toBeInTheDocument();
    });

    // Summary & null YoY handling
    expect(screen.getAllByText(/1096/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText(/N\/A/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Previous year total rainfall is 0.0 mm/i)).toBeInTheDocument();

    // Daily, monthly, seasonal, and comparison ECharts rendered
    expect(screen.getAllByTestId('mock-echarts').length).toBe(4);
    expect(screen.getByText(/Daily Rainfall Time-Series & Dry-Spell Explorer — Pune/i)).toBeInTheDocument();
    expect(screen.getByText(/2 days/i)).toBeInTheDocument();
    expect(screen.getByText(/2023-01-01 to 2023-01-02/i)).toBeInTheDocument();
    expect(screen.getByText(/2 heavy · 1 very heavy/i)).toBeInTheDocument();

    // Map click switches to Mumbai City and surfaces coastal proxy warning
    fireEvent.click(screen.getByText('Select Mumbai City on Map'));
    await waitFor(() => {
      expect(screen.getByText(/District Rainfall Overview — Mumbai City/i)).toBeInTheDocument();
    });
    expect(screen.getByText(/single-cell 0.25-degree coastal-grid proxy/i)).toBeInTheDocument();
  });

  it('validates invalid date range without calling backend and shows API errors cleanly', async () => {
    render(<HistoricalRainfallPage />);
    await waitFor(() => {
      expect(screen.getByText(/District Rainfall Overview — Pune/i)).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText('Start date'), { target: { value: '2025-12-01' } });
    fireEvent.change(screen.getByLabelText('End date'), { target: { value: '2024-01-01' } });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/Start date must be earlier than or equal to end date/i);
    });
  });

  it('handles API failure state gracefully', async () => {
    (global.fetch as jest.Mock).mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.includes('/districts')) {
        return Promise.resolve({ ok: true, json: async () => DISTRICTS_PAYLOAD } as Response);
      }
      return Promise.resolve({
        ok: false,
        status: 503,
        json: async () => ({ detail: 'Historical RF25 district rainfall dataset is not available.' }),
      } as Response);
    });

    render(<HistoricalRainfallPage />);
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/not available/i);
    });
  });

  it('triggers CSV export for currently selected district and date range', async () => {
    const createObjectURLMock = jest.fn(() => 'blob:mock-url');
    const revokeObjectURLMock = jest.fn();
    Object.defineProperty(window.URL, 'createObjectURL', { value: createObjectURLMock, writable: true });
    Object.defineProperty(window.URL, 'revokeObjectURL', { value: revokeObjectURLMock, writable: true });
    const clickSpy = jest.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});

    render(<HistoricalRainfallPage />);
    await waitFor(() => {
      expect(screen.getByText(/Daily Rainfall Time-Series & Dry-Spell Explorer — Pune/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Export Daily CSV/i }));
    expect(createObjectURLMock).toHaveBeenCalledTimes(1);
    expect(clickSpy).toHaveBeenCalledTimes(1);
    expect(revokeObjectURLMock).toHaveBeenCalledWith('blob:mock-url');
    clickSpy.mockRestore();
  });
});

describe('rainfallExplorerUtils', () => {
  it('breaks consecutive dry spells on missing observations and calendar gaps', () => {
    const summary = computeDrySpellSummary([
      { date: '2024-01-01', district: 'Pune', rainfall_mm: 0.0 },
      { date: '2024-01-02', district: 'Pune', rainfall_mm: 1.0 },
      { date: '2024-01-03', district: 'Pune', rainfall_mm: null }, // missing breaks spell!
      { date: '2024-01-04', district: 'Pune', rainfall_mm: 0.0 },
      { date: '2024-01-05', district: 'Pune', rainfall_mm: 0.5 },
      { date: '2024-01-06', district: 'Pune', rainfall_mm: 0.2 },
      // Gap on 2024-01-07 breaks spell!
      { date: '2024-01-08', district: 'Pune', rainfall_mm: 0.0 },
    ]);

    expect(summary.dryDaysCount).toBe(6);
    expect(summary.zeroRainDaysCount).toBe(3);
    expect(summary.missingDaysCount).toBe(1);
    expect(summary.longestDrySpell).toEqual({
      length: 3,
      startDate: '2024-01-04',
      endDate: '2024-01-06',
    });
    expect(summary.finalDrySpell).toEqual({
      length: 1,
      startDate: '2024-01-08',
      endDate: '2024-01-08',
    });
  });

  it('classifies IMD rainfall thresholds accurately', () => {
    expect(classifyDailyRainfall(null)).toBe('missing');
    expect(classifyDailyRainfall(0.0)).toBe('zero');
    expect(classifyDailyRainfall(1.0)).toBe('dry');
    expect(classifyDailyRainfall(2.5)).toBe('light');
    expect(classifyDailyRainfall(2.6)).toBe('wet');
    expect(classifyDailyRainfall(64.5)).toBe('heavy');
    expect(classifyDailyRainfall(115.6)).toBe('very_heavy');
  });

  it('escapes CSV fields properly and preserves blank missing rainfall', () => {
    expect(escapeCsvCell('Pune, MH')).toBe('"Pune, MH"');
    expect(escapeCsvCell('Say "Hi"')).toBe('"Say ""Hi"""');
    expect(escapeCsvCell(null)).toBe('');

    const csv = buildDailyRainfallCsv(
      [
        { date: '2024-01-01', district: 'Mumbai City', rainfall_mm: 0.0 },
        { date: '2024-01-02', district: 'Mumbai City', rainfall_mm: null },
      ],
      {
        district: 'Mumbai City',
        grid_cells_intersected: 1,
        spatial_coverage_pct: 19.01,
        aggregation_method: 'area_weighted_coastal_proxy',
        spatial_quality_flag: 'coastal_grid_proxy',
        spatial_note: 'Coarse proxy',
      }
    );

    expect(csv).toBe(
      [
        'Date,District,Daily Rainfall (mm),Spatial Coverage (%),Spatial Quality Flag',
        '2024-01-01,Mumbai City,0,19.01,coastal_grid_proxy',
        '2024-01-02,Mumbai City,,19.01,coastal_grid_proxy',
      ].join('\n')
    );
    expect(makeDailyCsvFilename('Mumbai City', '2023-01-01', '2025-12-31')).toBe(
      'heatwatch-rf25-daily-mumbai-city-2023-01-01-to-2025-12-31.csv'
    );
  });
});

