import './ProgressBar.css';

const STEP_LABELS = ['Credentials', 'Company Identity', 'Business Profile', 'Preferences'];

export default function ProgressBar({ currentStep }) {
  return (
    <div className="progress-bar-container">
      <div className="progress-steps">
        {STEP_LABELS.map((label, idx) => {
          const stepNum = idx + 1;
          const isActive = stepNum === currentStep;
          const isCompleted = stepNum < currentStep;

          return (
            <div
              key={label}
              className={`progress-step ${isActive ? 'active' : ''} ${isCompleted ? 'completed' : ''}`}
            >
              <div className="step-circle">
                {isCompleted ? '✓' : stepNum}
              </div>
              <span className="step-label">{label}</span>
            </div>
          );
        })}
      </div>
      <div className="progress-track">
        <div
          className="progress-fill"
          style={{ width: `${((currentStep - 1) / (STEP_LABELS.length - 1)) * 100}%` }}
        />
      </div>
    </div>
  );
}
