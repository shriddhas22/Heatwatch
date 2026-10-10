'use client';

import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { Activity, AlertTriangle, BarChart3, Bot, Check, CloudSun, FileText, LayoutDashboard, Map, Menu, Radio, Search, Send, Settings2, ShieldCheck, SlidersHorizontal, Thermometer, Users, X } from 'lucide-react';
import MaharashtraWeatherMap from '../components/MaharashtraWeatherMap';
import HistoricalWeatherChart from '../components/HistoricalWeatherChart';
import MaharashtraDistrictHeatMap from '../components/MaharashtraDistrictHeatMap';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
const tabs = [['Command Center', LayoutDashboard], ['Watch', Map], ['Analytics', BarChart3], ['AI Models', Bot], ['AWS Network', Radio], ['Social', Users], ['Advisory Studio', Send], ['Reports / About', FileText]] as const;
const regions = ['All regions', 'Northwest India', 'West & Central', 'East & Northeast', 'South Peninsular', 'Himalayas'];
const fallbackForecasts = [
  { region: 'Northwest India', tmax_mean: 42.4, heatwave_prob: 0.82, severity_class: 'Severe Heatwave' },
  { region: 'West & Central', tmax_mean: 40.8, heatwave_prob: 0.63, severity_class: 'Heatwave' },
  { region: 'East & Northeast', tmax_mean: 37.5, heatwave_prob: 0.31, severity_class: 'Heat Alert' },
  { region: 'South Peninsular', tmax_mean: 34.8, heatwave_prob: 0.08, severity_class: 'Normal' },
];

type Forecast = typeof fallbackForecasts[number];
type Summary = { station_count: number; post_count: number; advisory_count: number; severity_counts: Record<string, number>; average_sentiment: Record<string, number>; latest_forecasts: Forecast[] };
type Post = { id: number; text: string; region: string; sentiment: string; topic: string; platform: string; language: string; timestamp: string };
type Station = { id: number; name: string; region: string; status: string; latitude: number; longitude: number };
type AdvisoryState = { region: string; stakeholder: string };
type MaharashtraWeatherLocation = {
  name: string;
  timestamp: string;
  temperature: number | null;
  apparent_temperature: number | null;
  humidity: number | null;
  wind_speed: number | null;
  pressure: number | null;
};
type MaharashtraWeatherResponse = {
  locations: MaharashtraWeatherLocation[];
  failed_locations?: { name: string; error: string }[];
};

function severityTone(severity: string) { if (severity.includes('Severe')) return 'severe'; if (severity.includes('Heatwave')) return 'hot'; if (severity.includes('Alert')) return 'watch'; return 'normal'; }

