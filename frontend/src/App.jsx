// frontend/src/App.jsx
import React, { useState, useEffect } from 'react';
import Sidebar from './components/Sidebar';
import LiveFeed from './pages/LiveFeed';
import Analytics from './pages/Analytics';
import Logs from './pages/Logs';
import Plates from './pages/Plates';
import Events from './pages/Events';
import { getVideoStatus } from './api';
import { FiGithub, FiHelpCircle } from 'react-icons/fi';

const PAGE_META = {
  live:      { title: 'Live Feed',       subtitle: 'Real-time detection stream with ByteTrack IDs' },
  analytics: { title: 'Analytics',       subtitle: 'Aggregate vehicle distribution and trends' },
  events:    { title: 'Vehicle Events',  subtitle: 'Line-crossing events with plate matches' },
  plates:    { title: 'License Plates',  subtitle: 'Unique plate registry across all sessions' },
  logs:      { title: 'Application Logs', subtitle: 'Pipeline diagnostic output' },
};

export default function App() {
  const [activeTab, setActiveTab] = useState('live');
  const [isProcessing, setIsProcessing] = useState(false);

  useEffect(() => {
    getVideoStatus()
      .then(s => setIsProcessing(!!s.processing))
      .catch(() => {});
  }, []);

  const handleStart = () => {
    setIsProcessing(true);
    setActiveTab('live');
  };
  const handleStop = () => setIsProcessing(false);

  const renderActiveTab = () => {
    switch (activeTab) {
      case 'live':      return <LiveFeed isProcessing={isProcessing} onStopProcessing={handleStop} />;
      case 'analytics': return <Analytics />;
      case 'logs':      return <Logs />;
      case 'plates':    return <Plates />;
      case 'events':    return <Events />;
      default:          return <LiveFeed isProcessing={isProcessing} onStopProcessing={handleStop} />;
    }
  };

  const meta = PAGE_META[activeTab] || PAGE_META.live;
  const pill = isProcessing
    ? { cls: 'is-live', label: 'Processing' }
    : { cls: 'is-idle', label: 'Idle' };

  return (
    <div className="app-shell">
      <Sidebar
        isProcessing={isProcessing}
        onStart={handleStart}
        onStop={handleStop}
        activeTab={activeTab}
        onSelectTab={setActiveTab}
      />

      <main className="app-main">
        <header className="app-topbar">
          <div className="crumbs">
            <span>Dashboard</span>
            <span className="sep">/</span>
            <span className="current">{meta.title}</span>
          </div>

          <div className="row" style={{ gap: 12 }}>
            <span className={`status-pill ${pill.cls}`} title="Pipeline status">
              <span className="pulse" aria-hidden="true" />
              {pill.label}
            </span>
            <a
              className="btn btn-ghost"
              href="http://localhost:8000/docs"
              target="_blank"
              rel="noreferrer"
              title="API documentation"
            >
              <FiHelpCircle size={15} /> API Docs
            </a>
            <a
              className="btn btn-ghost"
              href="https://github.com"
              target="_blank"
              rel="noreferrer"
              title="Source repository"
              aria-label="Source repository"
            >
              <FiGithub size={15} />
            </a>
          </div>
        </header>

        <section className="app-content">
          <div className="page-head">
            <div>
              <h1>{meta.title}</h1>
              <div className="sub">{meta.subtitle}</div>
            </div>
          </div>

          {renderActiveTab()}
        </section>
      </main>
    </div>
  );
}
