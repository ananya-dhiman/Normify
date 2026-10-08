import {
  AlertTriangle, Clock, CheckCircle, Radio,
  ExternalLink, RefreshCw, WifiOff, FlaskConical, HelpCircle,
} from 'lucide-react';
import StatCard from '../components/StatCard';
import ObligationBadge from '../components/ObligationBadge';
import useLocalCompliance from '../hooks/useLocalCompliance';
import './DashboardPage.css';

const URGENCY_COLOR = {
  critical: 'var(--color-danger)',
  high: 'var(--color-danger)',
  medium: 'var(--color-warning)',
  low: 'var(--color-accent)',
};

const formatDate = (iso) =>
  iso
    ? new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-IN', {
        day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
      })
    : 'No date';

function dueLabel(item) {
  if (!item.due_date) return item.due_basis || 'No date calculated';
  const d = item.days_until;
  if (d == null) return formatDate(item.due_date);
  if (d < -365) {
    // A one-time filing never made stays open, but reporting it as "712 days
    // overdue" alongside this week's returns misrepresents what it is.
    return `Was due ${formatDate(item.due_date)} — long outstanding`;
  }
  if (d < 0) return `${formatDate(item.due_date)} — ${Math.abs(d)} days overdue`;
  if (d === 0) return `${formatDate(item.due_date)} — due today`;
  return `${formatDate(item.due_date)} — ${d} days left`;
}

// Show the year on the timeline whenever it is not the current one, so a
// historic default does not read as an upcoming date.
const timelineDate = (iso) => {
  const d = new Date(`${iso}T00:00:00Z`);
  const sameYear = d.getUTCFullYear() === new Date().getUTCFullYear();
  return d.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    ...(sameYear ? {} : { year: '2-digit' }),
    timeZone: 'UTC',
  });
};

