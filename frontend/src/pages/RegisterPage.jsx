import { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Scale, Eye, EyeOff, Info, ChevronLeft, ChevronRight,
  Zap, CalendarDays, Calendar, CheckCircle2
} from 'lucide-react';
import ProgressBar from '../components/ProgressBar';
import {
  INDIAN_STATES, COMPANY_TYPES, INDUSTRY_SECTORS,
  EMPLOYEE_RANGES, TURNOVER_RANGES, COMPLIANCE_CATEGORIES,
} from '../data/mockData';
import './RegisterPage.css';

export default function RegisterPage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(1);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [showSuccess, setShowSuccess] = useState(false);
  const [loadProgress, setLoadProgress] = useState(0);

  // Form state
  const [form, setForm] = useState({
    fullName: '', email: '', password: '', confirmPassword: '',
    companyName: '', companyType: '', state: '', yearOfIncorporation: '', cin: '', gstin: '',
    industry: '', employeeRange: '', turnoverRange: '',
    hasGST: false, hasFSSAI: false, hasImportExport: false, hasRBI: false,
    categories: ['gst', 'income-tax', 'mca'],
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

  const passwordsMatch = form.password && form.confirmPassword && form.password === form.confirmPassword;
  const passwordsMismatch = form.confirmPassword && form.password !== form.confirmPassword;

  const nextStep = () => {
    if (step < 4) setStep(step + 1);
    else handleComplete();
  };

  const prevStep = () => {
    if (step > 1) setStep(step - 1);
  };

  const handleComplete = () => {
    setShowSuccess(true);
    let progress = 0;
    const interval = setInterval(() => {
      progress += 2;
      setLoadProgress(progress);
      if (progress >= 100) {
        clearInterval(interval);
        setTimeout(() => navigate('/dashboard'), 500);
      }
    }, 60);
  };

  // Success screen
  if (showSuccess) {
    return (
      <div className="register-page">
        <div className="register-card success-card">
          <div className="success-checkmark">
            <CheckCircle2 size={64} />
          </div>
          <h2>Your compliance profile is ready!</h2>
          <p>Generating your personalized checklist...</p>
          <div className="success-loading-bar">
            <div className="success-loading-fill" style={{ width: `${loadProgress}%` }} />
          </div>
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

        {/* ---- Step 1: Credentials ---- */}
        {step === 1 && (
          <div className="step-content animate-fade-in">
            <h2 className="step-heading">Create Your Account</h2>
            <p className="step-sub">Let's start with your login credentials</p>

            <div className="form-grid">
              <div className="input-group">
                <label>Full Name</label>
                <input
                  className="input-field"
                  type="text"
                  placeholder="e.g. Aditi Agrawal"
                  value={form.fullName}
                  onChange={(e) => update('fullName', e.target.value)}
                />
              </div>
              <div className="input-group">
                <label>Email Address</label>
                <input
                  className="input-field"
                  type="email"
                  placeholder="you@company.com"
                  value={form.email}
                  onChange={(e) => update('email', e.target.value)}
                />
              </div>
              <div className="input-group">
                <label>Password</label>
                <div className="input-wrapper">
                  <input
                    className="input-field"
                    type={showPassword ? 'text' : 'password'}
                    placeholder="Min. 8 characters"
                    value={form.password}
                    onChange={(e) => update('password', e.target.value)}
                  />
                  <button
                    type="button"
                    className="toggle-password"
                    onClick={() => setShowPassword(!showPassword)}
                  >
                    {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>
              <div className="input-group">
                <label>Confirm Password</label>
                <div className="input-wrapper">
                  <input
                    className={`input-field ${passwordsMismatch ? 'error' : ''}`}
                    type={showConfirm ? 'text' : 'password'}
                    placeholder="Re-enter your password"
                    value={form.confirmPassword}
                    onChange={(e) => update('confirmPassword', e.target.value)}
                  />
                  <button
                    type="button"
                    className="toggle-password"
                    onClick={() => setShowConfirm(!showConfirm)}
                  >
                    {showConfirm ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
                {passwordsMismatch && (
                  <span className="field-error">Passwords do not match</span>
                )}
                {passwordsMatch && (
                  <span className="field-success">Passwords match ✓</span>
                )}
              </div>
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
              <span>Your company type is the most important field — it determines which MCA filings, labour laws, and tax obligations apply to you.</span>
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
                <label>Has GST Registration</label>
                <label className="toggle-switch">
                  <input type="checkbox" checked={form.hasGST} onChange={(e) => update('hasGST', e.target.checked)} />
                  <span className="toggle-slider" />
                </label>
              </div>
              <div className="toggle-container">
                <label>Has FSSAI License</label>
                <label className="toggle-switch">
                  <input type="checkbox" checked={form.hasFSSAI} onChange={(e) => update('hasFSSAI', e.target.checked)} />
                  <span className="toggle-slider" />
                </label>
              </div>
              <div className="toggle-container">
                <label>Has Import/Export Operations</label>
                <label className="toggle-switch">
                  <input type="checkbox" checked={form.hasImportExport} onChange={(e) => update('hasImportExport', e.target.checked)} />
                  <span className="toggle-slider" />
                </label>
              </div>
              <div className="toggle-container">
                <label>Has RBI-Regulated Activities</label>
                <label className="toggle-switch">
                  <input type="checkbox" checked={form.hasRBI} onChange={(e) => update('hasRBI', e.target.checked)} />
                  <span className="toggle-slider" />
                </label>
              </div>
            </div>

            <div className="info-box" style={{ marginTop: '16px' }}>
              <Info size={18} />
              <span>We store employee count and turnover as ranges only — not exact figures — to protect your financial privacy.</span>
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
          <button className="btn btn-primary" onClick={nextStep}>
            {step === 4 ? 'Complete Registration' : 'Next'}
            {step < 4 && <ChevronRight size={18} />}
          </button>
        </div>
      </div>
    </div>
  );
}
