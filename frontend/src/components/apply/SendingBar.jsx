// The stop of all sending, the resume and the silent worker (AC-15, AC-33, SAD §7).
// `Stop all` is always on the screen. It needs no PIN and asks no question.
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { getSendingState, stopSending } from '../../applyApi'
import { Button, Helper, Notice } from '../../ui'
import { LINE } from './BlocklistSettings'
import { ResumePanel } from './SubmissionQueue'

const POLL_MS = 10000
const WORKER_SILENT_MS = 60000

// The state on a timer and on focus. An older reply never replaces a newer one.
function useSendingState() {
  const [view, setView] = useState({ state: null, failed: false })
  const [now, setNow] = useState(Date.now)   // the time of the reply that gave the state
  const [stopFailed, setStopFailed] = useState(false)
  const sent = useRef(0)
  const shown = useRef(0)

  // a reply of a request that started before this call is now old
  const outdate = () => { shown.current = ++sent.current }

  const load = useCallback(async () => {
    const mine = ++sent.current
    let next = null
    try { next = await getSendingState() } catch { /* the screen says that the state is old */ }
    if (mine < shown.current) return
    shown.current = mine
    setView((v) => ({ state: next || v.state, failed: !next }))
    if (next) setNow(Date.now())
    if (next?.stopped_at) setStopFailed(false)
  }, [])

  useEffect(() => {
    const whenVisible = () => {
      if (document.visibilityState !== 'hidden') load()
    }
    load()
    const timer = setInterval(whenVisible, POLL_MS)
    window.addEventListener('focus', whenVisible)
    document.addEventListener('visibilitychange', whenVisible)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', whenVisible)
      document.removeEventListener('visibilitychange', whenVisible)
      outdate()
    }
  }, [load])

  // the reply of a stop or a resume is the newest state
  const accept = (state) => {
    outdate()
    setView({ state, failed: false })
    setNow(Date.now())
    setStopFailed(false)
  }
  const stopRefused = () => {
    outdate()
    setStopFailed(true)
    load()
  }

  return { ...view, now, load, accept, stopRefused, stopFailed }
}

// One request at a time. It does not go through the PIN guard.
function useStop({ accept, stopRefused }) {
  const busy = useRef(false)
  const [stopping, setStopping] = useState(false)
  const stop = async () => {
    if (busy.current) return
    busy.current = true
    setStopping(true)
    try {
      accept(await stopSending())
    } catch {
      stopRefused()
    }
    busy.current = false
    setStopping(false)
  }
  return { stop, stopping }
}

// Changes when the worker or a person moves the queue.
const activity = (state) => state && JSON.stringify([state.stopped_at, state.queued_count,
  state.running?.id, state.running?.status, state.next_submission_not_before])

function workerIsSilent(state, now) {
  if (!state) return false
  const work = !state.stopped_at || state.queued_count > 0 || !!state.running
  const seen = state.worker_last_seen_at
  return work && (!seen || now - Date.parse(seen) > WORKER_SILENT_MS)
}

function StateText({ state, failed }) {
  if (!state) {
    return <Helper>{failed ? 'The sending state is not known. It did not load.' : 'The system reads the sending state.'}</Helper>
  }
  const { stopped_at: stoppedAt, running, queued_count: queued } = state
  return (
    <>
      <span>{stoppedAt ? 'All sending is stopped. Unattended Mode is off.' : 'Sending is on.'}</span>
      {running && (
        <Helper>
          {stoppedAt
            ? `The Submission that runs now finishes: ${running.title}. No new one starts.`
            : `The system sends now: ${running.title}.`}
        </Helper>
      )}
      <Helper>{`In the queue: ${queued}`}</Helper>
      {failed && <Helper>The sending state did not load again. This can be old data.</Helper>}
    </>
  )
}

export default function SendingBar({ guard, onActivity }) {
  const sendingState = useSendingState()
  const { state, failed, now, load, accept, stopFailed } = sendingState
  const { stop, stopping } = useStop(sendingState)
  const [resuming, setResuming] = useState(false)
  const last = useRef(null)
  const signature = activity(state)

  useEffect(() => {
    if (!signature) return
    if (last.current && last.current !== signature) onActivity()
    last.current = signature
  }, [signature])

  const stopAll = () => { setResuming(false); stop() }
  const resumed = (next) => { setResuming(false); accept(next); load() }

  return (
    <div style={{ padding: '10px 20px', maxHeight: '45%', overflowY: 'auto', flex: '0 0 auto' }}>
      <section aria-label="Sending" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div style={LINE}>
          <Button variant="danger" size="sm" onClick={stopAll}>Stop all</Button>
          {state?.stopped_at && (
            <Button variant="secondary" size="sm" onClick={() => setResuming(true)}>Resume…</Button>
          )}
          {failed && <Button variant="secondary" size="sm" onClick={load}>Retry</Button>}
        </div>
        {stopping && <Helper>The stop request is on its way. Wait for the reply.</Helper>}
        {stopFailed && (
          <div role="alert">
            <Notice tone="bad" action={<Button variant="danger" size="sm" onClick={stopAll}>Retry stop</Button>}>
              <span>Sending is NOT stopped. The stop request failed, and sending can continue.</span>
            </Notice>
          </div>
        )}
        <div aria-live="polite" style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <StateText state={state} failed={failed} />
          {workerIsSilent(state, now) && (
            <Notice><Helper>The worker does not respond. Sending waits until the worker runs again.</Helper></Notice>
          )}
        </div>
      </section>
      {resuming && state?.stopped_at && (
        <ResumePanel guard={guard} onResumed={resumed} onRemoved={load} onClose={() => setResuming(false)} />
      )}
    </div>
  )
}
