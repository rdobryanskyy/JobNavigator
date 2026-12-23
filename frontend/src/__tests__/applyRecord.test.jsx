// T33 · The list of Submissions and the record of what was sent (AC-03, AC-06, AC-20, AC-33).
import { cleanup, within } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { ok, refused, click, dialog, pageOf, pinCells, typePin } from './applyHarness'
import {
  SUBMISSIONS, SNAPSHOT, PERMIT, WHY, subPath, sub, queued, content, application, open, fakeClock, bar, list,
  recordPart, noRegion, button, maybeButton, press, itemOf, openRecord, openApplication, alerts, unnamed,
} from './applySendingHarness'

beforeEach(fakeClock)
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

const WORDS = {
  queued: /queue|waits|waiting/i,
  running: /in progress|running|fill|sending/i,
  clicking: /press|send button|submit button|wait\w* for/i,
  confirmed: /^(?!.*not confirmed).*(confirmed|received)/i,
  unconfirmed: /not confirmed|unconfirmed|result (is )?unknown/i,
  failed: /failed/i,
  handoff: /by hand|yourself|handoff/i,
  cancelled: /cancel|removed|not sent/i,
}
const stateWords = (row) => {
  const copy = itemOf(list(), row.title).cloneNode(true)
  copy.querySelectorAll('button').forEach((b) => b.remove())
  return copy.textContent.replace(row.title, '').replace('Example GmbH', '').trim()
}

describe('Submissions · states', () => {
  it.each(Object.entries(WORDS))('shows %s in plain words', async (status, words) => {
    const row = sub(1, { status })
    await open({ subs: [row] })
    expect(stateWords(row)).toMatch(words)
    expect(stateWords(row)).not.toBe(status)   // never the raw code
    expect(stateWords(row)).not.toMatch(/\bclicking\b/)
  })

  it('has different words for each state', async () => {
    const rows = Object.keys(WORDS).map((status, i) => sub(i + 1, { status }))
    await open({ subs: rows })
    expect(new Set(rows.map(stateWords)).size).toBe(rows.length)
  })

  it('shows a closed vacancy as the reason (AC-06)', async () => {
    await open({ subs: [sub(1, { status: 'cancelled', reason_code: 'vacancy_closed' })] })
    expect(itemOf(list(), 'Sent role 1').textContent).toMatch(/employer closed the vacancy/i)
  })

  it('shows a hidden reason as hidden, without a guess', async () => {
    await open({ subs: [sub(1, { status: 'cancelled', reason_code: 'hidden' })] })
    const text = itemOf(list(), 'Sent role 1').textContent
    expect(text).toMatch(/hidden/i)
    expect(text).not.toMatch(/blocklist|similar/i)
  })

  it('needs no PIN and loads the next page', async () => {
    await open({
      locked: true,
      on: { [`GET ${SUBMISSIONS}`]: (req) => ok(req.query.get('after') === 'c1' ? pageOf([sub(2)]) : pageOf([sub(1)], 'c1')) },
    })
    expect(dialog()).toBeNull()
    await press(list(), /load more/i)
    expect(itemOf(list(), 'Sent role 1')).toBeTruthy()
    expect(itemOf(list(), 'Sent role 2')).toBeTruthy()
  })
})

const one = (over = {}, rec = {}, seed = {}) => {
  const row = sub(1, over)
  return open({ subs: [row], records: { [row.id]: rec }, ...seed })
}

