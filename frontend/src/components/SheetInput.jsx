import { useState } from 'react'
import api from '../api/client'

export default function SheetInput({ onSessionCreated }) {
  const [url, setUrl] = useState('')
  const [phase, setPhase] = useState('input')      // 'input' | 'checking' | 'report' | 'starting'
  const [checkResult, setCheckResult] = useState(null)
  const [error, setError] = useState(null)

  // ── Phase 1: Run precheck ────────────────────────────────────────────────────
  async function handlePrecheck(e) {
    e.preventDefault()
    setError(null)
    setPhase('checking')
    try {
      const { data } = await api.post('/precheck', { sheet_url: url })
      setCheckResult(data)
      setPhase('report')
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to fetch sheet for precheck.')
      setPhase('input')
    }
  }

  // ── Phase 2: Start the agent ─────────────────────────────────────────────────
  async function handleStart() {
    setError(null)
    setPhase('starting')
    try {
      const { data } = await api.post('/sessions', { sheet_url: url })
      onSessionCreated(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to process sheet.')
      setPhase('report')
    }
  }

  function handleReset() {
    setPhase('input')
    setCheckResult(null)
    setError(null)
  }

  // ── Input phase ──────────────────────────────────────────────────────────────
  if (phase === 'input' || phase === 'checking') {
    return (
      <div className="card">
        <h2 className="section-title">Import Google Sheet</h2>
        <p className="section-sub">
          Paste the URL of a public Google Sheet containing your cloud resource configuration.
        </p>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handlePrecheck} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <input
            id="sheet-url"
            className="input"
            type="url"
            placeholder="https://docs.google.com/spreadsheets/d/..."
            value={url}
            onChange={e => setUrl(e.target.value)}
            required
          />
          <button
            id="precheck-btn"
            className="btn btn-primary"
            type="submit"
            disabled={phase === 'checking' || !url}
            style={{ alignSelf: 'flex-start' }}
          >
            {phase === 'checking' ? (
              <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
                Finding missing values…
              </span>
            ) : '🔍 Find missing values'}
          </button>
        </form>

        <p style={{ marginTop: 20, fontSize: '0.8rem', color: 'var(--text-muted)' }}>
          The sheet must be set to <strong style={{ color: 'var(--text-secondary)' }}>"Anyone with the link can view"</strong>.
        </p>
      </div>
    )
  }

  // ── Precheck Report ──────────────────────────────────────────────────────────
  const { total_rows, column_issues = [], duplicate_groups = [] } = checkResult || {}
  const hasMissing = column_issues.length > 0
  const hasDuplicates = duplicate_groups.length > 0
  const hasIssues = hasMissing || hasDuplicates

  return (
    <div className="card">
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 4 }}>
        <h2 className="section-title" style={{ margin: 0 }}>Missing Values Report</h2>
        <button
          className="btn btn-outline"
          onClick={handleReset}
          style={{ fontSize: '0.75rem', padding: '4px 10px' }}
        >
          ← Change URL
        </button>
      </div>
      <p className="section-sub">
        Scanned <strong>{total_rows}</strong> row{total_rows !== 1 ? 's' : ''} across the sheet.
      </p>

      {error && <div className="alert alert-error" style={{ marginBottom: 16 }}>{error}</div>}

      {/* ── Issues found ── */}
      {hasIssues ? (
        <>
          {hasMissing && (
            <div style={{
              marginBottom: 24,
              borderRadius: 'var(--radius-sm)',
              border: '1px solid var(--warning-dim)',
              overflow: 'hidden',
            }}>
              <div style={{
                padding: '10px 14px',
                background: 'var(--warning-dim)',
                display: 'flex',
                alignItems: 'center',
                gap: 8,
              }}>
                <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--warning)' }}>
                  ⚡ {column_issues.length} column{column_issues.length > 1 ? 's' : ''} with missing values
                </span>
                <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginLeft: 'auto' }}>
                  Please fill in all missing values in the sheet before proceeding.
                </span>
              </div>

              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
                <thead>
                  <tr style={{ background: 'var(--surface)' }}>
                    <th style={thStyle}>Column Name</th>
                    <th style={{ ...thStyle, textAlign: 'center' }}>Missing</th>
                    <th style={thStyle}>Row Numbers</th>
                  </tr>
                </thead>
                <tbody>
                  {column_issues.map((col, i) => (
                    <tr
                      key={col.column}
                      style={{
                        borderTop: '1px solid var(--border)',
                        background: i % 2 === 0 ? 'transparent' : 'var(--surface)',
                      }}
                    >
                      <td style={tdStyle}>
                        <code style={{
                          background: 'var(--warning-dim)',
                          color: 'var(--warning)',
                          padding: '2px 7px',
                          borderRadius: 4,
                          fontSize: '0.75rem',
                          fontWeight: 600,
                        }}>
                          {col.column}
                        </code>
                      </td>
                      <td style={{ ...tdStyle, textAlign: 'center', fontWeight: 700, color: 'var(--warning)' }}>
                        {col.missing_count} / {total_rows}
                      </td>
                      <td style={{ ...tdStyle, color: 'var(--text-muted)', fontSize: '0.75rem' }}>
                        {col.missing_rows.length <= 12
                          ? col.missing_rows.join(', ')
                          : `${col.missing_rows.slice(0, 12).join(', ')} … +${col.missing_rows.length - 12} more`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {hasDuplicates && (
            <div style={{
              marginBottom: 24,
              borderRadius: 'var(--radius-sm)',
              border: '1px solid var(--warning-dim)',
              overflow: 'hidden',
            }}>
              <div style={{
                padding: '10px 14px',
                background: 'var(--warning-dim)',
                display: 'flex',
                alignItems: 'center',
                gap: 8,
              }}>
                <span style={{ fontSize: '0.85rem', fontWeight: 600, color: 'var(--warning)' }}>
                  ⚡ {duplicate_groups.length} duplicate row group{duplicate_groups.length > 1 ? 's' : ''} found
                </span>
                <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginLeft: 'auto' }}>
                  Please remove duplicate rows before proceeding.
                </span>
              </div>
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
                <thead>
                  <tr style={{ background: 'var(--surface)' }}>
                    <th style={thStyle}>Group</th>
                    <th style={{ ...thStyle, textAlign: 'center' }}>Count</th>
                    <th style={thStyle}>Row Numbers (Pairing)</th>
                  </tr>
                </thead>
                <tbody>
                  {duplicate_groups.map((group, i) => (
                    <tr
                      key={i}
                      style={{
                        borderTop: '1px solid var(--border)',
                        background: i % 2 === 0 ? 'transparent' : 'var(--surface)',
                      }}
                    >
                      <td style={tdStyle}>
                        Group {i + 1}
                      </td>
                      <td style={{ ...tdStyle, textAlign: 'center', fontWeight: 700, color: 'var(--warning)' }}>
                        {group.row_indices.length}
                      </td>
                      <td style={{ ...tdStyle, color: 'var(--text-muted)', fontSize: '0.75rem' }}>
                        {group.row_indices.join(' & ')}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : (
        /* ── All clear ── */
        <div style={{
          padding: '20px',
          background: 'var(--success-dim)',
          borderRadius: 'var(--radius-sm)',
          border: '1px solid rgba(5,150,105,0.2)',
          textAlign: 'center',
          marginBottom: 24,
        }}>
          <div style={{ fontSize: '1.75rem', marginBottom: 6 }}>✅</div>
          <p style={{ fontWeight: 600, color: 'var(--success)', margin: 0 }}>
            No issues found — all cells are filled in and there are no duplicate rows!
          </p>
        </div>
      )}

      {/* ── Actions ── */}
      <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
        <button
          id="process-btn"
          className="btn btn-primary"
          onClick={handleStart}
          disabled={phase === 'starting' || hasIssues}
        >
          {phase === 'starting' ? (
            <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className="spinner" style={{ width: 14, height: 14, borderWidth: 2 }} />
              Starting…
            </span>
          ) : hasIssues ? 'Fix Issues to Proceed' : '→ Start Provisioning'}
        </button>
        {hasIssues && (
          <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
            You must fix all issues in the Google Sheet to continue.
          </span>
        )}
      </div>
    </div>
  )
}

const thStyle = {
  padding: '8px 12px',
  textAlign: 'left',
  color: 'var(--text-muted)',
  fontSize: '0.7rem',
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.05em',
  whiteSpace: 'nowrap',
}

const tdStyle = {
  padding: '9px 12px',
  color: 'var(--text-secondary)',
  verticalAlign: 'middle',
}
