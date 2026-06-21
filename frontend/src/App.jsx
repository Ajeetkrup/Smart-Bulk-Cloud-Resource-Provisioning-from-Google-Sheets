import { useEffect, useRef, useState } from 'react'
import api from './api/client'
import Clarifications from './components/Clarifications'
import ConfirmResult from './components/ConfirmResult'
import HeaderMapping from './components/HeaderMapping'
import Preview from './components/Preview'
import SheetInput from './components/SheetInput'
import StepIndicator from './components/StepIndicator'

// step indices: 0=Ingest 1=Headers 2=Clarify 3=Preview 4=Confirm
export default function App() {
  const [step, setStep] = useState(0)
  const [session, setSession] = useState(null)   // full session response
  const [preview, setPreview] = useState(null)
  const [result, setResult] = useState(null)
  const pollRef = useRef(null)

  function stopPolling() {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }

  function startPolling(sessionId) {
    stopPolling()
    pollRef.current = setInterval(async () => {
      try {
        const { data } = await api.get(`/sessions/${sessionId}`)
        handleSessionUpdate(data)
      } catch {
        stopPolling()
      }
    }, 2000)
  }

  function handleSessionUpdate(data) {
    setSession(data)
    if (data.status === 'needs_clarification') {
      stopPolling()
      setStep(2)
    } else if (data.status === 'awaiting_confirm') {
      stopPolling()
      fetchPreview(data.session_id)
    } else if (data.status === 'complete') {
      stopPolling()
    }
  }

  async function fetchPreview(sessionId) {
    try {
      const { data } = await api.get(`/sessions/${sessionId}/preview`)
      setPreview(data)
      setStep(3)
    } catch {
      // preview not ready yet — polling will retry
    }
  }

  function handleSessionCreated(data) {
    setSession(data)
    setStep(1)  // always show header mapping first
    // stay on step 1 regardless of status — user clicks Next to advance
    if (data.status === 'processing') {
      startPolling(data.session_id)
    }
  }

  function handleMappingNext() {
    if (!session) return
    // Always go through Clarifications step, even if there are no ambiguities
    setStep(2)
  }

  async function handleClarificationsResolved(data) {
    setSession(prev => ({ ...prev, ...data }))
    if (data.status === 'needs_clarification') {
      // still more ambiguities
      setStep(2)
    } else if (data.status === 'awaiting_confirm') {
      await fetchPreview(session.session_id)
    }
  }

  function handleConfirmed(data) {
    setResult(data)
    setStep(4)
  }

  function handleReset() {
    stopPolling()
    setStep(0)
    setSession(null)
    setPreview(null)
    setResult(null)
  }

  useEffect(() => () => stopPolling(), [])

  return (
    <div className="app">
      <header className="app-header">
        <h1>Cloud Resource Provisioning</h1>
        <p>Bulk-provision cloud resources from a Google Sheet using AI-powered mapping</p>
      </header>

      <StepIndicator current={step} />

      {step === 0 && <SheetInput onSessionCreated={handleSessionCreated} />}

      {step === 1 && session && (
        <HeaderMapping
          mapping={session.header_mapping}
          confidence={session.header_confidence}
          onNext={handleMappingNext}
        />
      )}

      {step === 1 && session?.status === 'processing' && (
        <div className="card processing">
          <div className="spinner" />
          <p>Analyzing sheet data…</p>
        </div>
      )}

      {step === 2 && session && (
        <Clarifications
          sessionId={session.session_id}
          ambiguities={session.ambiguities || []}
          sessionStatus={session.status}
          onResolved={handleClarificationsResolved}
        />
      )}

      {step === 3 && preview && (
        <Preview
          sessionId={session.session_id}
          preview={preview}
          onConfirmed={handleConfirmed}
        />
      )}

      {step === 4 && result && (
        <ConfirmResult result={{ ...result, session_id: session?.session_id }} onReset={handleReset} />
      )}
    </div>
  )
}
