const STEPS = ['Ingest', 'Headers', 'Clarify', 'Preview', 'Confirm']

export default function StepIndicator({ current }) {
  return (
    <div className="step-indicator">
      {STEPS.map((label, i) => {
        const state =
          i < current ? 'completed' : i === current ? 'active' : ''
        return (
          <div key={label} className={`step-item ${state}`}>
            <div className="step-dot">
              {i < current ? '✓' : i + 1}
            </div>
            <span className="step-label">{label}</span>
          </div>
        )
      })}
    </div>
  )
}
