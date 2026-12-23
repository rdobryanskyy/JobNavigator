// T33 · Stop all, resume, the unconfirmed result and the deletion of the copies
// (AC-15, AC-16, AC-21, AC-31, AC-33). The accessible names are in applySendingHarness.jsx.
import { cleanup } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { ok, refused, deferred, click, dialog, pageOf, pinCells, typePin, settle } from './applyHarness'
import {
  SENDING, STOP, RESUME, SUBMISSIONS, COPIES, subPath, sub, queued, sending, stopped, ago, open, fakeClock, tick,
  bar, resumePart, list, recordPart, noRegion, button, maybeButton, press, itemOf, openRecord, confirmDialog,
  cancelDialog, alerts,
} from './applySendingHarness'

beforeEach(fakeClock)
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

const STOP_ALL = /^stop all/i
const never = () => new Promise(() => {})

describe('Stop all (AC-15, AC-33)', () => {
  it('stops at once with one request, without a question and without the PIN', async () => {
    const s = await open({ locked: true, sending: sending({ queued_count: 2 }) })
    await press(bar(), STOP_ALL)
    expect(s.posts(STOP)).toHaveLength(1)
    expect(dialog()).toBeNull()
    expect(pinCells()).toHaveLength(0)
    expect(bar().textContent).toMatch(/sending is stopped|stopped all sending|all sending is stopped/i)
    expect(button(bar(), /^resume/i)).toBeTruthy()
  })

  it('is on the screen while the state and the lists load', async () => {
    const s = await open({ on: { [`GET ${SENDING}`]: never, [`GET ${SUBMISSIONS}`]: never, 'GET /apply/applications': never } })
    await press(bar(), STOP_ALL)
    expect(s.posts(STOP)).toHaveLength(1)
  })

  it('is on the screen and works when the state and the lists fail', async () => {
    const fail = () => refused(500, 'server.error')
    const s = await open({ on: { [`GET ${SENDING}`]: fail, [`GET ${SUBMISSIONS}`]: fail, 'GET /apply/applications': fail } })
    await press(bar(), STOP_ALL)
    expect(s.posts(STOP)).toHaveLength(1)
  })

  it('shows very clearly that the stop failed, and sends it again on a retry', async () => {
    let fail = true
    const s = await open({ on: { [`POST ${STOP}`]: () => fail && refused(500, 'server.error') } })
    await press(bar(), STOP_ALL)
    expect(alerts()).toMatch(/not stopped|did not stop|could not stop|sending (can|may) (still )?continue/i)
    expect(bar().textContent).not.toMatch(/all sending is stopped|sending is stopped/i)
    fail = false
    const retry = maybeButton(bar(), /retry|try again/i) || button(bar(), STOP_ALL)
    await click(retry)
    expect(s.posts(STOP)).toHaveLength(2)
    expect(alerts()).not.toMatch(/not stopped|did not stop|could not stop/i)
  })

  it('keeps the failure of the stop when the next load of the state succeeds', async () => {
    await open({ on: { [`POST ${STOP}`]: () => refused(500, 'server.error') } })
    await press(bar(), STOP_ALL)
    await tick(120)
    expect(alerts()).toMatch(/not stopped|did not stop|could not stop|sending (can|may) (still )?continue/i)
  })

  it('sends one request for a double click', async () => {
    const reply = deferred()
    const s = await open({ on: { [`POST ${STOP}`]: () => reply.promise } })
    const stop = button(bar(), STOP_ALL)
    await click(stop)
    await click(stop)
    expect(s.posts(STOP)).toHaveLength(1)
  })

  it('says that the running Submission finishes, then shows its result', async () => {
    const running = sub(1, { status: 'running', finished_at: null })
    const s = await open({ subs: [running], sending: sending({ running }) })
    await press(bar(), STOP_ALL)
    expect(bar().textContent).toContain('Sent role 1')
    expect(bar().textContent).toMatch(/(finish|completes?|runs to the end)/i)
    const before = itemOf(list(), 'Sent role 1').textContent
    s.db.sending = stopped()
    s.db.subs = [sub(1)]
    await tick(120)
    expect(itemOf(list(), 'Sent role 1').textContent).not.toBe(before)
    expect(itemOf(list(), 'Sent role 1').textContent).toMatch(/confirmed|received/i)
  })

  it('never lets an old reply of the state replace the reply of the stop', async () => {
    const old = deferred()
    let hold = false
    await open({ on: { [`GET ${SENDING}`]: () => hold && old.promise } })
    hold = true
    window.dispatchEvent(new Event('focus'))
    await settle()
    await press(bar(), STOP_ALL)
    hold = false
    old.resolve(ok(sending()))
    await settle()
    expect(button(bar(), /^resume/i)).toBeTruthy()
  })
})

