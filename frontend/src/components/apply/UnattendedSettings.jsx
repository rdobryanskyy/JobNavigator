// Unattended Mode: the Trial Run, the Send Limits and the switch (AC-12, AC-25, AC-38, AC-39).
import React, { useCallback, useEffect, useRef, useState } from 'react'
import ConfirmDialog from '../../ConfirmDialog'
import {
  disableUnattended, enableUnattended, errorText, getUnattended, rangeText, unattendedErrorText,
  updateSendLimits,
} from '../../applyApi'
import { Button, Check, Helper, Input, Label, Meter, Notice, Switch } from '../../ui'
import { LINE, Part, useCommand } from './BlocklistSettings'

const RANGES = { min_score: [70, 100], daily_limit: [1, 10] }
const OFF_REASON = {
  three_failures: 'The mode went off because three Submissions in a row failed or were not confirmed.',
  marked_error: 'The mode went off because you marked a Submission as wrong. A new Trial Run started.',
  sending_stopped: 'The mode went off because you stopped all sending.',
  turned_off: 'You turned the mode off.',
}

// The newest reply wins. A reply without a Trial Run is not a state.
function useUnattendedState(unlocks) {
  const [view, setView] = useState({ state: null, error: '' })
  const latest = useRef(0)

  const put = useCallback((state) => { latest.current += 1; setView({ state, error: '' }) }, [])
  const load = useCallback(async () => {
    const mine = ++latest.current
    try {
      const state = await getUnattended()
      if (!state?.trial_run) throw new Error('not a state')
      if (mine === latest.current) setView({ state, error: '' })
    } catch (failure) {
      if (mine !== latest.current) return
      setView((v) => ({ ...v, error: errorText(failure, 'The Unattended Mode settings did not load.') }))
    }
  }, [])
  useEffect(() => { load() }, [load, unlocks])
  useEffect(() => {   // the worker or another tab can change the mode
    const again = () => { if (document.visibilityState !== 'hidden') load() }
    window.addEventListener('focus', again)
    document.addEventListener('visibilitychange', again)
    return () => {
      window.removeEventListener('focus', again)
      document.removeEventListener('visibilitychange', again)
    }
  }, [load])

  return { ...view, put, load }
}

// The values on the screen: a typed value, else the value of the server.
function formValues(state, draft) {
  const selected = draft.allowed_ats ?? state.allowed_ats
  return {
    min_score: draft.min_score ?? String(state.min_score),
    daily_limit: draft.daily_limit ?? String(state.daily_limit),
    allowed_ats: selected.filter((name) => state.supported_ats.includes(name)),
  }
}

// { limits } to send for these fields, or { error } for a value that is out of its range.
function parseLimits(values, fields = Object.keys(RANGES)) {
  const limits = {}
  for (const field of fields) {
    const [minimum, maximum] = RANGES[field]
    const text = values[field].trim()
    const number = Number(text)
    if (!/^\d+$/.test(text) || number < minimum || number > maximum) {
      return { error: rangeText(field, minimum, maximum) }
    }
    limits[field] = number
  }
  return { limits }
}

// Why the mode cannot go on now. The server can have more reasons.
function blockers({ supported_ats: supported, trial_run: trial }, selected) {
  if (!supported.length) {
    return ['No recruitment system has confirmed terms of use. Thus Unattended Mode cannot be turned on.']
  }
  return [
    trial.remaining > 0 && `Unattended Mode cannot be turned on yet: ${trial.remaining} more confirmed Submissions are necessary.`,
    !selected.length && 'To turn the mode on, select one or more recruitment systems.',
  ].filter(Boolean)
}

function Status({ state }) {
  const { confirmed, required, remaining } = state.trial_run
  const reason = !state.enabled_at && OFF_REASON[state.off_reason]
  return (
    <>
      {reason && <Notice><Helper>{reason}</Helper></Notice>}
      <Label>Trial Run</Label>
      <Meter ariaLabel="Trial Run" value={confirmed / required} />
      <Helper>{`${confirmed} of ${required} Submissions with Approval confirmed.${
        remaining > 0 ? ` Submissions that remain: ${remaining}.` : ''}`}</Helper>
      <Helper>{`Used today: ${state.used_today} of ${state.daily_limit}.`}</Helper>
    </>
  )
}

