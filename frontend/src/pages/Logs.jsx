// frontend/src/pages/Logs.jsx
import React, { useState, useEffect } from 'react';
import { fetchLogs } from '../api';
import { FiRefreshCw, FiInbox, FiLoader, FiInfo, FiAlertTriangle, FiXCircle } from 'react-icons/fi';

const LEVEL_META = {
  INFO:    { cls: 'badge-info',    icon: <FiInfo size={12} /> },
  WARNING: { cls: 'badge-warning', icon: <FiAlertTriangle size={12} /> },
  ERROR:   { cls: 'badge-danger',  icon: <FiXCircle size={12} /> },
};

export default function Logs() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [level, setLevel] = useState('ALL');

  const load = async () => {
    setLoading(true);
    try { setLogs(await fetchLogs(200, level)); }
    catch (err) { console.error(err); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, [level]);

  return (
    <div className="panel" style={{ display: 'flex', flexDirection: 'column', minHeight: 520 }}>
      <div className="panel-header">
        <div>
          <div className="panel-title">Application Logs</div>
          <div className="panel-subtitle">{loading ? 'Loading…' : `${logs.length} entries`}</div>
        </div>
        <div className="row" style={{ gap: 10 }}>
          <select
            value={level}
            onChange={e => setLevel(e.target.value)}
            style={{ width: 160 }}
            aria-label="Filter log level"
          >
            <option value="ALL">All levels</option>
            <option value="INFO">Info</option>
            <option value="WARNING">Warning</option>
            <option value="ERROR">Error</option>
          </select>
          <button className="btn btn-secondary" onClick={load} disabled={loading}>
            <FiRefreshCw size={14} className={loading ? 'spin' : ''} /> Refresh
          </button>
        </div>
      </div>

      <div className="table-wrap" style={{ flex: 1, minHeight: 0 }}>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th style={{ width: 180 }}>Timestamp</th>
                <th style={{ width: 110 }}>Level</th>
                <th style={{ width: 160 }}>Source</th>
                <th>Message</th>
              </tr>
            </thead>
            <tbody>
              {loading && logs.length === 0 ? (
                <tr><td colSpan="4">
                  <div className="empty"><div className="ico"><FiLoader size={18} className="spin" /></div><div className="sub">Loading logs…</div></div>
                </td></tr>
              ) : logs.length === 0 ? (
                <tr><td colSpan="4">
                  <div className="empty">
                    <div className="ico"><FiInbox size={18} /></div>
                    <div className="title">No logs yet</div>
                    <div className="sub">Pipeline output will appear here once processing begins.</div>
                  </div>
                </td></tr>
              ) : (
                logs.map(log => {
                  const meta = LEVEL_META[log.level] || LEVEL_META.INFO;
                  return (
                    <tr key={log.id}>
                      <td className="mono muted" style={{ whiteSpace: 'nowrap' }}>{log.timestamp}</td>
                      <td>
                        <span className={`badge ${meta.cls}`}>{meta.icon} {log.level}</span>
                      </td>
                      <td className="mono muted">{log.source || '—'}</td>
                      <td style={{ fontSize: '0.88rem' }}>{log.message}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