const fresh = queued(1)
const expired = queued(2, { approved_at: '2026-12-19T09:00:00Z', approval_expires_at: '2026-12-22T09:00:00Z' })
const stoppedQueue = (over = {}) => ({ subs: [fresh, expired, sub(3)], sending: stopped({ queued_count: 2 }), ...over })
const startResume = async (over) => {
  const s = await open(stoppedQueue(over))
  await press(bar(), /^resume/i)
  return s
}

describe('Resume (AC-15, AC-05)', () => {
  it('shows the queue and the expired Approvals before it sends anything', async () => {
    const s = await startResume()
    expect(s.writes()).toEqual([])
    expect(s.calls('GET', SUBMISSIONS).some((c) => c.query.get('status') === 'queued')).toBe(true)
    expect(itemOf(resumePart(), 'Sent role 1').textContent).not.toMatch(/expired/i)
    expect(itemOf(resumePart(), 'Sent role 1').textContent).toMatch(/23 Dec|Dec(ember)? 23|2026-12-23/)
    expect(itemOf(resumePart(), 'Sent role 2').textContent).toMatch(/expired/i)
    expect(resumePart().textContent).not.toContain('Sent role 3')
    expect(resumePart().textContent).toMatch(/Unattended Mode (stays|is|remains) off/i)
  })

  it('shows each page of a long queue', async () => {
    await startResume({
      on: {
        [`GET ${SUBMISSIONS}`]: (req) => req.query.get('status') === 'queued'
          && ok(req.query.get('after') ? pageOf([queued(5)]) : pageOf([queued(4)], 'c1')),
      },
    })
    const more = maybeButton(resumePart(), /load more/i)
    if (more) await click(more)
    expect(itemOf(resumePart(), 'Sent role 4')).toBeTruthy()
    expect(itemOf(resumePart(), 'Sent role 5')).toBeTruthy()
  })

  it('removes a Submission from the queue before sending continues', async () => {
    const s = await startResume()
    await press(itemOf(resumePart(), 'Sent role 2'), /remove/i)
    expect(s.posts(subPath(2, 'cancel'))).toHaveLength(1)
    expect(resumePart().textContent).not.toContain('Sent role 2')
    expect(s.posts(RESUME)).toHaveLength(0)
  })

  it('asks for the PIN, then resumes one time', async () => {
    const s = await startResume({ locked: true })
    await press(resumePart(), /^continue sending$/i)
    expect(pinCells()).toHaveLength(4)
    await typePin('4821')
    expect(s.db.sending.stopped_at).toBeNull()
    expect(maybeButton(bar(), /^resume/i)).toBeNull()
    expect(noRegion(/^resume sending$/i)).toBeNull()
  })

  it('sends one request for a double click', async () => {
    const reply = deferred()
    const s = await startResume({ on: { [`POST ${RESUME}`]: () => reply.promise } })
    const go = button(resumePart(), /^continue sending$/i)
    await click(go)
    await click(go)
    expect(s.posts(RESUME)).toHaveLength(1)
  })

  it('does not resume after Cancel', async () => {
    const s = await startResume()
    await press(resumePart(), /^cancel$/i)
    expect(noRegion(/^resume sending$/i)).toBeNull()
    expect(s.posts(RESUME)).toHaveLength(0)
  })

  it('does not let sending continue when the queue did not load', async () => {
    const s = await startResume({
      on: { [`GET ${SUBMISSIONS}`]: (req) => req.query.get('status') === 'queued' && refused(500, 'server.error') },
    })
    expect(alerts()).toMatch(/load|try again/i)
    const go = maybeButton(resumePart(), /^continue sending$/i)
    if (go) await click(go)
    expect(s.posts(RESUME)).toHaveLength(0)
    expect(button(bar(), STOP_ALL)).toBeTruthy()
  })
})

const unconfirmed = (over) => open({ subs: [sub(1, { status: 'unconfirmed' })], ...over })

describe('Unconfirmed result (AC-21)', () => {
  it('offers only "received" and "not received", and tells to look for a confirmation first', async () => {
    await unconfirmed()
    const part = await openRecord()
    expect(button(part, /^it was received$/i)).toBeTruthy()
    expect(button(part, /^it was not received$/i)).toBeTruthy()
    expect(maybeButton(part, /send|retry|resubmit|approve/i)).toBeNull()
    expect(part.textContent).toMatch(/(check|look|examine)[^.]*(e-?mail|confirmation)/i)
  })

  it.each([
    [/^it was received$/i, true],
    [/^it was not received$/i, false],
  ])('%s sends the result after the PIN and starts no new sending', async (name, received) => {
    const s = await unconfirmed({ locked: true })
    await press(list().querySelector('li'), /record/i)
    await typePin('4821')
    await press(recordPart(), name)
    const calls = s.posts(subPath(1, 'result'))
    expect(calls).toHaveLength(1)
    expect(calls[0].body).toEqual({ received })
    expect(s.writes()).toHaveLength(1)
    expect(maybeButton(recordPart(), /^it was (not )?received$/i)).toBeNull()
    expect(itemOf(list(), 'Sent role 1').textContent).toMatch(received ? /confirmed|received/i : /failed|not receive/i)
  })

  it('sends one request for a double click', async () => {
    const reply = deferred()
    const s = await unconfirmed({ on: { [`POST ${subPath(1, 'result')}`]: () => reply.promise } })
    const yes = button(await openRecord(), /^it was received$/i)
    await click(yes)
    await click(yes)
    expect(s.posts(subPath(1, 'result'))).toHaveLength(1)
  })

  it('shows a refusal of the result', async () => {
    await unconfirmed({ on: { [`POST ${subPath(1, 'result')}`]: () => refused(409, 'apply.invalid_state') } })
    await press(await openRecord(), /^it was received$/i)
    expect(alerts()).toMatch(/state|not saved|does not allow/i)
    expect(alerts()).not.toContain('server text')
  })
})