export default function DashboardPage() {
  const {
    profile, stats, urgentItems, timeline, recentCirculars,
    lastSync, loading, syncing, syncStatus, offline, error,
    refresh, markStatus,
  } = useLocalCompliance();

  if (loading) {
    return (
      <div className="dashboard-page">
        <div className="page-header">
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">Reading your checklist from this device...</p>
        </div>
      </div>
    );
  }

  const statCards = [
    { id: 'pending', label: 'Pending Actions', value: String(stats.pending),
      subtitle: 'compliance items open', color: 'warning', icon: AlertTriangle },
    { id: 'due', label: stats.overdue ? 'Overdue' : 'Due This Week',
      value: String(stats.overdue || stats.dueThisWeek),
      subtitle: stats.overdue ? 'past their deadline' : 'items need attention',
      color: 'danger', icon: Clock },
    { id: 'completed', label: 'Completed', value: String(stats.completed),
      subtitle: `${stats.completionRate}% of applicable items`, color: 'success', icon: CheckCircle },
    { id: 'circulars', label: 'Circulars Monitored', value: String(stats.circulars),
      subtitle: 'in your local cache', color: 'teal', icon: Radio },
  ];

  return (
    <div className="dashboard-page">
      <div className="page-header dashboard-header">
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">
            {profile?.companyName || 'Your business'}
            {profile?.companyType ? ` · ${profile.companyType}` : ''}
            {profile?.state ? ` · ${profile.state}` : ''}
          </p>
        </div>
        <div className="header-actions">
          {lastSync && (
            <span className="sync-meta">
              {lastSync.online ? null : <WifiOff size={13} />}
              {' '}Last checked{' '}
              {new Date(lastSync.at).toLocaleString('en-IN', {
                day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
              })}
            </span>
          )}
          <button className="btn btn-ghost btn-sm" onClick={refresh} disabled={syncing}>
            <RefreshCw size={15} className={syncing ? 'spin' : ''} />
            {syncing ? (syncStatus || 'Checking...') : 'Check for updates'}
          </button>
        </div>
      </div>

      {(error || offline) && (
        <div className="banner banner-warn">
          <WifiOff size={16} />
          <span>
            {error
              ? `${error} `
              : 'Cannot reach the Normify server right now. '}
            Everything below was generated on this device from cached public
            data, so your checklist still works. New circulars will appear once
            the connection is back.
          </span>
        </div>
      )}

      <div className="stat-grid">
        {statCards.map((stat) => (
          <StatCard
            key={stat.id}
            label={stat.label}
            value={stat.value}
            subtitle={stat.subtitle}
            color={stat.color}
            icon={stat.icon}
          />
        ))}
      </div>

      {/* ---- Urgent Items ---- */}
      <section className="dashboard-section">
        <h2 className="section-heading">
          <span className="urgent-dot" />
          Requires Immediate Attention
        </h2>

        {urgentItems.length === 0 ? (
          <div className="empty-state card">
            <CheckCircle size={28} />
            <p>Nothing urgent right now.</p>
            <span>
              {stats.pending} item{stats.pending === 1 ? '' : 's'} pending with more
              time to run.
            </span>
          </div>
        ) : (
          <div className="urgent-cards">
            {urgentItems.map((item) => (
              <div key={item.id} className="urgent-card card">
                <div className="urgent-card-top">
                  <span className={`badge badge-${item.overdue ? 'high' : item.urgency}`}>
                    {item.days_until != null && item.days_until < -365
                      ? 'LONG OUTSTANDING'
                      : item.overdue
                        ? 'OVERDUE'
                        : item.urgency.toUpperCase()}{' '}
                    · {item.source_body}
                  </span>
                  <span className="urgent-due">
                    <Clock size={14} /> {dueLabel(item)}
                  </span>
                </div>

                <h3 className="urgent-title">
                  {item.title}
                  {item.form ? <span className="form-tag">{item.form}</span> : null}
                </h3>

                <p className="urgent-source">
                  {item.origin === 'circular' ? item.source_title : 'Statutory compliance calendar'}
                  {item.source_date ? ` · ${formatDate(item.source_date)}` : ''}
                </p>

                <p className="urgent-summary">{item.ai_summary || item.action}</p>

                {item.threshold_uncertain && (
                  <p className="threshold-note">
                    <HelpCircle size={13} /> Applies if you cross the statutory
                    threshold. Your recorded range spans it, so confirm before
                    filing.
                  </p>
                )}

                <p className="citation-note">{item.citation}</p>

                <div className="urgent-actions">
                  <button
                    className="btn btn-sm btn-success"
                    onClick={() => markStatus(item.id, 'completed')}
                  >
                    Mark as Done ✓
                  </button>
                  {item.source_url && (
                    <a
                      className="btn btn-ghost btn-sm"
                      href={item.source_url}
                      target="_blank"
                      rel="noreferrer noopener"
                    >
                      View Circular <ExternalLink size={14} />
                    </a>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* ---- Two Column: Timeline + Circulars ---- */}
      <div className="dashboard-two-col">
        <section className="dashboard-section">
          <h2 className="section-heading">
            <Clock size={20} style={{ color: 'var(--color-accent)' }} />
            Upcoming Deadlines
          </h2>
          {timeline.length === 0 ? (
            <div className="empty-state card">
              <p>No dated obligations pending.</p>
            </div>
          ) : (
            <div className="timeline">
              {timeline.map((item, idx) => (
                <div key={item.id} className="timeline-item">
                  <div className="timeline-line">
                    <div
                      className="timeline-dot"
                      style={{ background: URGENCY_COLOR[item.urgency] }}
                    />
                    {idx < timeline.length - 1 && <div className="timeline-connector" />}
                  </div>
                  <div className="timeline-content">
                    <span className="timeline-date">{timelineDate(item.due_date)}</span>
                    <span className="timeline-title">
                      {item.form || item.title.slice(0, 42)}
                    </span>
                    <span
                      className="badge badge-sm"
                      style={{
                        background: `${URGENCY_COLOR[item.urgency]}22`,
                        color: URGENCY_COLOR[item.urgency],
                        border: `1px solid ${URGENCY_COLOR[item.urgency]}44`,
                      }}
                    >
                      {item.urgency}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="dashboard-section">
          <h2 className="section-heading">
            <Radio size={20} style={{ color: 'var(--color-accent)' }} />
            Recently Scraped Circulars
          </h2>
          {recentCirculars.length === 0 ? (
            <div className="empty-state card">
              <p>No circulars cached yet.</p>
              <span>Start the backend and choose Check for updates.</span>
            </div>
          ) : (
            <div className="circulars-list">
              {recentCirculars.map((c) => (
                <div key={c.id} className="circular-card">
                  <div className="circular-top">
                    <span className="badge badge-info">{c.portal}</span>
                    <span className="circular-time">
                      {formatDate(c.published_at) }
                    </span>
                  </div>
                  <p className="circular-title">{c.title}</p>
                  <div className="circular-bottom">
                    <span className="circular-category">{c.category}</span>
                    <ObligationBadge value={c.obligation} />
                    {c.provenance === 'fixture' && (
                      <span className="badge badge-sm badge-sample" title="Development fixture, not a scraped document">
                        <FlaskConical size={11} /> sample
                      </span>
                    )}
                    <span
                      className="urgency-indicator"
                      style={{ background: URGENCY_COLOR[c.urgency] }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
