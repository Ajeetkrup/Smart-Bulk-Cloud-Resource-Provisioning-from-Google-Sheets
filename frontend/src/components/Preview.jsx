import api from '../api/client'
import { useState } from 'react'

const FIELDS = ['resource_name', 'resource_type', 'region', 'instance_type', 'count', 'environment', 'availability_zone', 'tags']

function renderCell(field, value) {
  if (field === 'tags') {
    if (!value || (typeof value === 'object' && Object.keys(value).length === 0)) {
      return <span style={{ color: 'var(--text-muted)' }}>—</span>
    }
    if (typeof value === 'object') {
      return Object.entries(value).map(([k, v]) => `${k}=${v}`).join(', ')
    }
    return String(value)
  }
  return value ?? <span style={{ color: 'var(--text-muted)' }}>—</span>
}

export default function Preview({ sessionId, preview, onConfirmed }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function handleConfirm() {
    setLoading(true)
    setError(null)
    try {
      const { data } = await api.post(`/sessions/${sessionId}/confirm`)
      onConfirmed(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to confirm.')
    } finally {
      setLoading(false)
    }
  }

  const { resources = [], errors = [], total_rows, valid_rows, invalid_rows } = preview

  return (
    <div className="card">
      <h2 className="section-title">Preview</h2>
      <p className="section-sub">Review the processed resources before confirming provisioning.</p>

      <div style={{ display: 'flex', gap: 12, marginBottom: 24 }}>
        <Stat label="Total" value={total_rows} />
        <Stat label="Valid" value={valid_rows} color="var(--success)" />
        <Stat label="Invalid" value={invalid_rows} color="var(--error)" />
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {resources.length > 0 && (
        <div style={{ overflowX: 'auto', marginBottom: 24 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.8rem' }}>
            <thead>
              <tr>
                <th style={thStyle}>#</th>
                {FIELDS.map(f => <th key={f} style={thStyle}>{f}</th>)}
              </tr>
            </thead>
            <tbody>
              {resources.map((r, i) => (
                <tr key={r.id || i} style={{ borderBottom: '1px solid var(--border)' }}>
                  <td style={tdStyle}>{i + 1}</td>
                  {FIELDS.map(f => (
                    <td key={f} style={tdStyle}>{renderCell(f, r[f])}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {errors.length > 0 && (
        <details style={{ marginBottom: 24 }}>
          <summary style={{ cursor: 'pointer', fontSize: '0.875rem', color: 'var(--error)', marginBottom: 8 }}>
            {errors.length} invalid row{errors.length > 1 ? 's' : ''} (will be skipped)
          </summary>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
            {errors.map(e => (
              <div
                key={e.row_index}
                style={{
                  padding: '10px 14px',
                  background: 'var(--error-dim)',
                  borderRadius: 'var(--radius-sm)',
                  border: '1px solid rgba(239,68,68,0.2)',
                  fontSize: '0.8rem',
                }}
              >
                <strong>Row {e.row_index + 1}:</strong>{' '}
                {e.errors.map(err => `${err.field}: ${err.message}`).join(' · ')}
              </div>
            ))}
          </div>
        </details>
      )}

      <button
        id="confirm-btn"
        className="btn btn-primary"
        onClick={handleConfirm}
        disabled={loading || valid_rows === 0}
      >
        {loading ? 'Confirming…' : `Confirm & Provision ${valid_rows} resource${valid_rows !== 1 ? 's' : ''}`}
      </button>
    </div>
  )
}

function Stat({ label, value, color }) {
  return (
    <div style={{
      flex: 1,
      padding: '12px 16px',
      background: 'var(--surface)',
      borderRadius: 'var(--radius-sm)',
      border: '1px solid var(--border)',
      textAlign: 'center',
    }}>
      <div style={{ fontSize: '1.5rem', fontWeight: 700, color: color || 'var(--text)' }}>{value}</div>
      <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 2 }}>{label}</div>
    </div>
  )
}

const thStyle = {
  padding: '8px 12px',
  textAlign: 'left',
  color: 'var(--text-muted)',
  fontSize: '0.72rem',
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.05em',
  borderBottom: '1px solid var(--border)',
  whiteSpace: 'nowrap',
}

const tdStyle = {
  padding: '8px 12px',
  color: 'var(--text-secondary)',
  maxWidth: 160,
  overflow: 'hidden',
  textOverflow: 'ellipsis',
  whiteSpace: 'nowrap',
}