export default function Page() {
  const [active, setActive] = useState('Command Center');
  const [mobileNav, setMobileNav] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [forecasts, setForecasts] = useState<Forecast[]>(fallbackForecasts);
  const [stations, setStations] = useState<Station[]>([]);
  const [posts, setPosts] = useState<Post[]>([]);
  const [liveReading, setLiveReading] = useState({ temperature: 36.8, heat_index: 41.2, station: 'Delhi North' });
  const [region, setRegion] = useState('All regions');
  const [toast, setToast] = useState('');
  const [advisoryStatus, setAdvisoryStatus] = useState('No draft prepared');
  const [advisoryDraft, setAdvisoryDraft] = useState('');
  const [advisory, setAdvisory] = useState<AdvisoryState>({ region: 'Maharashtra (statewide)', stakeholder: 'Citizens' });

  useEffect(() => {
    Promise.all([
      fetch(`${API}/analytics/summary`).then((response) => response.ok ? response.json() : null),
      fetch(`${API}/stations`).then((response) => response.ok ? response.json() : []),
      fetch(`${API}/social/posts?limit=80`).then((response) => response.ok ? response.json() : []),
    ]).then(([data, stationData, postData]) => {
      if (data) { setSummary(data); setForecasts(data.latest_forecasts?.length ? data.latest_forecasts : fallbackForecasts); }
      setStations(stationData); setPosts(postData);
    }).catch(() => setToast('API unavailable: showing demo fallback data'));
    const stream = new EventSource(`${API}/stream/stations`);
    stream.addEventListener('reading', (event) => { const reading = JSON.parse((event as MessageEvent).data); setLiveReading(reading); });
    return () => stream.close();
  }, []);

  useEffect(() => { if (!toast) return; const timer = window.setTimeout(() => setToast(''), 2800); return () => window.clearTimeout(timer); }, [toast]);

  const filteredForecasts = useMemo(() => region === 'All regions' ? forecasts : forecasts.filter((item) => item.region === region), [forecasts, region]);
  const totals = useMemo(() => ({ stations: summary?.station_count ?? 0, posts: summary?.post_count ?? 0, advisories: summary?.advisory_count ?? 0, severe: summary?.severity_counts?.['Severe Heatwave'] ?? 0 }), [summary]);
  function navigate(label: string) { setActive(label); setMobileNav(false); }
  function prepareAdvisory() {
    setAdvisoryDraft(`DEMONSTRATION DRAFT — NOT AN OFFICIAL ALERT\n\nAudience: ${advisory.stakeholder}\nLocation: ${advisory.region}\n\nAdd current, locally verified weather information and approved guidance here. This sample has not been checked against a forecast or reviewed by an authorized person. Do not distribute it as an official warning.`);
    setAdvisoryStatus('Local demo draft prepared');
    setToast('Demonstration draft prepared for review');
  }
  function simulateRumor() { setPosts((current) => [{ id: Date.now(), text: 'Invented rumor wave: unverified cooling remedy claim', region: 'West & Central', sentiment: 'negative', topic: 'misinformation', platform: 'Platform A', language: 'en', timestamp: new Date().toISOString() }, ...current]); setToast('Synthetic rumor wave injected into the signal feed'); }

  const isWeatherPage = active === 'Watch' || active === 'Analytics';
  const pageNotice = active === 'Watch'
    ? 'Current weather-model data across configured Maharashtra locations.'
    : active === 'Analytics'
      ? 'Historical temperature trends and available district weather from Open-Meteo.'
      : active === 'AWS Network'
        ? 'Simulated station network — no physical sensor telemetry is connected.'
        : active === 'AI Models'
          ? 'AI/ML metrics and training controls are not implemented or evaluated.'
          : active === 'Social'
            ? 'Synthetic social-media examples — no real platforms are monitored.'
            : active === 'Advisory Studio'
              ? 'Local draft demonstration — not an official warning or government alert.'
              : active === 'Reports / About'
                ? 'Project scope, weather data sources, and demonstration-module limitations.'
                : 'Synthetic dashboard scenario — not live Maharashtra observations or forecasts.';

  return <main className="shell">
    <aside className={mobileNav ? 'sidebar open' : 'sidebar'}><div className="brand"><div className="brand-mark"><Thermometer size={20} /></div><div><strong>HEATWATCH</strong><span>MAHARASHTRA</span></div></div><div className="workspace-label">OPERATIONS DESK</div><nav>{tabs.map(([label, Icon]) => <button key={label} className={active === label ? 'nav-item active' : 'nav-item'} onClick={() => navigate(label)}><Icon size={17} /><span>{label}</span></button>)}</nav><div className="sidebar-foot"><div className="demo-chip"><span className="pulse" />{isWeatherPage ? 'Open-Meteo model data' : 'Demonstration content'}</div><div className="user-row"><div className="avatar">AK</div><div><b>HeatWatch</b><small>Maharashtra</small></div><Settings2 size={16} /></div></div></aside>
    {mobileNav && <button className="scrim" aria-label="Close navigation" onClick={() => setMobileNav(false)} />}
    <section className="content">
      <header className="topbar">
        <button className="icon-button menu" onClick={() => setMobileNav(true)} aria-label="Open navigation"><Menu size={20} /></button>
        <div>
          <span className="eyebrow">{active === 'Watch' ? 'MAHARASHTRA HEAT MONITORING AND VISUALIZATION' : 'HEATWATCH — MAHARASHTRA'}</span>
          <h1>{active}</h1>
        </div>
        <div className="top-actions">
          <span className="status-pill"><span className="live-dot" />{isWeatherPage ? 'Open-Meteo model data' : 'Demonstration content'}</span>
        </div>
      </header>
      <div className={isWeatherPage ? 'notice watch-notice' : 'notice'}>
        <Activity size={15} />
        <span>{pageNotice}</span>
      </div>
      <div className="page-body">
      {active === 'Command Center' && <SourceContext totals={totals} liveReading={liveReading} />}
      {active === 'Command Center' && <CommandCenter forecasts={filteredForecasts} totals={totals} liveReading={liveReading} onGenerate={() => navigate('Advisory Studio')} />}
      {active === 'Watch' && <Watch />}
      {active === 'Analytics' && <Analytics />}
      {active === 'AI Models' && <ModelView />}
      {active === 'AWS Network' && <Network liveReading={liveReading} totals={totals} stations={stations} />}
      {active === 'Social' && <Social posts={posts} region={region} setRegion={setRegion} onRumor={simulateRumor} />}
      {active === 'Advisory Studio' && <AdvisoryStudio status={advisoryStatus} draft={advisoryDraft} advisory={advisory} setAdvisory={setAdvisory} onGenerate={prepareAdvisory} />}
      {active === 'Reports / About' && <Reports />}
      </div>
    </section>
    {toast && <div className="toast"><Check size={15} />{toast}<button aria-label="Dismiss notification" onClick={() => setToast('')}><X size={14} /></button></div>}
  </main>;
}

