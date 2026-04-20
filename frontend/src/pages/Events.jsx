// frontend/src/pages/Events.jsx
import React, { useState, useEffect, useMemo } from 'react';
import { fetchEvents } from '../api';
import { FiSearch, FiRefreshCw, FiInbox, FiLoader } from 'react-icons/fi';

const VEHICLE_BADGE = {
  car: 'badge-cyan',
  truck: 'badge-warning',
  bus: 'badge-info',
  motorcycle: 'badge-success',
};

function fmtConf(c) {
  if (c == null) return '—';
  const pct = Math.round(c * 100);
  const cls = pct >= 80 ? 'badge-success' : pct >= 60 ? 'badge-warning' : 'badge-danger';
  return <span className={`badge ${cls}`}>{pct}%</span>;
}

export default function Events() {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const data = await fetchEvents(500);
      setEvents(data);
    } catch (err) { console.error(err); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); }, []);

  const filtered = useMemo(() => {
    if (!search) return events;
    const q = search.toLowerCase();
    return events.filter(e =>
      (e.vehicle_type && e.vehicle_type.toLowerCase().includes(q)) ||
      (e.plate_number && e.plate_number.toLowerCase().includes(q))
    );
  }, [events, search]);

  return (
    <div className="panel" style={{ display: 'flex', flexDirection: 'column', minHeight: 520 }}>
      <div className="panel-header">
        <div>
          <div className="panel-title">Line Crossing Events</div>
          <div className="panel-subtitle">
            {loading ? 'Loading…' : `${filtered.length} of ${events.length} events`}
          </div>
        </div>
        <div className="row" style={{ gap: 10 }}>
          <div className="input-with-icon" style={{ width: 280 }}>
            <span className="icon"><FiSearch size={14} /></span>
            <input
              className="input"
              type="search"
              placeholder="Search plate or type…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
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
                <th>Timestamp</th>
                <th>Type</th>
                <th>Plate</th>
                <th>Track</th>
                <th>Confidence</th>
                <th>Source</th>
              </tr>
            </thead>
            <tbody>
              {loading && events.length === 0 ? (
                <tr><td colSpan="6">
                  <div className="empty"><div className="ico"><FiLoader size={18} className="spin" /></div><div className="sub">Loading events…</div></div>
                </td></tr>
              ) : filtered.length === 0 ? (
                <tr><td colSpan="6">
                  <div className="empty">
                    <div className="ico"><FiInbox size={18} /></div>
                    <div className="title">No events found</div>
                    <div className="sub">{search ? 'Try a different search term.' : 'Start a video to record line crossings.'}</div>
                  </div>
                </td></tr>
              ) : (
                filtered.map(ev => (
                  <tr key={ev.id}>
                    <td className="mono muted" style={{ whiteSpace: 'nowrap' }}>{ev.timestamp}</td>
                    <td>
                      <span className={`badge ${VEHICLE_BADGE[ev.vehicle_type] || 'badge-neutral'}`}>
                        {ev.vehicle_type}
                      </span>
                    </td>
                    <td>
                      {ev.plate_number === 'UNKNOWN' || !ev.plate_number
                        ? <span className="plate unknown">unreadable</span>
                        : <span className="plate">{ev.plate_number}</span>}
                    </td>
                    <td className="mono">{ev.track_id != null ? `#${ev.track_id}` : '—'}</td>
                    <td>{fmtConf(ev.confidence)}</td>
                    <td className="muted" style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {ev.video_source || '—'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
