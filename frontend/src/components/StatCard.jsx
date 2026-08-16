import './StatCard.css';

const COLOR_MAP = {
  warning: { bg: 'rgba(246, 173, 85, 0.1)', border: 'rgba(246, 173, 85, 0.3)', text: '#F6AD55' },
  danger: { bg: 'rgba(252, 129, 129, 0.1)', border: 'rgba(252, 129, 129, 0.3)', text: '#FC8181' },
  success: { bg: 'rgba(72, 187, 120, 0.1)', border: 'rgba(72, 187, 120, 0.3)', text: '#48BB78' },
  teal: { bg: 'rgba(2, 128, 144, 0.1)', border: 'rgba(2, 128, 144, 0.3)', text: '#028090' },
};

export default function StatCard({ label, value, subtitle, color, icon: Icon }) {
  const c = COLOR_MAP[color] || COLOR_MAP.teal;

  return (
    <div className="stat-card" style={{ borderTop: `3px solid ${c.text}` }}>
      <div className="stat-card-header">
        <span className="stat-label">{label}</span>
        {Icon && (
          <div className="stat-icon" style={{ background: c.bg, color: c.text }}>
            <Icon size={18} />
          </div>
        )}
      </div>
      <div className="stat-value" style={{ color: c.text }}>{value}</div>
      <div className="stat-subtitle">{subtitle}</div>
    </div>
  );
}