function SourceContext({ totals, liveReading }: { totals: { stations: number }; liveReading: { station: string; temperature: number; heat_index: number } }) {
  return <section className="source-context">
    <div className="source-context-main"><span className="source-icon"><Radio size={16} /></span><div><strong>Command Center scenario — simulated data</strong><p>Not current Maharashtra weather, physical station telemetry, or a verified forecast.</p></div></div>
    <div className="source-facts">
      <span><b>DEMO DIRECTORY</b><em>{totals.stations} seeded station records</em></span>
      <span><b>DEMO STREAM</b><em>{liveReading.station} · simulated</em></span>
    </div>
    <div className="source-note"><b>How to read this</b><span>All scenario temperatures, regional outlooks, counts, and response-queue items on this page are illustrative demonstrations. Use Watch and Analytics for Open-Meteo Maharashtra weather data.</span></div>
  </section>;
}
function Kpi({ label, value, detail, tone }: { label: string; value: string; detail: string; tone: string }) { return <div className="kpi"><span className={`kpi-line ${tone}`} /><small>{label}</small><strong>{value}</strong><span className="kpi-detail">{detail}</span></div>; }
function PanelTitle({ title, icon, action }: { title: string; icon?: ReactNode; action?: ReactNode }) { return <div className="panel-title"><div>{icon}<h3>{title}</h3></div>{action}</div>; }
function ForecastPanel({ forecasts }: { forecasts: Forecast[] }) {
  return <section className="panel forecast-panel">
    <PanelTitle title="Illustrative national scenarios" icon={<CloudSun size={16} />} action={<span className="data-label">SEEDED DEMO DATA</span>} />
    <div className="forecast-list">{forecasts.slice(0, 7).map((forecast) => <div className="forecast-row" key={forecast.region}>
      <div className="region-name"><span className={`severity-dot ${severityTone(forecast.severity_class)}`} /><b>{forecast.region}</b><small>{forecast.severity_class} · illustrative</small></div>
      <div className="forecast-bar"><span style={{ width: `${Math.min(100, forecast.heatwave_prob * 100 + 20)}%` }} /></div>
      <strong>{forecast.tmax_mean.toFixed(1)} °C</strong><small>{Math.round(forecast.heatwave_prob * 100)}% demo value</small>
    </div>)}</div>
  </section>;
}
function CommandCenter({ forecasts, totals, liveReading, onGenerate }: { forecasts: Forecast[]; totals: { stations: number; posts: number; advisories: number; severe: number }; liveReading: { temperature: number; heat_index: number; station: string }; onGenerate: () => void }) {
  return <>
    <section className="hero">
      <div><span className="section-kicker">MAHARASHTRA PROJECT / DEMONSTRATION</span><h2>HeatWatch project overview</h2><p>These scenario values are simulated; use Watch and Analytics for Maharashtra Open-Meteo weather data.</p></div>
      <div className="hero-orbit"><div className="orbit-ring" /><div><strong>{liveReading.temperature.toFixed(1)} °C</strong><span>SIMULATED STREAM / {liveReading.station.toUpperCase()}</span></div></div>
    </section>
    <div className="kpi-grid">
      <Kpi label="Seeded demo scenarios" value={String(forecasts.length).padStart(2, '0')} detail={`${totals.severe} demo entries with severe labels`} tone="red" />
      <Kpi label="Simulated stream value" value={`${liveReading.temperature.toFixed(1)} °C`} detail="Not a sensor measurement" tone="amber" />
      <Kpi label="Generated social posts" value={totals.posts.toLocaleString()} detail="Stored local demo records" tone="blue" />
      <Kpi label="Stored demo advisories" value={String(totals.advisories).padStart(2, '0')} detail="Not official or active alerts" tone="green" />
    </div>
    <div className="grid-two">
      <ForecastPanel forecasts={forecasts} />
      <section className="panel response-panel">
        <PanelTitle title="Example response workflow" icon={<ShieldCheck size={16} />} action={<span className="queue-tag">DEMO ONLY</span>} />
        <div className="queue-item"><div className="queue-icon blue"><AlertTriangle size={16} /></div><div><b>Illustrative scenario entry</b><small>Simulated workflow content</small></div><span className="queue-tag">Example</span></div>
        <div className="queue-item"><div className="queue-icon blue"><Send size={16} /></div><div><b>Sample advisory draft</b><small>Requires authorized human review</small></div><span className="queue-tag">Draft</span></div>
        <button className="outline-button" onClick={onGenerate}>Open advisory studio</button>
      </section>
    </div>
  </>;
}

