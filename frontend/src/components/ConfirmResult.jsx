export default function ConfirmResult({ result, onReset }) {
  function downloadJson() {
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: 'application/json' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `provisioning-${result.session_id || 'result'}.json`
    a.click()
  }

  return (
    <div className="card" style={{ textAlign: 'center' }}>
      <div style={{ fontSize: '3rem', marginBottom: 16 }}>✅</div>
      <h2 className="section-title" style={{ marginBottom: 8 }}>Provisioning Confirmed</h2>
      <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: 32 }}>
        {result.confirmed_at
          ? `Confirmed at ${new Date(result.confirmed_at).toLocaleString()}`
          : 'Your resources have been confirmed.'}
      </p>

      <div style={{ display: 'flex', gap: 12, justifyContent: 'center', marginBottom: 32 }}>
        <Stat label="Provisioned" value={result.provisioned} color="var(--success)" />
        <Stat label="Skipped" value={result.skipped} color="var(--error)" />
        <Stat label="Total" value={result.total} />
      </div>

      <div style={{ display: 'flex', gap: 12, justifyContent: 'center' }}>
        <button id="download-btn" className="btn btn-primary" onClick={downloadJson}>
          ↓ Download JSON
        </button>
        <button id="reset-btn" className="btn btn-outline" onClick={onReset}>
          ← New Sheet
        </button>
      </div>
    </div>
  )
}

function Stat({ label, value, color }) {
  return (
    <div style={{
      minWidth: 100,
      padding: '14px 20px',
      background: 'var(--surface)',
      borderRadius: 'var(--radius-sm)',
      border: '1px solid var(--border)',
    }}>
      <div style={{ fontSize: '1.75rem', fontWeight: 700, color: color || 'var(--text)' }}>{value}</div>
      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 2 }}>{label}</div>
    </div>
  )
}
