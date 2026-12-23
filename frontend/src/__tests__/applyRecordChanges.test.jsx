// T33 · The open record, the Handoff and the state after a change (findings of the review).
import { cleanup, screen } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { appId, ok, refused, deferred, settle } from './applyHarness'
import {
  APPLICATION, COPIES, MANUAL, RESUME, SENDING, sub, queued, sending, stopped, ago, application, open, fakeClock, tick,
  bar, resumePart, recordPart, handoff, button, maybeButton, press, openRecord,
  openApplication, confirmDialog, alerts, subPath, subId, content,
} from './applySendingHarness'

beforeEach(fakeClock)
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

const DETAIL = 'The terms of use of this recruitment system are not confirmed.'
const early = (over = {}) => application({
  status: 'handoff', reason_code: 'channel_unsupported', current_snapshot: null, ...over,
})
const stubDownload = () => {
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  URL.createObjectURL = vi.fn(() => 'blob:test')
  URL.revokeObjectURL = vi.fn()
}
const pdf = () => ok(new Blob(['%PDF-1.7'], { type: 'application/pdf' }))

describe('Handoff from the preparation (AC-10, AC-39)', () => {
  it('gives the documents when there is no copy', async () => {
    stubDownload()
    const cv = `/resumes/${appId(71)}/pdf`
    const letter = `/cover-letters/${appId(72)}/pdf`
    const s = await open({ application: early(), on: { [`GET ${cv}`]: pdf, [`GET ${letter}`]: pdf } })
    await openApplication()
    await press(handoff(), /open cv/i)
    await press(handoff(), /open cover letter/i)
    expect([s.calls('GET', cv).length, s.calls('GET', letter).length]).toEqual([1, 1])
    expect(URL.createObjectURL).toHaveBeenCalledTimes(2)
  })

  it('says that there is no document', async () => {
    await open({ application: early({ resume_id: null, cover_letter_id: null }) })
    await openApplication()
    expect(maybeButton(handoff(), /open/i)).toBeNull()
    expect(handoff().textContent).toMatch(/no document/i)
  })

  it('shows the text of the reason', async () => {
    await open({ application: early({ reason_detail: DETAIL }) })
    await openApplication()
    expect(handoff().textContent).toContain(DETAIL)
  })

  it('stays after "Mark as wrong" on a picked failed Submission', async () => {
    const row = sub(1, { status: 'failed', reason_code: 'technical_failure' })
    await open({ subs: [row], application: early() })
    await openRecord()
    handoff()
    await press(recordPart(), /mark as wrong/i)
    await confirmDialog()
    expect(handoff()).toBeTruthy()
  })
})

describe('Sent by hand without a Submission (AC-26, AC-31)', () => {
  const byHand = () => application({
    status: 'submitted', submitted_via: 'manual', submitted_at: '2026-12-22T09:00:00Z', current_snapshot: null,
  })

  it('shows the method and the date, and deletes the copies', async () => {
    const s = await open({ application: byHand() })
    await openApplication()
    expect(recordPart().textContent).toMatch(/by you|by hand/i)
    expect(recordPart().textContent).toMatch(/22/)
    await press(recordPart(), /delete copies/i)
    expect(s.calls('DELETE', COPIES)).toHaveLength(0)
    await confirmDialog()
    expect(s.calls('DELETE', COPIES)).toHaveLength(1)
    expect(maybeButton(recordPart(), /delete copies/i)).toBeNull()
    expect(recordPart().textContent).toMatch(/copies are deleted/i)
  })

  it('shows the record at once after "I submitted it myself"', async () => {
    const s = await open({ application: early() })
    await openApplication()
    await press(handoff(), /i submitted it myself/i)
    await confirmDialog()
    expect(s.posts(MANUAL)).toHaveLength(1)
    expect(button(recordPart(), /delete copies/i)).toBeTruthy()
  })
})

