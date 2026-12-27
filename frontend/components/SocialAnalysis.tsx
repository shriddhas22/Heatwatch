'use client';

import { useEffect, useMemo, useState, type ReactNode } from 'react';
import ReactECharts from 'echarts-for-react';
import { Activity, BarChart3, Search } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type CountItem = { term: string; count: number };
type ActivityByMonth = { month: string; count: number };
type ActivityByYear = { year: number; count: number };
type Overview = {
  dataset: {
    id?: string;
    name: string;
    source_revision: string;
    source_path: string;
    platform: string;
    language: string;
    license: string;
    description: string;
    limitations: string[];
  };
  total: number;
  sentiment_method: { name: string; version: string; thresholds: string; note: string };
  sentiment_counts: Record<string, number>;
  date_range: { start: string | null; end: string | null };
  monthly_counts: ActivityByMonth[];
  yearly_counts: ActivityByYear[];
  top_terms: CountItem[];
};

const sentimentOptions = [
  { label: 'Positive', key: 'positive', color: '#29866e' },
  { label: 'Neutral', key: 'neutral', color: '#94a5aa' },
  { label: 'Negative', key: 'negative', color: '#cc6258' },
];

function percent(value: number, total: number) {
  return total ? `${((value / total) * 100).toFixed(1)}%` : '0.0%';
}

