// The PIN dialog of the human-only commands (AC-33, ADR-0006).
// `guard(action)` runs the action. When the server asks for an unlock, it opens
// the dialog and runs the action one more time after success. It resolves with
// `undefined` when the user cancels or the account changes. `onUnlocked` runs
// after each correct PIN.
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { accountChanged } from '../../api'
import { errorCode, errorText, unlockWithPin } from '../../applyApi'
import { Button, Heading, Helper, ModalPanel, Notice, PinPad } from '../../ui'

const NEEDS_DIALOG = ['apply.pin_required', 'apply.pin_not_set']

export function usePinUnlock(onUnlocked) {
  const [dialog, setDialog] = useState(null)   // null | { noPin }
  const waiters = useRef([])
  const opener = useRef(null)
  const unlocks = useRef(0)
  const notify = useRef(onUnlocked)
  notify.current = onUnlocked

  // Close the dialog and tell each waiting action if it can run again.
  const finish = useCallback((unlocked) => {
    if (unlocked) unlocks.current += 1
    const waiting = waiters.current
    waiters.current = []
    waiting.forEach((resolve) => resolve(unlocked))
    setDialog(null)
    if (unlocked) notify.current?.()
  }, [])

  useEffect(() => {
    const cancel = () => finish(false)
    window.addEventListener('jn:account-changed', cancel)
    return () => { window.removeEventListener('jn:account-changed', cancel); cancel() }
  }, [finish])

  // after the dialog is gone, so its focus trap cannot take the focus back
  useEffect(() => {
    if (dialog || !opener.current) return
    opener.current.focus()
    opener.current = null
  }, [dialog])

  const guard = useCallback(async (action) => {
    const before = unlocks.current
    try {
      return await action()
    } catch (error) {
      const code = errorCode(error)
      if (!NEEDS_DIALOG.includes(code)) throw error
      if (accountChanged()) return undefined
      // an unlock arrived while this action was on the wire
      if (unlocks.current !== before) return action()
      if (!waiters.current.length) opener.current = document.activeElement
      const answer = new Promise((resolve) => { waiters.current.push(resolve) })
      setDialog((d) => d || { noPin: code === 'apply.pin_not_set' })
      return (await answer) && !accountChanged() ? action() : undefined
    }
  }, [])

  const pinDialog = dialog && (
    <PinDialog noPin={dialog.noPin} onUnlocked={() => finish(true)} onCancel={() => finish(false)}
      onNoPin={() => setDialog({ noPin: true })} />
  )
  return { guard, pinDialog }
}

function refusal(error) {
  const code = errorCode(error)
  if (code === 'apply.wrong_pin') {
    const left = error.response.data.details?.tries_left
    return { error: Number.isFinite(left) ? `Wrong PIN · ${left} ${left === 1 ? 'try' : 'tries'} left` : 'Wrong PIN' }
  }
  if (code === 'apply.pin_cooldown') {
    const seconds = parseInt(error.response.headers?.['retry-after'], 10)
    return { cooldown: seconds > 0 ? seconds : 30 }
  }
  return { error: errorText(error, 'The PIN check failed. Try again.') }
}

function PinDialog({ noPin, onUnlocked, onNoPin, onCancel }) {
  const [pad, setPad] = useState({ attempt: 0, busy: false, error: '', cooldown: 0 })
  const open = useRef(true)
  useEffect(() => {
    open.current = true
    return () => { open.current = false }
  }, [])

  // The PIN goes only into the request. A new `attempt` empties the fields.
  const submit = async (pin) => {
    setPad((p) => ({ attempt: p.attempt + 1, busy: true, error: '', cooldown: 0 }))
    try {
      await unlockWithPin(pin)
      if (open.current) onUnlocked()
    } catch (error) {
      if (!open.current) return
      if (errorCode(error) === 'apply.pin_not_set') { onNoPin(); return }
      const next = refusal(error)
      setPad((p) => ({ attempt: p.attempt + 1, busy: false, error: '', cooldown: 0, ...next }))
    }
  }

  return (
    <ModalPanel title="PIN" labelledBy="apply-pin-title" onClose={onCancel} trapFocus width={400}
      style={{ padding: '22px 24px 18px', gap: 14 }}>
      <Heading id="apply-pin-title">{noPin ? 'Set a PIN first' : 'Enter your PIN'}</Heading>
      {noPin ? (
        <Notice tone="quiet">
          <Helper>This action needs the PIN of your account, and no PIN is set.</Helper>
          <Link to="/settings#accounts" onClick={onCancel}>Set a PIN in Settings</Link>
        </Notice>
      ) : (
        <>
          <Helper>The PIN opens the actions that only a person can do, for 15 minutes.</Helper>
          <PinPad onComplete={submit} busy={pad.busy} error={pad.error} cooldown={pad.cooldown}
            resetKey={pad.attempt} onCooldownEnd={() => setPad((p) => ({ ...p, cooldown: 0 }))} />
        </>
      )}
      <Button variant="secondary" onClick={onCancel} style={{ alignSelf: 'flex-end' }}>Cancel</Button>
    </ModalPanel>
  )
}
