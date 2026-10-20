'use client';

import React, { useState, useEffect, useRef } from 'react';
import {
  Activity,
  AlertTriangle,
  Bot,
  BrainCircuit,
  Check,
  CheckCircle2,
  ChevronRight,
  CloudRain,
  Cpu,
  Database,
  ExternalLink,
  Flame,
  Key,
  Layers,
  MapPin,
  RefreshCw,
  Send,
  ShieldAlert,
  Sliders,
  Sparkles,
  Thermometer,
  Wind,
  X,
  Zap,
} from 'lucide-react';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000';

type DistrictPrediction = {
  district: string;
  composite_risk_score: number;
  risk_band: string;
  rainfall_forecast: {
    predicted_rainfall_mm: number;
    recent_rainfall_mm: number;
    category: string;
    forecast_date?: string;
    metrics?: { mae_mm?: number; rmse_mm?: number; model?: string };
  };
  anomaly_diagnostics: {
    isolation_forest?: { score: number; is_anomaly: boolean };
    autoencoder?: { reconstruction_error: number; threshold: number; is_anomaly: boolean };
    consensus?: { verdict: string; level: string; any_anomaly: boolean; both_anomaly: boolean };
  };
  drought_assessment: {
    category: string;
    score?: number;
    indicators?: Record<string, number>;
  };
  live_weather: {
    temperature: number;
    apparent_temperature: number;
    humidity: number;
    wind_speed: number;
    category: string;
  };
  historical_baseline: {
    consecutive_dry_days: number;
    rainfall_7d_mm: number;
    rainfall_30d_mm: number;
    annual_rainfall_anomaly_mm: number;
  };
};

type SimulationResult = {
  district: string;
  simulation_parameters: {
    dry_days_delta: number;
    rainfall_delta_pct: number;
    temp_delta_c: number;
  };
  baseline_state: {
    consecutive_dry_days: number;
    rainfall_30d_mm: number;
    drought_category: string;
    anomaly_consensus: string;
  };
  simulated_state: {
    features: Record<string, number>;
    drought_category: string;
    anomaly_consensus: string;
    autoencoder_score: number;
    isolation_forest_score: number;
    any_anomaly_flag: boolean;
  };
  impact_summary: string;
};

type ChatMessage = {
  id: string;
  sender: 'user' | 'assistant';
  text: string;
  timestamp: string;
  predictions?: DistrictPrediction;
  sources?: Array<{ title: string; source_url: string; category?: string }>;
  generator?: string;
};

