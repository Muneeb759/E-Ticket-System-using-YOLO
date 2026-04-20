// frontend/src/pages/Analytics.jsx
import React, { useState, useEffect } from 'react';
import { fetchAnalytics } from '../api';
import {
  PieChart, Pie, Cell, BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, CartesianGrid, Legend
} from 'recharts';
import { FiRefreshCw, FiTrendingUp, FiBarChart2, FiLoader, FiAlertCircle } from 'react-icons/fi';

const COLORS = ['#22d3ee', '#a78bfa', '#10b981', '#f59e0b', '#ef4444', '#60a5fa'];

function TooltipBox({ active, payload, label }) {
  if (!active || !payload || !payload.length) return null;
  return (
    <div style={{
      background: 'rgba(10,14,26,0.96)',
      border: '1px solid var(--border-2)',
      borderRadius: 8,
      padding: '8px 12px',
      fontSize: '0.82rem',
      boxShadow: 'var(--shadow-md)',
    }}>
      {label && <div style={{ color: 'var(--text-3)', marginBottom: 4, textTransform: 'capitalize' }}>{label}</div>}
      {payload.map((p, i) => (
        <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 8, color: '#fff' }}>
          <span style={{ width: 8, height: 8, borderRadius: 2, background: p.color }} />
          <span style={{ textTransform: 'capitalize' }}>{p.name}:</span>
          <span className="mono tabular" style={{ fontWeight: 600 }}>{p.value}</span>
        </div>
      ))}
    </div>
  );
}

export default function Analytics() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const load = async () => {
    setLoading(true); setError(null);
    try {
      const summary = await fetchAnalytics();
      setData(summary);
    } catch (err) {
      console.error(err);
      setError('Failed to fetch analytics');
    } finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  if (loading && !data) {
    return (
      <div className="panel empty" style={{ padding: 60 }}>
        <div className="ico"><FiLoader size={22} className="spin" /></div>
        <div className="title">Loading analytics…</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="panel empty" style={{ padding: 60 }}>
        <div className="ico" style={{ color: 'var(--danger)' }}><FiAlertCircle size={22} /></div>
        <div className="title">{error}</div>
        <button className="btn btn-secondary" onClick={load}><FiRefreshCw size={14} /> Retry</button>
      </div>
    );
  }

  if (!data || Object.keys(data.by_type || {}).length === 0) {
    return (
      <div className="panel empty" style={{ padding: 60 }}>
        <div className="ico"><FiBarChart2 size={22} /></div>
        <div className="title">No analytics data yet</div>
        <div className="sub">Run the processor on a video from the sidebar to populate traffic analytics.</div>
      </div>
    );
  }

  const chartData = Object.entries(data.by_type).map(([name, value]) => ({ name, value }));
  const total = data.total_crossings;
  const topType = chartData.reduce((a, b) => (b.value > a.value ? b : a), chartData[0]);

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="row between">
        <div className="muted" style={{ fontSize: '0.85rem' }}>
          Aggregated across all sessions
        </div>
        <button className="btn btn-secondary" onClick={load} disabled={loading}>
          <FiRefreshCw size={14} className={loading ? 'spin' : ''} /> Refresh
        </button>
      </div>

      {/* KPI strip */}
      <div className="kpi-grid">
        <div className="kpi">
          <div className="kpi-header">
            <div className="kpi-label">Total Vehicles</div>
            <div className="kpi-icon"><FiTrendingUp size={15} /></div>
          </div>
          <div className="kpi-value gradient tabular">{total.toLocaleString()}</div>
          <div className="kpi-hint">All line crossings to date</div>
        </div>

        {chartData.map((item, idx) => {
          const pct = total ? ((item.value / total) * 100).toFixed(0) : 0;
          return (
            <div key={item.name} className="kpi">
              <div className="kpi-header">
                <div className="kpi-label" style={{ textTransform: 'uppercase' }}>{item.name}</div>
                <div className="kpi-icon" style={{ color: COLORS[idx % COLORS.length], borderColor: `${COLORS[idx % COLORS.length]}44`, background: `${COLORS[idx % COLORS.length]}14` }}>
                  <span style={{ width: 8, height: 8, borderRadius: 999, background: COLORS[idx % COLORS.length] }} />
                </div>
              </div>
              <div className="kpi-value tabular" style={{ color: COLORS[idx % COLORS.length] }}>
                {item.value.toLocaleString()}
              </div>
              <div className="kpi-hint">{pct}% of total · {item.name === topType.name ? 'top class' : 'share'}</div>
            </div>
          );
        })}
      </div>

      {/* Charts */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))', gap: 20 }}>
        <div className="panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">Distribution</div>
              <div className="panel-subtitle">Share of detections per class</div>
            </div>
          </div>
          <div style={{ height: 320 }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={chartData}
                  cx="50%" cy="50%"
                  innerRadius={70}
                  outerRadius={110}
                  paddingAngle={3}
                  dataKey="value"
                  stroke="rgba(0,0,0,0.3)"
                  strokeWidth={2}
                >
                  {chartData.map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip content={<TooltipBox />} />
                <Legend
                  iconType="circle"
                  wrapperStyle={{ fontSize: '0.82rem', paddingTop: 8 }}
                  formatter={(v) => <span style={{ color: 'var(--text-2)', textTransform: 'capitalize' }}>{v}</span>}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">Counts by Class</div>
              <div className="panel-subtitle">Absolute vehicle volume</div>
            </div>
          </div>
          <div style={{ height: 320 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 20, right: 16, left: -8, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.12)" vertical={false} />
                <XAxis
                  dataKey="name"
                  stroke="var(--text-3)"
                  tick={{ fill: 'var(--text-3)', fontSize: 12, textTransform: 'capitalize' }}
                  axisLine={{ stroke: 'var(--border-2)' }}
                  tickLine={false}
                />
                <YAxis
                  stroke="var(--text-3)"
                  tick={{ fill: 'var(--text-3)', fontSize: 12 }}
                  axisLine={{ stroke: 'var(--border-2)' }}
                  tickLine={false}
                />
                <Tooltip content={<TooltipBox />} cursor={{ fill: 'rgba(148,163,184,0.06)' }} />
                <Bar dataKey="value" radius={[6, 6, 0, 0]} maxBarSize={64}>
                  {chartData.map((_, i) => (
                    <Cell key={i} fill={COLORS[i % COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
}