describe('Deletion of the copies (AC-31)', () => {
  const DELETE = /delete (the )?copies/i
  const deletions = (s) => s.calls('DELETE', COPIES)

  it('warns about database backups first, and Cancel deletes nothing', async () => {
    const s = await open({ subs: [sub(1)] })
    await press(await openRecord(), DELETE)
    expect(deletions(s)).toHaveLength(0)
    expect(dialog().textContent).toMatch(/backup/i)
    await cancelDialog()
    expect(deletions(s)).toHaveLength(0)
  })

  it('deletes one time after the PIN and then says that the copies are deleted', async () => {
    const s = await open({ subs: [sub(1)], locked: true })
    await press(list().querySelector('li'), /record/i)
    await typePin('4821')
    s.db.open = false
    await press(recordPart(), DELETE)
    await confirmDialog()
    await typePin('4821')
    expect(s.db.application.copies_purged_at).toBeTruthy()
    expect(recordPart().textContent).toMatch(/cop(y|ies) (are|were|is) deleted|you deleted/i)
    expect(recordPart().textContent).not.toContain('Because of the sent product')
    expect(maybeButton(recordPart(), /open cv/i)).toBeNull()
    expect(maybeButton(recordPart(), DELETE)).toBeNull()
  })

  it('shows that a Submission is active, and keeps the record', async () => {
    await open({ subs: [sub(1)], on: { [`DELETE ${COPIES}`]: () => refused(409, 'apply.submission_active') } })
    await press(await openRecord(), DELETE)
    await confirmDialog()
    expect(alerts()).toMatch(/wait|not finished|in the queue|runs|running/i)
    expect(alerts()).not.toContain('server text')
    expect(recordPart().textContent).toContain('Because of the sent product')
  })

  it.each(['queued', 'running', 'clicking'])('is not offered for a %s Submission', async (status) => {
    await open({ subs: [sub(1, { status, finished_at: null })] })
    expect(maybeButton(await openRecord(), DELETE)).toBeNull()
  })

  it.each(['cancelled', 'confirmed'])('says that deleted copies of a %s Submission are deleted', async (status) => {
    const row = sub(1, { status })
    await open({ subs: [row], records: { [row.id]: { content: null, confirmation_text: null } } })
    const part = await openRecord()
    expect(part.textContent).toMatch(/cop(y|ies) (are|were|is) deleted|you deleted/i)
    expect(maybeButton(part, /open cv/i)).toBeNull()
  })
})

describe('Error mark (AC-16)', () => {
  const MARK = /mark.*(wrong|error)/i
  const marks = (s) => s.posts(subPath(1, 'error-mark'))

  it('asks first and names Unattended Mode and the Trial Run', async () => {
    const s = await open({ subs: [sub(1)] })
    await press(await openRecord(), MARK)
    expect(marks(s)).toHaveLength(0)
    expect(dialog().textContent).toMatch(/Unattended Mode[^.]*off/i)
    expect(dialog().textContent).toMatch(/Trial Run/i)
    await cancelDialog()
    expect(marks(s)).toHaveLength(0)
  })

  it('marks one time, then shows the mark and no second button', async () => {
    const s = await open({ subs: [sub(1)] })
    await press(await openRecord(), MARK)
    await confirmDialog()
    expect(marks(s)).toHaveLength(1)
    expect(recordPart().textContent).toMatch(/marked (as )?(wrong|an error)/i)
    expect(maybeButton(recordPart(), MARK)).toBeNull()
  })

  it.each(['unconfirmed', 'failed'])('is offered for a %s Submission', async (status) => {
    await open({ subs: [sub(1, { status })] })
    expect(button(await openRecord(), MARK)).toBeTruthy()
  })

  it.each(['queued', 'running', 'clicking', 'handoff', 'cancelled'])('is not offered for a %s Submission', async (status) => {
    await open({ subs: [sub(1, { status })] })
    expect(maybeButton(await openRecord(), MARK)).toBeNull()
  })
})
