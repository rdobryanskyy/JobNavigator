// Harness of the Apply settings tests (T34): a fake server with the replies of
// routes_apply_settings.py, on top of applyHarness.jsx.
//
// The accessible names that the tests use:
//   route /apply/settings, and a link to it on the Auto Apply screen;
//   one region per part: "Blocklist", "Verified Answers", "Trusted sources";
//   one listitem per entry, answer, CV and company;
//   Blocklist: fields "Current employer", "Related companies" (one per line),
//     "Company name", Select "Kind"; buttons "Save employer",
//     "I have no current employer", "Add company", "Remove";
//   Answers: Select "Kind", fields "Country", "Answer", "New value"; buttons
//     "Add answer", "Change", "Save", "Confirm again", "Remove";
//   Sources: button "Confirm"; each list has "Load more".
import React from 'react'
import { render, fireEvent, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { pageOf, ok, refused, fakeApi, settle, click } from './applyHarness'

export const BLOCKLIST = '/apply/blocklist'
export const EMPLOYER = '/apply/current-employer'
export const ANSWERS = '/apply/verified-answers'
export const CVS = '/apply/master-cvs'
export const COMPANIES = '/apply/companies'
export const UNLOCK = '/apply/unlock'
export const PIN = '4821'

const AT = '2026-11-05T12:00:00+00:00'
export const hash = (c) => c.repeat(64)
export const entry = (id, name, kind = 'other') => ({ id, name, kind, created_at: AT })
export const answer = (id, over = {}) => ({
  id, kind: 'work_permit', country: 'DE', value: 'yes', origin: 'job_seeker', confirmed_at: AT,
  expires_at: null, phrasings: [], created_at: AT, updated_at: AT, ...over,
})
export const cv = (id, name, over = {}) =>
  ({ resume_id: id, name, content_hash: hash('a'), confirmed: false, confirmed_at: null, ...over })
export const company = (id, name, over = {}) => ({
  company_id: id, name, scrape_urls: [`https://${id}.example.test/jobs`], content_hash: hash('b'),
  confirmed: false, confirmed_at: null, ...over,
})

// `seed` fills the lists. `seed.locked` makes the human-only requests need the PIN.
// `on['GET /path']` replaces one reply; a falsy result falls through.
export function server(seed = {}, on = {}) {
  const db = {
    blocklist: [], answers: [], cvs: [], companies: [], noEmployerAt: null, open: !seed.locked, ...seed,
  }
  let made = 0
  const nextId = () => `new-${++made}`
  const humanOnly = (req) =>
    req.path.startsWith(BLOCKLIST) || req.path === EMPLOYER || req.path.startsWith(ANSWERS)
    || req.path.endsWith('/confirmation')

  const confirmRow = (rows, key, id, sent, exclusive) => {
    const found = rows.find((r) => r[key] === id)
    if (!found) return { reply: refused(404, 'not_found'), rows }
    if (found.content_hash !== sent) return { reply: refused(409, 'apply.content_changed'), rows }
    const done = { ...found, confirmed: true, confirmed_at: AT }
    const rest = (r) => (exclusive ? { ...r, confirmed: false, confirmed_at: null } : r)
    return { reply: ok(done), rows: rows.map((r) => (r === found ? done : rest(r))) }
  }

  function handle(req) {
    const { method, path, body } = req
    const id = path.split('/')[3]
    if (path === UNLOCK) {
      if (method === 'POST') db.open = true
      return ok({ has_pin: true, unlocked_until: db.open ? '2026-12-23T10:15:00Z' : null })
    }
    if (!db.open && humanOnly(req)) return refused(403, 'apply.pin_required')
    if (method === 'GET') {
      if (path === BLOCKLIST) {
        return ok({ ...pageOf(db.blocklist), no_current_employer_confirmed_at: db.noEmployerAt })
      }
      if (path === ANSWERS) return ok(pageOf(db.answers))
      if (path === CVS) return ok(pageOf(db.cvs))
      if (path === COMPANIES) return ok(pageOf(db.companies))
    }
    if (method === 'POST' && path === BLOCKLIST) {
      const row = entry(nextId(), body.name, body.kind)
      db.blocklist = [...db.blocklist, row]
      return { status: 201, data: row }
    }
    if (method === 'DELETE' && path.startsWith(BLOCKLIST)) {
      db.blocklist = db.blocklist.filter((e) => e.id !== id)
      return { status: 204, data: '' }
    }
    if (method === 'PUT' && path === EMPLOYER) return setEmployer(body)
    if (method === 'POST' && path === ANSWERS) {
      const row = answer(nextId(), { kind: body.kind, country: body.country || null, value: body.value })
      db.answers = [...db.answers, row]
      return { status: 201, data: row }
    }
    if (path.startsWith(`${ANSWERS}/`)) return changeAnswer(method, id, body)
    if (method === 'POST' && path.endsWith('/confirmation')) {
      const isCv = path.startsWith(CVS)
      const list = isCv ? 'cvs' : 'companies'
      const { reply, rows } = confirmRow(db[list], isCv ? 'resume_id' : 'company_id', id, body.content_hash, isCv)
      db[list] = rows
      return reply
    }
    return ok([])   // the other screens of the app expect a list
  }

  function setEmployer(body) {
    const others = db.blocklist.filter((e) => e.kind !== 'current_employer')
    if (body.no_current_employer) {
      db.blocklist = others
      db.noEmployerAt = AT
    } else {
      const related = (body.related || []).map((name) => entry(nextId(), name, 'related'))
      db.blocklist = [...others, entry(nextId(), body.name, 'current_employer'), ...related]
      db.noEmployerAt = null
    }
    return ok({
      current_employer: db.blocklist.find((e) => e.kind === 'current_employer') || null,
      related: db.blocklist.filter((e) => e.kind === 'related'),
      no_current_employer_confirmed_at: db.noEmployerAt,
    })
  }

  function changeAnswer(method, id, body) {
    const found = db.answers.find((a) => a.id === id)
    if (!found) return refused(404, 'apply.answer_not_found')
    const changed = method === 'PATCH'
      ? { ...found, value: body.value, confirmed_at: AT, expires_at: found.expires_at && '2099-01-01T12:00:00+00:00' }
      : null
    db.answers = changed
      ? db.answers.map((a) => (a.id === id ? changed : a))
      : db.answers.filter((a) => a.id !== id)
    const cancels = method === 'DELETE' || body.value !== found.value
    return ok({ answer: changed, cancelled_submission_ids: cancels ? db.cancels || [] : [] })
  }

  const api = fakeApi((req) => {
    const own = on[`${req.method} ${req.path}`]
    return (own && own(req, db)) || handle(req)
  })
  const writes = () => api.sent.filter((c) => c.method !== 'GET' && !c.path.startsWith('/auth/') && c.path !== UNLOCK)
  return { ...api, db, writes }
}

const screens = import.meta.glob('../screens/ApplySettings.jsx')

export async function renderSettings() {
  const load = screens['../screens/ApplySettings.jsx']
  if (!load) throw new Error('not implemented: frontend/src/screens/ApplySettings.jsx (the screen does not exist)')
  const { default: ApplySettings } = await load()
  const utils = render(<MemoryRouter initialEntries={['/apply/settings']}><ApplySettings /></MemoryRouter>)
  await settle()
  return utils
}

export const blocklistPart = () => screen.getByRole('region', { name: /blocklist/i })
export const answersPart = () => screen.getByRole('region', { name: /verified answers/i })
export const sourcesPart = () => screen.getByRole('region', { name: /sources/i })

export const itemsOf = (part, text) =>
  within(part).queryAllByRole('listitem').filter((el) => el.textContent.includes(text))
export function item(part, text) {
  const found = itemsOf(part, text)
  if (found.length !== 1) throw new Error(`expected one listitem with "${text}", found ${found.length}`)
  return found[0]
}
export const button = (part, name) => within(part).getByRole('button', { name })
export const press = (part, name) => click(button(part, name))
export const field = (part, name) => within(part).getByLabelText(name)
export const type = (part, name, value) => fireEvent.change(field(part, name), { target: { value } })
export async function pick(part, label, option) {
  await click(field(part, label))
  await click(screen.getByRole('option', { name: option }))
}
export const isConfirmed = (el) => /confirmed/i.test(el.textContent) && !/not confirmed/i.test(el.textContent)
export const pageText = () => document.body.textContent