function Watch() {
  return <>
    <div className="view-heading">
      <div><span className="section-kicker">MAHARASHTRA / CURRENT WEATHER</span><h2>Current weather watch</h2><p>Current weather-model data across configured Maharashtra locations.</p></div>
    </div>
    <div className="watch-grid">
      <MaharashtraWeatherMap />
      <MaharashtraWeatherSummary />
    </div>
  </>;
}

function MaharashtraWeatherSummary() {
  const [locations, setLocations] = useState<MaharashtraWeatherLocation[]>([]);
  const [selectedName, setSelectedName] = useState('');
  const [failedCount, setFailedCount] = useState(0);
  const [status, setStatus] = useState<'loading' | 'ready' | 'unavailable'>('loading');

  useEffect(() => {
    const controller = new AbortController();
    fetch(`${API}/weather/maharashtra`, { signal: controller.signal })
      .then(async (response) => {
        if (!response.ok) throw new Error('Maharashtra weather request failed');
        const payload = (await response.json()) as MaharashtraWeatherResponse;
        if (!Array.isArray(payload.locations)) throw new Error('Maharashtra weather response is invalid');
        setLocations(payload.locations);
        setSelectedName(payload.locations[0]?.name ?? '');
        setFailedCount(payload.failed_locations?.length ?? 0);
        setStatus(payload.locations.length ? 'ready' : 'unavailable');
      })
      .catch(() => {
        if (!controller.signal.aborted) setStatus('unavailable');
      });
    return () => controller.abort();
  }, []);

  const selected = locations.find((location) => location.name === selectedName);
  const formatValue = (value: number | null, unit: string) =>
    typeof value === 'number' && Number.isFinite(value) ? `${value.toFixed(1)} ${unit}` : 'Unavailable';

  return (
    <section className="panel maharashtra-weather-summary" aria-label="Maharashtra current weather summary">
      <PanelTitle
        title="Location summary"
        icon={<Thermometer size={16} />}
        action={<span className="data-label">OPEN-METEO MODEL DATA</span>}
      />
      {status === 'loading' && <p className="weather-summary-status" role="status">Loading Maharashtra weather data...</p>}
      {status === 'unavailable' && <p className="weather-summary-status" role="status">Weather data is currently unavailable for configured Maharashtra locations.</p>}
      {status === 'ready' && selected && (
        <>
          <label className="weather-location-select">
            <span>Location</span>
            <select value={selectedName} onChange={(event) => setSelectedName(event.target.value)}>
              {locations.map((location) => <option key={location.name} value={location.name}>{location.name}</option>)}
            </select>
          </label>
          <div className="weather-summary-temperature">
            <strong>{formatValue(selected.temperature, '°C')}</strong>
            <span>Temperature</span>
          </div>
          <div className="metric"><span>Feels like</span><b>{formatValue(selected.apparent_temperature, '°C')}</b></div>
          <div className="metric"><span>Humidity</span><b>{formatValue(selected.humidity, '%')}</b></div>
          <div className="metric"><span>Wind speed</span><b>{formatValue(selected.wind_speed, 'km/h')}</b></div>
          <div className="metric"><span>Pressure</span><b>{formatValue(selected.pressure, 'hPa')}</b></div>
          <p className="weather-summary-timestamp">
            Updated {selected.timestamp.replace('T', ' ')} IST
          </p>
          {failedCount > 0 && <p className="weather-summary-unavailable">{failedCount} configured location{failedCount === 1 ? '' : 's'} unavailable.</p>}
          <p className="weather-summary-note">Numerical weather-model data from Open-Meteo; not measurements from physical weather sensors.</p>
        </>
      )}
    </section>
  );
}

