// Harness of the Unattended Mode tests (T35): a fake of the section Unattended Mode of
// routes_apply_sending.py, on top of applySettingsHarness.jsx.
//
// The accessible names that the tests use, on the screen /apply/settings:
//   region "Unattended Mode"; meter "Trial Run"; switch "Unattended Mode";
//   fields "Minimum score", "Daily limit"; one checkbox per system of `supported_ats`
//   (its name has the API value); buttons "Save limits", "Retry";
//   the confirm dialog of the switch has the buttons "Turn on" and "Cancel".
// The system names are invented, thus a name in the code cannot pass the tests.
import { screen, within, fireEvent } from '@testing-library/react'
import { ok, refused, click, settle } from './applyHarness'
import { server, renderSettings } from './applySettingsHarness'

export const PATH = '/apply/unattended'
export const SYSTEMS = ['alpha_ats', 'beta_ats']
const AT = '2026-12-01T09:00:00+00:00'

export const trial = (confirmed) =>
  ({ confirmed, required: 20, remaining: Math.max(0, 20 - confirmed), since: null })
export const state = (over = {}) => ({
  enabled_at: null, off_reason: null, min_score: 80, daily_limit: 5, used_today: 0,
  allowed_ats: [], supported_ats: SYSTEMS, trial_run: trial(20), ...over,
})
export const enabled = (over = {}) => state({ enabled_at: AT, allowed_ats: ['alpha_ats'], ...over })
export const refuse = (status, code, details) => () => refused(status, code, details ? { details } : {})

// `replies[METHOD]` replaces one reply; a falsy result falls through.
export function unattendedServer(initial = state(), replies = {}, seed = {}) {
  const box = { state: initial }
  const route = (method, apply) => (req, db) => {
    const own = replies[method]?.(req, db, box)
    if (own) return own
    box.state = apply(box.state, req.body)
    return ok(box.state)
  }
  const api = server(seed, {
    [`GET ${PATH}`]: route('GET', (s) => s),
    [`PUT ${PATH}`]: route('PUT', (s, body) => ({ ...s, ...body, enabled_at: AT, off_reason: null })),
    [`PATCH ${PATH}`]: route('PATCH', (s, body) => ({ ...s, ...body })),
    [`DELETE ${PATH}`]: route('DELETE', (s) => ({ ...s, enabled_at: null, off_reason: 'turned_off' })),
  })
  const changes = () => api.sent.filter((c) => c.path === PATH && c.method !== 'GET')
  return { ...api, box, changes }
}

export async function open(initial, replies, seed) {
  const s = unattendedServer(initial, replies, seed)
  await renderSettings()
  return s
}

export const part = () => screen.getByRole('region', { name: /unattended/i })
export const text = () => part().textContent
export const modeSwitch = () => within(part()).getByRole('switch', { name: /unattended/i })
export const isOn = () => modeSwitch().getAttribute('aria-checked') === 'true'
export const score = () => within(part()).getByLabelText(/minimum score/i)
export const limit = () => within(part()).getByLabelText(/daily limit/i)
export const typeIn = (field, value) => fireEvent.change(field, { target: { value } })
export const boxes = () => within(part()).queryAllByRole('checkbox')
export const system = (name) => within(part()).getByRole('checkbox', { name: new RegExp(name, 'i') })
export const isTicked = (name) => system(name).getAttribute('aria-checked') === 'true'
export const save = () => click(within(part()).getByRole('button', { name: /save limits/i }))
export const flip = () => click(modeSwitch())
export const inDialog = (name) => click(within(screen.getByRole('dialog')).getByRole('button', { name }))
export async function turnOn() {
  await flip()
  await inDialog(/turn on/i)
  await settle()
}
