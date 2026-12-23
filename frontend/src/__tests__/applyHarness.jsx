// Shared harness of the Apply screen tests (T31). The real api.js runs with a fake
// adapter, so its headers, account binding and auth events are part of each test.
import React from 'react'
import { render, fireEvent, act, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AxiosError } from 'axios'
import api, { _resetPageAccount, _resetSession } from '../api'

export const ACCOUNT_A = '11111111-1111-1111-1111-111111111111'
export const ACCOUNT_B = '22222222-2222-2222-2222-222222222222'

export const appId = (n) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`
export const appRow = (n, over = {}) => ({
  id: appId(n), job_id: appId(900 + n), company: 'Example GmbH', title: `Role number ${n}`, origin: 'manual',
  status: 'ready', reason_code: null, ats: 'greenhouse', submitted_at: null, submitted_via: null,
  copies_purged_at: null, created_at: '2026-12-23T08:00:00Z', updated_at: '2026-12-23T08:04:00Z', ...over,
})
export const pageOf = (items, next = null) => ({ items, has_next: !!next, has_prev: false, next_cursor: next })

export const ok = (data) => ({ status: 200, data })
export const refused = (status, code, extra = {}, headers = {}) =>
  ({ status, data: { code, message: `server text for ${code}`, ...extra }, headers })
export const deferred = () => {
  let resolve
  const promise = new Promise((r) => { resolve = r })
  return { promise, resolve }
}

// `route(req)` returns `ok(..)`, `refused(..)` or a promise of one. `req` = {method, path, query, body}.
export function fakeApi(route) {
  _resetPageAccount()
  _resetSession()
  const sent = []
  api.defaults.adapter = async (config) => {
    const url = new URL(api.getUri(config), 'http://localhost')
    const req = {
      method: String(config.method || 'get').toUpperCase(),
      path: url.pathname.replace(/^\/api/, ''),
      query: url.searchParams,
      url: url.href,
      body: config.data ? JSON.parse(config.data) : null,
      apiKey: config.headers['X-API-Key'] || null,
    }
    sent.push(req)
    const r = await route(req)
    const response = {
      status: r.status, statusText: String(r.status), data: r.data, config,
      headers: { 'x-jn-account': ACCOUNT_A, ...(r.headers || {}) },
    }
    if (r.status < 400) return response
    throw new AxiosError('refused', 'ERR_BAD_REQUEST', config, null, response)
  }
  return {
    sent,
    calls: (method, path) => sent.filter((c) => c.method === method && c.path === path),
  }
}

const screens = import.meta.glob('../screens/Apply.jsx')

export async function renderApply() {
  const load = screens['../screens/Apply.jsx']
  if (!load) throw new Error('not implemented: frontend/src/screens/Apply.jsx (the Apply screen does not exist)')
  const { default: Apply } = await load()
  const utils = render(<MemoryRouter initialEntries={['/apply']}><Apply /></MemoryRouter>)
  await settle()
  return utils
}

export const settle = () => act(async () => { for (let i = 0; i < 5; i++) await new Promise((r) => setTimeout(r, 0)) })

// The row of an Application: the control that opens it.
export function rowOf(title) {
  const el = screen.getByText(title).closest('button, a[href], [role="button"], [tabindex]')
  if (!el) throw new Error(`the row "${title}" is not reachable by keyboard`)
  return el
}
// The text of a row without the employer and the title: status and reason.
export const stateText = (title) => rowOf(title).textContent.replace(title, '').replace('Example GmbH', '').trim()

export async function click(el) {
  fireEvent.click(el)
  await settle()
}

// Select one status in the filter. The control has "status" or "filter" in its accessible name.
export async function pickStatus(name) {
  const control = screen.queryAllByLabelText(/status|filter/i)[0]
  if (!control) throw new Error('no control has the accessible name "status" or "filter"')
  if (control.tagName === 'SELECT') {
    const option = [...control.options].find((o) => name.test(o.textContent))
    fireEvent.change(control, { target: { value: option.value } })
    return settle()
  }
  fireEvent.click(control)
  await settle()
  for (const role of ['option', 'menuitemradio', 'menuitemcheckbox', 'menuitem', 'radio', 'tab', 'checkbox']) {
    const found = screen.queryAllByRole(role, { name })
    if (found.length) return click(found[0])
  }
  return click(within(control).getByRole('button', { name }))
}

export const dialog = () => screen.queryByRole('dialog')
export const pinCells = () => screen.queryAllByLabelText(/digit [1-4]/i)
export async function typePin(pin) {
  const cells = pinCells()
  if (cells.length !== 4) throw new Error(`expected 4 PIN fields, found ${cells.length}`)
  pin.split('').forEach((d, i) => fireEvent.change(cells[i], { target: { value: d } }))
  await settle()
}
