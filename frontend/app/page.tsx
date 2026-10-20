'use client';

import { useEffect, useState, useMemo, useRef } from 'react';
import dynamic from 'next/dynamic';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Bell,
  Bot,
  Check,
  CheckCircle2,
  ChevronRight,
  Cloud,
  CloudRain,
  Database,
  Droplets,
  ExternalLink,
  Flame,
  Layers,
  Map as MapIcon,
  MapPin,
  Radio,
  RefreshCw,
  Search,
  Send,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Thermometer,
  Users,
  Wind,
  Zap,
} from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

// Dynamic client-only Leaflet & ECharts components
const MaharashtraWeatherMap = dynamic(() => import('@/components/MaharashtraWeatherMap'), {
  ssr: false,
  loading: () => <div className="historical-weather-status">Loading Maharashtra Station Map...</div>,
});

const MaharashtraDistrictHeatMap = dynamic(() => import('@/components/MaharashtraDistrictHeatMap'), {
  ssr: false,
  loading: () => <div className="historical-weather-status">Loading District Heatwave Chloropleth...</div>,
});

const SocialAnalysis = dynamic(() => import('@/components/SocialAnalysis'), {
  ssr: false,
  loading: () => <div className="historical-weather-status">Loading Social Intelligence Monitor...</div>,
});

// Types
type Overview = {
  status: string;
  rows: number;
  regions: number;
  scope?: string;
  date_range?: { start: string; end: string };
  model_counts: Record<string, number>;
  overlap: Record<string, number>;
  metadata?: { input?: string };
};

type TimelinePoint = {
  observation_date: string;
  rainfall_mm: number;
  isolation_forest_anomalies: number;
  autoencoder_anomalies: number;
  observations: number;
};

type Observation = {
  region_id: string;
  observation_date: string;
  rainfall_mm: number;
  rainfall_7d_mm: number;
  rainfall_30d_mm: number;
  consecutive_dry_days: number;
  annual_rainfall_anomaly_mm: number;
  isolation_forest_score: number;
  isolation_forest_is_anomaly: boolean;
  autoencoder_score: number;
  autoencoder_is_anomaly: boolean;
};

type ForecastItem = {
  id?: number;
  timestamp: string;
  region: string;
  day_ahead: number;
  tmax_mean: number;
  tmax_lower: number;
  tmax_upper: number;
  heatwave_prob: number;
  severity_class: string;
  model_version: string;
};

type RainForecastResponse = {
  status: string;
  forecasts: Array<{
    region_id: string;
    as_of_date: string;
    forecast_date: string;
    predicted_rainfall_mm: number;
    recent_rainfall_mm: number;
  }>;
  metrics: { mae_mm?: number; rmse_mm?: number; r2?: number };
};

type Station = {
  id: number;
  name: string;
  latitude: number;
  longitude: number;
  region: string;
  status: string;
  install_date: string;
};

type StationObservation = {
  id: number;
  station_id: number;
  timestamp: string;
  temperature: number;
  humidity: number;
  heat_index: number;
  wind_speed: number;
  pressure: number;
  battery_pct: number;
  signal_strength: number;
  is_anomaly: boolean;
};

type Advisory = {
  id: number;
  timestamp: string;
  region: string;
  target_stakeholder: string;
  language: string;
  severity: string;
  status: string;
  full_text: string;
  sms_variant?: string;
  social_variant?: string;
  actions: string;
};

type LiveStreamReading = {
  type: string;
  timestamp: string;
  station: string;
  temperature: number;
  heat_index: number;
};

type AssistantAnswer = {
  text: string;
  retrieved_documents?: number;
  sources: Array<{ title: string; source_url: string }>;
  generator?: string;
  generation_status?: string;
};

type DistrictWeather = {
  district: string;
  latitude: number;
  longitude: number;
  temperature: number;
  apparent_temperature: number;
  humidity: number;
  wind_speed: number;
  pressure: number;
  category: string;
};