describe('An open record follows its Submission (AC-20, AC-21)', () => {
  it('shows the result when a running Submission ends', async () => {
    const running = sub(1, { status: 'running', finished_at: null })
    const s = await open({ subs: [running], sending: sending({ running }) })
    await openRecord()
    expect(maybeButton(recordPart(), /it was received/i)).toBeNull()
    s.db.subs = [sub(1, { status: 'unconfirmed' })]
    s.db.sending = sending()
    await tick(15)
    expect(button(recordPart(), /it was received/i)).toBeTruthy()
  })

  it('keeps the record and asks for no PIN when the unlock ended', async () => {
    const running = sub(1, { status: 'running', finished_at: null })
    const s = await open({ subs: [running], sending: sending({ running }) })
    await openRecord()
    s.db.open = false
    s.db.sending = sending()
    await tick(15)
    expect(document.querySelectorAll('[role="dialog"]')).toHaveLength(0)
    expect(recordPart().textContent).toContain('Sent role 1')
    expect(button(recordPart(), /retry/i)).toBeTruthy()
  })

  it('follows a Withdraw in the open review', async () => {
    const row = queued(1)
    const mine = application({ status: 'approved', submissions: [row] })
    const s = await open({
      subs: [row], application: mine,
      on: {
        [`POST ${APPLICATION}/withdraw`]: (_req, db) => {
          db.subs = [{ ...row, status: 'cancelled', reason_code: 'withdrawn' }]
          db.application = { ...mine, status: 'withdrawn', submissions: db.subs }
          return ok(db.application)
        },
      },
    })
    await openApplication()
    expect(recordPart().textContent).toMatch(/waits in the queue/i)
    await press(screen.getByRole('region', { name: /application review/i }), /withdraw/i)
    await confirmDialog()
    expect(s.db.application.status).toBe('withdrawn')
    expect(recordPart().textContent).not.toMatch(/waits in the queue/i)
  })

  it('loads the record again on Retry', async () => {
    let broken = true
    await open({ subs: [sub(1)], on: { [`GET ${subPath(1)}`]: () => broken && refused(500, 'x') } })
    await openRecord()
    expect(alerts()).toMatch(/did not load/i)
    broken = false
    await press(recordPart(), /retry/i)
    expect(recordPart().textContent).toContain('Sent role 1')
    expect(alerts()).toBe('')
  })

  it.each(['cancelled', 'handoff', 'queued', 'failed'])('does not say "sent" for a %s Submission', async (status) => {
    await open({ subs: [sub(1, { status })] })
    await openRecord()
    expect(recordPart().textContent).toMatch(/method: approval/i)
    expect(recordPart().textContent).not.toMatch(/sent with/i)
  })
})

describe('The sending state is true', () => {
  it('says that sending is on after a resume, also when the next load fails', async () => {
    let resumed = false
    await open({
      sending: stopped(),
      on: {
        [`POST ${RESUME}`]: () => { resumed = true },
        [`GET ${SENDING}`]: () => resumed && refused(500, 'x'),
      },
    })
    await press(bar(), /resume/i)
    await press(resumePart(), /continue sending/i)
    expect(resumed).toBe(true)
    expect(bar().textContent).not.toMatch(/sending is stopped/i)
    expect(bar().textContent).toMatch(/sending is on/i)
  })

  it('does not warn about the worker while a load waits after a long hidden time', async () => {
    let slow = null
    const s = await open({
      sending: sending({ queued_count: 1, worker_last_seen_at: ago(1) }),
      on: { [`GET ${SENDING}`]: () => slow?.promise },
    })
    const visible = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
    await tick(300)
    slow = deferred()
    visible.mockReturnValue('visible')
    window.dispatchEvent(new Event('focus'))
    await settle()
    expect(bar().textContent).not.toMatch(/does not respond/i)
    expect(s.calls('GET', SENDING).length).toBeGreaterThan(1)
  })
})

// Found on the real screen by tests/e2e/case_apply.py
describe('Uploads and the place of the Handoff', () => {
  const upload = { question_id: 'resume', text: 'Resume/CV', required: true, options: [], kind: null, country: null, value: null, source: null, verified_answer_id: null }

  it('does not say "No answer" for a document in the record', async () => {
    await open({ subs: [sub(1)], records: { [subId(1)]: { content: content({ questions: [upload] }) } } })
    await openRecord()
    expect(recordPart().textContent).toMatch(/resume\/cv.*stored pdf/i)
    expect(recordPart().textContent).not.toMatch(/no answer/i)
  })

  it('does not say "No answer" for a document in the Handoff', async () => {
    await open({ application: early({ questions: [upload] }) })
    await openApplication()
    expect(handoff().textContent).not.toMatch(/no answer/i)
  })

  it('shows the Handoff before the review', async () => {
    await open({ application: early() })
    await openApplication()
    const review = screen.getByRole('region', { name: /application review/i })
    expect(handoff().compareDocumentPosition(review) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })
})
