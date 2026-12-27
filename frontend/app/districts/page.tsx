'use client';

import { useEffect, useState } from 'react';
import { ArrowLeft, ChevronRight, Droplets, Flame, Map, MapPin, Search } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type RegionResponse = { regions: string[]; count: number };
type ObservationItem = {
  observation_date: string;
  rainfall_mm: number;
  rainfall_normal_mm?: number;
  rainfall_deficit_pct: number;
};
type AssessmentItem = {
  category: string;
  observation_date: string;
  score?: number | null;
};
type RegionDetail = {
  region_id: string;
  observations: ObservationItem[];
  assessments: AssessmentItem[];
};

export default function DistrictsPage() {
  const [regions, setRegions] = useState<string[]>([]);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<RegionDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    fetch(`${API}/api/drought/regions`)
      .then((res) => res.json() as Promise<RegionResponse>)
      .then(async (data) => {
        setRegions(data.regions || []);
        if (data.regions && data.regions.length > 0) {
          // Open Pune or first region by default for immediate dynamic view
          const initial = data.regions.includes('Pune') ? 'Pune' : data.regions[0];
          await openRegion(initial);
        }
      })
      .catch(() => setError('Unable to load district coverage.'))
      .finally(() => setLoading(false));
  }, []);

  const visible = regions.filter((region) =>
    region.toLowerCase().includes(query.toLowerCase())
  );

  async function openRegion(regionId: string) {
    try {
      const response = await fetch(`${API}/api/drought/regions/${encodeURIComponent(regionId)}`);
      if (response.ok) {
        const detail: RegionDetail = await response.json();
        setSelected(detail);
      }
    } catch {
      setError(`Failed to load records for ${regionId}`);
    }
  }

  // Safe 1-to-1 pairing of observations and assessments
  const observationPairs = selected
    ? selected.observations.map((obs, i) => ({
        obs,
        assessment: selected.assessments?.[i],
      }))
    : [];

  return (
    <PageShell active="Districts">
      <section className="subpage-heading">
        <div>
          <span className="drought-kicker">MAHARASHTRA DISTRICT INTELLIGENCE</span>
          <h1>36 District Meteorological Records</h1>
          <p>
            Explore normalized daily rainfall, historical normals, and departure deficits from verified IMD station imports.
          </p>
        </div>
        <label className="drought-search">
          <Search size={16} />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search 36 districts..."
          />
        </label>
      </section>

      {error && <p className="drought-alert" style={{ maxWidth: '1180px', margin: '0 auto 20px', color: '#dc2626' }}>{error}</p>}

      <div className="district-layout">
        <section className="drought-panel district-list">
          <div className="drought-panel-title">
            <Map size={18} />
            <h2>{visible.length} Districts Available</h2>
          </div>
          <div style={{ maxHeight: '600px', overflowY: 'auto' }}>
            {visible.map((region) => (
              <button
                className={selected?.region_id === region ? 'district-row selected' : 'district-row'}
                key={region}
                onClick={() => void openRegion(region)}
              >
                <span>{region}</span>
                <small>View records &rarr;</small>
              </button>
            ))}
          </div>
        </section>

        <section className="drought-panel district-detail">
          {selected ? (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px', marginBottom: '14px' }}>
                <div className="drought-panel-title" style={{ margin: 0 }}>
                  <MapPin size={18} color="#0d9488" />
                  <h2 style={{ margin: 0 }}>{selected.region_id} District Analysis</h2>
                </div>
                <a
                  href="/?tab=assistant"
                  className="hw-btn hw-btn-primary"
                  style={{ textDecoration: 'none', padding: '6px 14px', fontSize: '12px', display: 'inline-flex', alignItems: 'center', gap: '6px' }}
                >
                  ⚡ Run AI Prediction Suite (Groq)
                </a>
              </div>
              <div className="detail-stats">
                <span>
                  <b>{selected.observations.length}</b> Observations Scored
                </span>
                <span>
                  <b>{selected.observations[0]?.observation_date || '—'}</b> Start Date
                </span>
                <span>
                  <b>{selected.observations[selected.observations.length - 1]?.observation_date || '—'}</b> Latest Date
                </span>
              </div>

              <div className="record-table">
                <div className="record-head">
                  <span>Observation Date</span>
                  <span>Daily Rain</span>
                  <span>Departure Deficit</span>
                  <span>Risk Baseline</span>
                </div>
                {observationPairs
                  .slice(-14)
                  .reverse()
                  .map(({ obs, assessment }) => {
                    const isWatch = assessment?.category === 'Watch';
                    return (
                      <div className="record-row" key={obs.observation_date}>
                        <span>{obs.observation_date}</span>
                        <span style={{ fontWeight: 600 }}>{obs.rainfall_mm.toFixed(1)} mm</span>
                        <span style={{ color: obs.rainfall_deficit_pct < -50 ? '#ef4444' : '#64748b' }}>
                          {obs.rainfall_deficit_pct.toFixed(0)}%
                        </span>
                        <b style={{ color: isWatch ? '#d97706' : '#059669' }}>
                          {assessment?.category || 'Low'}
                        </b>
                      </div>
                    );
                  })}
              </div>
            </>
          ) : (
            <div className="empty-state" style={{ display: 'grid', placeItems: 'center', height: '350px', color: '#94a3b8' }}>
              <Map size={24} />
              <span>Select a district from the left panel to inspect rainfall records.</span>
            </div>
          )}
        </section>
      </div>
    </PageShell>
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
              <small>AND PATTERN ANALYSIS · DISTRICT METEOROLOGY</small>
            </div>
          </a>
          <nav className="hw-nav-inner" style={{ padding: 0 }}>
            <a className={`hw-tab-btn ${active === 'Overview' ? 'active' : ''}`} href="/">
              Dashboard
            </a>
            <a className="hw-tab-btn" href="/?tab=assistant">
              AI Copilot (Groq)
            </a>
            <a className="hw-tab-btn" href="/rainfall">
              Historical Rainfall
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
        Rainfall Anomaly Detection and Pattern Analysis · 36 Maharashtra Districts · Verified IMD NWIC Daily Rainfall Import
      </footer>
    </main>
  );
}
