// T33 · The warning about a silent worker (SAD §7) and the loads of the state (AC-15).
import { cleanup } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { ok, refused, deferred, click, settle } from './applyHarness'
import {
  SENDING, sub, sending, stopped, ago, open, fakeClock, tick, bar, list, button, maybeButton, press,
} from './applySendingHarness'

beforeEach(fakeClock)
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks() })

// the words of the warning
const WARNING = /(worker|sending (service|process))[^.]*(not (answer|respond|report|active|seen|run)|silent|no (signal|activity))|no (signal|activity) from the (worker|sending)/i
const warns = () => WARNING.test(bar().textContent)
const reads = (s) => s.calls('GET', SENDING).length

describe('Worker warning (SAD §7)', () => {
  it.each([
    ['older than 60 s with a queue', () => sending({ worker_last_seen_at: ago(61), queued_count: 1 }), true],
    ['never seen, with a queue', () => sending({ worker_last_seen_at: null, queued_count: 1 }), true],
    ['older than 60 s and sending not stopped', () => sending({ worker_last_seen_at: ago(3600) }), true],
    ['older than 60 s, stopped, with a queue', () => stopped({ worker_last_seen_at: ago(61), queued_count: 2 }), true],
    ['older than 60 s, stopped, nothing to send', () => stopped({ worker_last_seen_at: ago(3600) }), false],
    ['never seen, stopped, nothing to send', () => stopped({ worker_last_seen_at: null }), false],
    ['seen 50 s ago', () => sending({ worker_last_seen_at: ago(50), queued_count: 1 }), false],
  ])('%s', async (_case, state, expected) => {
    await open({ sending: state() })
    expect(warns()).toBe(expected)
  })

  it('shows the warning when 60 s pass without a new activity', async () => {
    await open({ sending: sending({ queued_count: 1, worker_last_seen_at: ago(0) }) })
    expect(warns()).toBe(false)
    await tick(75)
    expect(warns()).toBe(true)
  })

  it('removes the warning when the worker is active again', async () => {
    const s = await open({ sending: sending({ queued_count: 1, worker_last_seen_at: ago(600) }) })
    expect(warns()).toBe(true)
    s.db.sending = sending({ queued_count: 1, worker_last_seen_at: ago(0) })
    window.dispatchEvent(new Event('focus'))
    await settle()
    expect(warns()).toBe(false)
  })

  it('does not warn while the state is not known', async () => {
    await open({ on: { [`GET ${SENDING}`]: () => new Promise(() => {}) } })
    expect(warns()).toBe(false)
  })
})

describe('Loads of the sending state', () => {
  it('loads again on a timer', async () => {
    const s = await open()
    const before = reads(s)
    expect(before).toBeGreaterThan(0)
    await tick(60)
    expect(reads(s)).toBeGreaterThan(before)
    expect(reads(s) - before).toBeLessThanOrEqual(60)
  })

  it('loads again on focus', async () => {
    const s = await open()
    const before = reads(s)
    window.dispatchEvent(new Event('focus'))
    await settle()
    expect(reads(s)).toBeGreaterThan(before)
  })

  it('does not load while the document is hidden', async () => {
    const s = await open()
    bar()
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    const before = reads(s)
    await tick(300)
    expect(reads(s)).toBe(before)
  })

  it('stops the timer on unmount', async () => {
    const s = await open()
    bar()
    s.unmount()
    const before = reads(s)
    await tick(300)
    window.dispatchEvent(new Event('focus'))
    await settle()
    expect(reads(s)).toBe(before)
  })

  it('never lets an older reply replace a newer one', async () => {
    const old = deferred()
    let held = null
    await open({ on: { [`GET ${SENDING}`]: () => held && held.shift() } })
    held = [old.promise]
    window.dispatchEvent(new Event('focus'))
    await settle()
    held = [ok(stopped())]
    window.dispatchEvent(new Event('focus'))
    await settle()
    const sentNewer = held.length === 0   // a screen can also wait for the first reply
    old.resolve(ok(sending()))
    await settle()
    expect(!!maybeButton(bar(), /^resume/i)).toBe(sentNewer)
  })

  it('shows that the state did not load, and keeps the other parts', async () => {
    await open({ subs: [sub(1)], on: { [`GET ${SENDING}`]: () => refused(500, 'server.error') } })
    expect(bar().textContent).toMatch(/did not load|not known|unknown|try again/i)
    expect(button(bar(), /^stop all/i)).toBeTruthy()
    expect(list().textContent).toContain('Sent role 1')
  })

  it('shows that the list did not load, and loads it again on Retry', async () => {
    let fail = true
    await open({ subs: [sub(1)], on: { 'GET /apply/submissions': () => fail && refused(500, 'server.error') } })
    expect(list().textContent).toMatch(/did not load|try again/i)
    expect(button(bar(), /^stop all/i)).toBeTruthy()
    fail = false
    await press(list(), /retry|try again/i)
    expect(list().textContent).toContain('Sent role 1')
  })
})
