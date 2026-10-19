'use client';

import { useEffect, useState } from 'react';
import { AlertCircle, ArrowUpRight, Bot, Database, Droplets, Layers, Radar, Search, ShieldCheck } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
type Overview = { status: string; rows: number; regions: number; scope?: string; date_range?: { start: string; end: string }; model_counts: Record<string, number>; overlap: Record<string, number>; metadata?: { input?: string } };
type TimelinePoint = { observation_date: string; rainfall_mm: number; isolation_forest_anomalies: number; autoencoder_anomalies: number; observations: number };
type Observation = { region_id: string; observation_date: string; rainfall_mm: number; rainfall_7d_mm: number; rainfall_30d_mm: number; consecutive_dry_days: number; annual_rainfall_anomaly_mm: number; isolation_forest_score: number; isolation_forest_is_anomaly: boolean; autoencoder_score: number; autoencoder_is_anomaly: boolean };
type ObservationsResponse = { total: number; observations: Observation[] };
type ForecastResponse = { status: string; forecasts: Array<{ region_id: string; as_of_date: string; forecast_date: string; predicted_rainfall_mm: number; recent_rainfall_mm: number }>; metrics: { mae_mm?: number; rmse_mm?: number } };

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${API}${path}`);
  if (!response.ok) throw new Error(`Request failed (${response.status})`);
  return response.json();
}

export default function Page() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [timeline, setTimeline] = useState<TimelinePoint[]>([]);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [regions, setRegions] = useState<string[]>([]);
  const [region, setRegion] = useState('');
  const [model, setModel] = useState('either');
  const [anomalyOnly, setAnomalyOnly] = useState(true);
  const [question, setQuestion] = useState('What should I know about this rainfall signal?');
  const [answer, setAnswer] = useState<{ text: string; sources: Array<{ title: string; source_url: string }> } | null>(null);
  const [selectedPoint, setSelectedPoint] = useState<TimelinePoint | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    get<{ regions: string[] }>('/api/drought/regions')
      .then((regionData) => { setRegions(regionData.regions); })
      .catch(() => { setError('The comparison API is unavailable. Start the backend to load verified results.'); setLoading(false); });
  }, []);

  useEffect(() => {
    const query = region ? `?region_id=${encodeURIComponent(region)}` : '';
    const summary = get<Overview>(`/api/drought/model-comparison/overview${query}`);
    const chart = get<{ timeline: TimelinePoint[] }>(`/api/drought/model-comparison/timeline${query}`);
    const observationQuery = new URLSearchParams({ model, anomaly_only: String(anomalyOnly), limit: '18' });
    if (region) observationQuery.set('region_id', region);
    const forecastQuery = region ? `?region_id=${encodeURIComponent(region)}` : '';
    Promise.all([summary, chart, get<ObservationsResponse>(`/api/drought/model-comparison/observations?${observationQuery.toString()}`), get<ForecastResponse>(`/api/drought/forecast${forecastQuery}`)])
      .then(([summaryData, chartData, observationData, forecastData]) => { setOverview(summaryData); setTimeline(chartData.timeline); setObservations(observationData.observations); setForecast(forecastData); setSelectedPoint(null); setLoading(false); })
      .catch(() => { setError('The comparison API is unavailable. Start the backend to load verified results.'); setTimeline([]); setObservations([]); setLoading(false); });
  }, [region, model, anomalyOnly]);

  async function askAssistant() {
    const response = await fetch(`${API}/api/drought/assistant`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ assessment: { region_id: region || 'Maharashtra', category: 'historical rainfall anomaly', observation_date: overview?.date_range?.end || 'unknown' }, question }) });
    if (response.ok) setAnswer(await response.json());
  }

  const maxRainfall = Math.max(...timeline.map((point) => point.rainfall_mm), 1);
  const counts = overview?.model_counts || {};
  return <main className="comparison-shell">
    <header className="comparison-header">
      <a className="comparison-brand" href="/"><span className="comparison-mark"><Droplets size={21} /></span><span><strong>MAHARASHTRA</strong><small>RAINFALL ANOMALY LAB</small></span></a>
      <nav className="comparison-nav"><a className="active" href="/">Comparison</a><a href="/districts">Regions</a><a href="/sources">Methods & sources</a></nav>
      <span className="comparison-live"><i />{loading ? 'Loading' : error ? 'Offline' : 'Models online'}</span>
    </header>
    <section className="comparison-hero"><div><span className="comparison-kicker">UNSUPERVISED CLIMATE SIGNALS / 01</span><h1>Find the unusual<br /><em>without overclaiming.</em></h1><p>Two independent models scan historical rainfall patterns across Maharashtra. An anomaly is a statistical signal, not a drought declaration.</p></div><div className="hero-instrument"><Radar size={31} /><span>LAST TRAINED</span><strong>{overview?.date_range?.end || '—'}</strong><small>historical observations</small></div></section>
    {error && <div className="comparison-alert"><AlertCircle size={16} />{error}</div>}
    <section className="comparison-explainer"><div><span className="comparison-kicker">HOW TO READ THIS</span><h2>Three simple questions</h2></div><div className="explainer-step"><b>01</b><span><strong>What happened?</strong><small>Rainfall is compared with patterns in the training data.</small></span></div><div className="explainer-step"><b>02</b><span><strong>What looks unusual?</strong><small>Each model flags observations that look statistically different.</small></span></div><div className="explainer-step"><b>03</b><span><strong>What does it mean?</strong><small>Agreement is useful evidence for review, not a drought verdict.</small></span></div></section>
    <section className="comparison-kpis">
      <Metric icon={<Database />} label="Observations scored" value={overview ? overview.rows.toLocaleString() : '—'} note={overview?.metadata?.input?.split('\\').pop() || 'Awaiting artifact'} />
      <Metric icon={<Layers />} label="Flagged by either model" value={overview ? String(counts.either || 0) : '—'} note="Union of both signals" />
      <Metric icon={<ShieldCheck />} label="Models agree" value={overview ? String(overview.overlap.both || 0) : '—'} note="Shared anomaly flags" />
      <Metric icon={<ArrowUpRight />} label="Regions covered" value={overview ? String(overview.regions) : '—'} note="Maharashtra coverage" />
    </section>
    <section className="comparison-controls"><label><Search size={15} />Region<select value={region} onChange={(event) => setRegion(event.target.value)}><option value="">All Maharashtra</option>{regions.map((item) => <option key={item}>{item}</option>)}</select></label><label>Signal<select value={model} onChange={(event) => setModel(event.target.value)}><option value="either">Either model</option><option value="both">Both models</option><option value="isolation_forest">Isolation Forest</option><option value="autoencoder">Autoencoder</option></select></label><label className="toggle-label"><input type="checkbox" checked={anomalyOnly} onChange={(event) => setAnomalyOnly(event.target.checked)} /> Flagged observations only</label></section>
    <section className="forecast-strip"><div><span className="comparison-kicker">SHORT-HORIZON PREDICTION</span><h2>Next-day rainfall baseline</h2><p>Trained on recent district rainfall history. This is a forecast of rainfall amount, not a drought warning.</p></div><div className="forecast-value"><strong>{forecast?.forecasts.length === 1 ? `${forecast.forecasts[0].predicted_rainfall_mm.toFixed(1)} mm` : forecast?.forecasts.length ? `${forecast.forecasts.length} districts` : '—'}</strong><span>{forecast?.forecasts.length === 1 ? `${forecast.forecasts[0].region_id} · ${forecast.forecasts[0].forecast_date}` : 'Select one region for a forecast'}</span></div><div className="forecast-quality"><span>Test MAE</span><b>{forecast?.metrics.mae_mm ? `${forecast.metrics.mae_mm.toFixed(2)} mm` : '—'}</b><small>held-out baseline error</small></div></section>
    <div className="comparison-grid">
      <section className="comparison-panel timeline-panel"><PanelTitle icon={<Radar />} title="Rainfall timeline" detail={region || 'All regions'} /><div className="timeline-chart">{timeline.slice(-60).map((point) => <button className={selectedPoint?.observation_date === point.observation_date ? 'timeline-bar selected' : 'timeline-bar'} key={point.observation_date} title={`${point.observation_date}: ${point.rainfall_mm.toFixed(1)} mm`} onClick={() => setSelectedPoint(point)}><i style={{ height: `${Math.max(4, point.rainfall_mm / maxRainfall * 100)}%` }} /><b className={point.isolation_forest_anomalies + point.autoencoder_anomalies > 0 ? 'flag' : ''} /></button>)}</div><div className="timeline-axis"><span>{timeline[0]?.observation_date || '—'}</span><span>Click a day to inspect it · daily mean rainfall</span><span>{timeline[timeline.length - 1]?.observation_date || '—'}</span></div>{selectedPoint && <div className="timeline-readout"><strong>{selectedPoint.observation_date}</strong><span>{selectedPoint.rainfall_mm.toFixed(1)} mm average rainfall</span><b>{selectedPoint.isolation_forest_anomalies + selectedPoint.autoencoder_anomalies} model flags across {selectedPoint.observations} observations</b></div>}</section>
      <section className="comparison-panel overlap-panel"><PanelTitle icon={<Layers />} title="Model overlap" detail="Training output" /><div className="overlap-visual"><div className="overlap-circle isolation">{counts.isolation_forest || 0}<small>Isolation</small></div><div className="overlap-circle autoencoder">{counts.autoencoder || 0}<small>Autoencoder</small></div><div className="overlap-center">{overview?.overlap.both || 0}<small>agree</small></div></div><div className="overlap-legend"><span><i className="dot isolation-dot" />Isolation Forest only <b>{overview?.overlap.isolation_only || 0}</b></span><span><i className="dot auto-dot" />Autoencoder only <b>{overview?.overlap.autoencoder_only || 0}</b></span><span><i className="dot both-dot" />Both models <b>{overview?.overlap.both || 0}</b></span></div></section>
    </div>
    <section className="comparison-panel observations-panel"><PanelTitle icon={<Database />} title="Flagged observations" detail={`${observations.length} shown`} /><div className="observation-table"><div className="observation-head"><span>Region / date</span><span>Rainfall</span><span>Dry streak</span><span>Model signal</span></div>{observations.map((item) => <div className="observation-row" key={`${item.region_id}-${item.observation_date}`}><span><strong>{item.region_id}</strong><small>{item.observation_date}</small></span><b>{item.rainfall_mm.toFixed(1)} mm</b><span>{item.consecutive_dry_days} days</span><span className="signal-tags">{item.isolation_forest_is_anomaly && <i className="if-tag">IF</i>}{item.autoencoder_is_anomaly && <i className="ae-tag">AE</i>}</span></div>)}{!observations.length && <div className="comparison-empty">No observations match this filter.</div>}</div></section>
    <section className="assistant-panel"><div className="assistant-intro"><span className="assistant-icon"><Bot size={20} /></span><div><span className="comparison-kicker">CLIMATE INTELLIGENCE ASSISTANT</span><h2>Ask about the signal</h2><p>Answers are grounded in retrieved source material and will state when evidence is unavailable.</p></div></div><div className="assistant-form"><input value={question} onChange={(event) => setQuestion(event.target.value)} /><button className="comparison-button" onClick={() => void askAssistant}>Ask assistant</button></div>{answer && <div className="assistant-answer"><p>{answer.text}</p>{answer.sources.map((source) => <a href={source.source_url} target="_blank" rel="noreferrer" key={source.source_url}>{source.title} ↗</a>)}</div>}</section>
    <footer className="comparison-footer">Historical rainfall pattern analysis · Models are unsupervised · No official drought risk is predicted</footer>
  </main>;
}

function Metric({ icon, label, value, note }: { icon: React.ReactNode; label: string; value: string; note: string }) { return <div className="comparison-metric"><span>{icon}</span><small>{label}</small><strong>{value}</strong><em>{note}</em></div>; }
function PanelTitle({ icon, title, detail }: { icon: React.ReactNode; title: string; detail: string }) { return <div className="comparison-panel-title"><span>{icon}<h2>{title}</h2></span><small>{detail}</small></div>; }
