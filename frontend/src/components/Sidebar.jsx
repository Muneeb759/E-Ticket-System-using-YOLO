// frontend/src/components/Sidebar.jsx
import React, { useState, useEffect } from 'react';
import { fetchVideos, startVideo, stopVideo, clearDatabase } from '../api';
import {
  FiPlay, FiSquare, FiVideo, FiSettings, FiDatabase,
  FiAlertCircle, FiActivity, FiBarChart2, FiTerminal, FiCreditCard, FiList
} from 'react-icons/fi';

const NAV_ITEMS = [
  { id: 'live', label: 'Live Feed', icon: <FiVideo size={18} /> },
  { id: 'analytics', label: 'Analytics', icon: <FiBarChart2 size={18} /> },
  { id: 'events', label: 'Vehicle Events', icon: <FiList size={18} /> },
  { id: 'plates', label: 'License Plates', icon: <FiCreditCard size={18} /> },
  { id: 'logs', label: 'App Logs', icon: <FiTerminal size={18} /> },
];

export default function Sidebar({ isProcessing, onStart, onStop, activeTab, onSelectTab }) {
  const [videos, setVideos] = useState([]);
  const [selectedVideo, setSelectedVideo] = useState('');
  const [lineRatio, setLineRatio] = useState(0.25);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => { loadVideos(); }, []);

  const loadVideos = async () => {
    try {
      const data = await fetchVideos();
      setVideos(data);
      if (data.length > 0 && !selectedVideo) setSelectedVideo(data[0].name);
    } catch (err) {
      console.error(err);
      setError('Unable to reach backend (http://localhost:8000)');
    }
  };

  const handleStart = async () => {
    if (!selectedVideo) return;
    setLoading(true);
    setError(null);
    try {
      await startVideo(selectedVideo, lineRatio);
      onStart();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleStop = async () => {
    setLoading(true);
    try { await stopVideo(); onStop(); }
    catch (err) { console.error(err); }
    finally { setLoading(false); }
  };

  const handleClearDb = async () => {
    if (!window.confirm('Clear all events, logs, and plate records?\nThis action cannot be undone.')) return;
    try {
      await clearDatabase();
      alert('Database cleared successfully');
    } catch {
      alert('Failed to clear database');
    }
  };

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-mark" aria-hidden="true">
          <FiActivity size={20} />
        </div>
        <div>
          <div className="brand-name">Smart City</div>
          <div className="brand-sub">Traffic Intel</div>
        </div>
      </div>

      {error && (
        <div className="alert alert-danger" role="alert">
          <FiAlertCircle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
          <span>{error}</span>
        </div>
      )}

      <nav aria-label="Primary">
        <div className="section-label">Navigation</div>
        <div className="nav-list">
          {NAV_ITEMS.map(item => (
            <button
              key={item.id}
              type="button"
              className={`nav-item ${activeTab === item.id ? 'active' : ''}`}
              onClick={() => onSelectTab(item.id)}
              aria-current={activeTab === item.id ? 'page' : undefined}
            >
              <span className="ico">{item.icon}</span>
              <span>{item.label}</span>
            </button>
          ))}
        </div>
      </nav>

      <div>
        <div className="section-label"><FiVideo size={12} /> Video Source</div>
        {videos.length === 0 ? (
          <div className="alert alert-warning">
            <FiAlertCircle size={14} style={{ flexShrink: 0, marginTop: 2 }} />
            <span>No videos found in <code className="mono">data/videos/</code></span>
          </div>
        ) : (
          <select
            value={selectedVideo}
            onChange={e => setSelectedVideo(e.target.value)}
            disabled={isProcessing}
            aria-label="Select source video"
          >
            {videos.map(v => (
              <option key={v.name} value={v.name}>{v.name} — {v.size_mb} MB</option>
            ))}
          </select>
        )}
      </div>

      <div>
        <div className="section-label"><FiSettings size={12} /> Line Position</div>
        <div className="row between" style={{ marginBottom: 8 }}>
          <span className="muted" style={{ fontSize: '0.78rem' }}>Counting line height</span>
          <span className="mono tabular" style={{ fontSize: '0.82rem', color: 'var(--cyan-400)' }}>
            {(lineRatio * 100).toFixed(0)}%
          </span>
        </div>
        <input
          type="range"
          min="0.2" max="0.9" step="0.05"
          value={lineRatio}
          onChange={e => setLineRatio(parseFloat(e.target.value))}
          disabled={isProcessing}
          aria-label="Virtual line position"
        />
        <div className="muted" style={{ fontSize: '0.72rem', marginTop: 6 }}>
          0% = top of frame, 100% = bottom
        </div>
      </div>

      <div className="row" style={{ gap: 8 }}>
        <button
          className="btn btn-primary grow"
          onClick={handleStart}
          disabled={isProcessing || !selectedVideo || loading}
        >
          <FiPlay size={15} /> Start
        </button>
        <button
          className="btn btn-secondary grow"
          onClick={handleStop}
          disabled={!isProcessing || loading}
        >
          <FiSquare size={15} /> Stop
        </button>
      </div>

      <div style={{ marginTop: 'auto', paddingTop: 16, borderTop: '1px solid var(--border-1)' }}>
        <button className="btn btn-danger btn-block" onClick={handleClearDb}>
          <FiDatabase size={14} /> Clear Database
        </button>
        <div className="muted" style={{ fontSize: '0.7rem', textAlign: 'center', marginTop: 14, lineHeight: 1.6 }}>
          Phase 1 · Local Processing<br />
          <span className="mono">localhost:8000</span>
        </div>
      </div>
    </aside>
  );
}
