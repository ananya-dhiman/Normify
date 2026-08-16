import { useState, useMemo } from 'react';
import {
  Search, Filter, ChevronDown, ChevronUp,
  ExternalLink, CheckCircle, Clock
} from 'lucide-react';
import { CHECKLIST_ITEMS } from '../data/mockData';
import './ChecklistPage.css';

const CATEGORY_OPTIONS = ['All', 'GST', 'MCA', 'Labour', 'Income Tax', 'SEBI', 'RBI', 'FSSAI', 'DGFT'];
const STATUS_OPTIONS = ['All', 'Pending', 'Completed', 'Not Applicable'];
const URGENCY_OPTIONS = ['All', 'High', 'Medium', 'Low'];

const URGENCY_DOT = {
  HIGH: 'var(--color-danger)',
  MEDIUM: 'var(--color-warning)',
  LOW: 'var(--color-accent)',
};

export default function ChecklistPage() {
  const [items, setItems] = useState(CHECKLIST_ITEMS);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [urgencyFilter, setUrgencyFilter] = useState('All');
  const [expandedId, setExpandedId] = useState(null);

  const toggleDone = (id) => {
    setItems(prev =>
      prev.map(item =>
        item.id === id
          ? { ...item, status: item.status === 'completed' ? 'pending' : 'completed' }
          : item
      )
    );
  };

  const filtered = useMemo(() => {
    return items.filter(item => {
      if (search && !item.title.toLowerCase().includes(search.toLowerCase())) return false;
      if (categoryFilter !== 'All' && item.category.toLowerCase() !== categoryFilter.toLowerCase()) return false;
      if (statusFilter !== 'All' && item.status !== statusFilter.toLowerCase()) return false;
      if (urgencyFilter !== 'All' && item.urgency !== urgencyFilter.toUpperCase()) return false;
      return true;
    });
  }, [items, search, categoryFilter, statusFilter, urgencyFilter]);

  const pendingCount = items.filter(i => i.status === 'pending').length;
  const completedCount = items.filter(i => i.status === 'completed').length;

  return (
    <div className="checklist-page">
      <div className="page-header">
        <h1 className="page-title">Compliance Checklist</h1>
        <p className="page-subtitle">Track and manage all your compliance obligations</p>
      </div>

      {/* ---- Filters ---- */}
      <div className="filter-bar card">
        <div className="search-wrap">
          <Search size={18} className="search-icon" />
          <input
            className="input-field search-input"
            type="text"
            placeholder="Search checklist items..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="filter-dropdowns">
          <div className="filter-group">
            <Filter size={14} />
            <select
              className="input-field filter-select"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              {CATEGORY_OPTIONS.map(o => <option key={o} value={o}>{o === 'All' ? 'All Categories' : o}</option>)}
            </select>
          </div>
          <select
            className="input-field filter-select"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            {STATUS_OPTIONS.map(o => <option key={o} value={o}>{o === 'All' ? 'All Status' : o}</option>)}
          </select>
          <select
            className="input-field filter-select"
            value={urgencyFilter}
            onChange={(e) => setUrgencyFilter(e.target.value)}
          >
            {URGENCY_OPTIONS.map(o => <option key={o} value={o}>{o === 'All' ? 'All Urgency' : o}</option>)}
          </select>
        </div>
      </div>

      {/* ---- Summary ---- */}
      <div className="checklist-summary">
        Showing <strong>{filtered.length}</strong> of {items.length} items •{' '}
        <span className="summary-pending">{pendingCount} pending</span> •{' '}
        <span className="summary-completed">{completedCount} completed</span>
      </div>

      {/* ---- Items ---- */}
      <div className="checklist-items">
        {filtered.map((item) => {
          const isExpanded = expandedId === item.id;
          const isCompleted = item.status === 'completed';

          return (
            <div
              key={item.id}
              className={`checklist-item card ${isCompleted ? 'item-completed' : ''}`}
            >
              <div
                className="checklist-item-main"
                onClick={() => setExpandedId(isExpanded ? null : item.id)}
              >
                <div className="item-left">
                  <span
                    className="urgency-bar"
                    style={{ background: URGENCY_DOT[item.urgency] }}
                  />
                  <div className="item-info">
                    <div className="item-badges">
                      <span
                        className={`badge badge-${item.urgency.toLowerCase()}`}
                      >
                        {item.urgency}
                      </span>
                      <span className="badge badge-info">{item.category}</span>
                    </div>
                    <h3 className="item-title">{item.title}</h3>
                    <div className="item-meta">
                      <span className="item-due">
                        <Clock size={13} /> Due: {item.dueDate}
                      </span>
                      <span className="item-source">{item.source}</span>
                    </div>
                  </div>
                </div>

                <div className="item-right">
                  {isCompleted ? (
                    <span className="status-completed">
                      <CheckCircle size={16} /> Completed
                    </span>
                  ) : (
                    <button
                      className="btn btn-success btn-sm"
                      onClick={(e) => { e.stopPropagation(); toggleDone(item.id); }}
                    >
                      Mark Done
                    </button>
                  )}
                  {isExpanded ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
                </div>
              </div>

              {isExpanded && (
                <div className="checklist-item-expanded animate-fade-in">
                  <div className="expanded-summary">
                    <strong>AI Summary:</strong>
                    <p>{item.aiSummary}</p>
                  </div>
                  <div className="expanded-actions">
                    <button className="btn btn-ghost btn-sm">
                      View Original Circular <ExternalLink size={14} />
                    </button>
                    {isCompleted && (
                      <button
                        className="btn btn-ghost btn-sm"
                        onClick={() => toggleDone(item.id)}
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
          <div className="empty-state">
            <p>No checklist items match your filters.</p>
          </div>
        )}
      </div>
    </div>
  );
}
