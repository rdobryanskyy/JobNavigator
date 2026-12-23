// T31 · The Apply screen: route, menu item, list, states, filter and pages
// (AC-01, AC-14, AC-27). Contract: openapi.yaml `listApplications`.
import React from 'react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { render, fireEvent, cleanup, screen } from '@testing-library/react'
import axios from 'axios'
import {
  appRow, pageOf, ok, refused, deferred, fakeApi, renderApply, settle, rowOf, stateText, click, pickStatus,
} from './applyHarness'

const STATUSES = ['preparing', 'paused', 'needs_input', 'ready', 'approved', 'submitted', 'unconfirmed', 'handoff', 'closed', 'withdrawn']
const REASONS = [
  'channel_unsupported', 'form_unreadable', 'captcha_required', 'login_required', 'form_structure_unknown',
  'value_rejected', 'technical_failure', 'content_changed', 'approval_expired', 'vacancy_closed', 'blocklist_match',
  'company_similar', 'employer_unknown', 'role_similar', 'answer_not_verified', 'score_below_minimum',
  'ats_not_allowed', 'consent_not_allowed', 'source_not_trusted', 'daily_limit_reached', 'sending_stopped',
  'unattended_off', 'removed_from_queue', 'not_received', 'ai_unavailable', 'answer_removed', 'hidden',
]

const listOnly = (answer) => (req) => (req.path === '/apply/applications' ? answer(req) : ok({}))
const lists = (server) => server.calls('GET', '/apply/applications')
const moreButton = () => screen.queryByText(/show .*more|load more|^more$/i)

beforeEach(() => { localStorage.clear(); sessionStorage.clear() })
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('Apply · route and menu', () => {
  it('/apply shows the list, and the menu item differs from Applications', async () => {
    vi.stubGlobal('__APP_VERSION__', '3.1')
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }))
    localStorage.setItem('jobnavigator_welcomed', '1')
    axios.defaults.adapter = async (config) => ({ status: 200, statusText: 'OK', data: {}, headers: {}, config })
    // the other screens of the app expect a list, not an object
    fakeApi((req) => ok(req.path === '/apply/applications' ? pageOf([appRow(1)]) : []))
    window.history.pushState({}, '', '/apply')
    const { default: App } = await import('../App')
    const { container } = render(<App />)
    await settle()

    expect(window.location.pathname).toBe('/apply')
    const item = container.querySelector('a[href="/apply"]')
    expect(item, 'no menu item links to /apply').toBeTruthy()
    const name = (item.getAttribute('aria-label') || item.textContent).replace(/\d+/g, '').trim()
    expect(name).not.toBe('')
    expect(name).not.toMatch(/^applications$/i)
    expect(container.querySelector('a[href="/applications"]')).toBeTruthy()
    expect(screen.getByText('Role number 1')).toBeTruthy()
  })
})

describe('Apply · list states', () => {
  it('shows the loading state before the answer, and not the empty state', async () => {
    fakeApi(listOnly(() => new Promise(() => {})))
    await renderApply()
    expect(screen.queryAllByText(/loading/i).length + screen.queryAllByRole('status').length).toBeGreaterThan(0)
    expect(screen.queryByText(/no applications|nothing/i)).toBeNull()
  })

  it('shows the empty state for an account with no Application', async () => {
    fakeApi(listOnly(() => ok(pageOf([]))))
    await renderApply()
    expect(screen.getByText(/no applications|nothing/i)).toBeTruthy()
    expect(screen.queryByText(/loading/i)).toBeNull()
  })

  it('shows an error with a retry, and the retry loads the list', async () => {
    let fail = true
    const server = fakeApi(listOnly(() => (fail ? { status: 503, data: { detail: 'database is busy' } } : ok(pageOf([appRow(1)])))))
    await renderApply()
    expect(screen.queryByText(/no applications|nothing/i)).toBeNull()
    const retry = screen.getByRole('button', { name: /retry|try again/i })
    fail = false
    await click(retry)
    expect(screen.getByText('Role number 1')).toBeTruthy()
    expect(lists(server)).toHaveLength(2)
  })

  it('shows the list without a PIN dialog and without a request for a detail', async () => {
    const server = fakeApi(listOnly(() => ok(pageOf([appRow(1)]))))
    await renderApply()
    expect(screen.getByText('Role number 1')).toBeTruthy()
    expect(screen.getAllByText(/Example GmbH/).length).toBe(1)
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(server.sent.filter((c) => c.path.startsWith('/apply/applications/'))).toHaveLength(0)
  })
})

