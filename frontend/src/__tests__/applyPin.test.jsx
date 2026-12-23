// T31 · The PIN dialog of the human-only commands (AC-33, ADR-0006). The refused
// command here is `getApplication`: the user opens a row of the list.
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { fireEvent, act, cleanup, screen } from '@testing-library/react'
import { markAccountChanged } from '../api'
import {
  ACCOUNT_B, appId, appRow, pageOf, ok, refused, deferred, fakeApi, renderApply, settle, rowOf, click,
  dialog, pinCells, typePin,
} from './applyHarness'

const PIN = '4821'
const UNLOCK = '/apply/unlock'
const DETAIL = `/apply/applications/${appId(1)}`
const DETAIL_2 = `/apply/applications/${appId(2)}`

const detail = (n) => ({
  ...appRow(n), company_id: null, resume_id: null, cover_letter_id: null, application_id: null, reason_detail: null,
  form_url: 'https://jobs.example.test/apply/1', form_source: 'career_page', form_read_status: 'done',
  questions: [], consents: [], facts: [], open_items: [], current_snapshot: null, submissions: [],
})

// A server with the PIN rules of the contract. A test replaces one answer with `on`.
function server(on = {}) {
  const state = { open: false, hasPin: true }
  const api = fakeApi((req) => {
    const own = on[`${req.method} ${req.path}`]
    const answer = own && own(req, state)
    if (answer) return answer
    if (req.path === '/apply/applications') return ok(pageOf([appRow(1), appRow(2)]))
    if (req.path === UNLOCK) {
      if (req.method === 'POST') state.open = true
      return ok({ has_pin: state.hasPin, unlocked_until: state.open ? '2026-12-23T10:15:00Z' : null })
    }
    if (req.path.startsWith('/apply/applications/')) {
      if (!state.hasPin) return refused(403, 'apply.pin_not_set')
      return state.open ? ok(detail(req.path === DETAIL ? 1 : 2)) : refused(403, 'apply.pin_required')
    }
    return ok({})
  })
  return { ...api, state }
}

const gets = (s, path = DETAIL) => s.calls('GET', path).length
const posts = (s) => s.calls('POST', UNLOCK)
async function open(n = 1) {
  const row = rowOf(`Role number ${n}`)
  row.focus()
  await click(row)
}
async function escape() {
  fireEvent.keyDown(document.activeElement || document.body, { key: 'Escape' })
  await settle()
}
const events = []
const note = (e) => events.push(e.type)

beforeEach(() => {
  localStorage.clear(); sessionStorage.clear(); events.length = 0
  window.addEventListener('jn:unauthorized', note)
})
afterEach(() => { cleanup(); window.removeEventListener('jn:unauthorized', note); vi.restoreAllMocks() })

describe('PIN dialog · open and repeat', () => {
  it('opens on 403 apply.pin_required, then repeats the refused action one time', async () => {
    const s = server()
    await renderApply()
    await open()
    expect(dialog()).toBeTruthy()
    expect(dialog().getAttribute('aria-label') || dialog().getAttribute('aria-labelledby')).toBeTruthy()
    expect(gets(s)).toBe(1)
    await typePin(PIN)
    expect(posts(s).map((c) => c.body)).toEqual([{ pin: PIN }])
    expect(gets(s)).toBe(2)
    expect(s.sent.map((c) => `${c.method} ${c.path}`).filter((c) => c.endsWith(DETAIL) || c === `POST ${UNLOCK}`))
      .toEqual([`GET ${DETAIL}`, `POST ${UNLOCK}`, `GET ${DETAIL}`])
    expect(pinCells()).toHaveLength(0)
  })

  it('does not repeat in a loop when the repeated action is refused again', async () => {
    const s = server({ [`GET ${DETAIL}`]: () => refused(403, 'apply.pin_required') })
    await renderApply()
    await open()
    await typePin(PIN)
    await settle()
    expect(gets(s)).toBe(2)
    expect(posts(s)).toHaveLength(1)
  })

  it('opens from the keyboard', async () => {
    server()
    await renderApply()
    const row = rowOf('Role number 1')
    row.focus()
    if (!['BUTTON', 'A'].includes(row.tagName)) fireEvent.keyDown(row, { key: 'Enter' })
    else fireEvent.click(row)          // jsdom does not click a native button on Enter
    await settle()
    expect(dialog()).toBeTruthy()
  })

  it('does not open for another refusal, and shows the refusal', async () => {
    const s = server({ [`GET ${DETAIL}`]: () => refused(403, 'apply.human_only') })
    await renderApply()
    await open()
    expect(pinCells()).toHaveLength(0)
    expect(screen.queryByRole('alert') || screen.queryByText(/dashboard|browser|person|human|server text/i)).toBeTruthy()
    expect(posts(s)).toHaveLength(0)
  })

  it('makes one dialog for two actions that are refused at the same time', async () => {
    const s = server()
    await renderApply()
    fireEvent.click(rowOf('Role number 1'))
    fireEvent.click(rowOf('Role number 2'))
    await settle()
    expect(screen.getAllByRole('dialog')).toHaveLength(1)
    expect(pinCells()).toHaveLength(4)
    await typePin(PIN)
    expect(posts(s)).toHaveLength(1)
    const counts = [gets(s, DETAIL), gets(s, DETAIL_2)]
    expect(Math.max(...counts)).toBe(2)
    expect(counts.every((n) => n <= 2)).toBe(true)
    expect(pinCells()).toHaveLength(0)
  })
})

