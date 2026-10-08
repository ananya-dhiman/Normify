import { useEffect, useState } from 'react';
import { NavLink } from 'react-router-dom';
import {
  Scale, LayoutDashboard, CheckSquare, User, Menu, X, ShieldCheck,
} from 'lucide-react';
import { getProfile } from '../database/localDb';
import './Sidebar.css';

// Only routes that exist. The previous version linked two nav items to "#",
// which rendered as enabled controls that did nothing when clicked.
const NAV_ITEMS = [
  { to: '/dashboard', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/checklist', icon: CheckSquare, label: 'My Checklist' },
  { to: '/profile', icon: User, label: 'My Profile' },
];

export default function Sidebar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [profile, setProfile] = useState(null);

  useEffect(() => {
    getProfile().then(setProfile).catch(() => setProfile(null));
  }, []);

  const initials = (profile?.companyName || profile?.fullName || 'N')
    .split(' ')
    .map((w) => w[0])
    .slice(0, 2)
    .join('')
    .toUpperCase();

  const shortType = (() => {
    const m = (profile?.companyType || '').match(/\(([^)]+)\)/);
    return m ? m[1] : profile?.companyType || '';
  })();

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
          <div className="user-avatar">{initials}</div>
          <div className="user-info">
            <span className="user-company">
              {profile?.companyName || 'Set up your profile'}
            </span>
            <span className="user-meta">
              {[shortType, profile?.state].filter(Boolean).join(' • ') || 'Local device'}
            </span>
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

        <div className="sidebar-footer">
          <ShieldCheck size={14} />
          <span>Your data stays on this device</span>
        </div>
      </aside>
    </>
  );
}
