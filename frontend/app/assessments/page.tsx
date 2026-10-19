'use client';

import { useEffect, useState } from 'react';
import { AlertCircle, BarChart3, CheckCircle2, Map } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';
type Overview = { assessed: number; observations: number; latest_observation_date: string; category_counts: Record<string, number> };
type Assessment = { region_id: string; category: string; score: number | null; observation_date: string; indicators: Record<string, number>; method: string };
type Region = { regions: string[] };

export default function AssessmentsPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  useEffect(() => { async function load() { const summary = await fetch(`${API}/api/drought/overview`).then((response) => response.json() as Promise<Overview>); const regionData = await fetch(`${API}/api/drought/regions`).then((response) => response.json() as Promise<Region>); const records = await Promise.all(regionData.regions.map(async (region) => { const data = await fetch(`${API}/api/drought/regions/${encodeURIComponent(region)}`).then((response) => response.json()); return data.assessments[data.assessments.length - 1] as Assessment; })); setOverview(summary); setAssessments(records.filter(Boolean).sort((left, right) => left.category.localeCompare(right.category) || left.region_id.localeCompare(right.region_id))); } void load(); }, []);
  const highSignal = assessments.filter((item) => item.category === 'Watch');
  return <PageShell active="Assessments"><section className="subpage-heading"><div><span className="drought-kicker">BASELINE / CURRENT IMPORT</span><h1>Risk assessments</h1><p>Latest daily rainfall assessments using the transparent rule baseline.</p></div><div className="method-badge"><CheckCircle2 size={16} /> {overview?.assessed || 0} records assessed</div></section><div className="assessment-summary"><SummaryCard label="Watch" value={overview?.category_counts?.Watch || 0} tone="watch" /><SummaryCard label="Low" value={overview?.category_counts?.Low || 0} tone="low" /><SummaryCard label="Method" value="Rules" tone="method" /></div><section className="drought-panel"><div className="drought-panel-title"><BarChart3 size={18} /><h2>Latest district assessments</h2><small>{overview?.latest_observation_date || 'Loading'}</small></div><div className="assessment-table"><div className="assessment-head"><span>District</span><span>Category</span><span>Score</span><span>Date</span></div>{highSignal.concat(assessments.filter((item) => item.category !== 'Watch')).map((item) => <div className="assessment-row" key={item.region_id}><span><Map size={14} />{item.region_id}</span><b className={item.category === 'Watch' ? 'category-watch' : 'category-low'}>{item.category}</b><span>{item.score ?? '—'}</span><span>{item.observation_date}</span></div>)}</div></section><p className="disclaimer-line"><AlertCircle size={15} /> These are historical, rainfall-only rule outputs. They are not official drought declarations or future forecasts.</p></PageShell>;
}

function SummaryCard({ label, value, tone }: { label: string; value: number | string; tone: string }) { return <div className={`summary-card ${tone}`}><small>{label}</small><strong>{value}</strong></div>; }
function PageShell({ active, children }: { active: string; children: React.ReactNode }) { return <main className="drought-shell"><header className="drought-header"><a className="drought-brand" href="/"><span className="drought-mark"><BarChart3 size={22} /></span><div><strong>MAHARASHTRA</strong><span>DROUGHT INTELLIGENCE</span></div></a><nav className="drought-nav" aria-label="Drought Intelligence sections">{[['Overview', '/'], ['Districts', '/districts'], ['Assessments', '/assessments'], ['Sources & models', '/sources']].map(([label, href]) => <a className={active === label ? 'active' : ''} href={href} key={href}>{label}</a>)}</nav><span className="drought-status"><i className="status-dot ready" />Pipeline online</span></header>{children}<footer className="drought-footer">Drought Intelligence · Maharashtra · Transparent rule baseline</footer></main>;
}
