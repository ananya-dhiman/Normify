import { useState } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import {
  Scale, LayoutDashboard, CheckSquare, FileText,
  User, Bell, Menu, X
} from 'lucide-react';
import { MOCK_COMPANY, MOCK_USER } from '../data/mockData';
import './Sidebar.css';

const NAV_ITEMS = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/checklist', icon: CheckSquare, label: 'My Checklist' },
  { to: '#', icon: FileText, label: 'All Circulars' },
  { to: '/profile', icon: User, label: 'My Profile' },
  { to: '#', icon: Bell, label: 'Notifications' },
];

export default function Sidebar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  return (
    <>
      {/* Mobile hamburger */}
      <button
        className="sidebar-mobile-toggle"
        onClick={() => setMobileOpen(!mobileOpen)}
        aria-label="Toggle menu"
      >
        {mobileOpen ? <X size={24} /> : <Menu size={24} />}
      </button>

      {/* Overlay */}
      {mobileOpen && (
        <div className="sidebar-overlay" onClick={() => setMobileOpen(false)} />
      )}

      {/* Sidebar */}
      <aside className={`sidebar ${mobileOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-header">
          <Scale size={24} className="logo-icon" />
          <span className="logo-text">Normify</span>
        </div>

        <div className="sidebar-user">
          <div className="user-avatar">{MOCK_USER.initials}</div>
          <div className="user-info">
            <span className="user-company">{MOCK_COMPANY.name}</span>
            <span className="user-meta">{MOCK_COMPANY.typeShort} • {MOCK_COMPANY.state}</span>
          </div>
        </div>

        <nav className="sidebar-nav">
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.label}
              to={item.to}
              className={({ isActive }) =>
                `sidebar-link ${isActive ? 'active' : ''}`
              }
              onClick={() => setMobileOpen(false)}
            >
              <item.icon size={18} />
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-disclaimer">
          AI-generated content. Consult a CA for legal advice.
        </div>
      </aside>
    </>
  );
}