describe('Record of a Submission (AC-20, AC-03)', () => {
  it('shows the answers, consents, facts, confirmation, time, method and link', async () => {
    await one()
    const part = await openRecord()
    const text = part.textContent
    for (const wanted of [PERMIT, 'Ja', WHY, 'Because of the sent product', 'I agree to the processing of my data',
      'Keep my profile in the talent pool', 'Led a team of five developers', 'Thank you, we received it']) {
      expect(text).toContain(wanted)
    }
    expect(text).toMatch(/23 Dec|Dec(ember)? 23|2026-12-23/)
    expect(text).toMatch(/your approval|approved by you|with approval|method:? ?approval/i)
    expect(text).toMatch(/confirmed|received/i)
    const link = within(part).getByRole('link')
    expect(link.getAttribute('href')).toBe('https://jobs.example.test/apply/1')
    expect(link.getAttribute('rel')).toContain('noopener')
    expect(link.getAttribute('rel')).toContain('noreferrer')
  })

  it('tells an accepted consent from an empty one', async () => {
    await one()
    const part = await openRecord()
    const yes = itemOf(part, 'I agree to the processing of my data').textContent
    const no = itemOf(part, 'Keep my profile in the talent pool').textContent
    expect(yes).toMatch(/^(?!.*not accepted).*accepted/i)
    expect(no).toMatch(/not accepted|left empty|not selected/i)
  })

  it('names Unattended Mode as the method', async () => {
    await one({ mode: 'unattended', approved_at: null, approval_expires_at: null })
    expect((await openRecord()).textContent).toMatch(/Unattended Mode/)
  })

  it('shows the sent copy, not the present Application', async () => {
    await one({}, {}, { application: application({ questions: [], facts: [], consents: [] }) })
    expect((await openRecord()).textContent).toContain('Because of the sent product')
  })

  it('gets the two PDF files of the sent copy through the API client', async () => {
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    URL.createObjectURL = vi.fn(() => 'blob:test')
    URL.revokeObjectURL = vi.fn()
    const s = await one()
    const part = await openRecord()
    await press(part, /open cv/i)
    await press(part, /open cover letter/i)
    expect(s.calls('GET', `/apply/snapshots/${SNAPSHOT}/documents/cv`)).toHaveLength(1)
    expect(s.calls('GET', `/apply/snapshots/${SNAPSHOT}/documents/cover-letter`)).toHaveLength(1)
  })

  it('shows text of the employer and of the form as text, never as HTML', async () => {
    const html = '<img src=x onerror="alert(1)">'
    const { container } = await one({}, {
      confirmation_text: html,
      content: content({ form_url: 'javascript:alert(1)', consents: [{ consent_id: 'c1', text: '<b>bold</b>', required: true, accepted: true }] }),
    })
    const part = await openRecord()
    expect(part.textContent).toContain(html)
    expect(part.textContent).toContain('<b>bold</b>')
    expect(container.querySelector('img[src="x"], b')).toBeNull()
    expect(container.querySelector('a[href^="javascript"]')).toBeNull()
  })

  it('asks for the PIN, and shows nothing after Cancel', async () => {
    await one({}, {}, { locked: true })
    await press(itemOf(list(), 'Sent role 1'), /record/i)
    expect(pinCells()).toHaveLength(4)
    await press(dialog(), /cancel/i)
    expect(document.body.textContent).not.toContain('Because of the sent product')
  })

  it('shows the record after the PIN', async () => {
    await one({}, {}, { locked: true })
    await press(itemOf(list(), 'Sent role 1'), /record/i)
    await typePin('4821')
    expect(recordPart().textContent).toContain('Because of the sent product')
  })

  it('shows that the record did not open, and keeps the other parts', async () => {
    await one({}, {}, { on: { [`GET ${subPath(1)}`]: () => refused(404, 'apply.submission_not_found') } })
    await press(itemOf(list(), 'Sent role 1'), /record/i)
    expect(alerts()).toMatch(/not found|did not open|did not load/i)
    expect(alerts()).not.toContain('server text')
    expect(button(bar(), /^stop all/i)).toBeTruthy()
    expect(itemOf(list(), 'Sent role 1')).toBeTruthy()
  })

  it('shows the record when the Job Seeker opens the Application', async () => {
    const row = sub(1)
    await open({ subs: [row], application: application({ submissions: [row] }) })
    await openApplication()
    expect(recordPart().textContent).toContain('Thank you, we received it')
  })

  it('has no record for an Application without a Submission', async () => {
    await open({ application: application({ status: 'ready' }) })
    await openApplication()
    bar()
    expect(noRegion(/^submission record$/i)).toBeNull()
  })

  it('has a name for each control and writes no personal data to the console', async () => {
    const logs = ['log', 'info', 'warn', 'error', 'debug'].map((m) => vi.spyOn(console, m))
    const { container } = await one({ status: 'unconfirmed' })
    await openRecord()
    expect(unnamed(container)).toEqual([])
    const written = JSON.stringify(logs.flatMap((spy) => spy.mock.calls))
    expect(written).not.toMatch(/sent product|Arbeitserlaubnis|talent pool/)
  })
})