describe('PIN dialog · refusals of the PIN', () => {
  it('shows a wrong PIN with the tries left, and does not ask for the install password', async () => {
    let wrong = true
    const s = server({ [`POST ${UNLOCK}`]: () => (wrong ? refused(401, 'apply.wrong_pin', { details: { tries_left: 4 } }) : null) })
    await renderApply()
    await open()
    await typePin('0000')
    expect(dialog().textContent).toMatch(/wrong pin/i)
    expect(dialog().textContent).toMatch(/4 (tries|attempts)/i)
    expect(events).toEqual([])
    expect(gets(s)).toBe(1)
    expect(pinCells().map((c) => c.value)).toEqual(['', '', '', ''])
    wrong = false
    await typePin(PIN)
    expect(gets(s)).toBe(2)
  })

  it('shows the lock-out time from Retry-After and stops the input', async () => {
    const s = server({ [`POST ${UNLOCK}`]: () => refused(429, 'apply.pin_cooldown', {}, { 'retry-after': '27' }) })
    await renderApply()
    await open()
    await typePin(PIN)
    expect(dialog().textContent).toMatch(/27\s*s/)
    expect(pinCells().every((c) => c.disabled || c.readOnly)).toBe(true)
    expect(gets(s)).toBe(1)
  })
})

describe('PIN dialog · no PIN is set', () => {
  const expectSetLink = () => {
    const link = screen.getByRole('link', { name: /pin/i })
    expect(link.getAttribute('href')).toBe('/settings#accounts')
    expect(pinCells()).toHaveLength(0)
  }

  it('leads to the place where the user sets the PIN', async () => {
    const s = server()
    s.state.hasPin = false
    await renderApply()
    await open()
    expectSetLink()
    expect(posts(s)).toHaveLength(0)
    expect(gets(s)).toBe(1)
  })

  it('does the same when the unlock answers apply.pin_not_set', async () => {
    const s = server({ [`POST ${UNLOCK}`]: () => refused(403, 'apply.pin_not_set') })
    await renderApply()
    await open()
    await typePin(PIN)
    expectSetLink()
    expect(gets(s)).toBe(1)
  })
})

describe('PIN dialog · cancel and account change', () => {
  it('closes with Escape, gives the focus back and does not repeat the action', async () => {
    const s = server()
    await renderApply()
    await open()
    await escape()
    expect(dialog()).toBeNull()
    expect(document.activeElement).toBe(rowOf('Role number 1'))
    expect(posts(s)).toHaveLength(0)
    expect(gets(s)).toBe(1)
  })

  it('does not repeat the action when the user cancels while the PIN is checked', async () => {
    const slow = deferred()
    const s = server({ [`POST ${UNLOCK}`]: () => slow.promise })
    await renderApply()
    await open()
    await typePin(PIN)
    await escape()
    slow.resolve(ok({ has_pin: true, unlocked_until: '2026-12-23T10:15:00Z' }))
    await settle()
    expect(dialog()).toBeNull()
    expect(gets(s)).toBe(1)
  })

  it('does not repeat the action after an account change', async () => {
    const slow = deferred()
    const s = server({ [`POST ${UNLOCK}`]: () => slow.promise })
    await renderApply()
    await open()
    await typePin(PIN)
    await act(async () => { markAccountChanged({ id: ACCOUNT_B, name: 'Other' }) })
    slow.resolve(ok({ has_pin: true, unlocked_until: '2026-12-23T10:15:00Z' }))
    await settle()
    expect(gets(s)).toBe(1)
  })
})

