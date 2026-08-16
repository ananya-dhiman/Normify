import { CheckCircle, XCircle, Edit3 } from 'lucide-react';
import { MOCK_USER, MOCK_COMPANY, TRACKED_CATEGORIES } from '../data/mockData';
import './ProfilePage.css';

export default function ProfilePage() {
  return (
    <div className="profile-page">
      <div className="page-header">
        <h1 className="page-title">My Profile</h1>
        <p className="page-subtitle">Manage your account and company details</p>
      </div>

      <div className="profile-grid">
        {/* ---- Account Details ---- */}
        <div className="card profile-card">
          <h2 className="profile-card-heading">Account Details</h2>
          <div className="profile-avatar-section">
            <div className="profile-avatar-large">{MOCK_USER.initials}</div>
            <div>
              <h3 className="profile-name">{MOCK_USER.name}</h3>
              <p className="profile-email">{MOCK_USER.emailMasked}</p>
            </div>
          </div>

          <div className="profile-fields">
            <div className="profile-field">
              <span className="field-label">Member Since</span>
              <span className="field-value">{MOCK_USER.memberSince}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">Alert Preference</span>
              <span className="field-value">
                <span className="badge badge-info">⚡ {MOCK_USER.alertPreference}</span>
              </span>
            </div>
            <div className="profile-field">
              <span className="field-label">Language</span>
              <span className="field-value">{MOCK_USER.language}</span>
            </div>
          </div>

          <button className="btn btn-ghost btn-sm" style={{ marginTop: '16px' }}>
            <Edit3 size={14} /> Edit Preferences
          </button>
        </div>

        {/* ---- Company Profile ---- */}
        <div className="card profile-card">
          <h2 className="profile-card-heading">Company Profile</h2>

          <div className="profile-fields">
            <div className="profile-field">
              <span className="field-label">Company Name</span>
              <span className="field-value">{MOCK_COMPANY.name}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">Company Type</span>
              <span className="field-value">{MOCK_COMPANY.type}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">State</span>
              <span className="field-value">{MOCK_COMPANY.state}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">Year of Incorporation</span>
              <span className="field-value">{MOCK_COMPANY.yearOfIncorporation}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">Industry</span>
              <span className="field-value">{MOCK_COMPANY.industry}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">Employee Range</span>
              <span className="field-value">{MOCK_COMPANY.employeeRange}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">Turnover Range</span>
              <span className="field-value">{MOCK_COMPANY.turnoverRange}</span>
            </div>
            <div className="profile-field">
              <span className="field-label">GST Registered</span>
              <span className="field-value">
                {MOCK_COMPANY.gstRegistered
                  ? <span className="reg-yes"><CheckCircle size={14} /> Yes</span>
                  : <span className="reg-no"><XCircle size={14} /> No</span>
                }
              </span>
            </div>
            <div className="profile-field">
              <span className="field-label">FSSAI License</span>
              <span className="field-value">
                {MOCK_COMPANY.fssaiLicense
                  ? <span className="reg-yes"><CheckCircle size={14} /> Yes</span>
                  : <span className="reg-no"><XCircle size={14} /> No</span>
                }
              </span>
            </div>
            <div className="profile-field">
              <span className="field-label">Import/Export</span>
              <span className="field-value">
                {MOCK_COMPANY.importExport
                  ? <span className="reg-yes"><CheckCircle size={14} /> Yes</span>
                  : <span className="reg-no"><XCircle size={14} /> No</span>
                }
              </span>
            </div>
            <div className="profile-field">
              <span className="field-label">RBI Activities</span>
              <span className="field-value">
                {MOCK_COMPANY.rbiActivities
                  ? <span className="reg-yes"><CheckCircle size={14} /> Yes</span>
                  : <span className="reg-no"><XCircle size={14} /> No</span>
                }
              </span>
            </div>
          </div>

          <button className="btn btn-primary btn-sm" style={{ marginTop: '16px' }}>
            <Edit3 size={14} /> Edit Company Profile
          </button>
        </div>
      </div>

      {/* ---- Tracked Categories ---- */}
      <div className="card tracked-section">
        <h2 className="profile-card-heading">Compliance Categories You're Tracking</h2>
        <div className="tracked-grid">
          {TRACKED_CATEGORIES.map((cat) => (
            <span
              key={cat.label}
              className={`tracked-pill ${cat.active ? 'active' : 'inactive'}`}
            >
              {cat.active && <CheckCircle size={14} />}
              {cat.label}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
