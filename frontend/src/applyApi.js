// Calls of the automatic application (contracts/openapi.yaml), on top of api.js:
// the headers, the account binding and the auth events come from there.
import api from './api'

const body = (request) => request.then((r) => r.data)

export const listApplications = ({ status, after } = {}) =>
  body(api.get('/apply/applications', { params: { status: status || undefined, after: after || undefined } }))
export const getApplication = (id) => body(api.get(`/apply/applications/${encodeURIComponent(id)}`))
export const unlockWithPin = (pin) => body(api.post('/apply/unlock', { pin }))

// The review of one Application (T32). The Approval and the new preparation take an
// Idempotency-Key, so their callers post the path themselves.
export const applicationPath = (id) => `/apply/applications/${encodeURIComponent(id)}`
const part = (id, group, item, action) =>
  `${applicationPath(id)}/${group}/${encodeURIComponent(item)}/${action}`
// the reply is a summary: the caller loads the Application again
export const updateDraft = (id, edits) => api.patch(applicationPath(id), edits).then(() => null)
export const answerQuestion = (id, question, answer) =>
  body(api.post(part(id, 'questions', question, 'answer'), answer))
export const confirmFact = (id, fact, text) =>
  body(api.post(part(id, 'facts', fact, 'confirmation'), { text }))
export const withdrawApplication = (id) => body(api.post(`${applicationPath(id)}/withdraw`))

// With `responseType: 'blob'`, the body of an error is a Blob also. Read its code.
async function readBlobError(error) {
  const data = error?.response?.data
  if (data instanceof Blob) {
    const text = await new Promise((resolve) => {
      const reader = new FileReader()
      reader.onloadend = () => resolve(reader.result)
      reader.readAsText(data)
    })
    try { error.response.data = JSON.parse(text) } catch { /* not JSON: no code */ }
  }
  throw error
}
export const getSnapshotDocument = (snapshot, name) => body(api.get(
  `/apply/snapshots/${encodeURIComponent(snapshot)}/documents/${name}`, { responseType: 'blob' },
)).catch(readBlobError)
// The document itself, for an Application without a copy. `kind`: resumes | cover-letters.
export const getDocument = (kind, id) => body(api.get(
  `/${kind}/${encodeURIComponent(id)}/pdf`, { responseType: 'blob' },
)).catch(readBlobError)

// Apply settings (T34). The Blocklist, the answers and each confirmation need the PIN.
const page = (path) => (after) => body(api.get(path, { params: { after: after || undefined } }))
const at = (path, id) => `${path}/${encodeURIComponent(id)}`
const confirmAt = (path) => (id, contentHash) =>
  body(api.post(`${at(path, id)}/confirmation`, { content_hash: contentHash }))

export const listBlocklist = page('/apply/blocklist')
export const addBlocklistEntry = (entry) => body(api.post('/apply/blocklist', entry))
export const removeBlocklistEntry = (id) => body(api.delete(at('/apply/blocklist', id)))
export const setCurrentEmployer = (employer) => body(api.put('/apply/current-employer', employer))
export const listAnswers = page('/apply/verified-answers')
export const addAnswer = (answer) => body(api.post('/apply/verified-answers', answer))
export const changeAnswer = (id, value) => body(api.patch(at('/apply/verified-answers', id), { value }))
export const removeAnswer = (id) => body(api.delete(at('/apply/verified-answers', id)))
export const listMasterCvs = page('/apply/master-cvs')
export const confirmMasterCv = confirmAt('/apply/master-cvs')
export const listApplyCompanies = page('/apply/companies')
export const confirmApplyCompany = confirmAt('/apply/companies')

export const errorCode = (error) => error?.response?.data?.code || ''

