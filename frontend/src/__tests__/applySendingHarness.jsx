// The queue, the stop, the record and the Handoff (T33), on top of applyHarness.jsx.
// Contract: openapi.yaml listSubmissions, getSubmission, the sending calls and the decisions.
//
// The tests use these accessible names:
//   region "Sending" (always on the screen): buttons "Stop all" and "Resume…";
//   region "Resume sending": one listitem for each queued Submission with "Remove from queue",
//     buttons "Continue sending" and "Cancel";
//   region "Submissions": one listitem for each Submission with a button "Show record";
//   region "Submission record": "Open CV", "Open cover letter", "Delete copies",
//     "It was received", "It was not received", "Mark as wrong";
//   region "Handoff": one listitem for each answer with a "Copy…" button,
//     "I submitted it myself".
// In the record, each consent is a listitem. The confirm dialogs have one button and "Cancel".
// The worker warning is in "Sending", for example "The worker does not respond".
// A failed stop is an alert, for example "Sending is not stopped".
// The new parts add no role=status: applyPin.test.jsx expects only one such element.
import { act, screen, within } from '@testing-library/react'
import { expect, vi } from 'vitest'
import { appId, appRow, pageOf, ok, refused, fakeApi, renderApply, click, dialog, rowOf, settle } from './applyHarness'

export const NOW = new Date('2026-12-23T12:00:00Z')
export const ago = (seconds) => new Date(Date.now() - seconds * 1000).toISOString()
export const subId = (n) => appId(300 + n)
export const SNAPSHOT = appId(60)
export const SENDING = '/apply/sending'
export const STOP = '/apply/sending/stop'
export const RESUME = '/apply/sending/resume'
export const SUBMISSIONS = '/apply/submissions'
export const APPLICATION = `/apply/applications/${appId(1)}`
export const MANUAL = `${APPLICATION}/manual-submission`
export const COPIES = `${APPLICATION}/copies`
export const subPath = (n, action) => `${SUBMISSIONS}/${subId(n)}${action ? `/${action}` : ''}`

export const sub = (n, over = {}) => ({
  id: subId(n), package_id: appId(1), company: 'Example GmbH', title: `Sent role ${n}`, mode: 'approval',
  status: 'confirmed', attempt: 1, reason_code: null, approved_at: '2026-12-23T09:00:00Z',
  approval_expires_at: '2026-12-26T09:00:00Z', created_at: '2026-12-23T09:00:00Z',
  started_at: '2026-12-23T09:01:00Z', clicked_at: '2026-12-23T09:02:00Z',
  finished_at: '2026-12-23T09:03:00Z', resolved_at: null, marked_error_at: null, ...over,
})
export const queued = (n, over = {}) =>
  sub(n, { status: 'queued', attempt: 0, started_at: null, clicked_at: null, finished_at: null, ...over })

export const PERMIT = 'Haben Sie eine Arbeitserlaubnis für Deutschland?'
export const WHY = 'Why do you want to work here?'
const q = (id, text, value, source) =>
  ({ question_id: id, text, required: true, options: [], kind: 'other', country: null, value, source, verified_answer_id: null })
export const content = (over = {}) => ({
  snapshot: { id: SNAPSHOT, version: 1, sha256: 'a'.repeat(64), has_cover_letter: true, created_at: '2026-12-23T08:04:00Z' },
  form_url: 'https://jobs.example.test/apply/1',
  questions: [q('q1', PERMIT, 'Ja', 'verified_answer'), q('q2', WHY, 'Because of the sent product', 'model_draft')],
  consents: [
    { consent_id: 'c1', text: 'I agree to the processing of my data', required: true, accepted: true },
    { consent_id: 'c2', text: 'Keep my profile in the talent pool', required: false, accepted: false },
  ],
  facts: [{ fact_id: 'f1', text: 'Led a team of five developers', document: 'cv', source: 'master_cv', source_ref: 'work[0]' }],
  ...over,
})
export const record = (row, over = {}) =>
  ({ ...row, reason_detail: null, confirmation_text: 'Thank you, we received it', content: content(), ...over })

export const application = (over = {}) => ({
  ...appRow(1, { status: 'submitted' }), company_id: null, resume_id: appId(71), cover_letter_id: appId(72),
  application_id: null, reason_detail: null, form_url: 'https://jobs.example.test/apply/1',
  form_source: 'career_page', form_read_status: 'done', questions: content().questions,
  consents: content().consents, facts: content().facts, open_items: [], current_snapshot: content().snapshot,
  submissions: [], ...over,
})
export const sending = (over = {}) => ({
  stopped_at: null, unattended_enabled: false, queued_count: 0, running: null,
  worker_last_seen_at: ago(5), next_submission_not_before: null, ...over,
})
export const stopped = (over = {}) => sending({ stopped_at: '2026-12-23T11:00:00Z', ...over })

