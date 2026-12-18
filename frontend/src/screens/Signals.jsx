/**
 * Signals screen — manage personal exclusion signals.
 *
 * AC-04: delete a signal.
 * AC-05: toggle a signal enabled/disabled.
 * AC-08: trigger batch re-score.
 * AC-12: edit category and normalized_value inline.
 */
import React, { useState, useEffect, useCallback } from 'react'
import api from '../api'
import { useToasts, ToastStack } from '../Toast'
import {
  Button, FooterRow, HeaderRow, Heading, Helper, Input, Label,
  MenuItem, ModalPanel, PageTitle, Row, Select, Spinner, Switch, Tag,
} from '../ui'

const SIGNAL_CATEGORIES = [
  ['language_gap', 'Language gap'],
  ['domain_mismatch', 'Domain mismatch'],
  ['seniority_mismatch', 'Seniority mismatch'],
  ['location_mismatch', 'Location mismatch'],
  ['certification_missing', 'Certification missing'],
  ['other', 'Other'],
]

const CATEGORY_LABEL = Object.fromEntries(SIGNAL_CATEGORIES)

function EditSignalModal({ signal, onClose, onSaved }) {
  const [category, setCategory] = useState(signal.category)
  const [value, setValue] = useState(signal.normalized_value)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const handleSave = async () => {
    if (!value.trim()) { setError('Enter a value.'); return }
    setBusy(true)
    setError('')
    try {
      const { data } = await api.patch(`/signals/${signal.id}`, {
        category,
        normalized_value: value.trim(),
      })
      onSaved(data)
      onClose()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to save signal.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <ModalPanel title="Edit signal" onClose={onClose} width={440}
      style={{ padding: '22px 24px 18px', gap: 16 }}>
      <Heading>Edit signal</Heading>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <Label>Category</Label>
          <Select
            value={category}
            options={SIGNAL_CATEGORIES}
            onPick={setCategory}
            width="100%"
          />
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
          <Label>Value</Label>
          <Input value={value} onChange={setValue} invalid={!!error} />
          {error && <Helper style={{ color: 'var(--bad)' }}>{error}</Helper>}
        </div>
      </div>
      <FooterRow>
        <Button variant="secondary" onClick={onClose}>Cancel</Button>
        <Button variant="primary" busy={busy} onClick={handleSave}>Save</Button>
      </FooterRow>
    </ModalPanel>
  )
}

export default function Signals() {
  const [signals, setSignals] = useState([])
  const [loading, setLoading] = useState(true)
  const [rescoring, setRescoring] = useState(false)
  const [lastRescore, setLastRescore] = useState(null)
  const [editTarget, setEditTarget] = useState(null)
  const { addToast, toasts } = useToasts()

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/signals', { params: { limit: 100 } })
      setSignals(data.items || [])
    } catch {
      // keep existing state on error
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { load() }, [load])

  const toggleEnabled = async (sig) => {
    try {
      const { data } = await api.patch(`/signals/${sig.id}`, { enabled: !sig.enabled })
      setSignals((prev) => prev.map((s) => s.id === sig.id ? data : s))
    } catch {
      addToast({ message: 'Failed to update signal.', tone: 'bad' })
    }
  }

  const deleteSignal = async (sig) => {
    try {
      await api.delete(`/signals/${sig.id}`)
      setSignals((prev) => prev.filter((s) => s.id !== sig.id))
      addToast({ message: 'Signal removed.' })
    } catch {
      addToast({ message: 'Failed to remove signal.', tone: 'bad' })
    }
  }

  const handleRescore = async () => {
    setRescoring(true)
    try {
      const { data } = await api.post('/signals/rescore')
      const processed = data.processed ?? 0
      const status = data.status || 'complete'
      setLastRescore(new Date())
      addToast({ message: `Re-score ${status}: ${processed} job${processed === 1 ? '' : 's'} processed.` })
    } catch {
      addToast({ message: 'Re-score failed.', tone: 'bad' })
    } finally {
      setRescoring(false)
    }
  }

  const handleSaved = (updated) => {
    setSignals((prev) => prev.map((s) => s.id === updated.id ? updated : s))
    addToast({ message: 'Signal updated.' })
  }

  const fmtTime = (d) => {
    if (!d) return null
    return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }

  const active = signals.filter((s) => s.enabled)
  const inactive = signals.filter((s) => !s.enabled)

  return (
    <div className="jn-v2" style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
      <PageTitle>Signals</PageTitle>
      <ToastStack toasts={toasts} />

      <HeaderRow variant="screen" style={{ gap: 12 }}>
        <Heading style={{ flex: 1 }}>Signals</Heading>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          {lastRescore && (
            <Helper style={{ fontSize: 'var(--t-11-5)' }}>
              Last re-score: {fmtTime(lastRescore)}
            </Helper>
          )}
          <Button variant="secondary" busy={rescoring} onClick={handleRescore}>
            {rescoring ? 'Re-scoring…' : 'Re-score jobs'}
          </Button>
        </div>
      </HeaderRow>

      <div style={{ flex: 1, overflowY: 'auto', padding: '12px 24px 24px' }}>
        {loading ? (
          <div style={{ display: 'flex', justifyContent: 'center', padding: 40 }}>
            <Spinner size={22} />
          </div>
        ) : signals.length === 0 ? (
          <Helper style={{ padding: '32px 0', textAlign: 'center' }}>
            No signals yet. Add feedback on a job to create signals.
          </Helper>
        ) : (
          <>
            {active.length > 0 && (
              <section style={{ marginBottom: 24 }}>
                <Label style={{ display: 'block', marginBottom: 8 }}>
                  Active signals ({active.length})
                </Label>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  {active.map((sig) => (
                    <SignalRow
                      key={sig.id}
                      signal={sig}
                      onToggle={() => toggleEnabled(sig)}
                      onEdit={() => setEditTarget(sig)}
                      onDelete={() => deleteSignal(sig)}
                    />
                  ))}
                </div>
              </section>
            )}

            {inactive.length > 0 && (
              <section>
                <Label style={{ display: 'block', marginBottom: 8 }}>
                  Inactive signals ({inactive.length})
                </Label>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                  {inactive.map((sig) => (
                    <SignalRow
                      key={sig.id}
                      signal={sig}
                      onToggle={() => toggleEnabled(sig)}
                      onEdit={() => setEditTarget(sig)}
                      onDelete={() => deleteSignal(sig)}
                    />
                  ))}
                </div>
              </section>
            )}
          </>
        )}
      </div>

      {editTarget && (
        <EditSignalModal
          signal={editTarget}
          onClose={() => setEditTarget(null)}
          onSaved={handleSaved}
        />
      )}
    </div>
  )
}

function SignalRow({ signal, onToggle, onEdit, onDelete }) {
  return (
    <Row
      style={{
        gap: 10, opacity: signal.enabled ? 1 : 0.55,
        borderBottom: '1px solid var(--row-line)',
      }}
    >
      <Switch on={signal.enabled} onChange={onToggle} ariaLabel={signal.enabled ? 'Disable signal' : 'Enable signal'} />
      <Tag tone="neutral" style={{ flex: '0 0 auto' }}>
        {CATEGORY_LABEL[signal.category] || signal.category}
      </Tag>
      <span style={{ flex: 1, fontSize: 'var(--t-13)', color: 'var(--text-2)', minWidth: 0, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
        {signal.normalized_value}
      </span>
      <div style={{ display: 'flex', gap: 6, flex: '0 0 auto' }}>
        <Button variant="secondary" size="sm" onClick={onEdit}>Edit</Button>
        <Button variant="secondary" size="sm" onClick={onDelete}
          style={{ color: 'var(--bad)' }}>Delete</Button>
      </div>
    </Row>
  )
}
