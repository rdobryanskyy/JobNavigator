/**
 * FeedbackModal — four-state modal for job feedback and signal extraction.
 *
 * States:
 *   write  — text input, submit to API
 *   review — confirm extracted signals before saving
 *   note   — LLM returned no signals; saved as plain note
 *   done   — signals confirmed and saved
 *
 * AC-02: empty submit shows inline error — no API call.
 * AC-03: closing at review step discards in-memory signals (ADR-0005).
 * AC-09: LLM fallback shows note state.
 * AC-15: timeout/error treated as note.
 */
import React, { useState } from 'react'
import api from '../api'
import { Button, FooterRow, Helper, Heading, Label, ModalPanel, Textarea } from '../ui'

const CATEGORY_LABELS = {
  language_gap: 'Language gap',
  domain_mismatch: 'Domain mismatch',
  seniority_mismatch: 'Seniority mismatch',
  location_mismatch: 'Location mismatch',
  certification_missing: 'Certification missing',
  other: 'Other',
}

export default function FeedbackModal({ job, onClose, onDone }) {
  const [state, setState] = useState('write')
  const [text, setText] = useState('')
  const [textError, setTextError] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [feedbackId, setFeedbackId] = useState(null)
  const [extractedSignals, setExtractedSignals] = useState([])
  const [selected, setSelected] = useState([])

  // ── write state ───────────────────────────────────────────────────────────

  const handleSubmit = async () => {
    if (!text.trim()) {
      setTextError('Enter feedback text.')
      return
    }
    setTextError('')
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post(`/jobs/${job.id}/feedback`, { text })
      setFeedbackId(data.feedback.id)
      const signals = data.extracted_signals || []
      if (signals.length === 0) {
        // LLM returned nothing — feedback already saved as note (AC-09, AC-15)
        setState('note')
      } else {
        setExtractedSignals(signals)
        // Pre-select all extracted signals for the user to review
        setSelected(signals.map((_, i) => i))
        setState('review')
      }
    } catch (err) {
      const msg = err?.response?.data?.detail || err?.response?.data?.message || 'Failed to save feedback.'
      setError(msg)
    } finally {
      setBusy(false)
    }
  }

  // ── review state ──────────────────────────────────────────────────────────

  const toggleSignal = (i) => {
    setSelected((prev) =>
      prev.includes(i) ? prev.filter((x) => x !== i) : [...prev, i]
    )
  }

  const handleConfirm = async () => {
    const toSave = extractedSignals.filter((_, i) => selected.includes(i))
    if (toSave.length === 0) {
      // Nothing selected — treat as note
      setState('done')
      onDone?.()
      return
    }
    setBusy(true)
    setError('')
    try {
      await api.post('/signals', {
        job_id: job.id,
        source_feedback_id: feedbackId,
        signals: toSave.map(({ category, normalized_value }) => ({ category, normalized_value })),
      })
      setState('done')
      onDone?.()
    } catch (err) {
      const msg = err?.response?.data?.detail || err?.response?.data?.message || 'Failed to save signals.'
      setError(msg)
    } finally {
      setBusy(false)
    }
  }

  // ── render ────────────────────────────────────────────────────────────────

  if (state === 'write') {
    return (
      <ModalPanel
        title="Add feedback"
        onClose={onClose}
        width={500}
        style={{ padding: '22px 24px 18px', gap: 16 }}
      >
        <Heading>Add feedback</Heading>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <Label>What stopped you from applying?</Label>
          <Textarea
            value={text}
            onChange={(v) => { setText(v); if (v.trim()) setTextError('') }}
            placeholder="e.g. The job requires C1 German. I have B1."
            rows={4}
            invalid={!!textError}
            autoFocus
          />
          {textError && <Helper style={{ color: 'var(--bad)' }}>{textError}</Helper>}
        </div>
        <Helper>JobNavigator will extract signals to filter similar jobs automatically.</Helper>
        {error && <Helper style={{ color: 'var(--bad)' }}>{error}</Helper>}
        <FooterRow>
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button variant="primary" busy={busy} onClick={handleSubmit}>Analyze feedback</Button>
        </FooterRow>
      </ModalPanel>
    )
  }

  if (state === 'review') {
    return (
      <ModalPanel
        title="Review signals"
        onClose={onClose}
        width={500}
        style={{ padding: '22px 24px 18px', gap: 16 }}
      >
        <Heading>Review signals</Heading>
        <Helper>Select the signals to save. JobNavigator will penalize similar jobs in the feed.</Helper>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
          {extractedSignals.map((sig, i) => {
            const on = selected.includes(i)
            return (
              <div
                key={i}
                onClick={() => toggleSignal(i)}
                style={{
                  display: 'flex', alignItems: 'flex-start', gap: 10, padding: '10px 12px',
                  border: `1px solid ${on ? 'var(--accent)' : 'var(--card-border)'}`,
                  borderRadius: 'var(--radius-card)', cursor: 'pointer',
                  background: on ? 'var(--tag-accent-bg)' : 'var(--card-bg)',
                }}
              >
                <span style={{
                  flex: '0 0 14px', width: 14, height: 14, marginTop: 1,
                  border: on ? 'none' : '1px solid var(--check-border)',
                  borderRadius: 'var(--radius-inline)',
                  background: on ? 'var(--check-on-bg)' : 'var(--check-bg)',
                  color: 'var(--check-on-ink)', fontSize: 10,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                }}>{on ? '✓' : ''}</span>
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 'var(--t-12)', fontWeight: 500, color: 'var(--text)' }}>
                    {CATEGORY_LABELS[sig.category] || sig.category}
                  </div>
                  <Helper style={{ marginTop: 2 }}>{sig.normalized_value}</Helper>
                </div>
              </div>
            )
          })}
        </div>
        {error && <Helper style={{ color: 'var(--bad)' }}>{error}</Helper>}
        <FooterRow>
          <Button variant="secondary" onClick={onClose}>Discard</Button>
          <Button variant="primary" busy={busy} onClick={handleConfirm}
            disabled={selected.length === 0}>
            Save {selected.length > 0 ? `${selected.length} signal${selected.length === 1 ? '' : 's'}` : 'signals'}
          </Button>
        </FooterRow>
      </ModalPanel>
    )
  }

  if (state === 'note') {
    return (
      <ModalPanel
        title="Feedback saved"
        onClose={onClose}
        width={440}
        style={{ padding: '22px 24px 18px', gap: 16 }}
      >
        <Heading>Feedback saved</Heading>
        <Helper>No specific signals were extracted. The feedback is saved as a plain note.</Helper>
        <FooterRow>
          <Button variant="primary" onClick={onClose}>Close</Button>
        </FooterRow>
      </ModalPanel>
    )
  }

  // state === 'done'
  return (
    <ModalPanel
      title="Signals saved"
      onClose={onClose}
      width={440}
      style={{ padding: '22px 24px 18px', gap: 16 }}
    >
      <Heading>Signals saved</Heading>
      <Helper>The signals are saved. JobNavigator will penalize similar jobs in the next re-score.</Helper>
      <FooterRow>
        <Button variant="primary" onClick={onClose}>Close</Button>
      </FooterRow>
    </ModalPanel>
  )
}
