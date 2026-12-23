// The review of one Application (T32), on top of applyHarness.jsx. Contract: openapi.yaml
// `getApplication` and the calls that change or approve an Application.
//
// The tests use these accessible names:
//   the review is a region "Application review";
//   each question, fact and consent is a group with its own text in the name;
//   question: a text box, or a choice with "answer" in its name (options); a "Country" box
//     when the answer needs a country and the form names none; buttons "Save for this
//     Application", "Save as Verified Answer", "Confirm this answer";
//   fact: buttons "Confirm …" and "Remove …"; consent: a checkbox;
//   what stops Approval: an element with "before approval" in its name;
//   buttons "Approve", "Open CV", "Open cover letter", "Withdraw", "Prepare again";
//   dialogs: "It is another company", "It is another role", "Cancel"; for the current
//     employer a box "Current employer", "Save employer" and "I have no current employer".
import { screen, within, fireEvent } from '@testing-library/react'
import { expect } from 'vitest'
import api from '../api'
import { appId, appRow, pageOf, ok, fakeApi, renderApply, rowOf, click, dialog, settle } from './applyHarness'

export const DETAIL = `/apply/applications/${appId(1)}`
export const APPROVAL = `${DETAIL}/approval`
export const answerPath = (q) => `${DETAIL}/questions/${q}/answer`
export const factPath = (f) => `${DETAIL}/facts/${f}/confirmation`
export const SNAPSHOT = appId(60)
export const documentPath = (name) => `/apply/snapshots/${SNAPSHOT}/documents/${name}`
export const SHA_1 = 'a'.repeat(64)
export const SHA_2 = 'b'.repeat(64)

export const PERMIT = 'Haben Sie eine Arbeitserlaubnis für Deutschland?'
export const WHY = 'Why do you want to work here?'
export const SALARY = 'What is your expected salary?'
export const REQUIRED_CONSENT = 'I agree that Example GmbH processes my personal data for this application. '
  + 'It keeps the data for six months after the end of the procedure and then deletes all of it.'
export const TALENT_CONSENT = 'Keep my profile in the talent pool'
export const FACT = 'Led a team of five developers'
export const UNSOURCED = 'Holds a Scrum Master certificate'

export const question = (id, text, over = {}) => ({
  question_id: id, text, required: true, options: [], kind: 'other', country: null,
  value: null, source: null, verified_answer_id: null, ...over,
})
export const permit = (over = {}) => question('q1', PERMIT, {
  options: ['Ja', 'Nein'], kind: 'work_permit', country: 'DE', value: 'Ja', source: 'verified_answer',
  verified_answer_id: appId(50), ...over,
})
export const openAnswer = (value = 'Draft text of the model', over = {}) =>
  question('q2', WHY, { required: false, value, source: 'model_draft', ...over })
export const fact = (id, text, over = {}) =>
  ({ fact_id: id, text, document: 'cv', source: 'master_cv', source_ref: 'work[0].highlights[0]', ...over })
export const unsourced = () => fact('f2', UNSOURCED, { source: null, source_ref: null })
export const openItem = (kind, ref, suggested = null) => ({ kind, ref_id: ref, suggested_answer: suggested })
export const verified = (over = {}) => ({
  id: appId(50), kind: 'salary', country: null, value: '70000 EUR', origin: 'job_seeker',
  confirmed_at: '2026-09-01T08:00:00Z', expires_at: null, phrasings: [],
  created_at: '2026-09-01T08:00:00Z', updated_at: '2026-09-01T08:00:00Z', ...over,
})
export const snapshot = (sha = SHA_1, over = {}) =>
  ({ id: SNAPSHOT, version: 1, sha256: sha, has_cover_letter: true, created_at: '2026-12-23T08:04:00Z', ...over })

