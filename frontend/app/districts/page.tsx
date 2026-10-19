'use client';

import { useEffect, useState } from 'react';
import { ArrowLeft, Map, Search } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
type RegionResponse = { regions: string[]; count: number };
type Region = { region_id: string; observations: Array<{ observation_date: string; rainfall_mm: number; rainfall_deficit_pct: number }>; assessments: Array<{ category: string; observation_date: string }> };

export default function DistrictsPage() {
  const [regions, setRegions] = useState<string[]>([]);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<Region | null>(null);
  const [error, setError] = useState('');
  useEffect(() => { fetch(`${API}/api/drought/regions`).then((response) => response.json() as Promise<RegionResponse>).then((data) => setRegions(data.regions)).catch(() => setError('Unable to load district coverage.')); }, []);
  const visible = regions.filter((region) => region.toLowerCase().includes(query.toLowerCase()));
  async function openRegion(region: string) { const response = await fetch(`${API}/api/drought/regions/${encodeURIComponent(region)}`); if (response.ok) setSelected(await response.json()); }
  return <PageShell active="Districts"><section className="subpage-heading"><div><span className="drought-kicker">COVERAGE / 36 DISTRICTS</span><h1>District observations</h1><p>Browse the regions represented by the verified IMD rainfall import.</p></div><label className="drought-search"><Search size={16} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search district" /></label></section>{error && <p className="drought-alert">{error}</p>}<div className="district-layout"><section className="drought-panel district-list"><div className="drought-panel-title"><Map size={18} /><h2>{visible.length} districts available</h2></div>{visible.map((region) => <button className={selected?.region_id === region ? 'district-row selected' : 'district-row'} key={region} onClick={() => void openRegion(region)}><span>{region}</span><small>View rainfall record</small></button>)}</section><section className="drought-panel district-detail">{selected ? <><div className="drought-panel-title"><Map size={18} /><h2>{selected.region_id}</h2></div><div className="detail-stats"><span><b>{selected.observations.length}</b> observations</span><span><b>{selected.observations[0]?.observation_date || '—'}</b> first date</span><span><b>{selected.observations[selected.observations.length - 1]?.observation_date || '—'}</b> latest date</span></div><div className="record-table"><div className="record-head"><span>Date</span><span>Rainfall</span><span>Deficit</span><span>Baseline</span></div>{selected.observations.slice(-12).reverse().map((observation, index) => <div className="record-row" key={`${observation.observation_date}-${index}`}><span>{observation.observation_date}</span><span>{observation.rainfall_mm.toFixed(1)} mm</span><span>{observation.rainfall_deficit_pct.toFixed(0)}%</span><b>{selected.assessments[selected.assessments.length - 1 - index]?.category || '—'}</b></div>)}</div></> : <div className="empty-state"><Map size={18} />Select a district to inspect its imported rainfall observations.</div>}</section></div></PageShell>;
}

function PageShell({ active, children }: { active: string; children: React.ReactNode }) { return <main className="drought-shell"><header className="drought-header"><a className="drought-brand" href="/"><span className="drought-mark"><Map size={22} /></span><div><strong>MAHARASHTRA</strong><span>DROUGHT INTELLIGENCE</span></div></a><nav className="drought-nav" aria-label="Drought Intelligence sections">{[['Overview', '/'], ['Districts', '/districts'], ['Assessments', '/assessments'], ['Sources & models', '/sources']].map(([label, href]) => <a className={active === label ? 'active' : ''} href={href} key={href}>{label}</a>)}</nav><span className="drought-status"><i className="status-dot ready" />Pipeline online</span></header>{children}<footer className="drought-footer">Drought Intelligence · Maharashtra · Imported IMD rainfall records</footer></main>;
}