// `seed`: sending, subs, records (by id), application, locked, on['METHOD path'](req, db).
// A falsy reply of `on` falls through. `locked`: the human-only calls need the PIN.
export function server(seed = {}) {
  const db = {
    sending: sending(), subs: [], records: {}, application: application(), open: !seed.locked, ...seed,
  }
  const free = (req) => req.path === STOP || req.path === '/apply/unlock'
    || (req.method === 'GET' && [SENDING, SUBMISSIONS, '/apply/applications'].includes(req.path))
  const put = (row) => { db.subs = db.subs.map((s) => (s.id === row.id ? row : s)); return ok(row) }
  const one = (id) => db.subs.find((s) => s.id === id)

  function handle(req) {
    const { method, path, body, query } = req
    if (path === '/apply/unlock') {
      if (method === 'POST') db.open = true
      return ok({ has_pin: true, unlocked_until: db.open ? '2026-12-23T12:15:00Z' : null })
    }
    if (!db.open && !free(req)) return refused(403, 'apply.pin_required')
    if (path === '/apply/applications') return ok(pageOf([appRow(1, { status: db.application.status })]))
    if (path === APPLICATION) return ok(db.application)
    if (path === SENDING) return ok(db.sending)
    if (path === STOP) { db.sending = { ...db.sending, stopped_at: ago(0), unattended_enabled: false }; return ok(db.sending) }
    if (path === RESUME) { db.sending = { ...db.sending, stopped_at: null }; return ok(db.sending) }
    if (path === SUBMISSIONS) {
      const wanted = query.get('status')?.split(',')
      return ok(pageOf(db.subs.filter((s) => !wanted || wanted.includes(s.status))))
    }
    if (path.startsWith(`${SUBMISSIONS}/`)) {
      const [, , , id, action] = path.split('/')
      const row = one(id)
      if (!row) return refused(404, 'apply.submission_not_found')
      if (!action) return ok({ ...record(row), ...db.records[id], ...row })
      if (action === 'cancel') return put({ ...row, status: 'cancelled', reason_code: 'removed_from_queue' })
      if (action === 'result') {
        return put({ ...row, status: body.received ? 'confirmed' : 'failed', reason_code: body.received ? null : 'not_received' })
      }
      if (action === 'error-mark') return put({ ...row, marked_error_at: ago(0) })
    }
    if (path === MANUAL) {
      db.application = { ...db.application, status: 'submitted', submitted_via: 'manual', submitted_at: ago(0) }
      return ok(appRow(1, db.application))
    }
    if (path === COPIES && method === 'DELETE') {
      db.application = { ...db.application, copies_purged_at: ago(0), current_snapshot: null, questions: [], consents: [], facts: [] }
      db.records = Object.fromEntries(db.subs.map((s) => [s.id, { content: null, confirmation_text: null }]))
      return ok(appRow(1, db.application))
    }
    if (path.startsWith('/apply/snapshots/')) return ok(new Blob(['%PDF-1.7'], { type: 'application/pdf' }))
    return refused(500, 'test.no_route')
  }

  const api = fakeApi((req) => seed.on?.[`${req.method} ${req.path}`]?.(req, db) || handle(req))
  const posts = (path) => api.calls('POST', path)
  const writes = () => api.sent.filter((c) => c.method !== 'GET' && c.path !== '/apply/unlock')
  return { ...api, db, posts, writes }
}

export async function open(seed) {
  const s = server(seed)
  const utils = await renderApply()
  return { ...s, ...utils }
}

// call in beforeEach: the clock is at NOW, and the timers still run by themselves
export function fakeClock() {
  localStorage.clear()
  sessionStorage.clear()
  vi.useFakeTimers({ shouldAdvanceTime: true })
  vi.setSystemTime(NOW)
}
export async function tick(seconds) {
  await act(() => vi.advanceTimersByTimeAsync(seconds * 1000))
  await settle()
}

function region(name, label) {
  const found = screen.queryByRole('region', { name })
  if (!found) throw new Error(`not implemented: the region "${label}" is not on the screen`)
  return found
}
export const bar = () => region(/^sending$/i, 'Sending')
export const resumePart = () => region(/^resume sending$/i, 'Resume sending')
export const list = () => region(/^submissions$/i, 'Submissions')
export const recordPart = () => region(/^submission record$/i, 'Submission record')
export const handoff = () => region(/^handoff$/i, 'Handoff')
export const noRegion = (name) => screen.queryByRole('region', { name })

export const button = (scope, name) => within(scope).getByRole('button', { name })
export const maybeButton = (scope, name) => within(scope).queryByRole('button', { name })
export const press = (scope, name) => click(button(scope, name))
export function itemOf(scope, text) {
  const found = within(scope).queryAllByRole('listitem').find((li) => li.textContent.includes(text))
  if (!found) throw new Error(`no listitem has the text "${text}"`)
  return found
}
export const openRecord = async (n = 1) => {
  await press(itemOf(list(), `Sent role ${n}`), /record/i)
  return recordPart()
}
export const openApplication = () => click(rowOf('Role number 1'))
// The button of the open dialog that is not "Cancel".
export async function confirmDialog() {
  expect(dialog(), 'a dialog asks first').toBeTruthy()
  const yes = within(dialog()).getAllByRole('button').filter((b) => !/cancel|close|×/i.test(b.getAttribute('aria-label') || b.textContent))
  expect(yes).toHaveLength(1)
  await click(yes[0])
}
export const cancelDialog = () => click(within(dialog()).getByRole('button', { name: /^cancel$/i }))
export const alerts = () => screen.queryAllByRole('alert').map((a) => a.textContent).join(' | ')
export const unnamed = (container) => [...container.querySelectorAll('button, input, textarea, select, a[href], [role="button"], [role="checkbox"]')]
  .filter((el) => !(el.getAttribute('aria-label') || el.textContent.trim() || el.labels?.length
    || el.getAttribute('aria-labelledby') || el.getAttribute('title')))
  .map((el) => el.outerHTML.slice(0, 80))