function Analytics() { return <><div className="view-heading"><div><span className="section-kicker">MAHARASHTRA WEATHER ANALYTICS</span><h2>Historical and district weather</h2><p>Historical temperature profile for Mumbai and current model-based weather by district.</p></div></div><section className="panel chart-panel"><PanelTitle title="Historical Temperature Profile — Mumbai" icon={<BarChart3 size={16} />} action={<span className="data-label">Historical weather data from Open-Meteo</span>} /><HistoricalWeatherChart /></section><section className="panel" style={{ marginTop: '14px' }}><PanelTitle title="Maharashtra District Heat Map" icon={<Map size={16} />} action={<span className="data-label">Current weather — Open-Meteo</span>} /><MaharashtraDistrictHeatMap /></section></>; }

function ModelView() {
  return <>
    <div className="view-heading">
      <div><span className="section-kicker">MODEL CENTER / DEMONSTRATION</span><h2>AI and model status</h2><p>Model performance metrics are not available for this project.</p></div>
    </div>
    <div className="model-grid">
      <Kpi label="Forecast model" value="Not implemented" detail="No operational AI forecast" tone="blue" />
      <Kpi label="Evaluation metrics" value="Unavailable" detail="No RMSE, F1, or validation results" tone="amber" />
      <Kpi label="Training controls" value="Unavailable" detail="No model training is performed" tone="red" />
    </div>
    <section className="panel model-note">
      <div className="model-badge"><Bot size={22} /></div>
      <div><h3>Weather data is separate from AI claims</h3><p>Watch and Analytics visualize Open-Meteo numerical weather-model data. This page does not run an AI/ML forecast, calculate model accuracy, or support retraining.</p></div>
    </section>
  </>;
}