function LimitField({ label, value, onChange }) {
  return (
    <div style={LINE}>
      <Label>{label}</Label>
      <Input ariaLabel={label} inputMode="numeric" value={value} onChange={onChange} style={{ width: 80 }} />
    </div>
  )
}

function Limits({ supported, values, changed, onEdit, onSave }) {
  const toggle = (name, on) => onEdit('allowed_ats',
    on ? [...values.allowed_ats, name] : values.allowed_ats.filter((n) => n !== name))
  return (
    <>
      {supported.length > 0 && <Label>Recruitment systems</Label>}
      {supported.map((name) => (
        <Check key={name} label={name} checked={values.allowed_ats.includes(name)}
          onChange={(on) => toggle(name, on)} />
      ))}
      <LimitField label="Minimum score" value={values.min_score} onChange={(v) => onEdit('min_score', v)} />
      <LimitField label="Daily limit" value={values.daily_limit} onChange={(v) => onEdit('daily_limit', v)} />
      <div style={LINE}>
        <Button variant="secondary" size="sm" disabled={!changed} onClick={onSave}>Save limits</Button>
      </div>
    </>
  )
}

// The three commands of the screen. Each typed value is checked before it goes out.
function useActions({ state, values, draft, setDraft, put, reload, command }) {
  const [asking, setAsking] = useState(null)   // the values that the person confirms

  const send = (action, sent) => command.run(action,
    (reply) => {
      put(reply)
      if (sent) setDraft((current) => (current === sent ? {} : current))
    },
    (failure) => { command.setError(unattendedErrorText(failure)); return reload() })

  const withLimits = (next, fields) => {
    const { limits, error } = parseLimits(values, fields)
    command.setError(error || '')
    if (limits) next(limits)
  }

  return {
    asking,
    // Only the changed values: the others on the screen can be older than those of the server
    save: () => withLimits((limits) => {
      const systems = draft.allowed_ats ? { allowed_ats: values.allowed_ats } : {}
      send(() => updateSendLimits({ ...systems, ...limits }), draft)
    }, Object.keys(RANGES).filter((field) => draft[field] !== undefined)),
    flip: () => (state.enabled_at
      ? send(disableUnattended)
      : withLimits((limits) => setAsking({ allowed_ats: values.allowed_ats, ...limits }))),
    cancel: () => setAsking(null),
    confirm: () => {
      setAsking(null)
      send(() => enableUnattended(asking), draft)
    },
  }
}

function Controls({ state, put, reload, command }) {
  const [draft, setDraft] = useState({})   // only the typed values that are not saved
  const values = formValues(state, draft)
  const on = !!state.enabled_at
  const why = on ? [] : blockers(state, values.allowed_ats)
  const { asking, save, flip, cancel, confirm } =
    useActions({ state, values, draft, setDraft, put, reload, command })

  return (
    <>
      <Status state={state} />
      <Switch label="Unattended Mode" on={on} onChange={flip} disabled={why.length > 0}
        style={{ alignSelf: 'flex-start' }} />
      {why.map((line) => <Helper key={line}>{line}</Helper>)}
      <Limits supported={state.supported_ats} values={values} onSave={save}
        changed={Object.keys(draft).length > 0}
        onEdit={(field, value) => setDraft((d) => ({ ...d, [field]: value }))} />
      {asking && (
        <ConfirmDialog title="Turn on Unattended Mode?" label="Turn on"
          body={`The system then sends up to ${asking.daily_limit} applications each day without your review of each one. `
            + `Systems: ${asking.allowed_ats.join(', ')}. Minimum score: ${asking.min_score}.`}
          onCancel={cancel} onConfirm={confirm} />
      )}
    </>
  )
}

export default function UnattendedSettings({ guard, unlocks }) {
  const { state, error, put, load } = useUnattendedState(unlocks)
  const command = useCommand(guard)

  return (
    <Part title="Unattended Mode" error={command.error}
      help="The system can send applications that agree with your Send Limits.">
      {error && (
        <div role="alert">
          <Notice tone="bad" action={<Button variant="secondary" size="sm" onClick={load}>Retry</Button>}>
            <Helper>{error}</Helper>
          </Notice>
        </div>
      )}
      {!state && !error && <div role="status"><Helper>Loading…</Helper></div>}
      {state && <Controls state={state} put={put} reload={load} command={command} />}
    </Part>
  )
}
