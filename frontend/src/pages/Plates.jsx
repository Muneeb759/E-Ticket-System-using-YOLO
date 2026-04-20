// frontend/src/pages/Plates.jsx
import React, { useState, useEffect } from 'react';
import { fetchPlates } from '../api';
import { FiSearch, FiCreditCard, FiHash, FiLoader, FiInbox } from 'react-icons/fi';

export default function Plates() {
  const [plates, setPlates] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');

  useEffect(() => {
    const timer = setTimeout(() => load(), 300);
    return () => clearTimeout(timer);
  }, [search]);

  const load = async () => {
    setLoading(true);
    try { setPlates(await fetchPlates(search)); }
    catch (err) { console.error(err); }
    finally { setLoading(false); }
  };

  const totalDetections = plates.reduce((sum, p) => sum + (p.occurrence_count || 0), 0);

  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))' }}>
        <div className="kpi">
          <div className="kpi-header">
            <div className="kpi-label">Unique Plates</div>
            <div className="kpi-icon"><FiCreditCard size={15} /></div>
          </div>
          <div className="kpi-value gradient tabular">{plates.length.toLocaleString()}</div>
          <div className="kpi-hint">{search ? `Matching "${search}"` : 'Distinct plates registered'}</div>
        </div>
        <div className="kpi">
          <div className="kpi-header">
            <div className="kpi-label">Total Detections</div>
            <div className="kpi-icon"><FiHash size={15} /></div>
          </div>
          <div className="kpi-value tabular">{totalDetections.toLocaleString()}</div>
          <div className="kpi-hint">Cumulative sightings across sessions</div>
        </div>
      </div>

      <div className="panel" style={{ display: 'flex', flexDirection: 'column', minHeight: 480 }}>
        <div className="panel-header">
          <div>
            <div className="panel-title">Plate Registry</div>
            <div className="panel-subtitle">OCR history with occurrence frequency</div>
          </div>
          <div className="input-with-icon" style={{ width: 280 }}>
            <span className="icon"><FiSearch size={14} /></span>
            <input
              className="input"
              type="search"
              placeholder="Search plate number…"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
        </div>

        <div className="table-wrap" style={{ flex: 1, minHeight: 0 }}>
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Plate</th>
                  <th>Type</th>
                  <th>Detections</th>
                  <th>First Seen</th>
                  <th>Last Seen</th>
                  <th>Last Source</th>
                </tr>
              </thead>
              <tbody>
                {loading && plates.length === 0 ? (
                  <tr><td colSpan="6">
                    <div className="empty"><div className="ico"><FiLoader size={18} className="spin" /></div><div className="sub">Loading plates…</div></div>
                  </td></tr>
                ) : plates.length === 0 ? (
                  <tr><td colSpan="6">
                    <div className="empty">
                      <div className="ico"><FiInbox size={18} /></div>
                      <div className="title">No plates found</div>
                      <div className="sub">{search ? 'No matching plates. Try a broader search.' : 'Process a video to populate the registry.'}</div>
                    </div>
                  </td></tr>
                ) : (
                  plates.map(plate => (
                    <tr key={plate.id}>
                      <td><span className="plate">{plate.plate_number}</span></td>
                      <td style={{ textTransform: 'capitalize' }} className="muted">{plate.vehicle_type || '—'}</td>
                      <td><span className="badge badge-cyan">{plate.occurrence_count}</span></td>
                      <td className="mono muted">{plate.first_seen}</td>
                      <td className="mono muted">{plate.last_seen}</td>
                      <td className="muted" style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {plate.video_source || '—'}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
