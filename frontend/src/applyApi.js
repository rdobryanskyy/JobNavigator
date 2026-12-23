// Calls of the automatic application (contracts/openapi.yaml), on top of api.js:
// the headers, the account binding and the auth events come from there.
import api from './api'

const body = (request) => request.then((r) => r.data)

export const listApplications = ({ status, after } = {}) =>
  body(api.get('/apply/applications', { params: { status: status || undefined, after: after || undefined } }))
export const getApplication = (id) => body(api.get(`/apply/applications/${encodeURIComponent(id)}`))
export const unlockWithPin = (pin) => body(api.post('/apply/unlock', { pin }))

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
}
// The server writes its messages for the contract; the dashboard shows its own text.
export const errorText = (error, fallback) => ERROR_TEXT[errorCode(error)] || fallback
