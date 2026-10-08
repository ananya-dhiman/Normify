import { useMemo, useState } from 'react';
import {
  Search, Filter, ChevronDown, ChevronUp, ExternalLink,
  CheckCircle, Clock, Sparkles, ShieldCheck, HelpCircle,
  AlertTriangle, RefreshCw, Eye, EyeOff,
} from 'lucide-react';
import useLocalCompliance from '../hooks/useLocalCompliance';
import ObligationBadge from '../components/ObligationBadge';
import { PrivacyViolationError } from '../api/llmService';
import './ChecklistPage.css';

const STATUS_OPTIONS = ['All', 'Pending', 'Completed', 'Not applicable'];
const URGENCY_OPTIONS = ['All', 'Critical', 'High', 'Medium', 'Low'];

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
    : null;

export default function ChecklistPage() {
  const {
    checklist, loading, syncing, syncStatus, refresh, markStatus,
    explain, inspectOutbound,
  } = useLocalCompliance();

  const [search, setSearch] = useState('');
  const [bodyFilter, setBodyFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('Pending');
  const [urgencyFilter, setUrgencyFilter] = useState('All');
  const [expandedId, setExpandedId] = useState(null);

  // Per-item UI state for the AI summary and the disclosure panel.
  const [explaining, setExplaining] = useState({});
  const [explainError, setExplainError] = useState({});
  const [outbound, setOutbound] = useState({});

  const bodies = useMemo(
    () => ['All', ...new Set(checklist.map((i) => i.source_body).filter(Boolean))],
    [checklist],
  );

  const filtered = useMemo(
    () =>
      checklist.filter((item) => {
        if (search) {
          const q = search.toLowerCase();
          const hay = `${item.title} ${item.form ?? ''} ${item.citation ?? ''} ${item.source_title ?? ''}`;
          if (!hay.toLowerCase().includes(q)) return false;
        }
        if (bodyFilter !== 'All' && item.source_body !== bodyFilter) return false;
        if (statusFilter !== 'All') {
          const want = statusFilter.toLowerCase().replace(' ', '_');
          if (item.status !== want) return false;
        }
        if (urgencyFilter !== 'All' && item.urgency !== urgencyFilter.toLowerCase()) {
          return false;
        }
        return true;
      }),
    [checklist, search, bodyFilter, statusFilter, urgencyFilter],
  );

  const pendingCount = checklist.filter((i) => i.status === 'pending').length;
  const completedCount = checklist.filter((i) => i.status === 'completed').length;
  const notApplicableCount = checklist.filter(
    (i) => i.status === 'not_applicable',
  ).length;

  const handleExplain = async (item) => {
    setExplaining((s) => ({ ...s, [item.id]: true }));
    setExplainError((s) => ({ ...s, [item.id]: null }));
    try {
      await explain(item);
    } catch (err) {
      // A PrivacyViolationError means the guard stopped the request before it
      // was sent. Surfacing that plainly is the point: a silent retry would
      // hide exactly the failure the guard exists to catch.
      setExplainError((s) => ({
        ...s,
        [item.id]:
          err instanceof PrivacyViolationError
            ? `Request blocked before sending: ${err.message}`
            : err.message,
      }));
    } finally {
      setExplaining((s) => ({ ...s, [item.id]: false }));
    }
  };

  const toggleOutbound = async (item) => {
    if (outbound[item.id]) {
      setOutbound((s) => ({ ...s, [item.id]: null }));
      return;
    }
    const preview = await inspectOutbound(item);
    setOutbound((s) => ({ ...s, [item.id]: preview }));
  };

  if (loading) {
    return (
      <div className="checklist-page">
        <div className="page-header">
          <h1 className="page-title">Compliance Checklist</h1>
          <p className="page-subtitle">Reading from this device...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="checklist-page">
      <div className="page-header dashboard-header">
        <div>
          <h1 className="page-title">Compliance Checklist</h1>
          <p className="page-subtitle">
            Generated on this device by matching the public rulebook against your
            local profile
          </p>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={refresh} disabled={syncing}>
          <RefreshCw size={15} className={syncing ? 'spin' : ''} />
          {syncing ? (syncStatus || 'Checking...') : 'Re-run rule engine'}
        </button>
      </div>

      {/* ---- Filters ---- */}
      <div className="filter-bar card">
        <div className="search-wrap">
          <Search size={18} className="search-icon" />
          <input
            className="input-field search-input"
            type="text"
            placeholder="Search by obligation, form number or citation..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="filter-dropdowns">
          <div className="filter-group">
            <Filter size={14} />
            <select
              className="input-field filter-select"
              value={bodyFilter}
              onChange={(e) => setBodyFilter(e.target.value)}
            >
              {bodies.map((o) => (
                <option key={o} value={o}>{o === 'All' ? 'All regulators' : o}</option>
              ))}
            </select>
          </div>
          <select
            className="input-field filter-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o} value={o}>{o === 'All' ? 'All status' : o}</option>
            ))}
          </select>
          <select
            className="input-field filter-select"
            value={urgencyFilter}
            onChange={(e) => setUrgencyFilter(e.target.value)}
          >
            {URGENCY_OPTIONS.map((o) => (
              <option key={o} value={o}>{o === 'All' ? 'All urgency' : o}</option>
            ))}
          </select>
        </div>
      </div>

      <div className="checklist-summary">
        Showing <strong>{filtered.length}</strong> of {checklist.length} items ·{' '}
        <span className="summary-pending">{pendingCount} pending</span> ·{' '}
        <span className="summary-completed">{completedCount} completed</span>
        {/* Printed only when non-zero, but never omitted when it is: without
            it the three numbers do not sum to the item count and the line
            reads like a miscount. */}
        {notApplicableCount > 0 && (
          <>
            {' · '}
            <span className="summary-na">
              {notApplicableCount} not applicable
            </span>
          </>
        )}
      </div>

      {/* ---- Items ---- */}
      <div className="checklist-items">
        {filtered.map((item) => {
          const isExpanded = expandedId === item.id;
          const isCompleted = item.status === 'completed';
          const isNA = item.status === 'not_applicable';
          const disclosure = outbound[item.id];

          return (
            <div
              key={item.id}
              className={`checklist-item card ${isCompleted ? 'item-completed' : ''} ${isNA ? 'item-na' : ''}`}
            >
              <div
                className="checklist-item-main"
                onClick={() => setExpandedId(isExpanded ? null : item.id)}
              >
                <div className="item-left">
                  <span
                    className="urgency-bar"
                    style={{ background: URGENCY_COLOR[item.urgency] }}
                  />
                  <div className="item-info">
                    <div className="item-badges">
                      <span className={`badge badge-${item.urgency}`}>
                        {item.overdue ? 'OVERDUE' : item.urgency}
                      </span>
                      <span className="badge badge-info">{item.source_body}</span>
                      {item.form && <span className="badge badge-form">{item.form}</span>}
                      {item.origin === 'statutory_calendar' && (
                        <span className="badge badge-sm" title="From the compliance calendar, not triggered by a new circular">
                          calendar
                        </span>
                      )}
                      <ObligationBadge value={item.obligation} />
                      {item.threshold_uncertain && (
                        <span className="badge badge-sm badge-uncertain" title="Your recorded range spans the statutory threshold">
                          <HelpCircle size={11} /> check threshold
                        </span>
                      )}
                    </div>

                    <h3 className="item-title">{item.title}</h3>

                    <div className="item-meta">
                      <span className="item-due">
                        <Clock size={13} />{' '}
                        {item.due_date
                          ? `Due ${formatDate(item.due_date)}${
                              item.days_until != null
                                ? item.days_until < 0
                                  ? ` (${Math.abs(item.days_until)} days overdue)`
                                  : ` (${item.days_until} days left)`
                                : ''
                            }`
                          : item.due_basis}
                      </span>
                      <span className="item-source">{item.citation}</span>
                    </div>
                  </div>
                </div>

                <div className="item-right">
                  {isCompleted ? (
                    <span className="status-completed">
                      <CheckCircle size={16} /> Completed
                    </span>
                  ) : isNA ? (
                    <span className="status-na">No longer applies</span>
                  ) : (
                    <button
                      className="btn btn-success btn-sm"
                      onClick={(e) => { e.stopPropagation(); markStatus(item.id, 'completed'); }}
                    >
                      Mark Done
                    </button>
                  )}
                  {isExpanded ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
                </div>
              </div>

              {isExpanded && (
                <div className="checklist-item-expanded animate-fade-in">
                  <div className="expanded-block">
                    <strong>What you need to do</strong>
                    <p>{item.action}</p>
                  </div>

                  <div className="expanded-block">
                    <strong>If you miss it</strong>
                    <p>{item.penalty}</p>
                  </div>

                  <div className="expanded-block">
                    <strong>Why this applies to you</strong>
                    <p>
                      {item.why_applies?.length
                        ? item.why_applies.join('; ')
                        : 'Applies to all entity types.'}
                      {item.origin === 'circular' && item.matched_keywords?.length ? (
                        <>
                          {' '}Matched the circular on:{' '}
                          <em>{item.matched_keywords.join(', ')}</em>.
                        </>
                      ) : null}
                    </p>
                    <p className="due-basis-note">Due date basis: {item.due_basis}</p>
                  </div>

                  <div className="expanded-block ai-block">
                    <strong>
                      <Sparkles size={14} /> Context-specific summary
                    </strong>
                    {item.ai_summary ? (
                      <p>{item.ai_summary}</p>
                    ) : (
                      <p className="muted">
                        Not generated yet. Normify sends only category
                        information, never your company identity.
                      </p>
                    )}

                    {explainError[item.id] && (
                      <p className="explain-error">
                        <AlertTriangle size={13} /> {explainError[item.id]}
                      </p>
                    )}

                    <div className="ai-actions">
                      <button
                        className="btn btn-primary btn-sm"
                        onClick={() => handleExplain(item)}
                        disabled={explaining[item.id]}
                      >
                        <Sparkles size={14} />
                        {explaining[item.id]
                          ? 'Generating...'
                          : item.ai_summary
                            ? 'Regenerate'
                            : 'Explain this for my business'}
                      </button>
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => toggleOutbound(item)}
                      >
                        {disclosure ? <EyeOff size={14} /> : <Eye size={14} />}
                        {disclosure ? 'Hide what gets sent' : 'Show exactly what gets sent'}
                      </button>
                    </div>

                    {/*
                       The disclosure panel. The privacy claim is only worth
                       something if the user can check it, so the app shows the
                       literal outbound payload rather than describing it.
                    */}
                    {disclosure && (
                      <div className="disclosure-panel">
                        <div className="disclosure-head">
                          <ShieldCheck size={15} />
                          <span>This is the entire request that leaves your device</span>
                        </div>
                        <pre className="disclosure-prompt">{disclosure.prompt}</pre>
                        <div className="disclosure-cols">
                          <div>
                            <h4>Sent</h4>
                            <ul>
                              {disclosure.sent.map((s) => (
                                <li key={s.field}>
                                  <code>{s.field}</code>: {String(s.value)}
                                </li>
                              ))}
                            </ul>
                          </div>
                          <div>
                            <h4>Withheld from every request</h4>
                            <ul className="withheld">
                              {disclosure.withheld.length ? (
                                disclosure.withheld.map((f) => (
                                  <li key={f}><code>{f}</code></li>
                                ))
                              ) : (
                                <li className="muted">
                                  You have not stored any of these fields.
                                </li>
                              )}
                            </ul>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="expanded-actions">
                    {item.source_url ? (
                      <a
                        className="btn btn-ghost btn-sm"
                        href={item.source_url}
                        target="_blank"
                        rel="noreferrer noopener"
                      >
                        View Original Circular <ExternalLink size={14} />
                      </a>
                    ) : item.origin === 'circular' ? (
                      // Matched a circular that carries no link. Testing
                      // source_url alone put the statutory-calendar message
                      // on these, directly contradicting the "Matched the
                      // circular on ..." line a few rows above it.
                      <span className="muted small">
                        Matched a circular, but no public link was recorded
                        for it.
                      </span>
                    ) : (
                      <span className="muted small">
                        From the statutory calendar; no single circular to open.
                      </span>
                    )}
                    {isCompleted && (
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => markStatus(item.id, 'pending')}
                      >
                        ↩ Mark as Pending
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          );
        })}

        {filtered.length === 0 && (
          <div className="empty-state card">
            <p>No checklist items match your filters.</p>
            {checklist.length === 0 && (
              <span>
                Start the backend, then choose Re-run rule engine to generate
                your checklist.
              </span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