export default function AIPredictionStudio({ initialDistrict = 'Pune' }: { initialDistrict?: string }) {
  // District & Prediction State
  const [districts, setDistricts] = useState<string[]>([
    'Pune', 'Solapur', 'Nagpur', 'Nashik', 'Aurangabad', 'Akola', 'Kolhapur',
    'Amravati', 'Ahmednagar', 'Jalgaon', 'Latur', 'Satara', 'Sangli', 'Nanded',
  ]);
  const [selectedDistrict, setSelectedDistrict] = useState<string>(initialDistrict);
  const [prediction, setPrediction] = useState<DistrictPrediction | null>(null);
  const [predicting, setPredicting] = useState<boolean>(false);

  // Simulation State
  const [simParams, setSimParams] = useState({
    dry_days_delta: 14,
    rainfall_delta_pct: -40,
    temp_delta_c: 2.5,
  });
  const [simulationResult, setSimulationResult] = useState<SimulationResult | null>(null);
  const [simulating, setSimulating] = useState<boolean>(false);

  // Groq API Key & Assistant Config Modal State
  const [groqKey, setGroqKey] = useState<string>('');
  const [selectedModel, setSelectedModel] = useState<string>('llama-3.3-70b-versatile');
  const [isConfigModalOpen, setIsConfigModalOpen] = useState<boolean>(false);
  const [groqStatus, setGroqStatus] = useState<{ configured: boolean; provider: string; active_model?: string }>({
    configured: false,
    provider: 'checking...',
  });
  const [testingConnection, setTestingConnection] = useState<boolean>(false);
  const [testResult, setTestResult] = useState<{ status: string; message: string; latency_ms?: number } | null>(null);

  // Chat State
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome-1',
      sender: 'assistant',
      text:
        'Welcome to the **Rainfall Anomaly Detection and Pattern Analysis Copilot**.\n\n' +
        'I am connected directly to our **Next-Day Rainfall Forecaster (RandomForest)**, ' +
        '**Dual-Model Anomaly Detectors (Isolation Forest & MLP Autoencoder)**, and official **IMD/NDMA RAG documents**.\n\n' +
        'Ask me to predict rainfall, evaluate anomaly scores, test climate shocks, or generate mitigation advisories for any Maharashtra district.',
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      generator: 'system-grounded-assistant',
    },
  ]);
  const [chatInput, setChatInput] = useState<string>('');
  const [chatLoading, setChatLoading] = useState<boolean>(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  // 1. Load Districts & Initial Status
  useEffect(() => {
    async function loadInitial() {
      // Load saved key from localStorage if present
      const savedKey = localStorage.getItem('heatwatch_groq_key') || '';
      if (savedKey) {
        setGroqKey(savedKey);
        void fetch(`${API}/api/drought/assistant/config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ groq_api_key: savedKey }),
        });
      }

      try {
        const [distRes, statusRes] = await Promise.allSettled([
          fetch(`${API}/api/drought/predictions/districts`).then((r) => r.json()),
          fetch(`${API}/api/drought/assistant/status`).then((r) => r.json()),
        ]);

        if (distRes.status === 'fulfilled' && Array.isArray(distRes.value?.districts)) {
          setDistricts(distRes.value.districts);
        }

        if (statusRes.status === 'fulfilled') {
          setGroqStatus({
            configured: statusRes.value?.groq_configured || Boolean(savedKey),
            provider: statusRes.value?.provider || 'deterministic-ml-rag',
            active_model: statusRes.value?.active_model || 'llama-3.3-70b-versatile',
          });
          if (statusRes.value?.active_model) {
            setSelectedModel(statusRes.value.active_model);
          }
        }
      } catch {}
    }
    void loadInitial();
  }, []);

  // 2. Fetch Comprehensive Prediction for Selected District
  const runPrediction = async (districtName = selectedDistrict) => {
    setPredicting(true);
    try {
      const res = await fetch(`${API}/api/drought/predictions/comprehensive`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ district: districtName }),
      });
      if (res.ok) {
        const data = (await res.json()) as DistrictPrediction;
        setPrediction(data);
      }
    } catch (e) {
      console.error('Error fetching prediction:', e);
    } finally {
      setPredicting(false);
    }
  };

  useEffect(() => {
    void runPrediction(selectedDistrict);
  }, [selectedDistrict]);

  // 3. Run Climate Shock Simulation
  const runSimulation = async () => {
    setSimulating(true);
    try {
      const res = await fetch(`${API}/api/drought/predictions/simulate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          district: selectedDistrict,
          dry_days_delta: Number(simParams.dry_days_delta),
          rainfall_delta_pct: Number(simParams.rainfall_delta_pct),
          temp_delta_c: Number(simParams.temp_delta_c),
        }),
      });
      if (res.ok) {
        setSimulationResult(await res.json());
      }
    } catch (e) {
      console.error('Simulation error:', e);
    } finally {
      setSimulating(false);
    }
  };

  // 4. Test Groq Connection
  const handleTestConnection = async () => {
    setTestingConnection(true);
    setTestResult(null);
    try {
      const res = await fetch(`${API}/api/drought/assistant/test-connection`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ groq_api_key: groqKey }),
      });
      const data = await res.json();
      setTestResult(data);
    } catch (e: any) {
      setTestResult({ status: 'error', message: e?.message || 'Connection test failed.' });
    } finally {
      setTestingConnection(false);
    }
  };

  // 5. Save Groq Configuration
  const handleSaveConfig = async () => {
    localStorage.setItem('heatwatch_groq_key', groqKey);
    try {
      const res = await fetch(`${API}/api/drought/assistant/config`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ groq_api_key: groqKey, model: selectedModel }),
      });
      if (res.ok) {
        setGroqStatus({
          configured: Boolean(groqKey),
          provider: groqKey ? 'groq' : 'deterministic-ml-rag',
          active_model: selectedModel,
        });
        setIsConfigModalOpen(false);
      }
    } catch (e) {
      console.error('Config save error:', e);
    }
  };

  // 6. Handle Chat Submission
  const handleSendMessage = async (customPrompt?: string) => {
    const prompt = (customPrompt || chatInput).trim();
    if (!prompt || chatLoading) return;

    const userMsg: ChatMessage = {
      id: `usr-${Date.now()}`,
      sender: 'user',
      text: prompt,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };

    setChatMessages((prev) => [...prev, userMsg]);
    if (!customPrompt) setChatInput('');
    setChatLoading(true);

    try {
      const res = await fetch(`${API}/api/drought/assistant/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question: prompt,
          district: selectedDistrict,
          groq_api_key: groqKey || undefined,
          model: selectedModel,
        }),
      });

      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();

      const assistantMsg: ChatMessage = {
        id: `ast-${Date.now()}`,
        sender: 'assistant',
        text: data.text,
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        predictions: data.predictions,
        sources: data.sources,
        generator: data.generator,
      };

      setChatMessages((prev) => [...prev, assistantMsg]);
    } catch {
      setChatMessages((prev) => [
        ...prev,
        {
          id: `err-${Date.now()}`,
          sender: 'assistant',
          text: 'Unable to reach the prediction engine. Please check API server status.',
          timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          generator: 'error',
        },
      ]);
    } finally {
      setChatLoading(false);
      setTimeout(() => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' }), 100);
    }
  };

  return (
    <div className="ai-studio-container">
      {/* 1. Header Banner & Groq Status */}
      <div className="ai-header-banner">
        <div className="ai-header-title">
          <div className="ai-header-icon">
            <BrainCircuit size={28} />
          </div>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <h2 style={{ margin: 0, fontSize: '20px', fontWeight: 800 }}>
                Rainfall Anomaly Detection & Pattern Analysis Suite
              </h2>
              <span className="pred-badge alert" style={{ fontSize: '10px' }}>
                LIVE ML PIPELINE
              </span>
            </div>
            <p style={{ margin: '4px 0 0', fontSize: '13px', color: '#94a3b8' }}>
              Next-day rainfall regressions, Autoencoder neural reconstruction, Isolation Forest outlier scores, and Groq LLM reasoning.
            </p>
          </div>
        </div>

        <div className="ai-header-actions">
          <button
            className={`groq-status-badge ${groqStatus.configured ? '' : 'unconfigured'}`}
            onClick={() => setIsConfigModalOpen(true)}
            title="Configure Groq API Key and Model"
          >
            <Zap size={14} />
            {groqStatus.configured ? (
              <span>Groq LLM: {groqStatus.active_model || selectedModel}</span>
            ) : (
              <span>⚡ Setup Groq API Key</span>
            )}
            <Key size={12} style={{ opacity: 0.7 }} />
          </button>

          <button
            className="hw-btn hw-btn-secondary"
            onClick={() => runPrediction(selectedDistrict)}
            disabled={predicting}
            style={{ color: '#fff', borderColor: '#334155' }}
          >
            <RefreshCw size={14} className={predicting ? 'animate-spin' : ''} />
            {predicting ? 'Predicting...' : 'Refresh Telemetry'}
          </button>
        </div>
      </div>

      {/* 2. District Quick Selector */}
      <div
        style={{
          background: '#ffffff',
          border: '1px solid #e2e8f0',
          borderRadius: '12px',
          padding: '16px 20px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '12px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <MapPin size={18} color="#0d9488" />
          <span style={{ fontSize: '13px', fontWeight: 700, color: '#1e293b' }}>
            Target District for ML Inference:
          </span>
          <select
            className="hw-select"
            style={{ minWidth: '180px', fontWeight: 700 }}
            value={selectedDistrict}
            onChange={(e) => setSelectedDistrict(e.target.value)}
          >
            {districts.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </div>

        {/* Quick district shortcut chips */}
        <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
          {['Pune', 'Solapur', 'Nagpur', 'Akola', 'Nashik', 'Aurangabad'].map((d) => (
            <button
              key={d}
              onClick={() => setSelectedDistrict(d)}
              style={{
                background: selectedDistrict === d ? '#0d9488' : '#f1f5f9',
                color: selectedDistrict === d ? '#fff' : '#475569',
                border: 'none',
                padding: '4px 10px',
                borderRadius: '6px',
                fontSize: '12px',
                fontWeight: 600,
                cursor: 'pointer',
                transition: 'all 0.15s',
              }}
            >
              {d}
            </button>
          ))}
        </div>
      </div>

      {/* 3. Live ML Prediction & Diagnostics KPI Grid */}
      {prediction && (
        <div className="prediction-kpi-grid">
          {/* Card 1: Next-Day Rainfall Forecaster */}
          <div className="pred-kpi-card rain">
            <div className="pred-kpi-header">
              <span>Next-Day Rainfall Forecast</span>
              <CloudRain size={16} color="#0284c7" />
            </div>
            <div className="pred-kpi-value">
              {prediction.rainfall_forecast.predicted_rainfall_mm.toFixed(2)}{' '}
              <span style={{ fontSize: '14px', fontWeight: 500, color: '#64748b' }}>mm</span>
            </div>
            <div className="pred-kpi-sub">
              <span className="pred-badge normal">{prediction.rainfall_forecast.category}</span>
              <span>Recent: {prediction.rainfall_forecast.recent_rainfall_mm} mm</span>
            </div>
            <div style={{ marginTop: '10px', fontSize: '11px', color: '#94a3b8', borderTop: '1px solid #f1f5f9', paddingTop: '8px' }}>
              Model: Random Forest Regressor · MAE ~2.64 mm
            </div>
          </div>

          {/* Card 2: Dual-Model Anomaly Diagnostic */}
          <div className="pred-kpi-card anomaly">
            <div className="pred-kpi-header">
              <span>Dual Anomaly Diagnostic</span>
              <AlertTriangle size={16} color="#f59e0b" />
            </div>
            <div className="pred-kpi-value" style={{ fontSize: '20px' }}>
              {prediction.anomaly_diagnostics.consensus?.verdict || 'Normal Climatology'}
            </div>
            <div className="pred-kpi-sub" style={{ marginTop: '10px' }}>
              <span
                className={`pred-badge ${
                  prediction.anomaly_diagnostics.consensus?.level === 'Severe'
                    ? 'severe'
                    : prediction.anomaly_diagnostics.consensus?.level === 'Watch'
                    ? 'watch'
                    : 'normal'
                }`}
              >
                {prediction.anomaly_diagnostics.consensus?.level || 'Normal'} Level
              </span>
            </div>
            <div style={{ marginTop: '8px', fontSize: '11px', color: '#64748b', display: 'flex', flexDirection: 'column', gap: '2px' }}>
              <span>
                Autoencoder MSE: <b>{prediction.anomaly_diagnostics.autoencoder?.reconstruction_error.toFixed(4)}</b> (thresh: {prediction.anomaly_diagnostics.autoencoder?.threshold})
              </span>
              <span>
                Isolation Forest: <b>{prediction.anomaly_diagnostics.isolation_forest?.score.toFixed(4)}</b>
              </span>
            </div>
          </div>

          {/* Card 3: IMD Drought Assessment */}
          <div className="pred-kpi-card drought">
            <div className="pred-kpi-header">
              <span>IMD Drought Baseline</span>
              <ShieldAlert size={16} color="#ea580c" />
            </div>
            <div className="pred-kpi-value">
              {prediction.drought_assessment.category}
            </div>
            <div className="pred-kpi-sub">
              <span className="pred-badge watch">{prediction.historical_baseline.consecutive_dry_days} Dry Days</span>
              <span>30d: {prediction.historical_baseline.rainfall_30d_mm} mm</span>
            </div>
            <div style={{ marginTop: '10px', fontSize: '11px', color: '#94a3b8', borderTop: '1px solid #f1f5f9', paddingTop: '8px' }}>
              Annual Deficit: {prediction.historical_baseline.annual_rainfall_anomaly_mm} mm
            </div>
          </div>

          {/* Card 4: Live Climate Stress */}
          <div className="pred-kpi-card weather">
            <div className="pred-kpi-header">
              <span>Real-Time Weather</span>
              <Thermometer size={16} color="#0d9488" />
            </div>
            <div className="pred-kpi-value">
              {prediction.live_weather.temperature}°C
            </div>
            <div className="pred-kpi-sub">
              <span>Heat Index: <b>{prediction.live_weather.apparent_temperature}°C</b></span>
              <span className="pred-badge alert">{prediction.live_weather.category}</span>
            </div>
            <div style={{ marginTop: '10px', fontSize: '11px', color: '#94a3b8', borderTop: '1px solid #f1f5f9', paddingTop: '8px' }}>
              Humidity: {prediction.live_weather.humidity}% · Wind: {prediction.live_weather.wind_speed} km/h
            </div>
          </div>

          {/* Card 5: Composite Risk Score */}
          <div className="pred-kpi-card composite">
            <div className="pred-kpi-header">
              <span>Composite Risk Index</span>
              <Activity size={16} color="#8b5cf6" />
            </div>
            <div className="pred-kpi-value">
              {prediction.composite_risk_score} <span style={{ fontSize: '14px', color: '#64748b' }}>/ 100</span>
            </div>
            <div className="pred-kpi-sub">
              <span className="pred-badge severe">{prediction.risk_band}</span>
            </div>
            <div style={{ marginTop: '10px', fontSize: '11px', color: '#94a3b8', borderTop: '1px solid #f1f5f9', paddingTop: '8px' }}>
              Synthesizes Rain, Anomaly, Heat & Drought Deficit
            </div>
          </div>
        </div>
      )}

      {/* 4. Two-Column Layout: What-If Climate Simulator & Copilot Chat */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px', alignItems: 'start' }}>
        {/* Left Column: What-If Environmental Shock Simulator */}
        <div className="simulation-panel">
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', marginBottom: '8px' }}>
            <Sliders size={20} color="#0d9488" />
            <h3 style={{ margin: 0, fontSize: '16px', fontWeight: 800 }}>
              Climate Shock & Anomaly Simulator
            </h3>
          </div>
          <p style={{ margin: '0 0 16px', fontSize: '12px', color: '#64748b', lineHeight: 1.5 }}>
            Simulate dry streaks and precipitation deficits to test live ML anomaly sensitivity for <b>{selectedDistrict}</b>.
          </p>

          <div className="simulation-controls-grid">
            <div className="slider-group">
              <label>
                <span>Add Consecutive Dry Days:</span>
                <span className="val">+{simParams.dry_days_delta} Days</span>
              </label>
              <input
                type="range"
                className="hw-slider"
                min="0"
                max="45"
                step="1"
                value={simParams.dry_days_delta}
                onChange={(e) => setSimParams({ ...simParams, dry_days_delta: Number(e.target.value) })}
              />
            </div>

            <div className="slider-group">
              <label>
                <span>Rainfall Deficit Shock:</span>
                <span className="val">{simParams.rainfall_delta_pct}%</span>
              </label>
              <input
                type="range"
                className="hw-slider"
                min="-100"
                max="50"
                step="5"
                value={simParams.rainfall_delta_pct}
                onChange={(e) => setSimParams({ ...simParams, rainfall_delta_pct: Number(e.target.value) })}
              />
            </div>

            <div className="slider-group">
              <label>
                <span>Temperature Surge:</span>
                <span className="val">+{simParams.temp_delta_c}°C</span>
              </label>
              <input
                type="range"
                className="hw-slider"
                min="0"
                max="8"
                step="0.5"
                value={simParams.temp_delta_c}
                onChange={(e) => setSimParams({ ...simParams, temp_delta_c: Number(e.target.value) })}
              />
            </div>
          </div>

          <button
            className="hw-btn hw-btn-primary"
            style={{ width: '100%', marginTop: '6px' }}
            onClick={runSimulation}
            disabled={simulating}
          >
            <Sparkles size={16} />
            {simulating ? 'Computing Neural Anomaly Shock...' : `Run Shock Simulation on ${selectedDistrict}`}
          </button>

          {/* Simulation Output Box */}
          {simulationResult && (
            <div className="simulation-diff-panel">
              <div style={{ fontSize: '12px', fontWeight: 700, color: '#0f172a', textTransform: 'uppercase' }}>
                Simulation Impact Analysis
              </div>
              <p style={{ fontSize: '13px', margin: '6px 0 12px', color: '#1e293b', lineHeight: 1.5 }}>
                {simulationResult.impact_summary}
              </p>

              <div className="sim-diff-grid">
                <div className="sim-state-box">
                  <small style={{ color: '#64748b', fontWeight: 600 }}>BASELINE STATE</small>
                  <div style={{ marginTop: '6px', fontSize: '13px' }}>
                    <div>Dry Days: <b>{simulationResult.baseline_state.consecutive_dry_days}</b></div>
                    <div>Drought Risk: <b>{simulationResult.baseline_state.drought_category}</b></div>
                    <div>Verdict: <b>{simulationResult.baseline_state.anomaly_consensus}</b></div>
                  </div>
                </div>

                <div className="sim-state-box simulated">
                  <small style={{ color: '#b45309', fontWeight: 700 }}>SIMULATED SHOCK STATE</small>
                  <div style={{ marginTop: '6px', fontSize: '13px' }}>
                    <div>Dry Days: <b>{simulationResult.simulated_state.features.consecutive_dry_days}</b></div>
                    <div>Drought Risk: <b style={{ color: '#dc2626' }}>{simulationResult.simulated_state.drought_category}</b></div>
                    <div>Autoencoder MSE: <b>{simulationResult.simulated_state.autoencoder_score}</b></div>
                    <div>Verdict: <b>{simulationResult.simulated_state.anomaly_consensus}</b></div>
                  </div>
                </div>
              </div>

              <button
                className="hw-btn hw-btn-secondary"
                style={{ width: '100%', marginTop: '12px', fontSize: '12px' }}
                onClick={() =>
                  handleSendMessage(
                    `Analyze the simulated shock in ${selectedDistrict}: ${simParams.dry_days_delta} extra dry days with ${simParams.rainfall_delta_pct}% rainfall deficit. What mitigation protocols should be triggered?`
                  )
                }
              >
                <Bot size={14} /> Ask AI Copilot to Prescribe Mitigation Protocol
              </button>
            </div>
          )}
        </div>

        {/* Right Column: AI Agentic Copilot Chat */}
        <div className="copilot-chat-box">
          <div className="copilot-chat-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <Bot size={20} color="#38bdf8" />
              <div>
                <strong style={{ fontSize: '14px' }}>Predictive Climate AI Copilot</strong>
                <div style={{ fontSize: '11px', color: '#94a3b8' }}>
                  Model: {groqStatus.configured ? (groqStatus.active_model || selectedModel) : 'Local RAG + ML Engine'}
                </div>
              </div>
            </div>
            <button
              onClick={() => setIsConfigModalOpen(true)}
              style={{
                background: 'rgba(255, 255, 255, 0.1)',
                border: '1px solid rgba(255, 255, 255, 0.2)',
                color: '#fff',
                padding: '4px 10px',
                borderRadius: '6px',
                fontSize: '11px',
                cursor: 'pointer',
              }}
            >
              Key Settings
            </button>
          </div>

          {/* Quick Prompts */}
          <div style={{ padding: '10px 16px', background: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
            <small style={{ fontSize: '11px', color: '#64748b', fontWeight: 600 }}>Suggested Questions:</small>
            <div className="hw-chip-list" style={{ margin: '6px 0 0' }}>
              {[
                `🔮 Forecast ${selectedDistrict} Rainfall`,
                `⚠️ Anomaly Diagnostics for ${selectedDistrict}`,
                '🌾 Marathwada Cotton Crop Advisory',
                '📋 IMD Agricultural Drought Trigger Criteria',
                '🚨 NDMA Heatwave Red Alert Protocol',
              ].map((q) => (
                <button key={q} className="hw-chip" onClick={() => void handleSendMessage(q)}>
                  {q}
                </button>
              ))}
            </div>
          </div>

          {/* Messages */}
          <div className="chat-message-list">
            {chatMessages.map((msg) => (
              <div key={msg.id} className={`chat-bubble ${msg.sender}`}>
                {msg.sender === 'assistant' && (
                  <div className="chat-generator-tag">
                    <Sparkles size={12} />
                    <span>{msg.generator || 'ai-assistant'}</span>
                  </div>
                )}

                <div
                  style={{ whiteSpace: 'pre-wrap' }}
                  dangerouslySetInnerHTML={{
                    __html: msg.text
                      .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
                      .replace(/### (.*?)\n/g, '<h4 style="margin: 8px 0 4px; font-size: 14px;">$1</h4>')
                      .replace(/#### (.*?)\n/g, '<h5 style="margin: 6px 0 2px; font-size: 13px;">$1</h5>')
                      .replace(/- (.*?)\n/g, '• $1<br/>'),
                  }}
                />

                {/* Grounded Evidence Citations */}
                {msg.sources && msg.sources.length > 0 && (
                  <div className="chat-citations">
                    <small style={{ fontSize: '10px', color: '#64748b', textTransform: 'uppercase', display: 'block', marginBottom: '4px' }}>
                      Grounded Official Citations:
                    </small>
                    <div>
                      {msg.sources.map((src, idx) => (
                        <a
                          key={idx}
                          href={src.source_url}
                          target="_blank"
                          rel="noreferrer"
                          className="citation-chip"
                        >
                          {src.title} <ExternalLink size={10} />
                        </a>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ))}
            {chatLoading && (
              <div className="chat-bubble assistant" style={{ display: 'flex', alignItems: 'center', gap: '8px', color: '#64748b' }}>
                <RefreshCw size={14} className="animate-spin" />
                <span>Synthesizing ML predictions & official guidelines via Groq LLM...</span>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Chat Input Bar */}
          <div className="chat-input-bar">
            <input
              className="hw-input"
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') void handleSendMessage();
              }}
              placeholder={`Ask anything about ${selectedDistrict} or climate predictions...`}
              disabled={chatLoading}
              style={{ fontSize: '13px' }}
            />
            <button
              className="hw-btn hw-btn-primary"
              onClick={() => void handleSendMessage()}
              disabled={chatLoading || !chatInput.trim()}
              style={{ padding: '0 18px' }}
            >
              <Send size={15} />
            </button>
          </div>
        </div>
      </div>

      {/* 5. Groq API Key Configuration Modal */}
      {isConfigModalOpen && (
        <div className="hw-modal-overlay">
          <div className="hw-modal-card">
            <div className="hw-modal-header">
              <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <Zap size={20} color="#38bdf8" />
                <strong style={{ fontSize: '16px' }}>Configure Groq AI Inference</strong>
              </div>
              <button
                onClick={() => setIsConfigModalOpen(false)}
                style={{ background: 'none', border: 'none', color: '#94a3b8', cursor: 'pointer' }}
              >
                <X size={20} />
              </button>
            </div>

            <div className="hw-modal-body">
              <p style={{ fontSize: '13px', color: '#64748b', margin: '0 0 16px' }}>
                Enter your Groq API key to unlock blazing-fast reasoning (~500 tokens/sec) grounded in our ML models and RAG knowledge base.
              </p>

              <div className="hw-form-group">
                <label style={{ fontSize: '13px', fontWeight: 700, display: 'block', marginBottom: '6px' }}>
                  Groq API Key:
                </label>
                <input
                  type="password"
                  className="hw-input"
                  value={groqKey}
                  onChange={(e) => setGroqKey(e.target.value)}
                  placeholder="gsk_..."
                  style={{ fontFamily: 'DM Mono', fontSize: '13px' }}
                />
                <small style={{ fontSize: '11px', color: '#64748b', marginTop: '4px', display: 'block' }}>
                  Don't have a key? Get one instantly for free at{' '}
                  <a href="https://console.groq.com/keys" target="_blank" rel="noreferrer" style={{ color: '#0d9488', textDecoration: 'underline' }}>
                    console.groq.com/keys
                  </a>
                </small>
              </div>

              <div className="hw-form-group" style={{ marginTop: '14px' }}>
                <label style={{ fontSize: '13px', fontWeight: 700, display: 'block', marginBottom: '6px' }}>
                  LLM Model Selection:
                </label>
                <select
                  className="hw-select"
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  style={{ width: '100%' }}
                >
                  <option value="llama-3.3-70b-versatile">LLaMA 3.3 70B Versatile (Recommended - High Reasoning)</option>
                  <option value="llama-3.1-8b-instant">LLaMA 3.1 8B Instant (Ultra-Fast ~800 tok/s)</option>
                  <option value="mixtral-8x7b-32768">Mixtral 8x7B 32k (Extended Context)</option>
                </select>
              </div>

              {/* Connection Test Result */}
              {testResult && (
                <div
                  style={{
                    marginTop: '16px',
                    padding: '10px 14px',
                    borderRadius: '8px',
                    fontSize: '12px',
                    background: testResult.status === 'connected' ? '#ecfdf5' : '#fef2f2',
                    border: `1px solid ${testResult.status === 'connected' ? '#a7f3d0' : '#fecaca'}`,
                    color: testResult.status === 'connected' ? '#065f46' : '#991b1b',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '8px',
                  }}
                >
                  {testResult.status === 'connected' ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />}
                  <span>
                    {testResult.message}{' '}
                    {testResult.latency_ms ? `(${testResult.latency_ms} ms roundtrip)` : ''}
                  </span>
                </div>
              )}
            </div>

            <div className="hw-modal-footer">
              <button
                className="hw-btn hw-btn-secondary"
                onClick={handleTestConnection}
                disabled={testingConnection || !groqKey.trim()}
              >
                {testingConnection ? 'Testing...' : 'Test Connection'}
              </button>
              <button className="hw-btn hw-btn-primary" onClick={handleSaveConfig}>
                <Check size={14} /> Save Configuration
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
