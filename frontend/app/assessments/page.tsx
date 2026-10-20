'use client';

import { useEffect, useState } from 'react';
import { AlertCircle, BarChart3, CheckCircle2, Flame, Map, MapPin } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type Overview = {
  assessed: number;
  observations: number;
  latest_observation_date: string;
  category_counts: Record<string, number>;
};

type Assessment = {
  region_id: string;
  category: string;
  score: number | null;
  observation_date: string;
  indicators: Record<string, number>;
  method: string;
};

type RegionResponse = { regions: string[] };

export default function AssessmentsPage() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function load() {
      try {
        setLoading(true);
        const [summary, regionData] = await Promise.all([
          fetch(`${API}/api/drought/overview`).then((r) => r.json() as Promise<Overview>),
          fetch(`${API}/api/drought/regions`).then((r) => r.json() as Promise<RegionResponse>),
        ]);

        const records = await Promise.all(
          (regionData.regions || []).map(async (region) => {
            try {
              const res = await fetch(`${API}/api/drought/regions/${encodeURIComponent(region)}`);
              if (res.ok) {
                const data = await res.json();
                return data.assessments?.[data.assessments.length - 1] as Assessment;
              }
            } catch {}
            return null;
          })
        );

        setOverview(summary);
        setAssessments(
          records
            .filter((item): item is Assessment => Boolean(item))
            .sort((a, b) => a.category.localeCompare(b.category) || a.region_id.localeCompare(b.region_id))
        );
      } catch {
      } finally {
        setLoading(false);
      }
    }
    void load();
  }, []);

  const watchSignals = assessments.filter((item) => item.category === 'Watch');
  const normalSignals = assessments.filter((item) => item.category !== 'Watch');

  return (
    <PageShell active="Assessments">
      <section className="subpage-heading">
        <div>
          <span className="drought-kicker">RULE-BASED TRANSPARENT BASELINE</span>
          <h1>District Risk Assessments</h1>
          <p>
            Deterministic evaluation of rainfall deficits and continuous dry-streak conditions across all 36 Maharashtra districts.
          </p>
        </div>
        <div className="method-badge">
          <CheckCircle2 size={16} /> {overview?.assessed || 0} records evaluated
        </div>
      </section>

      <div className="assessment-summary">
        <SummaryCard label="Watch Status" value={overview?.category_counts?.Watch || watchSignals.length} tone="watch" />
        <SummaryCard label="Low Risk Status" value={overview?.category_counts?.Low || normalSignals.length} tone="low" />
        <SummaryCard label="Assessment Method" value="Rules Baseline" tone="method" />
      </div>

      <section className="drought-panel assessment-panel">
        <div className="drought-panel-title">
          <BarChart3 size={18} color="#0d9488" />
          <h2>Latest Evaluated District Risk States</h2>
          <small>{overview?.latest_observation_date ? `As of ${overview.latest_observation_date}` : 'Loading...'}</small>
        </div>

        {loading ? (
          <div style={{ padding: '40px', textAlign: 'center', color: '#64748b' }}>
            Evaluating 36 district risk baselines...
          </div>
        ) : (
          <div className="assessment-table">
            <div className="assessment-head">
              <span>District</span>
              <span>Category</span>
              <span>Deficit Score</span>
              <span>Observation Date</span>
            </div>
            {watchSignals.concat(normalSignals).map((item) => (
              <div className="assessment-row" key={item.region_id}>
                <span>
                  <MapPin size={14} color="#0d9488" />
                  <strong>{item.region_id}</strong>
                </span>
                <b className={item.category === 'Watch' ? 'category-watch' : 'category-low'}>
                  {item.category}
                </b>
                <span>{item.score !== null && item.score !== undefined ? item.score : '0.0'}</span>
                <span>{item.observation_date}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      <p className="disclaimer-line">
        <AlertCircle size={15} /> Transparent baseline outputs are historical indicators of precipitation stress, not official governmental drought declarations.
      </p>
    </PageShell>
  );
}

function SummaryCard({ label, value, tone }: { label: string; value: number | string; tone: string }) {
  return (
    <div className={`summary-card ${tone}`}>
      <small>{label}</small>
      <strong>{value}</strong>
    </div>
  );
}

function PageShell({ active, children }: { active: string; children: React.ReactNode }) {
  return (
    <main className="hw-shell">
      <header className="hw-header">
        <div className="hw-header-inner">
          <a className="hw-brand" href="/">
            <div className="hw-brand-icon">
              <Flame size={22} />
            </div>
            <div className="hw-brand-title">
              <strong>RAINFALL ANOMALY DETECTION</strong>
              <small>AND PATTERN ANALYSIS · RISK ASSESSMENT LAB</small>
            </div>
          </a>
          <nav className="hw-nav-inner" style={{ padding: 0 }}>
            <a className={`hw-tab-btn ${active === 'Overview' ? 'active' : ''}`} href="/">
              Dashboard
            </a>
            <a className="hw-tab-btn" href="/?tab=assistant">
              AI Copilot (Groq)
            </a>
            <a className={`hw-tab-btn ${active === 'Districts' ? 'active' : ''}`} href="/districts">
              Districts (36)
            </a>
            <a className={`hw-tab-btn ${active === 'Assessments' ? 'active' : ''}`} href="/assessments">
              Risk Assessments
            </a>
            <a className={`hw-tab-btn ${active === 'Sources' ? 'active' : ''}`} href="/sources">
              Sources & Models
            </a>
          </nav>
        </div>
      </header>
      <div style={{ padding: '0 24px 60px', maxWidth: '1400px', width: '100%', margin: '0 auto' }}>
        {children}
      </div>
      <footer style={{ background: '#0f172a', borderTop: '1px solid #1e293b', color: '#94a3b8', padding: '20px', textAlign: 'center', fontSize: '12px', marginTop: 'auto' }}>
        Rainfall Anomaly Detection and Pattern Analysis · Drought Intelligence · Transparent Rule Baseline
      </footer>
    </main>
  );
}
