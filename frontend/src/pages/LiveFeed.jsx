// frontend/src/pages/LiveFeed.jsx
import React, { useState, useEffect, useRef } from 'react';
import { createWebSocketUrl, getVideoStatus } from '../api';
import {
  FiWifi, FiWifiOff, FiLoader, FiPlayCircle,
  FiTruck, FiActivity, FiChevronRight, FiZap, FiFilm
} from 'react-icons/fi';

const VEHICLE_ICON = {
  car: <FiTruck size={14} />,
  truck: <FiTruck size={14} />,
  bus: <FiTruck size={14} />,
  motorcycle: <FiActivity size={14} />,
};

export default function LiveFeed({ isProcessing, onStopProcessing }) {
  const [frame, setFrame] = useState(null);
  const [stats, setStats] = useState({
    frame_number: 0, total_frames: 1, fps: 0,
    total_crossed: 0, vehicle_counts: {}, recent_events: []
  });
  const [wsStatus, setWsStatus] = useState('disconnected'); // disconnected | connecting | connected
  const wsRef = useRef(null);

  useEffect(() => {
    let interval;
    if (isProcessing) {
      interval = setInterval(async () => {
        try {
          const s = await getVideoStatus();
          if (!s.processing) onStopProcessing();
        } catch (err) { console.error(err); }
      }, 3000);
    }
    return () => clearInterval(interval);
  }, [isProcessing, onStopProcessing]);

  useEffect(() => {
    if (!isProcessing) {
      if (wsRef.current) { wsRef.current.close(); wsRef.current = null; }
      setWsStatus('disconnected');
      return;
    }

    const connectWs = () => {
      setWsStatus('connecting');
      const ws = new WebSocket(createWebSocketUrl());
      ws.onopen = () => setWsStatus('connected');
      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.frame) setFrame(data.frame);
          if (data.stats) setStats(data.stats);
        } catch (e) { console.error('WS parse error', e); }
      };
      ws.onclose = () => {
        setWsStatus('disconnected');
        if (isProcessing) setTimeout(connectWs, 2000);
      };
      ws.onerror = (err) => console.error('WS error', err);
      wsRef.current = ws;
    };

    connectWs();
    return () => { if (wsRef.current) wsRef.current.close(); };
  }, [isProcessing]);

  const progress = stats.total_frames ? Math.min((stats.frame_number / stats.total_frames) * 100, 100) : 0;

  const wsBadge = {
    connected:    { cls: 'badge-success', icon: <FiWifi size={12} />,    text: 'Connected' },
    connecting:   { cls: 'badge-warning', icon: <FiLoader size={12} className="spin" />, text: 'Connecting' },
    disconnected: { cls: 'badge-neutral', icon: <FiWifiOff size={12} />, text: 'Offline' },
  }[wsStatus];

  return (
    <div className="live-grid">
      {/* Left: stats stack */}
      <div className="stack" style={{ gap: 16 }}>
        {/* Session status */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">Session</div>
              <div className="panel-subtitle">Realtime telemetry</div>
            </div>
            <span className={`badge ${wsBadge.cls}`}>
              {wsBadge.icon} {wsBadge.text}
            </span>
          </div>

          <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, marginBottom: 14 }}>
            <div className="kpi-value gradient tabular" style={{ fontSize: '2.4rem' }}>
              {stats.total_crossed}
            </div>
            <div className="muted" style={{ fontSize: '0.85rem' }}>crossings</div>
          </div>

          <div className="stack" style={{ gap: 8 }}>
            <div className="row between" style={{ fontSize: '0.82rem' }}>
              <span className="muted"><FiZap size={12} style={{ marginRight: 6, verticalAlign: '-2px' }} />Processing FPS</span>
              <span className="mono tabular" style={{ fontWeight: 600 }}>{stats.fps.toFixed(1)}</span>
            </div>
            <div className="row between" style={{ fontSize: '0.82rem' }}>
              <span className="muted"><FiFilm size={12} style={{ marginRight: 6, verticalAlign: '-2px' }} />Frame</span>
              <span className="mono tabular" style={{ fontWeight: 600 }}>
                {stats.frame_number.toLocaleString()} / {stats.total_frames.toLocaleString()}
              </span>
            </div>
            <div className="progress" role="progressbar" aria-valuenow={progress} aria-valuemin="0" aria-valuemax="100">
              <div className="bar" style={{ width: `${progress}%` }} />
            </div>
            <div className="row between muted" style={{ fontSize: '0.72rem' }}>
              <span>Progress</span>
              <span className="tabular">{progress.toFixed(1)}%</span>
            </div>
          </div>
        </div>

        {/* Class counts */}
        <div className="panel">
          <div className="panel-header">
            <div className="panel-title">Class Counts</div>
            <span className="badge badge-cyan">{Object.keys(stats.vehicle_counts).length} types</span>
          </div>
          {Object.keys(stats.vehicle_counts).length === 0 ? (
            <div className="empty" style={{ padding: '18px 0' }}>
              <div className="ico"><FiTruck size={18} /></div>
              <div className="sub">No vehicles counted yet</div>
            </div>
          ) : (
            <div className="stack" style={{ gap: 8 }}>
              {Object.entries(stats.vehicle_counts).map(([label, count]) => (
                <div key={label} className="row between" style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'rgba(148,163,184,0.04)',
                  border: '1px solid var(--border-1)',
                }}>
                  <span className="row" style={{ gap: 8, textTransform: 'capitalize', fontSize: '0.88rem' }}>
                    <span className="kpi-icon" style={{ width: 24, height: 24, borderRadius: 6 }}>
                      {VEHICLE_ICON[label] || <FiTruck size={14} />}
                    </span>
                    {label}
                  </span>
                  <span className="mono tabular" style={{ fontWeight: 700, color: 'var(--cyan-400)' }}>
                    {count}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Recent crossings */}
        <div className="panel" style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' }}>
          <div className="panel-header">
            <div className="panel-title">Recent Crossings</div>
            <span className="badge badge-neutral">{stats.recent_events.length}</span>
          </div>
          <div style={{ overflowY: 'auto', flex: 1, minHeight: 0 }}>
            {stats.recent_events.length === 0 ? (
              <div className="empty" style={{ padding: '14px 0' }}>
                <div className="ico"><FiChevronRight size={18} /></div>
                <div className="sub">Events will appear here as vehicles cross the line</div>
              </div>
            ) : (
              <div className="stack" style={{ gap: 8 }}>
                {stats.recent_events.map((ev, i) => (
                  <div key={i} style={{
                    padding: '10px 12px',
                    borderRadius: 8,
                    background: 'rgba(5,7,13,0.4)',
                    borderLeft: '3px solid var(--violet-500)',
                    border: '1px solid var(--border-1)',
                  }}>
                    <div className="row between" style={{ marginBottom: 6 }}>
                      <strong style={{ textTransform: 'capitalize', fontSize: '0.85rem' }}>
                        {ev.label} <span className="muted mono">#{ev.track_id ?? '?'}</span>
                      </strong>
                      <span className="badge badge-cyan">{ev.direction}</span>
                    </div>
                    <div className="row" style={{ fontSize: '0.78rem' }}>
                      <span className="muted">Plate:</span>
                      {ev.plate && ev.plate !== 'UNKNOWN'
                        ? <span className="plate">{ev.plate}</span>
                        : <span className="plate unknown">unreadable</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Right: video */}
      <div className="panel video-panel">
        {frame ? (
          <>
            <img
              src={`data:image/jpeg;base64,${frame}`}
              alt="Live detection feed"
              className="video-img"
            />
            <div className="video-overlay">
              <span className="badge badge-danger"><span className="dot" /> LIVE</span>
              <span className="badge badge-neutral mono">{stats.fps.toFixed(1)} fps</span>
            </div>
          </>
        ) : (
          <div className="empty" style={{ padding: 48 }}>
            <div className="ico" style={{ width: 64, height: 64 }}>
              {isProcessing ? <FiLoader size={26} className="spin" /> : <FiPlayCircle size={28} />}
            </div>
            <div className="title">
              {isProcessing ? 'Buffering video stream…' : 'No stream running'}
            </div>
            <div className="sub">
              {isProcessing
                ? 'Connecting to the WebSocket. The first frame will appear shortly.'
                : 'Select a video in the sidebar and press Start to begin detection.'}
            </div>
          </div>
        )}
      </div>

      <style>{`
        .live-grid {
          display: grid;
          grid-template-columns: 320px minmax(0, 1fr);
          gap: 20px;
          height: calc(100vh - var(--topbar-h) - 140px);
          min-height: 560px;
        }
        .video-panel {
          position: relative;
          padding: 0;
          overflow: hidden;
          display: flex;
          align-items: center;
          justify-content: center;
          background: #000;
          min-height: 400px;
        }
        .video-img {
          width: 100%;
          height: 100%;
          object-fit: contain;
          display: block;
        }
        .video-overlay {
          position: absolute;
          top: 14px; left: 14px;
          display: flex; gap: 8px;
          pointer-events: none;
        }
        @media (max-width: 1100px) {
          .live-grid { grid-template-columns: 1fr; height: auto; }
        }
      `}</style>
    </div>
  );
}