describe('PIN dialog · the PIN is not kept', () => {
  it('is not in storage, in the URL, in a log or in a field after it is sent', async () => {
    const logs = ['log', 'info', 'warn', 'error', 'debug'].map((m) => vi.spyOn(console, m))
    const s = server({ [`POST ${UNLOCK}`]: () => refused(401, 'apply.wrong_pin', { details: { tries_left: 4 } }) })
    await renderApply()
    await open()
    await typePin(PIN)
    expect(posts(s)).toHaveLength(1)
    const stored = JSON.stringify([{ ...localStorage }, { ...sessionStorage }, window.location.href])
    expect(stored).not.toContain(PIN)
    expect(s.sent.map((c) => c.url).join(' ')).not.toContain(PIN)
    expect(logs.flatMap((l) => l.mock.calls).map((a) => a.map(String).join(' ')).join(' ')).not.toContain(PIN)
    expect(document.body.innerHTML).not.toContain(PIN)
    expect(pinCells().map((c) => c.value).join('')).toBe('')
  })
})

describe('PIN dialog · an install with a password', () => {
  afterEach(() => localStorage.removeItem('jobnavigator_api_key'))
  const session = '/auth/set-session'

  it('sends the cookie and not the stored key, so the server accepts a person', async () => {
    localStorage.setItem('jobnavigator_api_key', 'install-password')
    const s = server()
    await renderApply()
    await open()
    expect(dialog()).toBeTruthy()
    await typePin(PIN)
    expect(gets(s)).toBe(2)
    expect(s.calls('POST', session)).toHaveLength(1)
    expect(s.sent.filter((c) => c.apiKey)).toEqual([])
  })

  it('sends the key when the browser gets no session', async () => {
    localStorage.setItem('jobnavigator_api_key', 'install-password')
    const s = server({ [`POST ${session}`]: () => refused(500, 'server_error') })
    await renderApply()
    expect(s.calls('GET', '/apply/applications').map((c) => c.apiKey)).toEqual(['install-password'])
  })

  it('renews a session that ended, one time', async () => {
    localStorage.setItem('jobnavigator_api_key', 'install-password')
    let ended = true
    const s = server({ [`GET ${DETAIL}`]: () => { if (!ended) return null; ended = false; return refused(401, 'unauthorized') } })
    await renderApply()
    await open()
    expect(dialog()).toBeTruthy()
    expect(events).toEqual([])
    expect(s.calls('POST', session)).toHaveLength(2)
  })

  it('asks for the password when the new session does not help', async () => {
    localStorage.setItem('jobnavigator_api_key', 'install-password')
    const s = server({ [`GET ${DETAIL}`]: () => refused(401, 'unauthorized') })
    await renderApply()
    await open()
    expect(gets(s)).toBe(2)
    expect(events.length).toBe(1)
  })
})

describe('PIN dialog · after a correct PIN', () => {
  it('loads the hidden reasons and keeps the rows', async () => {
    const s = server({
      'GET /apply/applications': (req, state) => ok(req.query.get('after')
        ? pageOf([appRow(2, { status: 'handoff', reason_code: state.open ? 'captcha_required' : 'hidden' })])
        : pageOf([appRow(1, { status: 'handoff', reason_code: state.open ? 'blocklist_match' : 'hidden' })], 'c1')),
    })
    await renderApply()
    await click(screen.getByText('Load more'))
    expect(rowOf('Role number 1').textContent).toMatch(/hidden/i)
    await open()
    await typePin(PIN)
    await settle()
    expect(rowOf('Role number 1').textContent).toMatch(/blocklist/i)
    expect(rowOf('Role number 2').textContent).toMatch(/captcha/i)
    expect(s.calls('GET', '/apply/applications')).toHaveLength(4)
  })

  it('shows the result outside the scroll area', async () => {
    server()
    await renderApply()
    await open()
    await typePin(PIN)
    expect(screen.getByRole('status').closest('.v2-scroll')).toBeNull()
  })

  it('uses the singular for the last try', async () => {
    server({ [`POST ${UNLOCK}`]: () => refused(401, 'apply.wrong_pin', { details: { tries_left: 1 } }) })
    await renderApply()
    await open()
    await typePin('0000')
    expect(dialog().textContent).toMatch(/1 try left/)
  })
})