export const detail = (over = {}, n = 1) => ({
  ...appRow(n), company_id: null, resume_id: appId(71), cover_letter_id: appId(72), application_id: null,
  reason_detail: null, form_url: 'https://jobs.example.test/apply/1', form_source: 'career_page',
  form_read_status: 'done',
  questions: [permit(), openAnswer()],
  consents: [
    { consent_id: 'c1', text: REQUIRED_CONSENT, required: true, accepted: true },
    { consent_id: 'c2', text: TALENT_CONSENT, required: false, accepted: false },
  ],
  facts: [fact('f1', FACT)], open_items: [], current_snapshot: snapshot(), submissions: [], ...over,
})

export const submission = () => ({
  id: appId(30), package_id: appId(1), company: 'Example GmbH', title: 'Role number 1', mode: 'approval',
  status: 'queued', attempt: 0, reason_code: null, approved_at: '2026-12-23T09:00:00Z',
  approval_expires_at: '2026-12-26T09:00:00Z', created_at: '2026-12-23T09:00:00Z', started_at: null,
  clicked_at: null, finished_at: null, resolved_at: null, marked_error_at: null,
})
export const queued = () => ({ status: 202, data: submission() })

// `on['METHOD path'](req, state)` replaces one answer. `state.detail` is the server data.
export async function openReview(over = {}, on = {}) {
  const state = { detail: detail(over) }
  const server = fakeApi((req) => {
    const own = on[`${req.method} ${req.path}`]
    const answer = own && own(req, state)
    if (answer) return answer
    if (req.path === '/apply/applications') return ok(pageOf([appRow(1), appRow(2)]))
    if (req.path === '/apply/unlock') return ok({ has_pin: true, unlocked_until: null })
    if (req.path === DETAIL) return ok(state.detail)
    if (req.path === `/apply/applications/${appId(2)}`) return ok(detail({ questions: [openAnswer('Second draft')] }, 2))
    return { status: 500, data: { code: 'test.no_route', message: `no route ${req.method} ${req.path}` } }
  })
  // the headers and the response type of each call
  const configs = []
  const adapter = api.defaults.adapter
  api.defaults.adapter = (config) => { configs.push(config); return adapter(config) }
  const keys = () => configs.filter((c) => c.url.endsWith('/approval')).map((c) => c.headers['Idempotency-Key'])
  const utils = await renderApply()
  await click(rowOf('Role number 1'))
  return { ...utils, server, state, configs, keys }
}

export const review = () => {
  const found = screen.queryByRole('region', { name: /application review/i })
  if (!found) throw new Error('not implemented: the region "Application review" does not show the Application')
  return found
}
export const inReview = () => within(review())
export const group = (name) => inReview().getByRole('group', { name: (n) => n.includes(name) })
export const textbox = (name) => inReview().getByRole('textbox', { name: (n) => n.includes(name) })
export const button = (name, scope = inReview()) => scope.getByRole('button', { name })
export const approveButton = () => inReview().queryByRole('button', { name: /^approve/i })
export const approve = () => click(button(/^approve/i))
export const type = async (el, value) => { fireEvent.change(el, { target: { value } }); await settle() }
export const isChecked = (el) => (el.tagName === 'INPUT' ? el.checked : el.getAttribute('aria-checked') === 'true')
export const isDisabled = (el) => el.disabled || el.getAttribute('aria-disabled') === 'true'
export const alerts = () => screen.queryAllByRole('alert').map((a) => a.textContent).join(' | ')
export const blockers = () => inReview().queryAllByLabelText(/before approval/i).map((e) => e.textContent).join(' | ')
// The text of an element without its controls, so that a button name does not count.
export function plainText(el) {
  const copy = el.cloneNode(true)
  copy.querySelectorAll('button, [role="button"], input, textarea, select, label').forEach((c) => c.remove())
  return copy.textContent
}
export const inDialog = () => {
  expect(dialog(), 'a dialog is open').toBeTruthy()
  return within(dialog())
}
export async function choose(scope, control, option) {
  const el = scope.getByLabelText(control)
  if (el.tagName === 'SELECT') {
    const found = [...el.options].find((o) => option.test(o.textContent))
    fireEvent.change(el, { target: { value: found.value } })
    return settle()
  }
  await click(el)
  return click(screen.getByRole('option', { name: option }))
}
