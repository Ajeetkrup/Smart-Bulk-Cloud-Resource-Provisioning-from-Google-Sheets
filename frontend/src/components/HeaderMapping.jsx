const THRESHOLD = 0.75

function confidenceBadge(conf) {
  if (conf >= THRESHOLD) return <span className="badge badge-success">{Math.round(conf * 100)}%</span>
  return <span className="badge badge-warning">{Math.round(conf * 100)}%</span>
}

export default function HeaderMapping({ mapping, confidence, onNext }) {
  const entries = Object.entries(mapping || {})

  return (
    <div className="card">
      <h2 className="section-title">Header Mapping</h2>
      <p className="section-sub">
        The AI mapped your sheet columns to canonical fields. Review before continuing.
      </p>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 8, marginBottom: 28 }}>
        {entries.map(([raw, canonical]) => (
          <div
            key={raw}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '10px 14px',
              background: 'var(--surface)',
              borderRadius: 'var(--radius-sm)',
              border: '1px solid var(--border)',
            }}
          >
            <span style={{ fontFamily: 'monospace', fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
              {raw}
            </span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>→</span>
              <span style={{ fontSize: '0.85rem', fontWeight: 500 }}>
                {canonical ?? <em style={{ color: 'var(--text-muted)' }}>unmapped</em>}
              </span>
              {canonical && confidenceBadge(confidence?.[raw] ?? 1)}
            </div>
          </div>
        ))}
      </div>

      <button id="mapping-next-btn" className="btn btn-primary" onClick={onNext}>
        Continue →
      </button>
    </div>
  )
}