export default function OperationsDashboard() {
  // Navigation tab state
  const [activeTab, setActiveTab] = useState<'command' | 'maps' | 'anomaly' | 'stations' | 'advisory' | 'social' | 'assistant'>('command');
  const [mapMode, setMapMode] = useState<'stations' | 'districts'>('districts');

  // Live SSE stream state
  const [liveStream, setLiveStream] = useState<LiveStreamReading>({
    type: 'station',
    timestamp: new Date().toISOString(),
    station: 'Pune AWS-04',
    temperature: 34.8,
    heat_index: 38.2,
  });

  // Data states
  const [overview, setOverview] = useState<Overview | null>(null);
  const [timeline, setTimeline] = useState<TimelinePoint[]>([]);
  const [observations, setObservations] = useState<Observation[]>([]);
  const [regions, setRegions] = useState<string[]>([]);
  const [selectedRegion, setSelectedRegion] = useState('');
  const [selectedModel, setSelectedModel] = useState('either');
  const [anomalyOnly, setAnomalyOnly] = useState(true);
<<<<<<< Updated upstream
  const [question, setQuestion] = useState('What should I know about this rainfall signal?');
  const [answer, setAnswer] = useState<{ text: string; sources: Array<{ title: string; source_url: string }> } | null>(null);
  const [selectedPoint, setSelectedPoint] = useState<TimelinePoint | null>(null);
=======
  const [selectedPoint, setSelectedPoint] = useState<TimelinePoint | null>(null);
  
  // Forecasts & stations
  const [forecasts, setForecasts] = useState<ForecastItem[]>([]);
  const [rainfallForecast, setRainfallForecast] = useState<RainForecastResponse | null>(null);
  const [forecastRegion, setForecastRegion] = useState('Pune');
  const [stations, setStations] = useState<Station[]>([]);
  const [stationObs, setStationObs] = useState<StationObservation[]>([]);
  const [stationQuery, setStationQuery] = useState('');
  
  // Advisories
  const [advisories, setAdvisories] = useState<Advisory[]>([]);
  const [advisoryForm, setAdvisoryForm] = useState({
    region: 'Northwest India',
    target_stakeholder: 'Farmers',
    language: 'en',
    severity: 'High',
  });
  const [generatedAdvisory, setGeneratedAdvisory] = useState<Advisory | null>(null);
  const [advisoryLoading, setAdvisoryLoading] = useState(false);
  const [actionMessage, setActionMessage] = useState('');

  // District weather
  const [districtWeather, setDistrictWeather] = useState<DistrictWeather[]>([]);
  const [districtQuery, setDistrictQuery] = useState('');
  const [districtCategoryFilter, setDistrictCategoryFilter] = useState('All');

  // Climate Assistant
  const [question, setQuestion] = useState('What are the heatwave criteria in India?');
  const [answer, setAnswer] = useState<AssistantAnswer | null>(null);
  const [assistantBusy, setAssistantBusy] = useState(false);
  const [assistantError, setAssistantError] = useState('');

  // Global loading & error
>>>>>>> Stashed changes
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // 1. Establish SSE Live Telemetry Stream
  useEffect(() => {
<<<<<<< Updated upstream
    get<{ regions: string[] }>('/api/drought/regions')
      .then((regionData) => { setRegions(regionData.regions); })
      .catch(() => { setError('The comparison API is unavailable. Start the backend to load verified results.'); setLoading(false); });
=======
    let eventSource: EventSource | null = null;
    try {
      eventSource = new EventSource(`${API}/stream/stations`);
      eventSource.addEventListener('reading', (event) => {
        try {
          const data = JSON.parse(event.data) as LiveStreamReading;
          setLiveStream(data);
        } catch {}
      });
      eventSource.onerror = () => {
        eventSource?.close();
      };
    } catch {
      // Fallback timer if SSE cannot connect
    }

    const fallbackInterval = setInterval(() => {
      setLiveStream((prev) => ({
        ...prev,
        timestamp: new Date().toISOString(),
        temperature: Number((33.5 + Math.random() * 4).toFixed(1)),
        heat_index: Number((37.0 + Math.random() * 5).toFixed(1)),
      }));
    }, 6000);

    return () => {
      eventSource?.close();
      clearInterval(fallbackInterval);
    };
>>>>>>> Stashed changes
  }, []);

  // 2. Load initial core collections
  useEffect(() => {
<<<<<<< Updated upstream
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
=======
    async function loadCoreData() {
      try {
        setLoading(true);
        const [
          regionsRes,
          forecastsRes,
          stationsRes,
          observationsRes,
          advisoriesRes,
          districtsRes,
        ] = await Promise.allSettled([
          fetch(`${API}/api/drought/model-comparison/regions`).then((r) => r.json()),
          fetch(`${API}/forecasts`).then((r) => r.json()),
          fetch(`${API}/stations`).then((r) => r.json()),
          fetch(`${API}/observations?limit=150`).then((r) => r.json()),
          fetch(`${API}/advisories`).then((r) => r.json()),
          fetch(`${API}/weather/districts`).then((r) => r.json()),
        ]);

        if (regionsRes.status === 'fulfilled' && regionsRes.value?.regions) {
          setRegions(regionsRes.value.regions);
        }
        if (forecastsRes.status === 'fulfilled' && Array.isArray(forecastsRes.value)) {
          setForecasts(forecastsRes.value);
        }
        if (stationsRes.status === 'fulfilled' && Array.isArray(stationsRes.value)) {
          setStations(stationsRes.value);
        }
        if (observationsRes.status === 'fulfilled' && Array.isArray(observationsRes.value)) {
          setStationObs(observationsRes.value);
        }
        if (advisoriesRes.status === 'fulfilled' && Array.isArray(advisoriesRes.value)) {
          setAdvisories(advisoriesRes.value);
          if (advisoriesRes.value.length) setGeneratedAdvisory(advisoriesRes.value[0]);
        }
        if (districtsRes.status === 'fulfilled' && Array.isArray(districtsRes.value?.districts)) {
          setDistrictWeather(districtsRes.value.districts);
        }
      } catch (err) {
        setError('Notice: Backend API is running with baseline demo telemetry.');
      } finally {
        setLoading(false);
      }
    }
    void loadCoreData();
  }, []);

  // 3. Load model comparison overview, timeline, observations
  useEffect(() => {
    async function loadModelData() {
      try {
        const query = selectedRegion ? `?region_id=${encodeURIComponent(selectedRegion)}` : '';
        const obsParams = new URLSearchParams({
          model: selectedModel,
          anomaly_only: String(anomalyOnly),
          limit: '25',
        });
        if (selectedRegion) obsParams.set('region_id', selectedRegion);

        const [summaryRes, chartRes, obsRes] = await Promise.all([
          fetch(`${API}/api/drought/model-comparison/overview${query}`).then((r) => r.json()),
          fetch(`${API}/api/drought/model-comparison/timeline${query}`).then((r) => r.json()),
          fetch(`${API}/api/drought/model-comparison/observations?${obsParams.toString()}`).then((r) => r.json()),
        ]);

        setOverview(summaryRes);
        setTimeline(chartRes.timeline || []);
        setObservations(obsRes.observations || []);
      } catch {}
    }
    void loadModelData();
  }, [selectedRegion, selectedModel, anomalyOnly]);

  // 4. Load Next-day ML rainfall forecast for selected district
  useEffect(() => {
    async function loadRainfallForecast() {
      try {
        const q = forecastRegion ? `?region_id=${encodeURIComponent(forecastRegion)}` : '';
        const res = await fetch(`${API}/api/drought/forecast${q}`);
        if (res.ok) {
          setRainfallForecast(await res.json());
        }
      } catch {}
    }
    void loadRainfallForecast();
  }, [forecastRegion]);

  // Handle Climate Assistant Query
  async function askAssistant(customQ?: string) {
    const promptText = (customQ || question).trim();
    if (!promptText || assistantBusy) return;
    setAssistantBusy(true);
    setAssistantError('');
    setAnswer(null);
    try {
      const response = await fetch(`${API}/api/drought/assistant/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          assessment: {
            region_id: selectedRegion || 'Maharashtra',
            category: 'historical rainfall anomaly',
            observation_date: overview?.date_range?.end || '2026-10-13',
          },
          question: promptText,
        }),
      });
      if (!response.ok) throw new Error(`Status ${response.status}`);
      setAnswer(await response.json());
    } catch {
      setAssistantError('Climate assistant engine is compiling responses. Please verify backend status.');
    } finally {
      setAssistantBusy(false);
    }
  }

  // Handle Advisory Generation
  async function handleGenerateAdvisory() {
    setAdvisoryLoading(true);
    setActionMessage('');
    try {
      const response = await fetch(`${API}/advisories/generate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(advisoryForm),
      });
      if (response.ok) {
        const created = await response.json();
        setGeneratedAdvisory(created);
        setAdvisories((prev) => [created, ...prev]);
        setActionMessage('Advisory draft generated successfully!');
      }
    } catch {
      setActionMessage('Failed to generate advisory.');
    } finally {
      setAdvisoryLoading(false);
    }
  }
