// Calls of the automatic application (contracts/openapi.yaml), on top of api.js:
// the headers, the account binding and the auth events come from there.
import api from './api'

const body = (request) => request.then((r) => r.data)

export const listApplications = ({ status, after } = {}) =>
  body(api.get('/apply/applications', { params: { status: status || undefined, after: after || undefined } }))
export const getApplication = (id) => body(api.get(`/apply/applications/${encodeURIComponent(id)}`))
export const unlockWithPin = (pin) => body(api.post('/apply/unlock', { pin }))

export const errorCode = (error) => error?.response?.data?.code || ''

const ERROR_TEXT = {
  'apply.pin_required': 'This action still needs the PIN. Try it again.',
  'apply.human_only': 'Only a person in the dashboard can do this.',
  'apply.application_not_found': 'This Application was not found.',
}
// The server writes its messages for the contract; the dashboard shows its own text.
export const errorText = (error, fallback) => ERROR_TEXT[errorCode(error)] || fallback