function Network({ liveReading, totals, stations }: { liveReading: { temperature: number; heat_index: number; station: string }; totals: { stations: number }; stations: Station[] }) {
  const [query, setQuery] = useState('');
  const visible = stations.filter((item) => item.name.toLowerCase().includes(query.toLowerCase()) || item.region.toLowerCase().includes(query.toLowerCase()));

  return <>
    <div className="view-heading">
      <div><span className="section-kicker">AUTOMATIC WEATHER STATION / DEMONSTRATION</span><h2>Simulated network</h2><p>Search the seeded local demo directory. It does not represent deployed Maharashtra sensors.</p></div>
      <span className="workflow-state">Simulation only</span>
    </div>
    <section className="demo-disclosure" role="note">No AWS hardware, physical weather sensors, or external telemetry are connected. Stream readings, station health, anomaly flags, signal strength, and battery figures on this page are simulated or illustrative.</section>
    <div className="network-grid">
      <section className="panel station-highlight">
        <div className="station-status">SIMULATED STREAM EXAMPLE</div>
        <h3>{liveReading.station}</h3>
        <strong>{liveReading.temperature.toFixed(1)} °C</strong>
        <p>Illustrative heat index: {liveReading.heat_index.toFixed(1)} °C; humidity value below is a fixed demo example.</p>
        <div className="signal-line"><span style={{ width: '92%' }} /></div>
        <small>Example values only: signal strength 92%, battery 88%.</small>
      </section>
      <section className="panel station-list">
        <PanelTitle title="Illustrative station health" icon={<ShieldCheck size={16} />} />
        <div className="health-row">Directory entries <b>{totals.stations}</b></div>
        <div className="health-row">Demo anomaly flags <b>2 examples</b></div>
        <div className="health-row">Example median battery <b>88%</b></div>
        <div className="health-row">Example median signal <b>91%</b></div>
      </section>
    </div>
    <section className="panel station-table">
      <PanelTitle title="Seeded demo station directory" icon={<Search size={16} />} action={<label className="search-box"><Search size={14} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search station or region" /></label>} />
      <div className="table-row table-head"><span>DEMO STATION</span><span>DEMO REGION</span><span>SEEDED STATUS</span><span>EXAMPLE COORDINATES</span></div>
      {visible.slice(0, 8).map((station) => <div className="table-row" key={station.id}><b>{station.name}</b><span>{station.region}</span><span>{station.status}</span><span>{station.latitude.toFixed(2)}, {station.longitude.toFixed(2)}</span></div>)}
      {!visible.length && <p className="demo-empty-state">No matching station examples.</p>}
    </section>
  </>;
}

function Social({ posts, region, setRegion, onRumor }: { posts: Post[]; region: string; setRegion: (value: string) => void; onRumor: () => void }) {
  const [query, setQuery] = useState('');
  const [sentiment, setSentiment] = useState('All');
  const filtered = posts.filter((post) => (region === 'All regions' || post.region === region) && (sentiment === 'All' || post.sentiment === sentiment) && (!query || post.text.toLowerCase().includes(query.toLowerCase())));

  return <>
    <div className="view-heading">
      <div><span className="section-kicker">SOCIAL DATA / DEMONSTRATION</span><h2>Simulated social feed</h2><p>Explore generated example posts and their assigned demo labels.</p></div>
      <button className="solid-button" onClick={onRumor}><AlertTriangle size={15} /> Add simulated example post</button>
    </div>
    <section className="demo-disclosure" role="note">This page uses generated posts stored in the local database. Platform names, post text, sentiment labels, and topics are synthetic examples; no real social-media platforms are monitored, and this is not measured public sentiment.</section>
    <div className="social-grid">
      <Kpi label="Example posts loaded" value={posts.length.toLocaleString()} detail="Sample returned by local API (maximum 80)" tone="blue" />
      <section className="panel topics"><PanelTitle title="About these examples" icon={<Activity size={16} />} /><p>Sentiment labels and topic text are generated for interface demonstration only. No sentiment percentages or live trend rankings are calculated.</p></section>
    </div>
    <section className="panel post-panel">
      <PanelTitle title="Generated example posts" icon={<Users size={16} />} action={<span className="data-label">{filtered.length} visible in current sample</span>} />
      <div className="control-strip compact">
        <label className="search-box"><Search size={14} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search example posts" /></label>
        <select value={region} onChange={(event) => setRegion(event.target.value)}>{regions.map((item) => <option key={item}>{item}</option>)}</select>
        <select value={sentiment} onChange={(event) => setSentiment(event.target.value)}><option>All</option><option>positive</option><option>neutral</option><option>negative</option></select>
      </div>
      <div className="post-list">
        {filtered.slice(0, 8).map((post) => <article className="post-row" key={post.id}><div className={`sentiment-mark ${post.sentiment}`} /><div><b>{post.topic}</b><p>{post.text}</p><small>Simulated source: {post.platform} · {post.region} · {post.language}</small></div><span className="status-text">{post.sentiment} demo label</span></article>)}
        {!filtered.length && <p className="demo-empty-state">No example posts match these filters.</p>}
      </div>
    </section>
  </>;
}

function AdvisoryStudio({ status, draft, advisory, setAdvisory, onGenerate }: { status: string; draft: string; advisory: AdvisoryState; setAdvisory: (value: AdvisoryState) => void; onGenerate: () => void }) {
  return <>
    <div className="view-heading">
      <div><span className="section-kicker">MAHARASHTRA / DRAFT WORKSPACE</span><h2>Advisory studio</h2><p>Prepare a local demonstration draft for human review.</p></div>
      <span className="workflow-state">{status}</span>
    </div>
    <section className="demo-disclosure" role="note">Drafts are not official government alerts or verified weather guidance. No forecast values are added. An authorized human reviewer must verify content and approve it before any public dissemination.</section>
    <div className="studio-grid">
      <section className="panel form-panel">
        <PanelTitle title="Draft details" icon={<Send size={16} />} />
        <label>Target stakeholder<select value={advisory.stakeholder} onChange={(event) => setAdvisory({ ...advisory, stakeholder: event.target.value })}><option>Citizens</option><option>Farmers</option><option>Health Agencies</option><option>Municipal Corporations</option><option>Disaster Management Authorities</option></select></label>
        <label>Maharashtra location<select value={advisory.region} onChange={(event) => setAdvisory({ ...advisory, region: event.target.value })}>{['Maharashtra (statewide)', 'Mumbai', 'Pune', 'Nagpur', 'Nashik', 'Aurangabad', 'Kolhapur', 'Solapur', 'Amravati'].map((item) => <option key={item}>{item}</option>)}</select></label>
        <button className="solid-button full" onClick={onGenerate}><Send size={16} /> Prepare demo draft</button>
      </section>
      <section className="panel advisory-preview">
        <div className="preview-meta"><span>LOCAL DEMONSTRATION DRAFT</span><span className="status-text">NOT OFFICIAL</span></div>
        <h3>{advisory.region}</h3>
        <p className="advisory-draft-text">{draft || 'Choose an audience and Maharashtra location, then prepare a demonstration draft.'}</p>
        <div className="preview-footer"><span>Authorized human review required before dissemination</span><button className="text-button" disabled={!draft} onClick={() => { void navigator.clipboard?.writeText(draft); }}>Copy draft</button></div>
      </section>
    </div>
  </>;
}

function Reports() {
  return <>
    <div className="view-heading"><div><span className="section-kicker">PROJECT / DATA PROVENANCE</span><h2>About HeatWatch</h2><p>HeatWatch — Maharashtra Heat Monitoring and Visualization.</p></div></div>
    <section className="about-grid">
      <div className="about-card"><span>01</span><h3>Geographic scope</h3><p>HeatWatch focuses on Maharashtra, India. Its weather views are intended to summarize available model data for the state.</p></div>
      <div className="about-card"><span>02</span><h3>Current weather</h3><p>Open-Meteo supplies current numerical weather-model data. Watch displays returned values for configured Maharashtra locations; these are not readings from a physical sensor network.</p></div>
      <div className="about-card"><span>03</span><h3>Historical temperatures</h3><p>Analytics charts historical maximum, mean, and minimum temperatures for Mumbai using Open-Meteo archive data.</p></div>
      <div className="about-card"><span>04</span><h3>District visualization</h3><p>The Maharashtra district heat map displays available weather data over district boundaries. Unavailable district data remains marked as unavailable.</p></div>
      <div className="about-card"><span>05</span><h3>Representative coordinates</h3><p>Each district request uses a representative coordinate. A value at one coordinate does not establish the exact temperature throughout that district.</p></div>
      <div className="about-card"><span>06</span><h3>Partial data availability</h3><p>Some location or district requests may fail. The maps report partial coverage and do not substitute fabricated temperatures for missing data.</p></div>
      <div className="about-card"><span>07</span><h3>Demonstration modules</h3><p>The station directory and stream, Command Center scenarios, social posts, and advisory examples use seeded, simulated, or illustrative content. They are not real monitoring results.</p></div>
      <div className="about-card"><span>08</span><h3>AI/model status</h3><p>No operational AI/ML forecast or evaluated model is implemented. The AI Models page does not report experimental accuracy results or perform retraining.</p></div>
    </section>
    <section className="panel methodology">
      <PanelTitle title="Data sources at a glance" icon={<SlidersHorizontal size={16} />} />
      <div className="method-grid"><span><b>Current weather</b>Open-Meteo numerical weather-model data</span><span><b>Historical weather</b>Open-Meteo archive data</span><span><b>Boundary data</b>Local Maharashtra GeoJSON files</span><span><b>Other modules</b>Local demonstration data; not operational feeds</span></div>
    </section>
  </>;
}
