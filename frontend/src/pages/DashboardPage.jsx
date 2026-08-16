import { useState } from 'react';
import {
  AlertTriangle, Clock, CheckCircle, Radio,
  ExternalLink, CheckSquare
} from 'lucide-react';
import StatCard from '../components/StatCard';
import {
  DASHBOARD_STATS, URGENT_ITEMS, TIMELINE_ITEMS, RECENT_CIRCULARS,
} from '../data/mockData';
import './DashboardPage.css';

const STAT_ICONS = {
  pending: AlertTriangle,
  due: Clock,
  completed: CheckCircle,
  circulars: Radio,
};

const URGENCY_DOT = {
  HIGH: 'var(--color-danger)',
  MEDIUM: 'var(--color-warning)',
  LOW: 'var(--color-accent)',
};

export default function DashboardPage() {
  const [completedUrgent, setCompletedUrgent] = useState({});

  const toggleUrgent = (id) => {
    setCompletedUrgent(prev => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="dashboard-page">
      <div className="page-header">
        <h1 className="page-title">Dashboard</h1>
        <p className="page-subtitle">Your compliance overview at a glance</p>
      </div>

      {/* ---- Stat Cards ---- */}
      <div className="stat-grid">
        {DASHBOARD_STATS.map((stat) => (
          <StatCard
            key={stat.id}
            label={stat.label}
            value={stat.value}
            subtitle={stat.subtitle}
            color={stat.color}
            icon={STAT_ICONS[stat.id]}
          />
        ))}
      </div>

      {/* ---- Urgent Items ---- */}
      <section className="dashboard-section">
        <h2 className="section-heading">
          <span className="urgent-dot" />
          Requires Immediate Attention
        </h2>

        <div className="urgent-cards">
          {URGENT_ITEMS.map((item) => (
            <div
              key={item.id}
              className={`urgent-card card ${completedUrgent[item.id] ? 'completed' : ''}`}
            >
              <div className="urgent-card-top">
                <span className="badge badge-high">{item.urgency} • {item.category}</span>
                <span className="urgent-due">
                  <Clock size={14} /> Due: {item.dueDate} — {item.daysLeft} days left
                </span>
              </div>
              <h3 className="urgent-title">{item.title}</h3>
              <p className="urgent-source">{item.source}</p>
              <p className="urgent-summary">{item.aiSummary}</p>
              <div className="urgent-actions">
                <button
                  className={`btn btn-sm ${completedUrgent[item.id] ? 'btn-ghost' : 'btn-success'}`}
                  onClick={() => toggleUrgent(item.id)}
                >
                  {completedUrgent[item.id] ? '↩ Undo' : 'Mark as Done ✓'}
                </button>
                <button className="btn btn-ghost btn-sm">
                  View Circular <ExternalLink size={14} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ---- Two Column: Timeline + Circulars ---- */}
      <div className="dashboard-two-col">
        {/* Timeline */}
        <section className="dashboard-section">
          <h2 className="section-heading">
            <Clock size={20} style={{ color: 'var(--color-accent)' }} />
            Upcoming Deadlines
          </h2>
          <div className="timeline">
            {TIMELINE_ITEMS.map((item, idx) => (
              <div key={idx} className="timeline-item">
                <div className="timeline-line">
                  <div
                    className="timeline-dot"
                    style={{ background: URGENCY_DOT[item.urgency] }}
                  />
                  {idx < TIMELINE_ITEMS.length - 1 && <div className="timeline-connector" />}
                </div>
                <div className="timeline-content">
                  <span className="timeline-date">{item.date}</span>
                  <span className="timeline-title">{item.title}</span>
                  <span
                    className="badge badge-sm"
                    style={{
                      background: `${URGENCY_DOT[item.urgency]}22`,
                      color: URGENCY_DOT[item.urgency],
                      border: `1px solid ${URGENCY_DOT[item.urgency]}44`,
                    }}
                  >
                    {item.urgency}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Recent Circulars */}
        <section className="dashboard-section">
          <h2 className="section-heading">
            <Radio size={20} style={{ color: 'var(--color-accent)' }} />
            Recently Scraped Circulars
          </h2>
          <div className="circulars-list">
            {RECENT_CIRCULARS.map((c) => (
              <div key={c.id} className="circular-card">
                <div className="circular-top">
                  <span className="badge badge-info">{c.source}</span>
                  <span className="circular-time">{c.daysAgo} days ago</span>
                </div>
                <p className="circular-title">{c.title}</p>
                <div className="circular-bottom">
                  <span className="circular-category">{c.category}</span>
                  <span
                    className="urgency-indicator"
                    style={{ background: URGENCY_DOT[c.urgency] }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