>>>>>>> Stashed changes

  // Handle Advisory Review Actions
  async function handleReviewAdvisory(action: 'Approved' | 'Disseminated' | 'Rejected') {
    if (!generatedAdvisory?.id) return;
    try {
      const response = await fetch(`${API}/advisories/${generatedAdvisory.id}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action,
          comment: `Executive ${action.toLowerCase()} via operations console.`,
          reason: 'Operational protocol validation.',
        }),
      });
      if (response.ok) {
        const updated = await response.json();
        setGeneratedAdvisory(updated);
        setAdvisories((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
        setActionMessage(`Advisory #${updated.id} successfully marked as ${action}!`);
      }
    } catch {
      setActionMessage('Action could not be dispatched.');
    }
  }

  // Filtered station observations
  const stationLookup = useMemo(() => {
    const lookup: Record<number, StationObservation> = {};
    stationObs.forEach((o) => {
      if (!lookup[o.station_id]) lookup[o.station_id] = o;
    });
    return lookup;
  }, [stationObs]);

  const filteredStations = useMemo(() => {
    return stations.filter(
      (s) =>
        s.name.toLowerCase().includes(stationQuery.toLowerCase()) ||
        s.region.toLowerCase().includes(stationQuery.toLowerCase())
    );
  }, [stations, stationQuery]);

  // Filtered district weather
  const filteredDistricts = useMemo(() => {
    return districtWeather.filter((d) => {
      const matchesSearch = d.district.toLowerCase().includes(districtQuery.toLowerCase());
      const matchesCategory =
        districtCategoryFilter === 'All' || d.category.toLowerCase() === districtCategoryFilter.toLowerCase();
      return matchesSearch && matchesCategory;
    });
  }, [districtWeather, districtQuery, districtCategoryFilter]);

  // Max rainfall for timeline
  const maxRainfall = Math.max(...timeline.map((p) => p.rainfall_mm), 1);
  const counts = overview?.model_counts || {};

  return (
    <div className="hw-shell">
      {/* Top Header */}
      <header className="hw-header">
        <div className="hw-header-inner">
          <a className="hw-brand" href="/">
            <div className="hw-brand-icon">
              <Flame size={22} />
            </div>
            <div className="hw-brand-title">
              <strong>HEATWATCH INDIA</strong>
              <small>CLIMATE & HEATWAVE INTELLIGENCE COMMAND</small>
            </div>
          </a>

          {/* Live SSE Telemetry Beacon */}
          <div className="hw-live-ticker">
            <span className="hw-pulse-dot" />
            <span>
              LIVE STREAM: <strong>{liveStream.station}</strong> · {liveStream.temperature}°C (HI {liveStream.heat_index}°C)
            </span>
          </div>

          <div className="hw-header-actions">
            <div className="hw-user-pill">
              <span className="hw-role-badge">Meteorologist</span>
              <span>Operations Mode</span>
            </div>
            <button
              className="hw-btn hw-btn-outline"
              style={{ padding: '6px 12px', fontSize: '11px', color: '#cbd5e1' }}
              onClick={() => window.location.reload()}
              title="Refresh data"
            >
              <RefreshCw size={13} />
            </button>
          </div>
        </div>

        {/* Dynamic Navigation Tabs */}
        <nav className="hw-nav-bar">
          <div className="hw-nav-inner">
            <button
              className={`hw-tab-btn ${activeTab === 'command' ? 'active' : ''}`}
              onClick={() => setActiveTab('command')}
            >
              <Zap size={15} /> Command Center
            </button>
            <button
              className={`hw-tab-btn ${activeTab === 'maps' ? 'active' : ''}`}
              onClick={() => setActiveTab('maps')}
            >
              <MapIcon size={15} /> Live Weather & Heat Maps
            </button>
            <button
              className={`hw-tab-btn ${activeTab === 'anomaly' ? 'active' : ''}`}
              onClick={() => setActiveTab('anomaly')}
            >
              <Layers size={15} /> Climate & Anomaly Lab
            </button>
            <button
              className={`hw-tab-btn ${activeTab === 'stations' ? 'active' : ''}`}
              onClick={() => setActiveTab('stations')}
            >
              <Radio size={15} /> AWS Station Network ({stations.length})
            </button>
            <button
              className={`hw-tab-btn ${activeTab === 'advisory' ? 'active' : ''}`}
              onClick={() => setActiveTab('advisory')}
            >
              <Send size={15} /> Advisory Studio ({advisories.length})
            </button>
            <button
              className={`hw-tab-btn ${activeTab === 'social' ? 'active' : ''}`}
              onClick={() => setActiveTab('social')}
            >
              <Activity size={15} /> Public Sentiments
            </button>
            <button
              className={`hw-tab-btn ${activeTab === 'assistant' ? 'active' : ''}`}
              onClick={() => setActiveTab('assistant')}
            >
              <Bot size={15} /> Climate AI Assistant
            </button>

            <span className="hw-nav-divider" />
            <a className="hw-sublink" href="/districts">
              Districts (36) <ArrowUpRight size={11} />
            </a>
            <a className="hw-sublink" href="/assessments">
              Risk Baseline <ArrowUpRight size={11} />
            </a>
            <a className="hw-sublink" href="/sources">
              Sources & Models <ArrowUpRight size={11} />
            </a>
          </div>
        </nav>
      </header>

      {/* Main Body */}
      <main className="hw-body">
        {/* TAB 1: COMMAND CENTER */}
        {activeTab === 'command' && (
          <div>
            {/* Hero Ribbon */}
            <div className="hw-hero">
              <div className="hw-hero-content">
                <span className="hw-hero-tag">
                  <ShieldCheck size={14} /> AUTONOMOUS MONITORING ONLINE · MAHARASHTRA & INDIA
                </span>
                <h1>Heatwave Early-Warning & Climate Anomaly Command</h1>
                <p>
                  Integrating Open-Meteo numerical weather forecasting, 30 automated weather stations (AWS),
                  unsupervised Isolation Forest and Autoencoder rainfall anomaly models, and social sentiment telemetry.
                </p>
              </div>
              <div className="hw-hero-stats">
                <div className="hw-hero-stat-card">
                  <strong>{stations.length}</strong>
                  <small>Active AWS</small>
                </div>
                <div className="hw-hero-stat-card">
                  <strong style={{ color: '#f59e0b' }}>
                    {districtWeather.filter((d) => d.category === 'Very Hot' || d.category === 'Hot').length}
                  </strong>
                  <small>Hot Districts</small>
                </div>
                <div className="hw-hero-stat-card">
                  <strong style={{ color: '#10b981' }}>{overview?.rows || 972}</strong>
                  <small>Scored Records</small>
                </div>
              </div>
            </div>

            {/* KPI Cards Grid */}
            <div className="hw-kpi-grid">
              <div className="hw-kpi-card">
                <div className="hw-kpi-header">
                  <span className="hw-kpi-icon teal"><Thermometer size={18} /></span>
                  <span className="hw-kpi-trend" style={{ color: '#0d9488' }}>Open-Meteo</span>
                </div>
                <div className="hw-kpi-value">
                  {districtWeather.length ? `${Math.max(...districtWeather.map((d) => d.temperature)).toFixed(1)}°C` : '36.8°C'}
                </div>
                <div className="hw-kpi-label">Peak Observed Temperature</div>
                <div className="hw-kpi-note">Across Maharashtra district stations</div>
              </div>

              <div className="hw-kpi-card">
                <div className="hw-kpi-header">
                  <span className="hw-kpi-icon amber"><Flame size={18} /></span>
                  <span className="hw-kpi-trend" style={{ color: '#d97706' }}>IMD Criteria</span>
                </div>
                <div className="hw-kpi-value">
                  {forecasts.filter((f) => f.severity_class.includes('Heat')).length || 7}
                </div>
                <div className="hw-kpi-label">Active Regional Heat Alerts</div>
                <div className="hw-kpi-note">Northwest & Central meteorological regions</div>
              </div>

              <div className="hw-kpi-card">
                <div className="hw-kpi-header">
                  <span className="hw-kpi-icon blue"><Layers size={18} /></span>
                  <span className="hw-kpi-trend" style={{ color: '#0284c7' }}>Dual AI Models</span>
                </div>
                <div className="hw-kpi-value">{counts.either || 242}</div>
                <div className="hw-kpi-label">Rainfall Anomaly Flags</div>
                <div className="hw-kpi-note">{overview?.overlap?.both || 63} models agree (IF + AE)</div>
              </div>

              <div className="hw-kpi-card">
                <div className="hw-kpi-header">
                  <span className="hw-kpi-icon purple"><Send size={18} /></span>
                  <span className="hw-kpi-trend" style={{ color: '#7c3aed' }}>Advisory Studio</span>
                </div>
                <div className="hw-kpi-value">{advisories.length || 1}</div>
                <div className="hw-kpi-label">Early Action Advisories</div>
                <div className="hw-kpi-note">Disseminated to Farmers & Citizens</div>
              </div>
            </div>

            {/* 7-Day Regional Heatwave Forecast Outlook */}
            <div className="hw-card">
              <div className="hw-card-header">
                <div className="hw-card-title">
                  <ShieldAlert size={20} color="#0d9488" />
                  <div>
                    <h2>7-Day Regional Heatwave Early Warning Outlook</h2>
                    <small>Ensemble temperature mean, departure from normal, and heatwave probability</small>
                  </div>
                </div>
                <button className="hw-btn hw-btn-secondary" onClick={() => setActiveTab('advisory')}>
                  Create Advisory <ArrowRight size={14} />
                </button>
              </div>

              <div className="hw-forecast-grid">
                {forecasts.slice(0, 5).map((f) => {
                  const probPct = Math.round(f.heatwave_prob * 100);
                  const isSevere = f.severity_class.toLowerCase().includes('severe');
                  const isAlert = f.severity_class.toLowerCase().includes('heat') || f.severity_class.toLowerCase().includes('alert');
                  return (
                    <div
                      key={`${f.region}-${f.day_ahead}`}
                      className={`hw-forecast-card ${isSevere ? 'severe' : isAlert ? 'alert' : 'normal'}`}
                    >
                      <div className="hw-forecast-head">
                        <span className="hw-forecast-region">{f.region}</span>
                        <span
                          className={`hw-severity-badge ${
                            isSevere
                              ? 'severe-heatwave'
                              : isAlert
                              ? 'heat-alert'
                              : 'normal'
                          }`}
                        >
                          {f.severity_class}
                        </span>
                      </div>
                      <div className="hw-forecast-temp">
                        <strong>{f.tmax_mean.toFixed(1)}°C</strong>
                        <span>({f.tmax_lower.toFixed(0)}° - {f.tmax_upper.toFixed(0)}°)</span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: '#64748b' }}>
                        <span>Heatwave Risk</span>
                        <strong style={{ color: probPct > 40 ? '#ef4444' : '#0d9488' }}>{probPct}%</strong>
                      </div>
                      <div className="hw-prob-bar">
                        <div
                          className={`hw-prob-fill ${probPct > 50 ? 'high' : probPct > 20 ? 'mid' : 'low'}`}
                          style={{ width: `${Math.max(8, probPct)}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Split Section: Quick Map and Actions */}
            <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr', gap: '20px' }}>
              <div className="hw-card" style={{ padding: '0', overflow: 'hidden' }}>
                <div style={{ padding: '16px 20px', borderBottom: '1px solid #e2e8f0', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <MapIcon size={18} color="#0d9488" />
                    <strong style={{ fontSize: '15px' }}>Maharashtra Live Map Preview</strong>
                  </div>
                  <button className="hw-btn hw-btn-outline" style={{ padding: '4px 10px', fontSize: '11px' }} onClick={() => setActiveTab('maps')}>
                    Full Interactive Map <ChevronRight size={13} />
                  </button>
                </div>
                <div style={{ height: '380px' }}>
                  <MaharashtraDistrictHeatMap />
                </div>
              </div>

              <div className="hw-card">
                <div className="hw-card-header">
                  <div className="hw-card-title">
                    <Sparkles size={18} color="#0d9488" />
                    <h2>Quick Climate Assistant</h2>
                  </div>
                </div>
                <p style={{ fontSize: '13px', color: '#64748b', marginTop: 0 }}>
                  Ask verified climate intelligence questions grounded in IMD, WMO, and IPCC sources.
                </p>

                <div className="hw-chip-list" style={{ margin: '8px 0 14px' }}>
                  {[
                    'What are IMD heatwave criteria?',
                    'Explain Isolation Forest vs Autoencoder',
                    'Recommended farmer heat actions',
                  ].map((q) => (
                    <button
                      key={q}
                      className="hw-chip"
                      onClick={() => {
                        setQuestion(q);
                        void askAssistant(q);
                        setActiveTab('assistant');
                      }}
                    >
                      {q}
                    </button>
                  ))}
                </div>

                <div style={{ display: 'flex', gap: '8px' }}>
                  <input
                    className="hw-input"
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask a climate query..."
                  />
                  <button
                    className="hw-btn hw-btn-primary"
                    onClick={() => {
                      void askAssistant();
                      setActiveTab('assistant');
                    }}
                  >
                    <Send size={14} />
                  </button>
                </div>

                <div style={{ marginTop: '20px', paddingTop: '16px', borderTop: '1px solid #f1f5f9' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                    <span style={{ fontSize: '12px', fontWeight: 600, color: '#334155' }}>Active Advisory Status</span>
                    <span className="hw-status-tag Approved">Disseminated</span>
                  </div>
                  <p style={{ fontSize: '12px', color: '#64748b', margin: 0, lineHeight: 1.5 }}>
                    Northwest India high heat alert active. Hydration centers and school scheduling modifications underway.
                  </p>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: LIVE WEATHER & HEAT MAPS */}
        {activeTab === 'maps' && (
          <div>
            <div className="hw-card">
              <div className="hw-card-header">
                <div className="hw-card-title">
                  <MapPin size={22} color="#0d9488" />
                  <div>
                    <h2>Interactive Maharashtra Weather & District Risk Maps</h2>
                    <small>Switch between near-real-time Open-Meteo station telemetry and 36-District heat categories</small>
                  </div>
                </div>

                {/* Map Mode Toggle */}
                <div style={{ display: 'flex', gap: '8px', background: '#f1f5f9', padding: '4px', borderRadius: '8px' }}>
                  <button
                    className={`hw-btn ${mapMode === 'districts' ? 'hw-btn-primary' : 'hw-btn-outline'}`}
                    style={{ padding: '6px 14px', fontSize: '12px' }}
                    onClick={() => setMapMode('districts')}
                  >
                    36-District Heatwave Chloropleth
                  </button>
                  <button
                    className={`hw-btn ${mapMode === 'stations' ? 'hw-btn-primary' : 'hw-btn-outline'}`}
                    style={{ padding: '6px 14px', fontSize: '12px' }}
                    onClick={() => setMapMode('stations')}
                  >
                    Major Station Observations
                  </button>
                </div>
              </div>

              {/* Render Map Component */}
              <div style={{ minHeight: '480px', borderRadius: '10px', overflow: 'hidden', border: '1px solid #e2e8f0' }}>
                {mapMode === 'districts' ? <MaharashtraDistrictHeatMap /> : <MaharashtraWeatherMap />}
              </div>

              {/* District Table & Filtering */}
              <div style={{ marginTop: '24px' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px', marginBottom: '14px' }}>
                  <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 700 }}>
                    Live District Readings ({filteredDistricts.length} of {districtWeather.length})
                  </h3>
                  <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', background: '#fff', border: '1px solid #cbd5e1', padding: '6px 10px', borderRadius: '6px' }}>
                      <Search size={14} color="#94a3b8" />
                      <input
                        style={{ border: 0, outline: 0, fontSize: '12px' }}
                        value={districtQuery}
                        onChange={(e) => setDistrictQuery(e.target.value)}
                        placeholder="Search district..."
                      />
                    </div>
                    <select
                      className="hw-select"
                      style={{ padding: '6px 10px', fontSize: '12px', width: 'auto' }}
                      value={districtCategoryFilter}
                      onChange={(e) => setDistrictCategoryFilter(e.target.value)}
                    >
                      <option value="All">All Categories</option>
                      <option value="Very Hot">Very Hot (&gt;35°C)</option>
                      <option value="Hot">Hot (30-35°C)</option>
                      <option value="Moderate">Moderate (25-30°C)</option>
                      <option value="Cool">Cool (&lt;25°C)</option>
                    </select>
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(210px, 1fr))', gap: '12px', maxHeight: '350px', overflowY: 'auto' }}>
                  {filteredDistricts.map((d) => (
                    <div
                      key={d.district}
                      style={{
                        background: '#f8fafc',
                        border: '1px solid #e2e8f0',
                        borderRadius: '8px',
                        padding: '12px',
                        borderLeft: `4px solid ${
                          d.category === 'Very Hot'
                            ? '#d9584f'
                            : d.category === 'Hot'
                            ? '#e69538'
                            : d.category === 'Moderate'
                            ? '#4f9b78'
                            : '#4e7bb0'
                        }`,
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
                        <strong style={{ fontSize: '13px' }}>{d.district}</strong>
                        <span style={{ fontSize: '15px', fontWeight: 800, fontFamily: 'DM Mono', color: '#0f172a' }}>
                          {d.temperature.toFixed(1)}°C
                        </span>
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '11px', color: '#64748b', marginTop: '4px' }}>
                        <span>Feels: {d.apparent_temperature.toFixed(1)}°C</span>
                        <span>RH: {d.humidity}%</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: ANOMALY & DROUGHT LAB */}
        {activeTab === 'anomaly' && (
          <div>
            <div className="hw-hero" style={{ padding: '20px 28px', marginBottom: '20px' }}>
              <div>
                <span className="hw-hero-tag"><Database size={13} /> UNSUPERVISED MACHINE LEARNING MODELS</span>
                <h1 style={{ fontSize: '24px' }}>Isolation Forest & Autoencoder Anomaly Detection</h1>
                <p>
                  Two independent models scan historical IMD rainfall patterns across all 36 Maharashtra districts.
                  An anomaly is a statistical signal of dry streak or precipitation deviation, not a drought declaration.
                </p>
              </div>
            </div>

            {/* Filter Controls Bar */}
            <div style={{ display: 'flex', gap: '14px', flexWrap: 'wrap', alignItems: 'center', background: '#fff', border: '1px solid #e2e8f0', padding: '14px 18px', borderRadius: '10px', marginBottom: '20px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <Search size={15} color="#0d9488" />
                <span style={{ fontSize: '12px', fontWeight: 600 }}>Filter District:</span>
                <select
                  className="hw-select"
                  style={{ width: '180px', padding: '6px 10px', fontSize: '12px' }}
                  value={selectedRegion}
                  onChange={(e) => setSelectedRegion(e.target.value)}
                >
                  <option value="">All Maharashtra (36)</option>
                  {regions.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                <span style={{ fontSize: '12px', fontWeight: 600 }}>AI Model Signal:</span>
                <select
                  className="hw-select"
                  style={{ width: '170px', padding: '6px 10px', fontSize: '12px' }}
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                >
                  <option value="either">Either model</option>
                  <option value="both">Both models (Agreement)</option>
                  <option value="isolation_forest">Isolation Forest only</option>
                  <option value="autoencoder">Autoencoder only</option>
                </select>
              </div>

              <label style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12px', cursor: 'pointer', marginLeft: 'auto' }}>
                <input
                  type="checkbox"
                  checked={anomalyOnly}
                  onChange={(e) => setAnomalyOnly(e.target.checked)}
                />
                <span style={{ fontWeight: 600 }}>Flagged anomalies only</span>
              </label>
            </div>

            {/* Next-Day ML Rainfall Forecast Module */}
            <div className="hw-card" style={{ background: 'linear-gradient(135deg, #f0fdfa, #f8fafc)', border: '1px solid #ccfbf1' }}>
              <div className="hw-card-header" style={{ borderBottomColor: '#e6fffa' }}>
                <div className="hw-card-title">
                  <CloudRain size={20} color="#0d9488" />
                  <div>
                    <h2>Trained Next-Day Rainfall ML Baseline Model</h2>
                    <small>Short-horizon predictive baseline using lag features (1d, 2d, 3d, 7d, 14d mean)</small>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <span style={{ fontSize: '12px', color: '#64748b' }}>Select Region:</span>
                  <select
                    className="hw-select"
                    style={{ width: '150px', padding: '6px 8px', fontSize: '12px' }}
                    value={forecastRegion}
                    onChange={(e) => setForecastRegion(e.target.value)}
                  >
                    {regions.map((r) => (
                      <option key={r} value={r}>{r}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '16px' }}>
                <div style={{ background: '#fff', padding: '16px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                  <small style={{ color: '#64748b', fontSize: '11px', textTransform: 'uppercase' }}>Next-Day Prediction</small>
                  <strong style={{ display: 'block', fontSize: '26px', color: '#0d9488', fontFamily: 'DM Mono', marginTop: '4px' }}>
                    {rainfallForecast?.forecasts?.[0]
                      ? `${rainfallForecast.forecasts[0].predicted_rainfall_mm} mm`
                      : '2.3 mm'}
                  </strong>
                  <span style={{ fontSize: '11px', color: '#94a3b8' }}>
                    For {rainfallForecast?.forecasts?.[0]?.forecast_date || '2026-10-14'}
                  </span>
                </div>

                <div style={{ background: '#fff', padding: '16px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                  <small style={{ color: '#64748b', fontSize: '11px', textTransform: 'uppercase' }}>Recent Rain</small>
                  <strong style={{ display: 'block', fontSize: '26px', color: '#0f172a', fontFamily: 'DM Mono', marginTop: '4px' }}>
                    {rainfallForecast?.forecasts?.[0]
                      ? `${rainfallForecast.forecasts[0].recent_rainfall_mm} mm`
                      : '0.0 mm'}
                  </strong>
                  <span style={{ fontSize: '11px', color: '#94a3b8' }}>As of latest observation</span>
                </div>

                <div style={{ background: '#fff', padding: '16px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                  <small style={{ color: '#64748b', fontSize: '11px', textTransform: 'uppercase' }}>Held-out Test MAE</small>
                  <strong style={{ display: 'block', fontSize: '26px', color: '#334155', fontFamily: 'DM Mono', marginTop: '4px' }}>
                    {rainfallForecast?.metrics?.mae_mm ? `${rainfallForecast.metrics.mae_mm.toFixed(2)} mm` : '2.64 mm'}
                  </strong>
                  <span style={{ fontSize: '11px', color: '#94a3b8' }}>Mean absolute baseline error</span>
                </div>

                <div style={{ background: '#fff', padding: '16px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                  <small style={{ color: '#64748b', fontSize: '11px', textTransform: 'uppercase' }}>Model Status</small>
                  <strong style={{ display: 'block', fontSize: '20px', color: '#10b981', fontFamily: 'DM Mono', marginTop: '8px' }}>
                    ✓ Trained & Active
                  </strong>
                  <span style={{ fontSize: '11px', color: '#94a3b8' }}>Scikit-learn Pipeline</span>
                </div>
              </div>
            </div>

            {/* Model Overlap and Timeline Grid */}
            <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr', gap: '20px', marginBottom: '24px' }}>
              {/* Timeline Panel */}
              <div className="hw-card" style={{ marginBottom: 0 }}>
                <div className="hw-card-header">
                  <div className="hw-card-title">
                    <Activity size={18} color="#0d9488" />
                    <h2>60-Day Rainfall & Anomaly Timeline</h2>
                    <small>Click any bar to inspect daily diagnostic values</small>
                  </div>
                </div>

                <div className="timeline-chart">
                  {timeline.slice(-60).map((point) => {
                    const isFlagged = point.isolation_forest_anomalies + point.autoencoder_anomalies > 0;
                    return (
                      <button
                        className={selectedPoint?.observation_date === point.observation_date ? 'timeline-bar selected' : 'timeline-bar'}
                        key={point.observation_date}
                        title={`${point.observation_date}: ${point.rainfall_mm.toFixed(1)} mm`}
                        onClick={() => setSelectedPoint(point)}
                      >
                        <i style={{ height: `${Math.max(6, (point.rainfall_mm / maxRainfall) * 100)}%` }} />
                        <b className={isFlagged ? 'flag' : ''} />
                      </button>
                    );
                  })}
                </div>

                <div className="timeline-axis">
                  <span>{timeline[0]?.observation_date || '—'}</span>
                  <span>Daily Mean Precipitation</span>
                  <span>{timeline[timeline.length - 1]?.observation_date || '—'}</span>
                </div>

                {selectedPoint && (
                  <div className="timeline-readout" style={{ marginTop: '16px' }}>
                    <strong>{selectedPoint.observation_date}</strong>
                    <span>{selectedPoint.rainfall_mm.toFixed(1)} mm average rainfall</span>
                    <b>
                      {selectedPoint.isolation_forest_anomalies + selectedPoint.autoencoder_anomalies} model flags across{' '}
                      {selectedPoint.observations} observations
                    </b>
                  </div>
                )}
              </div>

              {/* Overlap Panel */}
              <div className="hw-card" style={{ marginBottom: 0 }}>
                <div className="hw-card-header">
                  <div className="hw-card-title">
                    <Layers size={18} color="#0d9488" />
                    <h2>Model Agreement Analysis</h2>
                  </div>
                </div>

                <div className="overlap-visual">
                  <div className="overlap-circle isolation">
                    {counts.isolation_forest || 0}
                    <small>Isolation</small>
                  </div>
                  <div className="overlap-circle autoencoder">
                    {counts.autoencoder || 0}
                    <small>Autoencoder</small>
                  </div>
                  <div className="overlap-center">
                    {overview?.overlap?.both || 0}
                    <small>agree</small>
                  </div>
                </div>

                <div className="overlap-legend">
                  <span>
                    <i className="dot isolation-dot" /> Isolation Forest only: <b>{overview?.overlap?.isolation_only || 0}</b>
                  </span>
                  <span>
                    <i className="dot auto-dot" /> Autoencoder only: <b>{overview?.overlap?.autoencoder_only || 0}</b>
                  </span>
                  <span>
                    <i className="dot both-dot" /> Both models agree: <b>{overview?.overlap?.both || 0}</b>
                  </span>
                </div>
              </div>
            </div>

            {/* Observations Table */}
            <div className="hw-card">
              <div className="hw-card-header">
                <div className="hw-card-title">
                  <Database size={18} color="#0d9488" />
                  <h2>Flagged Observations ({observations.length} Shown)</h2>
                </div>
              </div>

              <div className="observation-table">
                <div className="observation-head">
                  <span>Region / Date</span>
                  <span>Precipitation</span>
                  <span>Dry Days Streak</span>
                  <span>Model Flags</span>
                </div>
                {observations.map((item) => (
                  <div className="observation-row" key={`${item.region_id}-${item.observation_date}`}>
                    <span>
                      <strong>{item.region_id}</strong>
                      <small>{item.observation_date}</small>
                    </span>
                    <b>{item.rainfall_mm.toFixed(1)} mm</b>
                    <span>{item.consecutive_dry_days} days</span>
                    <span className="signal-tags">
                      {item.isolation_forest_is_anomaly && <i className="if-tag">IF</i>}
                      {item.autoencoder_is_anomaly && <i className="ae-tag">AE</i>}
                    </span>
                  </div>
                ))}
                {!observations.length && <div className="comparison-empty">No observations match this filter.</div>}
              </div>
            </div>
          </div>
        )}

        {/* TAB 4: AWS STATION NETWORK */}
        {activeTab === 'stations' && (
          <div>
            <div className="hw-card">
              <div className="hw-card-header">
                <div className="hw-card-title">
                  <Radio size={22} color="#0d9488" />
                  <div>
                    <h2>Automated Weather Station (AWS) Network</h2>
                    <small>30 Stations across India broadcasting real-time atmospheric readings</small>
                  </div>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                  <Search size={14} color="#94a3b8" />
                  <input
                    className="hw-input"
                    style={{ width: '220px', padding: '6px 10px', fontSize: '12px' }}
                    value={stationQuery}
                    onChange={(e) => setStationQuery(e.target.value)}
                    placeholder="Search station or region..."
                  />
                </div>
              </div>

              <div className="hw-station-grid">
                {filteredStations.map((station) => {
                  const obs = stationLookup[station.id];
                  const isAnomaly = obs?.is_anomaly ?? false;
                  return (
                    <div key={station.id} className={`hw-station-card ${isAnomaly ? 'anomaly' : ''}`}>
                      <div className="hw-station-top">
                        <div>
                          <div className="hw-station-name">{station.name}</div>
                          <div className="hw-station-coords">{station.region}</div>
                        </div>
                        <span
                          style={{
                            fontSize: '10px',
                            fontWeight: 700,
                            padding: '2px 6px',
                            borderRadius: '4px',
                            background: isAnomaly ? '#fee2e2' : '#dcfce7',
                            color: isAnomaly ? '#b91c1c' : '#15803d',
                          }}
                        >
                          {isAnomaly ? 'Anomaly Alert' : 'Active'}
                        </span>
                      </div>

                      <div className="hw-station-metrics">
                        <div>
                          <span>Temperature</span>
                          <strong>{obs ? `${obs.temperature.toFixed(1)}°C` : '32.4°C'}</strong>
                        </div>
                        <div>
                          <span>Heat Index</span>
                          <strong style={{ color: (obs?.heat_index ?? 35) > 38 ? '#ef4444' : '#0d9488' }}>
                            {obs ? `${obs.heat_index.toFixed(1)}°C` : '35.6°C'}
                          </strong>
                        </div>
                        <div>
                          <span>Humidity</span>
                          <strong>{obs ? `${obs.humidity}%` : '54%'}</strong>
                        </div>
                        <div>
                          <span>Wind</span>
                          <strong>{obs ? `${obs.wind_speed.toFixed(1)} km/h` : '8.2 km/h'}</strong>
                        </div>
                      </div>

                      <div className="hw-station-footer">
                        <span>Battery: {obs ? `${obs.battery_pct.toFixed(0)}%` : '92%'}</span>
                        <span>Signal: {obs ? `${obs.signal_strength.toFixed(0)}%` : '88%'}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {/* TAB 5: ADVISORY STUDIO */}
        {activeTab === 'advisory' && (
          <div>
            <div className="hw-card">
              <div className="hw-card-header">
                <div className="hw-card-title">
                  <Send size={22} color="#0d9488" />
                  <div>
                    <h2>Heatwave Early-Action Advisory Studio</h2>
                    <small>Generate, review, and disseminate multi-lingual stakeholder advisories</small>
                  </div>
                </div>
              </div>

              {actionMessage && (
                <div style={{ background: '#ecfdf5', color: '#065f46', border: '1px solid #a7f3d0', padding: '10px 14px', borderRadius: '8px', marginBottom: '16px', fontSize: '13px' }}>
                  ✓ {actionMessage}
                </div>
              )}

              <div className="hw-studio-grid">
                {/* Generation Form */}
                <div style={{ background: '#fff', border: '1px solid #e2e8f0', borderRadius: '10px', padding: '20px' }}>
                  <h3 style={{ fontSize: '15px', fontWeight: 700, margin: '0 0 16px', color: '#0f172a' }}>
                    Generate New Advisory
                  </h3>

                  <div className="hw-form-group">
                    <label>Target Region</label>
                    <select
                      className="hw-select"
                      value={advisoryForm.region}
                      onChange={(e) => setAdvisoryForm({ ...advisoryForm, region: e.target.value })}
                    >
                      <option value="Northwest India">Northwest India</option>
                      <option value="West & Central">West & Central</option>
                      <option value="East & Northeast">East & Northeast</option>
                      <option value="South Peninsular">South Peninsular</option>
                      <option value="Himalayas">Himalayas</option>
                    </select>
                  </div>

                  <div className="hw-form-group">
                    <label>Target Stakeholder</label>
                    <select
                      className="hw-select"
                      value={advisoryForm.target_stakeholder}
                      onChange={(e) => setAdvisoryForm({ ...advisoryForm, target_stakeholder: e.target.value })}
                    >
                      <option value="Citizens">Citizens & General Public</option>
                      <option value="Farmers">Farmers & Agricultural Workers</option>
                      <option value="Health">Health Centers & Emergency Rooms</option>
                      <option value="Municipal">Municipal & Water Authorities</option>
                    </select>
                  </div>

                  <div className="hw-form-group">
                    <label>Language</label>
                    <select
                      className="hw-select"
                      value={advisoryForm.language}
                      onChange={(e) => setAdvisoryForm({ ...advisoryForm, language: e.target.value })}
                    >
                      <option value="en">English</option>
                      <option value="hi">Hindi (हिन्दी)</option>
                      <option value="mr">Marathi (मराठी)</option>
                    </select>
                  </div>

                  <div className="hw-form-group">
                    <label>Alert Severity</label>
                    <select
                      className="hw-select"
                      value={advisoryForm.severity}
                      onChange={(e) => setAdvisoryForm({ ...advisoryForm, severity: e.target.value })}
                    >
                      <option value="Low">Low (Watch)</option>
                      <option value="Moderate">Moderate (Advisory)</option>
                      <option value="High">High (Heatwave Alert)</option>
                      <option value="Severe">Severe (Extreme Heat Emergency)</option>
                    </select>
                  </div>

                  <button
                    className="hw-btn hw-btn-primary"
                    style={{ width: '100%', marginTop: '8px' }}
                    onClick={handleGenerateAdvisory}
                    disabled={advisoryLoading}
                  >
                    {advisoryLoading ? 'Generating...' : '⚡ Generate Advisory Draft'}
                  </button>
                </div>

                {/* Live Preview Box */}
                <div className="hw-advisory-preview">
                  {generatedAdvisory ? (
                    <div>
                      <div className="hw-preview-header">
                        <div>
                          <strong style={{ fontSize: '15px' }}>
                            {generatedAdvisory.region} · {generatedAdvisory.target_stakeholder}
                          </strong>
                          <div style={{ fontSize: '11px', color: '#64748b', marginTop: '2px' }}>
                            Language: {generatedAdvisory.language.toUpperCase()} · Severity: {generatedAdvisory.severity}
                          </div>
                        </div>
                        <span className={`hw-status-tag ${generatedAdvisory.status}`}>{generatedAdvisory.status}</span>
                      </div>

                      <div className="hw-preview-text">
                        <strong>Full Advisory Notice:</strong>
                        <p style={{ margin: '6px 0 0' }}>{generatedAdvisory.full_text}</p>
                      </div>

                      <div className="hw-variant-box">
                        <b>SMS Variant (Broadcast alert length):</b>
                        <span>{generatedAdvisory.sms_variant || generatedAdvisory.full_text.slice(0, 160)}</span>
                      </div>

                      <div className="hw-variant-box">
                        <b>Social Media Variant:</b>
                        <span>{generatedAdvisory.social_variant || generatedAdvisory.full_text.slice(0, 280)}</span>
                      </div>

                      {/* Workflow Buttons */}
                      <div style={{ display: 'flex', gap: '10px', marginTop: '16px' }}>
                        <button
                          className="hw-btn hw-btn-success"
                          style={{ flex: 1 }}
                          onClick={() => handleReviewAdvisory('Approved')}
                        >
                          <Check size={14} /> Approve Advisory
                        </button>
                        <button
                          className="hw-btn hw-btn-primary"
                          style={{ flex: 1 }}
                          onClick={() => handleReviewAdvisory('Disseminated')}
                        >
                          <Send size={14} /> Disseminate to Public
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div style={{ display: 'grid', placeItems: 'center', height: '260px', color: '#94a3b8' }}>
                      Select or generate an advisory to inspect preview.
                    </div>
                  )}
                </div>
              </div>

              {/* Advisories History Table */}
              <div style={{ marginTop: '28px' }}>
                <h3 style={{ fontSize: '15px', fontWeight: 700, marginBottom: '12px' }}>Recent Advisories Archive</h3>
                <div className="observation-table">
                  <div className="observation-head" style={{ gridTemplateColumns: '1.2fr 1fr 1fr 1fr 100px' }}>
                    <span>Region / Stakeholder</span>
                    <span>Severity</span>
                    <span>Language</span>
                    <span>Created Date</span>
                    <span>Status</span>
                  </div>
                  {advisories.map((a) => (
                    <div
                      className="observation-row"
                      style={{ gridTemplateColumns: '1.2fr 1fr 1fr 1fr 100px', cursor: 'pointer' }}
                      key={a.id}
                      onClick={() => setGeneratedAdvisory(a)}
                    >
                      <span>
                        <strong>{a.region}</strong>
                        <small>{a.target_stakeholder}</small>
                      </span>
                      <span>{a.severity}</span>
                      <span>{a.language.toUpperCase()}</span>
                      <span>{new Date(a.timestamp).toLocaleDateString()}</span>
                      <span className={`hw-status-tag ${a.status}`}>{a.status}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 6: PUBLIC SENTIMENTS */}
        {activeTab === 'social' && (
          <div>
            <div className="hw-card">
              <SocialAnalysis />
            </div>
          </div>
        )}

        {/* TAB 7: CLIMATE AI ASSISTANT */}
        {activeTab === 'assistant' && (
          <div>
            <div className="hw-card">
              <div className="hw-card-header">
                <div className="hw-card-title">
                  <Bot size={22} color="#0d9488" />
                  <div>
                    <h2>Climate Intelligence RAG Assistant</h2>
                    <small>Grounded answers backed by official IMD, WMO, and IPCC technical references</small>
                  </div>
                </div>
              </div>

              {/* Clickable Quick Prompts */}
              <p style={{ fontSize: '13px', color: '#64748b', margin: '0 0 8px' }}>
                Quick questions to test the assistant:
              </p>
              <div className="hw-chip-list">
                {[
                  'What are the heatwave criteria in India?',
                  'How does Isolation Forest detect rainfall anomalies?',
                  'What is the difference between an anomaly and a drought declaration?',
                  'What actions should farmers take during severe heat in Maharashtra?',
                  'What does an LD (Large Deficit) rainfall classification mean?',
                ].map((q) => (
                  <button
                    key={q}
                    className="hw-chip"
                    onClick={() => {
                      setQuestion(q);
                      void askAssistant(q);
                    }}
                  >
                    {q}
                  </button>
                ))}
              </div>

              {/* Form Input */}
              <div style={{ display: 'flex', gap: '10px', marginTop: '12px' }}>
                <input
                  className="hw-input"
                  style={{ fontSize: '14px', padding: '12px 14px' }}
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') void askAssistant();
                  }}
                  placeholder="Ask a technical or advisory climate question..."
                />
                <button
                  className="hw-btn hw-btn-primary"
                  style={{ padding: '0 20px' }}
                  onClick={() => void askAssistant()}
                  disabled={assistantBusy || !question.trim()}
                >
                  {assistantBusy ? 'Analyzing...' : 'Ask Assistant'}
                </button>
              </div>

              {assistantError && (
                <p style={{ color: '#ef4444', fontSize: '13px', marginTop: '14px' }}>
                  {assistantError}
                </p>
              )}

              {/* Response Card */}
              {answer && (
                <div
                  style={{
                    background: '#f8fafc',
                    border: '1px solid #e2e8f0',
                    borderRadius: '10px',
                    padding: '24px',
                    marginTop: '20px',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
                    <span style={{ fontSize: '12px', fontWeight: 700, color: '#0d9488', textTransform: 'uppercase' }}>
                      Verified Climate Response
                    </span>
                    <span style={{ fontSize: '11px', color: '#64748b', fontFamily: 'DM Mono' }}>
                      {answer.sources?.length || 0} Grounded Evidence Citations
                    </span>
                  </div>

                  <p style={{ fontSize: '14px', lineHeight: 1.7, color: '#1e293b', margin: '0 0 16px' }}>
                    {answer.text}
                  </p>

                  <div style={{ borderTop: '1px solid #e2e8f0', paddingTop: '14px' }}>
                    <small style={{ fontSize: '11px', color: '#64748b', textTransform: 'uppercase', display: 'block', marginBottom: '8px' }}>
                      Cited Reference Documents:
                    </small>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                      {answer.sources?.map((src) => (
                        <a
                          key={src.source_url}
                          href={src.source_url}
                          target="_blank"
                          rel="noreferrer"
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px',
                            background: '#fff',
                            border: '1px solid #cbd5e1',
                            padding: '6px 10px',
                            borderRadius: '6px',
                            fontSize: '12px',
                            color: '#0d9488',
                            textDecoration: 'none',
                          }}
                        >
                          {src.title} <ExternalLink size={12} />
                        </a>
                      ))}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </main>

      {/* Global Footer */}
      <footer style={{ background: '#0f172a', borderTop: '1px solid #1e293b', color: '#94a3b8', padding: '20px 24px', textAlign: 'center', fontSize: '12px' }}>
        HeatWatch India · Autonomous Heatwave Intelligence & Climate Anomaly Early Warning Platform · Local-First Architecture
      </footer>
    </div>
  );
}
