import { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Scale, Info, ChevronLeft, ChevronRight, ShieldCheck,
  Zap, CalendarDays, Calendar, CheckCircle2, AlertTriangle,
} from 'lucide-react';
import ProgressBar from '../components/ProgressBar';
import {
  INDIAN_STATES, COMPANY_TYPES, INDUSTRY_SECTORS,
  EMPLOYEE_RANGES, TURNOVER_RANGES, COMPLIANCE_CATEGORIES,
} from '../data/referenceData';
import { saveProfile } from '../database/localDb';
import { syncPublicData } from '../services/sync';
import './RegisterPage.css';

export default function RegisterPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [showSuccess, setShowSuccess] = useState(false);
  const [loadProgress, setLoadProgress] = useState(0);
  const [statusLine, setStatusLine] = useState('');
  const [error, setError] = useState(null);

  /*
     Onboarding state. There is no password field: the server holds no user
     account to authenticate against, so a credential here would be
     security theatre. Email is optional and is the only field that can
     ever reach the server, and only if the user opts into digests.
  */
  const [form, setForm] = useState({
    fullName: '', email: '', emailOptIn: false,
    companyName: '', companyType: '', state: '', yearOfIncorporation: '', cin: '', gstin: '',
    industry: '', employeeRange: '', turnoverRange: '',
    hasGST: false, hasFSSAI: false, hasImportExport: false,
    fssaiLicenceExpiry: '',
    categories: ['gst', 'mca', 'fssai'],
    alertFrequency: 'daily',
    language: 'english',
  });

  const update = (key, val) => setForm(prev => ({ ...prev, [key]: val }));
  const toggleCategory = (id) => {
    setForm(prev => ({
      ...prev,
      categories: prev.categories.includes(id)
        ? prev.categories.filter(c => c !== id)
        : [...prev.categories, id],
    }));
  };

  // Onboarding cannot proceed without the fields the rule engine needs to
  // decide which obligations apply. Everything else is genuinely optional.
  const canProceed = () => {
    if (step === 2) return Boolean(form.companyType && form.state);
    if (step === 3) return Boolean(form.industry && form.employeeRange && form.turnoverRange);
    return true;
  };

  const nextStep = () => {
    if (step < 4) setStep(step + 1);
    else handleComplete();
  };

  const prevStep = () => {
    if (step > 1) setStep(step - 1);
  };

  /*
     Completing onboarding writes the profile to IndexedDB on this device,
     downloads the public circulars feed and rulebook, and runs the rule
     engine locally. No request carrying profile data is made at any point:
     the two network calls are a GET of public circulars and a GET of the
     public rulebook, both identical for every user of the app.
  */
  const handleComplete = async () => {
    setError(null);
    setShowSuccess(true);
    setLoadProgress(10);

    try {
      setStatusLine('Saving your profile to this device');
      await saveProfile({
        fullName: form.fullName.trim(),
        email: form.email.trim(),
        emailOptIn: form.emailOptIn,
        companyName: form.companyName.trim(),
        companyType: form.companyType,
        state: form.state,
        yearOfIncorporation: form.yearOfIncorporation,
        cin: form.cin.trim(),
        gstin: form.gstin.trim(),
        industry: form.industry,
        employeeRange: form.employeeRange,
        turnoverRange: form.turnoverRange,
        hasGST: form.hasGST,
        hasFSSAI: form.hasFSSAI,
        hasImportExport: form.hasImportExport,
        fssaiLicenceExpiry: form.fssaiLicenceExpiry || null,
        categories: form.categories,
        alertFrequency: form.alertFrequency,
        language: form.language,
        onboarded_at: new Date().toISOString(),
      });
      setLoadProgress(35);

      const report = await syncPublicData((msg) => {
        setStatusLine(msg);
        setLoadProgress((p) => Math.min(90, p + 15));
      });

      setLoadProgress(100);
      if (report.engine?.ran) {
        setStatusLine(
          `${report.engine.added} compliance actions generated on this device`,
        );
      } else if (report.error) {
        setError(report.error);
        return;
      }

      setTimeout(() => navigate('/dashboard'), 700);
    } catch (err) {
      setError(err.message ?? 'Something went wrong saving your profile.');
    }
  };

  // Success / progress screen
  if (showSuccess) {
    return (
      <div className="register-page">
        <div className="register-card success-card">
          {error ? (
            <>
              <div className="success-checkmark" style={{ color: 'var(--danger, #c0392b)' }}>
                <AlertTriangle size={64} />
              </div>
              <h2>Your profile is saved on this device</h2>
              <p>{error}</p>
              <div className="step-actions" style={{ marginTop: 20 }}>
                <button className="btn btn-ghost" onClick={() => setShowSuccess(false)}>
                  Back to the form
                </button>
                <div style={{ flex: 1 }} />
                <button className="btn btn-primary" onClick={() => navigate('/dashboard')}>
                  Continue anyway
                </button>
              </div>
            </>
          ) : (
            <>
              <div className="success-checkmark">
                <CheckCircle2 size={64} />
              </div>
              <h2>Setting up your compliance profile</h2>
              <p>{statusLine || 'Working on this device...'}</p>
              <div className="success-loading-bar">
                <div className="success-loading-fill" style={{ width: `${loadProgress}%` }} />
              </div>
            </>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="register-page">
      <div className="register-card card">
        <Link to="/" className="register-logo">
          <Scale size={24} className="logo-icon" />
          <span className="logo-text">Normify</span>
        </Link>

        <ProgressBar currentStep={step} />

        {/* ---- Step 1: Who you are (no credentials) ---- */}
        {step === 1 && (
          <div className="step-content animate-fade-in">
            <h2 className="step-heading">Set Up On This Device</h2>
            <p className="step-sub">
              There is no account and no password. Normify keeps your compliance
              profile on this device.
            </p>

            <div className="privacy-callout">
              <ShieldCheck size={20} />
              <div>
                <strong>Why there is nothing to sign in to</strong>
                <p>
                  Your company details never reach our server, so there is no
                  account for anyone to break into and no password for you to
                  remember. Everything below is written to this browser's local
                  storage. You can export it to move devices, or erase it
                  completely from the profile page.
                </p>
              </div>
            </div>

            <div className="form-grid">
              <div className="input-group">
                <label>Your Name <span className="optional-tag">(Optional)</span></label>
                <input
                  className="input-field"
                  type="text"
                  placeholder="e.g. Aditi Agrawal"
                  value={form.fullName}
                  onChange={(e) => update('fullName', e.target.value)}
                />
              </div>
              <div className="input-group">
                <label>Email Address <span className="optional-tag">(Optional)</span></label>
                <input
                  className="input-field"
                  type="email"
                  placeholder="you@company.com"
                  value={form.email}
                  onChange={(e) => update('email', e.target.value)}
                />
              </div>
            </div>

            <div className="toggle-container" style={{ marginTop: 8 }}>
              <label>
                Email me category digests
                <span className="toggle-hint">
                  The only thing that would leave this device: your email and the
                  category names you pick. Never your company details.
                </span>
              </label>
              <label className="toggle-switch">
                <input
                  type="checkbox"
                  checked={form.emailOptIn}
                  onChange={(e) => update('emailOptIn', e.target.checked)}
                />
                <span className="toggle-slider" />
              </label>
            </div>

            <div className="info-box" style={{ marginTop: '16px' }}>
              <Info size={18} />
              <span>
                Leave both fields blank if you prefer. The checklist works
                entirely without them.
              </span>
            </div>
          </div>
        )}

        {/* ---- Step 2: Company Identity ---- */}
        {step === 2 && (
          <div className="step-content animate-fade-in">
            <h2 className="step-heading">Company Identity</h2>
            <p className="step-sub">Basic details about your registered entity</p>

            <div className="form-grid">
              <div className="input-group">
                <label>Company Name</label>
                <input
                  className="input-field"
                  type="text"
                  placeholder="e.g. Acme Tech Pvt Ltd"
                  value={form.companyName}
                  onChange={(e) => update('companyName', e.target.value)}
                />
              </div>
              <div className="input-group">
                <label>Company Type</label>
                <select
                  className="input-field"
                  value={form.companyType}
                  onChange={(e) => update('companyType', e.target.value)}
                >
                  <option value="">Select company type</option>
                  {COMPANY_TYPES.map(t => <option key={t} value={t}>{t}</option>)}
                </select>
              </div>
              <div className="input-group">
                <label>State of Registration</label>
                <select
                  className="input-field"
                  value={form.state}
                  onChange={(e) => update('state', e.target.value)}
                >
                  <option value="">Select state</option>
                  {INDIAN_STATES.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
              </div>
              <div className="input-group">
                <label>Year of Incorporation</label>
                <input
                  className="input-field"
                  type="number"
                  placeholder="e.g. 2023"
                  min="1900"
                  max="2026"
                  value={form.yearOfIncorporation}
                  onChange={(e) => update('yearOfIncorporation', e.target.value)}
                />
              </div>
              <div className="input-group">
                <label>CIN — Corporate Identity Number <span className="optional-tag">(Optional)</span></label>
                <input
                  className="input-field"
                  type="text"
                  placeholder="e.g. U72200MH2023PTC123456"
                  value={form.cin}
                  onChange={(e) => update('cin', e.target.value)}
                />
              </div>
              <div className="input-group">
                <label>GSTIN <span className="optional-tag">(Optional)</span></label>
                <input
                  className="input-field"
                  type="text"
                  placeholder="e.g. 27AABCU9603R1ZM"
                  value={form.gstin}
                  onChange={(e) => update('gstin', e.target.value)}
                />
              </div>
            </div>

            <div className="info-box" style={{ marginTop: '20px' }}>
              <Info size={18} />
              <span>
                Company type is the single strongest filter in the rule engine:
                India's compliance landscape is structured around entity type,
                so a Pvt Ltd and an LLP owe different filings on different dates.
              </span>
            </div>

            <div className="privacy-callout subtle">
              <ShieldCheck size={18} />
              <div>
                <p>
                  Company name, CIN and GSTIN are stored on this device for
                  display only. They are excluded from every outbound request by
                  an allowlist, and a second check blocks any request that
                  contains them. You can see exactly what gets sent on any
                  checklist item.
                </p>
              </div>
            </div>
          </div>
        )}

        {/* ---- Step 3: Business Profile ---- */}
        {step === 3 && (
          <div className="step-content animate-fade-in">
            <h2 className="step-heading">Business Profile</h2>
            <p className="step-sub">Details that help us personalize your compliance checklist</p>

            <div className="form-grid">
              <div className="input-group">
                <label>Industry Sector</label>
                <select
                  className="input-field"
                  value={form.industry}
                  onChange={(e) => update('industry', e.target.value)}
                >
                  <option value="">Select industry</option>
                  {INDUSTRY_SECTORS.map(i => <option key={i} value={i}>{i}</option>)}
                </select>
              </div>
              <div className="input-group">
                <label>Employee Count Range</label>
                <select
                  className="input-field"
                  value={form.employeeRange}
                  onChange={(e) => update('employeeRange', e.target.value)}
                >
                  <option value="">Select range</option>
                  {EMPLOYEE_RANGES.map(r => <option key={r} value={r}>{r}</option>)}
                </select>
              </div>
              <div className="input-group full-width">
                <label>Annual Turnover Range</label>
                <select
                  className="input-field"
                  value={form.turnoverRange}
                  onChange={(e) => update('turnoverRange', e.target.value)}
                >
                  <option value="">Select range</option>
                  {TURNOVER_RANGES.map(r => <option key={r} value={r}>{r}</option>)}
                </select>
              </div>
            </div>

            <div className="toggles-section">
              <h3 className="toggles-heading">Applicable Registrations</h3>
              <div className="toggle-container">
                <label>
                  GST registered
                  <span className="toggle-hint">
                    Turns on the GSTR-1, GSTR-3B and annual return obligations
                  </span>
                </label>
                <label className="toggle-switch">
                  <input type="checkbox" checked={form.hasGST} onChange={(e) => update('hasGST', e.target.checked)} />
                  <span className="toggle-slider" />
                </label>
              </div>
              <div className="toggle-container">
                <label>
                  Holds an FSSAI licence
                  <span className="toggle-hint">
                    Turns on licence renewal, Form D1, labelling and hygiene rules
                  </span>
                </label>
                <label className="toggle-switch">
                  <input type="checkbox" checked={form.hasFSSAI} onChange={(e) => update('hasFSSAI', e.target.checked)} />
                  <span className="toggle-slider" />
                </label>
              </div>
              <div className="toggle-container">
                <label>
                  Imports or Exports Food
                  <span className="toggle-hint">
                    Triggers the FSSAI import clearance and FICS requirements
                  </span>
                </label>
                <label className="toggle-switch">
                  <input type="checkbox" checked={form.hasImportExport} onChange={(e) => update('hasImportExport', e.target.checked)} />
                  <span className="toggle-slider" />
                </label>
              </div>
            </div>

            {form.hasFSSAI && (
              <div className="input-group" style={{ marginTop: '16px' }}>
                <label>
                  FSSAI Licence Expiry Date{' '}
                  <span className="optional-tag">(Optional)</span>
                </label>
                <input
                  className="input-field"
                  type="date"
                  value={form.fssaiLicenceExpiry}
                  onChange={(e) => update('fssaiLicenceExpiry', e.target.value)}
                />
                <span className="field-hint">
                  Renewal must be applied for 30 days before expiry. Without this
                  date we can flag the obligation but not the deadline.
                </span>
              </div>
            )}

            <div className="info-box" style={{ marginTop: '16px' }}>
              <Info size={18} />
              <span>
                Headcount and turnover are stored as ranges, never exact figures.
                The rule engine only needs the range to decide which statutory
                thresholds you cross, and the range stays on this device.
              </span>
            </div>
          </div>
        )}

        {/* ---- Step 4: Preferences ---- */}
        {step === 4 && (
          <div className="step-content animate-fade-in">
            <h2 className="step-heading">Compliance Preferences</h2>
            <p className="step-sub">Choose what to track and how you'd like to be notified</p>

            <h3 className="subsection-heading">Categories to Track</h3>
            <div className="category-grid">
              {COMPLIANCE_CATEGORIES.map(cat => (
                <label key={cat.id} className={`category-checkbox ${form.categories.includes(cat.id) ? 'checked' : ''}`}>
                  <input
                    type="checkbox"
                    checked={form.categories.includes(cat.id)}
                    onChange={() => toggleCategory(cat.id)}
                  />
                  <span className="category-check-icon">
                    {form.categories.includes(cat.id) ? '✓' : ''}
                  </span>
                  <span>{cat.label}</span>
                </label>
              ))}
            </div>

            <h3 className="subsection-heading" style={{ marginTop: '28px' }}>Alert Frequency</h3>
            <div className="alert-options">
              <button
                type="button"
                className={`alert-card ${form.alertFrequency === 'immediate' ? 'selected' : ''}`}
                onClick={() => update('alertFrequency', 'immediate')}
              >
                <Zap size={22} />
                <span className="alert-card-title">Immediate</span>
                <span className="alert-card-desc">Email within minutes of a high-urgency update</span>
              </button>
              <button
                type="button"
                className={`alert-card ${form.alertFrequency === 'daily' ? 'selected' : ''}`}
                onClick={() => update('alertFrequency', 'daily')}
              >
                <CalendarDays size={22} />
                <span className="alert-card-title">Daily Digest</span>
                <span className="alert-card-desc">One consolidated email every morning</span>
              </button>
              <button
                type="button"
                className={`alert-card ${form.alertFrequency === 'weekly' ? 'selected' : ''}`}
                onClick={() => update('alertFrequency', 'weekly')}
              >
                <Calendar size={22} />
                <span className="alert-card-title">Weekly Digest</span>
                <span className="alert-card-desc">Every Monday morning summary</span>
              </button>
            </div>

            <h3 className="subsection-heading" style={{ marginTop: '28px' }}>Preferred Language</h3>
            <div className="language-toggle">
              <button
                type="button"
                className={`lang-btn ${form.language === 'english' ? 'active' : ''}`}
                onClick={() => update('language', 'english')}
              >
                English
              </button>
              <button
                type="button"
                className={`lang-btn ${form.language === 'hindi' ? 'active' : ''}`}
                onClick={() => update('language', 'hindi')}
              >
                Hindi
              </button>
            </div>
          </div>
        )}

        {/* ---- Navigation Buttons ---- */}
        <div className="step-actions">
          {step > 1 && (
            <button className="btn btn-ghost" onClick={prevStep}>
              <ChevronLeft size={18} /> Back
            </button>
          )}
          <div style={{ flex: 1 }} />
          <button
            className="btn btn-primary"
            onClick={nextStep}
            disabled={!canProceed()}
            title={canProceed() ? '' : 'Fill the required fields to continue'}
          >
            {step === 4 ? 'Generate My Checklist' : 'Next'}
            {step < 4 && <ChevronRight size={18} />}
          </button>
        </div>
      </div>
    </div>
  );
}