export default function SocialAnalysis() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API}/social/overview`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error(`Social analytics request failed (${response.status})`);
        setOverview(await response.json());
      })
      .catch((reason: unknown) => {
        if (reason instanceof DOMException && reason.name === 'AbortError') return;
        setError(reason instanceof Error ? reason.message : 'Unable to load social analytics.');
      })
      .finally(() => setLoading(false));
    return () => controller.abort();
  }, []);

  const monthOption = useMemo(() => ({
    color: ['#287ba3'],
    tooltip: { trigger: 'axis', valueFormatter: (value: number) => value.toLocaleString() },
    grid: { left: 45, right: 18, top: 18, bottom: 34 },
    xAxis: {
      type: 'category',
      data: (overview?.monthly_counts ?? []).map((item) => item.month),
      axisLabel: { color: '#5e7380', fontSize: 10, interval: Math.max(0, Math.floor((overview?.monthly_counts.length ?? 0) / 10) - 1) },
      axisLine: { lineStyle: { color: '#dfe8e9' } },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { color: '#5e7380', fontSize: 10 },
      splitLine: { lineStyle: { color: '#edf2f4' } },
    },
    series: [{
      name: 'Tweets',
      type: 'bar',
      data: (overview?.monthly_counts ?? []).map((item) => item.count),
      itemStyle: { color: '#287ba3', borderRadius: [3, 3, 0, 0] },
      barMaxWidth: 16,
    }],
  }), [overview]);

  const yearOption = useMemo(() => ({
    color: ['#29866e'],
    tooltip: { trigger: 'axis', valueFormatter: (value: number) => value.toLocaleString() },
    grid: { left: 45, right: 18, top: 18, bottom: 34 },
    xAxis: {
      type: 'category',
      data: (overview?.yearly_counts ?? []).map((item) => String(item.year)),
      axisLabel: { color: '#5e7380', fontSize: 10 },
      axisLine: { lineStyle: { color: '#dfe8e9' } },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      axisLabel: { color: '#5e7380', fontSize: 10 },
      splitLine: { lineStyle: { color: '#edf2f4' } },
    },
    series: [{
      name: 'Tweets',
      type: 'bar',
      data: (overview?.yearly_counts ?? []).map((item) => item.count),
      itemStyle: { color: '#29866e', borderRadius: [3, 3, 0, 0] },
      barMaxWidth: 34,
    }],
  }), [overview]);

  if (loading) {
    return <div className="historical-weather-status">Loading local social dataset analysis…</div>;
  }

  if (error) {
    return <div className="historical-weather-status error" role="alert">{error}</div>;
  }

  if (!overview || !overview.total) {
    return (
      <>
        <SocialHeading />
        <div className="demo-empty-state panel">No usable List workbook records are available. Run the documented local import command after checking the dataset path.</div>
      </>
    );
  }

  const isSyntheticDemo = overview.dataset.id === 'synthetic-social-demo';
  const sentiments = sentimentOptions.map(({ key, label, color }) => ({
    key, label, color, count: overview.sentiment_counts[key] ?? 0,
  }));

  return (
    <>
      <SocialHeading isSyntheticDemo={isSyntheticDemo} />
      <section className="demo-disclosure" role="note">
        {isSyntheticDemo
          ? 'Locally seeded synthetic demonstration posts only — not live monitoring and not the historical 2010–2017 Twitter archive.'
          : 'Local, keyword-collected archive only — not live monitoring or a representative survey. The archive provides no tweet IDs, author location, or geographic coordinates, so no Maharashtra location is inferred. Its source, collection method, timezone, and reuse license were not included. Tweet text and source keys are therefore excluded from API responses and the dashboard.'}
      </section>

      <div className="social-grid">
        <Kpi
          label={isSyntheticDemo ? 'Seeded demo records' : 'Deduplicated records'}
          value={overview.total.toLocaleString()}
          detail={isSyntheticDemo ? 'Local demonstration seed (seed_db.py)' : 'List workbooks only; composite timestamp + text key'}
          tone="blue"
        />
        <section className="panel topics">
          <PanelTitle title="Dataset coverage" icon={<Activity size={16} />} />
          <p>{overview.dataset.description}</p>
          <p><strong>Source date range:</strong> {overview.date_range.start ?? 'Unavailable'} to {overview.date_range.end ?? 'Unavailable'}</p>
          <small>
            {isSyntheticDemo
              ? 'Synthetic demonstration timestamps stored locally in heatwatch.db.'
              : 'Workbook timestamps have no documented timezone; chart dates use the stored values without timezone conversion.'}
          </small>
        </section>
      </div>

      <div className="social-analysis-grid">
        <section className="panel social-chart-panel">
          <PanelTitle title="Tweet activity by month" icon={<BarChart3 size={16} />} />
          <ReactECharts option={monthOption} style={{ height: 280, width: '100%' }} notMerge lazyUpdate />
        </section>
        <section className="panel social-chart-panel">
          <PanelTitle title="Tweet activity by year" icon={<BarChart3 size={16} />} />
          <ReactECharts option={yearOption} style={{ height: 280, width: '100%' }} notMerge lazyUpdate />
        </section>

        <section className="panel sentiment-panel">
          <PanelTitle title="Exploratory sentiment (VADER)" icon={<Activity size={16} />} />
          {sentiments.map(({ key, label, count, color }) => (
            <div className="sentiment-bar-row" key={key}>
              <div><span>{label}</span><strong>{count.toLocaleString()}</strong><small>{percent(count, overview.total)}</small></div>
              <span className={`sentiment-bar ${key}`}><i style={{ width: `${(count / overview.total) * 100}%`, backgroundColor: color }} /></span>
            </div>
          ))}
          <small className="social-method-note">{overview.sentiment_method.name} {overview.sentiment_method.version}: {overview.sentiment_method.thresholds}. {overview.sentiment_method.note}</small>
        </section>

        <section className="panel">
          <PanelTitle title="Frequent terms, not topics" icon={<Search size={16} />} />
          <p className="social-panel-note">Simple English token frequency after removing common stop words, URLs, and query terms.</p>
          <div className="social-chip-list">
            {overview.top_terms.map((item) => (
              <span className="social-chip" key={item.term}>{item.term}<b>{item.count.toLocaleString()}</b></span>
            ))}
            {!overview.top_terms.length && <p className="demo-empty-state">No terms available.</p>}
          </div>
        </section>
      </div>

      <section className="panel social-attribution">
        <PanelTitle title="Source, method, and limitations" icon={<Activity size={16} />} />
        <p><strong>Local source:</strong> <code>{overview.dataset.source_path}</code> — {overview.dataset.source_revision}.</p>
        {!isSyntheticDemo && (
          <>
            <p><strong>Searches represented:</strong> “heat wave india” and “heatwave india”; monthly files under <code>List</code> only. The separate <code>Count</code> workbooks were not treated as tweets or imported.</p>
            <p><strong>Processing:</strong> 141,606 source rows inspected; missing text excluded; duplicate rows collapsed using normalized timestamp plus case-folded text. No tweet identifier exists, so this key is an approximation and may collapse distinct identical posts. No source timestamps were timezone-converted.</p>
            <p><strong>Sentiment:</strong> application-calculated VADER scores, not dataset annotations. VADER is English-oriented; language was not supplied or validated, scores were not evaluated on this corpus, and classifications are exploratory only.</p>
            <p><strong>Terms:</strong> token frequencies, not a topic model. No hashtags are separately provided. No post-level geographic field exists, so social counts are not joined to Maharashtra weather records.</p>
            <p><strong>Use terms:</strong> No license, source collector, or platform reuse documentation was included with the provided archive. The dashboard does not display tweet text or per-tweet source identifiers; confirm rights before redistribution or public deployment.</p>
          </>
        )}
        {overview.dataset.limitations.map((limitation) => <p key={limitation}>{limitation}</p>)}
      </section>
    </>
  );
}

function SocialHeading({ isSyntheticDemo = false }: { isSyntheticDemo?: boolean }) {
  return (
    <div className="view-heading">
      <div>
        <span className="section-kicker">
          {isSyntheticDemo ? 'SOCIAL DATA / SYNTHETIC DEMO' : 'SOCIAL DATA / LOCAL ARCHIVE'}
        </span>
        <h2>{isSyntheticDemo ? 'Synthetic Social Sentiment Demo' : 'Heatwave Twitter activity'}</h2>
        <p>
          {isSyntheticDemo
            ? 'Seeded demonstration posts (2026); not the 2010–2017 Twitter archive.'
            : 'Keyword-search archive analysis, 2010–2017.'}
        </p>
      </div>
    </div>
  );
}

function Kpi({ label, value, detail, tone }: { label: string; value: string; detail: string; tone: string }) {
  return <section className="kpi"><span className={`kpi-line ${tone}`} /><small>{label}</small><strong>{value}</strong><span className="kpi-detail">{detail}</span></section>;
}

function PanelTitle({ title, icon, action }: { title: string; icon: ReactNode; action?: ReactNode }) {
  return <div className="panel-title"><div>{icon}<h3>{title}</h3></div>{action}</div>;
}
