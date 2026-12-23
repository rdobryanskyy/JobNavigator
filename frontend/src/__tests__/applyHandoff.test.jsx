// T33 · The Handoff and the manual sending (AC-10, AC-26, AC-30).
import { cleanup, within } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { refused, deferred, click, pinCells, typePin } from './applyHarness'
import {
  MANUAL, SNAPSHOT, PERMIT, WHY, sub, content, application, open, fakeClock, list, handoff, noRegion,
  button, maybeButton, press, itemOf, openApplication, confirmDialog, cancelDialog, alerts, unnamed,
} from './applySendingHarness'

beforeEach(fakeClock)
afterEach(() => { cleanup(); vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

const MINE = /^i submitted it myself$/i
const handed = (over = {}) => application({ status: 'handoff', reason_code: 'captcha_required', ...over })
const openHandoff = async (seed = {}) => {
  const s = await open({ application: handed(), ...seed })
  await openApplication()
  return s
}
const stubClipboard = (writeText) => vi.stubGlobal('navigator', { ...window.navigator, clipboard: { writeText } })

describe('Handoff (AC-10)', () => {
  it.each([
    ['captcha_required', /CAPTCHA/i],
    ['login_required', /login/i],
    ['form_structure_unknown', /structure/i],
    ['value_rejected', /rejected a value/i],
    ['channel_unsupported', /channel is not supported/i],
    ['technical_failure', /technical failure/i],
  ])('gives the reason %s in plain words', async (code, words) => {
    await openHandoff({ application: handed({ reason_code: code }) })
    expect(handoff().textContent).toMatch(words)
    expect(handoff().textContent).not.toContain(code)
  })

  it('gives the link of the form, the two documents and each answer', async () => {
    await openHandoff()
    const link = within(handoff()).getByRole('link')
    expect(link.getAttribute('href')).toBe('https://jobs.example.test/apply/1')
    expect(link.getAttribute('rel')).toContain('noopener')
    expect(link.getAttribute('rel')).toContain('noreferrer')
    expect(button(handoff(), /open cv/i)).toBeTruthy()
    expect(button(handoff(), /open cover letter/i)).toBeTruthy()
    expect(itemOf(handoff(), PERMIT).textContent).toContain('Ja')
    expect(itemOf(handoff(), WHY).textContent).toContain('Because of the sent product')
  })

  it('gets the CV of the copy through the API client', async () => {
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    URL.createObjectURL = vi.fn(() => 'blob:test')
    URL.revokeObjectURL = vi.fn()
    const s = await openHandoff()
    await press(handoff(), /open cv/i)
    expect(s.calls('GET', `/apply/snapshots/${SNAPSHOT}/documents/cv`)).toHaveLength(1)
  })

  it('copies the exact answer', async () => {
    const writeText = vi.fn(() => Promise.resolve())
    stubClipboard(writeText)
    await openHandoff()
    await press(itemOf(handoff(), WHY), /copy/i)
    expect(writeText.mock.calls).toEqual([['Because of the sent product']])
  })

  it('does not say "Copied" when the browser refuses the clipboard', async () => {
    stubClipboard(() => Promise.reject(new Error('blocked')))
    await openHandoff()
    await press(itemOf(handoff(), WHY), /copy/i)
    expect(handoff().textContent).not.toMatch(/copied/i)
  })

  it.each(['javascript:alert(1)', 'data:text/html,x'])('makes no link from %s', async (url) => {
    const { container } = await openHandoff({ application: handed({ form_url: url }) })
    expect(within(handoff()).queryByRole('link')).toBeNull()
    expect(container.querySelector('a[href^="javascript"], a[href^="data:"]')).toBeNull()
  })

  it('has a name for each control', async () => {
    const { container } = await openHandoff()
    handoff()
    expect(unnamed(container)).toEqual([])
  })

  it.each([
    ['handoff', 'captcha_required'],
    ['failed', 'technical_failure'],   // AC-30
  ])('opens for a picked %s Submission', async (status, reason) => {
    const row = sub(1, { status, reason_code: reason })
    await open({ subs: [row], application: handed({ reason_code: reason }) })
    await press(itemOf(list(), 'Sent role 1'), /record/i)
    expect(button(handoff(), MINE)).toBeTruthy()
    expect(itemOf(handoff(), WHY).textContent).toContain('Because of the sent product')
  })

  it.each(['ready', 'submitted', 'approved'])('is not there for a %s Application', async (status) => {
    await openHandoff({ application: application({ status }) })
    expect(noRegion(/^handoff$/i)).toBeNull()
    list()
  })
})

describe('Manual sending (AC-26)', () => {
  it('asks first, then marks the Application one time', async () => {
    const s = await openHandoff()
    await press(handoff(), MINE)
    expect(s.posts(MANUAL)).toHaveLength(0)
    await cancelDialog()
    expect(s.posts(MANUAL)).toHaveLength(0)
    await press(handoff(), MINE)
    await confirmDialog()
    expect(s.posts(MANUAL)).toHaveLength(1)
    expect(noRegion(/^handoff$/i)).toBeNull()
  })

  it('needs the PIN', async () => {
    const s = await openHandoff()
    s.db.open = false
    await press(handoff(), MINE)
    await confirmDialog()
    expect(pinCells()).toHaveLength(4)
    await typePin('4821')
    expect(s.db.application.submitted_via).toBe('manual')
  })

  it('sends one request for a double click', async () => {
    const reply = deferred()
    const s = await openHandoff({ on: { [`POST ${MANUAL}`]: () => reply.promise } })
    await press(handoff(), MINE)
    await confirmDialog()
    const again = maybeButton(handoff(), MINE)
    if (again) await click(again)
    expect(s.posts(MANUAL)).toHaveLength(1)
    expect(document.querySelectorAll('[role="dialog"]')).toHaveLength(0)
  })

  it('shows a refusal and keeps the Handoff', async () => {
    await openHandoff({ on: { [`POST ${MANUAL}`]: () => refused(409, 'apply.invalid_state') } })
    await press(handoff(), MINE)
    await confirmDialog()
    expect(alerts()).toMatch(/state|not saved|does not allow/i)
    expect(alerts()).not.toContain('server text')
    expect(handoff()).toBeTruthy()
  })
})
