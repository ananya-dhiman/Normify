import { Link } from 'react-router-dom';
import {
  ClipboardList, Bot, CheckCircle2, ArrowRight,
  Shield, Zap, Globe, TrendingUp
} from 'lucide-react';
import Navbar from '../components/Navbar';
import {
  REGULATORY_BODIES, LANDING_STATS, COMPARISON_ROWS,
} from '../data/referenceData';
import './LandingPage.css';

const STEPS = [
  {
    icon: ClipboardList,
    title: 'Register Your Startup Profile',
    desc: 'Tell us your company type, industry, employee count, and turnover. Takes 5 minutes.',
  },
  {
    icon: Bot,
    title: 'AI Monitors Portals Daily',
    desc: 'We scrape MCA, GST, SEBI, RBI, FSSAI and 7 more portals every day and classify new circulars using NLP.',
  },
  {
    icon: CheckCircle2,
    title: 'Get Your Personalized Checklist',
    desc: 'Receive action items with due dates tailored to your company — not a generic list.',
  },
];

export default function LandingPage() {
  return (
    <div className="landing-page">
      <Navbar />

      {/* ---- Hero ---- */}
      <section className="hero">
        <div className="hero-inner">
          <div className="hero-badge animate-fade-in">
            <Zap size={14} />
            AI-Powered • Made for Indian Startups
          </div>
          <h1 className="hero-title animate-fade-in-up">
            Stop Missing<br />Compliance Deadlines.
          </h1>
          <p className="hero-subtitle animate-fade-in-up" style={{ animationDelay: '0.1s' }}>
            Normify monitors 10+ government portals daily, classifies new circulars using AI,
            and delivers personalized compliance checklists — so you never miss a filing deadline again.
          </p>
          <div className="hero-actions animate-fade-in-up" style={{ animationDelay: '0.2s' }}>
            <Link to="/register" className="btn btn-accent btn-lg">
              Start for Free <ArrowRight size={18} />
            </Link>
            <a href="#how-it-works" className="btn btn-ghost btn-lg">
              See How It Works
            </a>
          </div>
          <p className="hero-trust animate-fade-in-up" style={{ animationDelay: '0.3s' }}>
            <Shield size={14} />
            No credit card required • Covers MCA, GST, SEBI, RBI, FSSAI & more
          </p>
        </div>
        <div className="hero-glow" />
      </section>

      {/* ---- Stats Bar ---- */}
      <section className="stats-bar">
        <div className="stats-bar-inner">
          {LANDING_STATS.map((stat) => (
            <div key={stat.label} className="stat-item">
              <span className="stat-item-value">{stat.value}</span>
              <span className="stat-item-label">{stat.label}</span>
            </div>
          ))}
        </div>
      </section>

      {/* ---- How It Works ---- */}
      <section className="section" id="how-it-works">
        <div className="section-inner">
          <h2 className="section-title">How It Works</h2>
          <p className="section-subtitle">Three simple steps to automate your compliance tracking</p>
          <div className="steps-grid">
            {STEPS.map((step, idx) => (
              <div key={step.title} className="step-card card">
                <div className="step-number">{idx + 1}</div>
                <div className="step-icon-wrap">
                  <step.icon size={28} />
                </div>
                <h3 className="step-title">{step.title}</h3>
                <p className="step-desc">{step.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---- Regulatory Bodies ---- */}
      <section className="section section-alt">
        <div className="section-inner">
          <h2 className="section-title">
            <Globe size={24} style={{ color: 'var(--color-accent)' }} />
            We Monitor All Major Indian Regulatory Bodies
          </h2>
          <div className="reg-grid">
            {REGULATORY_BODIES.map((body) => (
              <div key={body} className="reg-badge">
                {body}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* ---- Comparison ---- */}
      <section className="section">
        <div className="section-inner">
          <h2 className="section-title">
            <TrendingUp size={24} style={{ color: 'var(--color-accent)' }} />
            Why Normify Over Manual Tracking?
          </h2>
          <div className="comparison-table-wrap card">
            <table className="comparison-table">
              <thead>
                <tr>
                  <th>Feature</th>
                  <th>Manual / Spreadsheet</th>
                  <th className="highlight-col">Normify</th>
                </tr>
              </thead>
              <tbody>
                {COMPARISON_ROWS.map((row) => (
                  <tr key={row.feature}>
                    <td>{row.feature}</td>
                    <td>
                      {typeof row.manual === 'boolean'
                        ? (row.manual ? <span className="check">✅</span> : <span className="cross">❌</span>)
                        : <span className="text-muted">{row.manual}</span>
                      }
                    </td>
                    <td className="highlight-col">
                      {typeof row.normify === 'boolean'
                        ? (row.normify ? <span className="check">✅</span> : <span className="cross">❌</span>)
                        : <span className="text-accent">{row.normify}</span>
                      }
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* ---- Footer ---- */}
      <footer className="footer">
        <div className="footer-inner">
          <div className="footer-brand">
            <div className="footer-logo">
              <Shield size={20} className="logo-icon" />
              <span className="logo-text">Normify</span>
            </div>
            <p className="footer-tagline">Automating Compliance. Empowering Startups.</p>
          </div>

          <div className="footer-links">
            <a href="#top">Home</a>
            <a href="#how-it-works">Features</a>
            <a href="#how-it-works">How It Works</a>
            <Link to="/register">Get Started</Link>
          </div>

          <div className="footer-disclaimer">
            Normify provides AI-generated informational content only.
            Consult a qualified CA for binding compliance decisions.
          </div>
        </div>
      </footer>
    </div>
  );
}