const ERROR_TEXT = {
  'apply.pin_required': 'This action still needs the PIN. Try it again.',
  'apply.human_only': 'Only a person in the dashboard can do this.',
  'apply.application_not_found': 'This Application was not found.',
  'apply.blocklist_duplicate': 'This company is already on the Blocklist.',
  'apply.answer_exists': 'This answer exists already. Change it in the list.',
  'apply.content_changed': 'The data changed and was loaded again. Examine it before you confirm.',
  'apply.invalid_value': 'A value is missing or not valid.',
  'apply.invalid_state': 'The state of the Application does not allow this action.',
  'apply.copy_failed': 'The system could not make the PDF files. Nothing was saved. Try again.',
  'apply.verified_answer_required': 'This answer must be a Verified Answer.',
  'apply.country_mismatch': 'This answer is for another country.',
  'apply.question_not_found': 'This question was not found.',
  'apply.answer_not_found': 'This Verified Answer was not found.',
  'apply.fact_not_found': 'This fact was not found.',
  'apply.fact_changed': 'The text of the fact changed. Examine it again.',
  'apply.document_not_found': 'This document was not found.',
  'apply.submission_not_found': 'This Submission was not found.',
  'apply.submission_active': 'A Submission is in the queue or runs now. Wait until it ends.',
}
// The server writes its messages for the contract; the dashboard shows its own text.
export const errorText = (error, fallback) => ERROR_TEXT[errorCode(error)] || fallback

// Unattended Mode (T35). A read needs no PIN, each change needs it.
export const getUnattended = () => body(api.get('/apply/unattended'))
export const enableUnattended = (limits) => body(api.put('/apply/unattended', limits))
export const updateSendLimits = (changes) => body(api.patch('/apply/unattended', changes))
export const disableUnattended = () => body(api.delete('/apply/unattended'))

export const LIMIT_NAME = { min_score: 'minimum score', daily_limit: 'daily limit' }
export const rangeText = (field, minimum, maximum) =>
  `The ${LIMIT_NAME[field]} must be a whole number from ${minimum} to ${maximum}.`

const UNATTENDED_TEXT = {
  'apply.trial_run_incomplete': ({ remaining }) =>
    `The Trial Run is not complete. Confirmed Submissions that remain: ${remaining}.`,
  'apply.sending_stopped': () => 'Sending is stopped. Resume sending first.',
  'apply.master_cv_not_confirmed': () => 'Confirm a Master CV under Trusted sources first.',
  'apply.no_allowed_ats': () => 'Select one or more recruitment systems.',
  'apply.ats_not_supported': ({ ats }) => `These systems are not supported: ${ats.join(', ')}.`,
  'apply.out_of_range': ({ field, minimum, maximum }) => rangeText(field, minimum, maximum),
}
export const unattendedErrorText = (error) =>
  UNATTENDED_TEXT[errorCode(error)]?.(error.response.data.details || {})
  || errorText(error, 'The change was not saved. Try again.')

// The queue, the stop, the record and the Handoff (T33).
// `Stop all` needs no PIN. The time limit makes a silent server an error with a retry.
const STOP_TIMEOUT_MS = 15000
const submissionPath = (id) => at('/apply/submissions', id)

export const listSubmissions = ({ status, after } = {}) =>
  body(api.get('/apply/submissions', { params: { status: status || undefined, after: after || undefined } }))
export const getSubmission = (id) => body(api.get(submissionPath(id)))
export const cancelSubmission = (id) => body(api.post(`${submissionPath(id)}/cancel`))
export const resolveSubmissionResult = (id, received) =>
  body(api.post(`${submissionPath(id)}/result`, { received }))
export const markSubmissionError = (id) => body(api.post(`${submissionPath(id)}/error-mark`))
export const getSendingState = () => body(api.get('/apply/sending'))
export const stopSending = () => body(api.post('/apply/sending/stop', null, { timeout: STOP_TIMEOUT_MS }))
export const resumeSending = () => body(api.post('/apply/sending/resume'))
export const markSubmittedManually = (id) => body(api.post(`${applicationPath(id)}/manual-submission`, {}))
export const deleteApplicationCopies = (id) => body(api.delete(`${applicationPath(id)}/copies`))