describe('Apply · status and reason', () => {
  const show = async (rows) => {
    fakeApi(listOnly(() => ok(pageOf(rows))))
    await renderApply()
    return rows.map((r) => stateText(r.title))
  }
  const readable = (texts, codes) => texts.forEach((t, i) => {
    expect(t, `no label for ${codes[i]}`).toMatch(/\p{L}{2}/u)
    expect(t, `raw code for ${codes[i]}`).not.toContain('_')
  })

  it('gives each status of the contract its own readable label', async () => {
    const texts = await show(STATUSES.map((status, i) => appRow(i + 1, { status })))
    readable(texts, STATUSES)
    expect(new Set(texts).size).toBe(STATUSES.length)
  })

  it('gives each reason code of the contract its own readable label (AC-14)', async () => {
    const texts = await show(REASONS.map((reason_code, i) => appRow(i + 1, { reason_code })))
    readable(texts, REASONS)
    expect(new Set(texts).size).toBe(REASONS.length)
  })

  it('names the local AI Provider as the reason of a paused Application (AC-27)', async () => {
    const [text] = await show([appRow(1, { status: 'paused', reason_code: 'ai_unavailable' })])
    expect(text).toMatch(/AI(?![a-z])/)
  })

  it('shows a neutral text for an unknown status and an unknown reason', async () => {
    const [plain, reason, status] = await show([
      appRow(1),
      appRow(2, { reason_code: 'brand_new_code' }),
      appRow(3, { status: 'brand_new_status' }),
    ])
    expect(reason).not.toBe(plain)
    expect(status).toMatch(/\p{L}{2}/u)
    expect(reason + status).not.toMatch(/brand.new|undefined|null/i)
  })

  it('shows an unknown employer as text, and not as "null" (AC-19)', async () => {
    fakeApi(listOnly(() => ok(pageOf([appRow(1, { company: null })]))))
    await renderApply()
    expect(rowOf('Role number 1').textContent).toMatch(/unknown/i)
    expect(rowOf('Role number 1').textContent).not.toMatch(/null/i)
  })

  it('shows outside text only as text', async () => {
    const title = '<img src=x onerror="window.pwned=1">'
    fakeApi(listOnly(() => ok(pageOf([appRow(1, { title, company: '<a href="javascript:alert(1)">Evil</a>' })]))))
    const { container } = await renderApply()
    expect(screen.getByText(title)).toBeTruthy()
    expect(container.querySelector('img, a[href^="javascript"]')).toBeNull()
  })
})

describe('Apply · filter by status', () => {
  const byStatus = (req) => {
    const status = req.query.get('status')
    if (status === 'ready') return ok(pageOf([appRow(2)]))
    if (status === 'submitted') return ok(pageOf([appRow(3, { status: 'submitted' })]))
    return ok(pageOf([appRow(1, { status: 'closed' })]))
  }

  it('asks the server for the selected status and shows only that answer', async () => {
    const server = fakeApi(listOnly(byStatus))
    await renderApply()
    expect(lists(server)[0].query.has('status')).toBe(false)
    await pickStatus(/ready/i)
    expect(lists(server).at(-1).query.get('status')).toBe('ready')
    expect(screen.getByText('Role number 2')).toBeTruthy()
    expect(screen.queryByText('Role number 1')).toBeNull()
  })

  it('ignores a late answer of an old filter', async () => {
    const slow = deferred()
    fakeApi(listOnly((req) => (req.query.get('status') === 'ready' ? slow.promise : byStatus(req))))
    await renderApply()
    await pickStatus(/ready/i)
    await pickStatus(/submitted/i)
    expect(screen.getByText('Role number 3')).toBeTruthy()
    slow.resolve(ok(pageOf([appRow(2)])))
    await settle()
    expect(screen.getByText('Role number 3')).toBeTruthy()
    expect(screen.queryByText('Role number 2')).toBeNull()
  })
})

describe('Apply · pages by cursor', () => {
  const paged = (req) => (req.query.get('after') === 'c1'
    ? ok(pageOf([appRow(2), appRow(3)]))           // row 2 moved: it is on both pages
    : ok(pageOf([appRow(1), appRow(2)], 'c1')))

  it('adds the next page after the cursor, without duplicates', async () => {
    const server = fakeApi(listOnly(paged))
    await renderApply()
    await click(moreButton())
    expect(lists(server).at(-1).query.get('after')).toBe('c1')
    expect(screen.getByText('Role number 1')).toBeTruthy()
    expect(screen.getAllByText('Role number 2')).toHaveLength(1)
    expect(screen.getByText('Role number 3')).toBeTruthy()
    expect(moreButton()).toBeNull()
  })

  it('keeps the keyboard focus on the button while the next page loads', async () => {
    const slow = deferred()
    fakeApi(listOnly((req) => (req.query.get('after') === 'c1' ? slow.promise : ok(pageOf([appRow(1)], 'c1')))))
    await renderApply()
    const button = moreButton()
    button.focus()
    await click(button)
    expect(document.activeElement).toBe(button)
    expect(button.textContent).toMatch(/loading/i)
    slow.resolve(ok(pageOf([appRow(2)], 'c2')))
    await settle()
    expect(document.activeElement).toBe(button)
  })

  it('does not add a late page of an old filter', async () => {
    const slow = deferred()
    fakeApi(listOnly((req) => {
      if (req.query.get('after') === 'c1') return slow.promise
      if (req.query.get('status') === 'submitted') return ok(pageOf([appRow(5, { status: 'submitted' })]))
      return ok(pageOf([appRow(1)], 'c1'))
    }))
    await renderApply()
    fireEvent.click(moreButton())
    await settle()
    await pickStatus(/submitted/i)
    slow.resolve(ok(pageOf([appRow(9)])))
    await settle()
    expect(screen.getByText('Role number 5')).toBeTruthy()
    expect(screen.queryByText('Role number 9')).toBeNull()
    expect(screen.queryByText('Role number 1')).toBeNull()
  })

  it('keeps the loaded rows when the next page fails', async () => {
    fakeApi(listOnly((req) => (req.query.get('after') ? refused(422, 'apply.invalid_value') : paged(req))))
    await renderApply()
    await click(moreButton())
    expect(screen.getByText('Role number 1')).toBeTruthy()
    expect(screen.getAllByRole('button', { name: /retry|try again|more/i }).length).toBeGreaterThan(0)
  })
})
