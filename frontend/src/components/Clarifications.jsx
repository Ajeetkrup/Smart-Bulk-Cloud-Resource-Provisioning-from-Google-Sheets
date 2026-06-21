import { useState } from 'react'
import api from '../api/client'

export default function Clarifications({ sessionId, ambiguities, sessionStatus, onResolved }) {
  const [answers, setAnswers] = useState({})
  const [customValues, setCustomValues] = useState({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  function getValue(ambId) {
    return answers[ambId] === '__custom__' ? (customValues[ambId] || '') : (answers[ambId] || '')
  }

  async function handleSubmit(e) {
    e?.preventDefault?.()
    const resolutions = {}
    for (const amb of ambiguities) {
      const val = getValue(amb.ambiguity_id)
      if (val) resolutions[amb.ambiguity_id] = val
    }

    setLoading(true)
    setError(null)
    try {
      const { data } = await api.post(`/sessions/${sessionId}/clarifications`, { resolutions })
      onResolved(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to submit clarifications.')
    } finally {
      setLoading(false)
    }
  }

  const allAnswered = ambiguities.every(a => getValue(a.ambiguity_id).trim())

  if (!ambiguities || ambiguities.length === 0) {
    async function handleContinue() {
      setLoading(true)
      setError(null)
      try {
        // Session is already at await_confirm — no clarification interrupt to resume.
        // Just signal the parent to fetch the preview directly.
        if (sessionStatus === 'awaiting_confirm') {
          onResolved({ status: 'awaiting_confirm', ambiguities: [] })
          return
        }
        // Session is still at await_clarification — post empty resolutions to advance it.
        const { data } = await api.post(`/sessions/${sessionId}/clarifications`, { resolutions: {} })
        onResolved(data)
      } catch (err) {
        setError(err.response?.data?.detail || 'Failed to continue.')
      } finally {
        setLoading(false)
      }
    }

    return (
      <div className="card">
        <h2 className="section-title">Clarifications Needed</h2>
        <p style={{ marginBottom: '20px' }}>No questions available.</p>
        {error && <div className="alert alert-error">{error}</div>}
        <button
          className="btn btn-primary"
          onClick={handleContinue}
          disabled={loading}
        >
          {loading ? 'Continuing...' : 'Continue →'}
        </button>
      </div>
    )
  }

  return (
    <div className="card">
      <h2 className="section-title">Clarifications Needed</h2>
      <p className="section-sub">
        The AI flagged {ambiguities.length} {ambiguities.length === 1 ? 'issue' : 'issues'} that need your input.
      </p>

      {error && <div className="alert alert-error">{error}</div>}

      <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
        {ambiguities.map((amb, i) => (
          <div
            key={amb.ambiguity_id}
            style={{
              padding: '16px',
              background: 'var(--surface)',
              borderRadius: 'var(--radius-sm)',
              border: '1px solid var(--border)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
              <span className={`badge ${amb.type === 'missing' ? 'badge-error' : 'badge-warning'}`}>
                {amb.type}
              </span>
              <span style={{ fontSize: '0.8rem', fontFamily: 'monospace', color: 'var(--text-secondary)' }}>
                {amb.field}
              </span>
            </div>

            <p style={{ fontSize: '0.875rem', marginBottom: 12, lineHeight: 1.5 }}>{amb.question}</p>

            {amb.options?.length > 0 ? (
              <>
                <select
                  id={`clarify-select-${i}`}
                  className="select"
                  value={answers[amb.ambiguity_id] || ''}
                  onChange={e => setAnswers(prev => ({ ...prev, [amb.ambiguity_id]: e.target.value }))}
                >
                  <option value="">— Select an option —</option>
                  {amb.options.map(opt => (
                    <option key={opt} value={opt}>{opt}</option>
                  ))}
                  {!(amb.options.length === 2 && amb.options.includes('Yes') && amb.options.includes('No')) && (
                    <option value="__custom__">Enter custom value…</option>
                  )}
                </select>

                {answers[amb.ambiguity_id] === '__custom__' && (
                  <input
                    id={`clarify-custom-${i}`}
                    className="input"
                    style={{ marginTop: 8 }}
                    placeholder="Type your value"
                    value={customValues[amb.ambiguity_id] || ''}
                    onChange={e => setCustomValues(prev => ({ ...prev, [amb.ambiguity_id]: e.target.value }))}
                  />
                )}
              </>
            ) : (
              <input
                id={`clarify-input-${i}`}
                className="input"
                placeholder="Enter value"
                value={answers[amb.ambiguity_id] || ''}
                onChange={e => setAnswers(prev => ({ ...prev, [amb.ambiguity_id]: e.target.value }))}
              />
            )}
          </div>
        ))}

        <button
          id="clarify-submit-btn"
          className="btn btn-primary"
          type="submit"
          disabled={loading || !allAnswered}
          style={{ alignSelf: 'flex-start' }}
        >
          {loading ? 'Submitting…' : 'Submit Answers →'}
        </button>
      </form>
    </div>
  )
}
