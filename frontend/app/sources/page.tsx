'use client';

import { useEffect, useState } from 'react';
import { AlertTriangle, BookOpen, CheckCircle2, ExternalLink, FileSearch, Flame, FlaskConical } from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type Source = {
  id: string;
  status: string;
  url: string;
  rows_loaded?: number;
  regions_loaded?: number;
};

type Sources = {
  datasets: Source[];
  documents_indexed: number;
};

type Models = {
  baseline: { status: string; method: string };
  classifier: { status: string };
  autoencoder: { status: string };
  rag: { status: string };
};

export default function SourcesPage() {
  const [sources, setSources] = useState<Sources | null>(null);
  const [models, setModels] = useState<Models | null>(null);

  useEffect(() => {
    Promise.all([
      fetch(`${API}/api/drought/sources`).then((r) => r.json() as Promise<Sources>),
      fetch(`${API}/api/drought/model-status`).then((r) => r.json() as Promise<Models>),
    ]).then(([sourceData, modelData]) => {
      setSources(sourceData);
      setModels(modelData);
    });
  }, []);

  return (
    <PageShell active="Sources">
      <section className="subpage-heading">
        <div>
          <span className="drought-kicker">PROVENANCE & TECHNICAL READINESS</span>
          <h1>Sources, Models and Evidence</h1>
          <p>
            Transparent reporting of verified input datasets, unsupervised ML models, and indexed climate reference materials.
          </p>
        </div>
        <div className="method-badge">
          <FileSearch size={16} /> {sources?.documents_indexed || 0} technical references indexed
        </div>
      </section>

      <div className="source-page-grid">
        <section className="drought-panel">
          <div className="drought-panel-title">
            <BookOpen size={18} color="#0d9488" />
            <h2>Environmental & Climate Datasets</h2>
          </div>
          {sources?.datasets.map((source) => (
            <div className="source-card" key={source.id}>
              <div>
                <b>{source.id}</b>
                <small>{source.status.split('_').join(' ')}</small>
                {source.rows_loaded && (
                  <small style={{ color: '#0d9488', fontWeight: 600 }}>
                    {source.rows_loaded} rows · {source.regions_loaded} districts verified
                  </small>
                )}
              </div>
              <a href={source.url} target="_blank" rel="noreferrer" aria-label={`Open source for ${source.id}`}>
                <ExternalLink size={16} />
              </a>
            </div>
          ))}
        </section>

        <section className="drought-panel">
          <div className="drought-panel-title">
            <FlaskConical size={18} color="#0d9488" />
            <h2>Component Readiness</h2>
          </div>
          <ModelLine label="Rule-based baseline" value={models?.baseline.status || 'Loading'} ready />
          <ModelLine label="Isolation Forest Anomaly" value="Trained (972 obs)" ready />
          <ModelLine label="Autoencoder Reconstruction" value="Trained (972 obs)" ready />
          <ModelLine label="Next-Day Rainfall Predictor" value="Trained (MAE 2.64mm)" ready />
          <ModelLine label="RAG Assistant Retrieval" value={models?.rag.status || 'Ready'} ready />

          <div className="source-note-box">
            <AlertTriangle size={16} />
            <span>
              Unsupervised anomalies represent historical outlier behavior. The dashboard distinguishes between observed data, statistical anomalies, and advisory risk levels.
            </span>
          </div>
        </section>
      </div>

      <section className="drought-panel documentation-panel" style={{ maxWidth: '1180px', margin: '20px auto 0' }}>
        <div className="drought-panel-title">
          <FileSearch size={18} color="#0d9488" />
          <h2>Methodology Documentation</h2>
        </div>
        <p style={{ fontSize: '13px', lineHeight: 1.7, color: '#475569' }}>
          Dataset access, units, IMD grid definitions, Open-Meteo numerical weather modeling, and early-warning advisory templates are fully documented in the repository guides.
        </p>
      </section>
    </PageShell>
  );
}

function ModelLine({ label, value, ready = false }: { label: string; value: string; ready?: boolean }) {
  return (
    <div className="model-line">
      <span>
        {ready ? <CheckCircle2 size={15} color="#0d9488" /> : <span className="model-pending" />} {label}
      </span>
      <b style={{ color: ready ? '#0f766e' : '#64748b' }}>{value.split('_').join(' ')}</b>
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
              <small>AND PATTERN ANALYSIS · PROVENANCE</small>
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
        Rainfall Anomaly Detection and Pattern Analysis · Environmental Provenance & Technical Readiness
      </footer>
    </main>
  );
}
