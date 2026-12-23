// T36 · The ways into an Application from Jobs, Companies and Persona
// (AC-01, AC-11, AC-32, AC-36, AC-37). Contract: openapi.yaml `createApplication`,
// `listApplications`, `prepareApplicationAgain` and the company confirmation.
//
// The component: components/apply/PrepareButton.jsx, default export, prop `job`.
// The accessible names that the tests use:
//   buttons "Prepare application" and "Prepare again";
//   fields "Link to the form" and "Employer" (for a vacancy of a job board; they can
//     show at once, or after "Prepare application");
//   an error has role="alert";
//   the way to the Application: a move to /apply…, or a link to /apply… with
//     "application" in its name;
//   Companies: "Confirmed" / "Not confirmed" and the button "Confirm …" (on the row
//     or in the drawer);
//   Persona: a link with "Verified Answers" in its name to /apply/settings.
import React from 'react'
import { render, screen, cleanup, fireEvent, act } from '@testing-library/react'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { AxiosError } from 'axios'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import api from '../api'
import {
  appId, appRow, pageOf, ok, refused, deferred, fakeApi, settle, click, dialog, typePin,
} from './applyHarness'

const APPLICATIONS = '/apply/applications'
const COMPANIES = '/apply/companies'
const prepareOf = (n) => `${APPLICATIONS}/${appId(n)}/prepare`
const PASTED = 'https://jobs.example.test/apply/7'
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

const vacancy = (n, over = {}) => ({
  id: appId(900 + n), title: `Vacancy number ${n}`, company: 'Example GmbH', source: 'direct', link_kind: 'direct',
  url: `https://jobs.example.test/apply/${n}`, apply_url: null, status: 'new', saved: false,
  discovered_at: '2026-12-22T08:00:00Z', description: '', cv_scores: {}, ...over,
})
const CAREER = vacancy(1)
const BOARD = vacancy(2, {
  source: 'stepstone', link_kind: 'board', url: 'https://www.stepstone.de/stellenangebote--x.html',
})
// The row of the Application of a vacancy
const applicationOf = (job, n, over = {}) => appRow(n, { job_id: job.id, title: job.title, ...over })
const created = (job, over = {}) => ({ status: 202, data: applicationOf(job, 50, { status: 'preparing', ...over }) })
const networkError = () => { throw new AxiosError('Network Error', 'ERR_NETWORK') }

// `on['METHOD /path'](req)` replaces one reply. `rows` are the Applications of the account.
function server(on = {}, rows = []) {
  const fake = fakeApi((req) => {
    const own = on[`${req.method} ${req.path}`]
    if (own) return own(req)
    if (req.path === APPLICATIONS && req.method === 'GET') return ok(pageOf(rows))
    return ok([])
  })
  // fakeApi does not keep the Idempotency-Key header
  const inner = api.defaults.adapter
  const keys = []
  api.defaults.adapter = (config) => {
    if (config.headers['Idempotency-Key']) keys.push(String(config.headers['Idempotency-Key']))
    return inner(config)
  }
  return { ...fake, keys, posts: () => fake.sent.filter((c) => c.method === 'POST' && c.path.startsWith(APPLICATIONS)) }
}

const components = import.meta.glob('../components/apply/PrepareButton.jsx')
let location = null
function Probe() {
  location = useLocation()
  return null
}

async function renderEntry(job) {
  const load = components['../components/apply/PrepareButton.jsx']
  if (!load) throw new Error('not implemented: frontend/src/components/apply/PrepareButton.jsx does not exist')
  const { default: PrepareButton } = await load()
  const utils = render(<MemoryRouter initialEntries={['/feed']}><PrepareButton job={job} /><Probe /></MemoryRouter>)
  await settle()
  return utils
}

const PREPARE = /^prepare( the)?( application)?$/i
const AGAIN = /prepare( the)?( application)? again/i
const prepareButton = () => screen.getByRole('button', { name: PREPARE })
const againButton = () => screen.getByRole('button', { name: AGAIN })
const linkField = () => screen.queryByLabelText(/link to the (application |employer )?form/i)
const employerField = () => screen.queryByLabelText(/^employer( name)?$/i)
const type = (el, value) => fireEvent.change(el, { target: { value } })
const applicationLink = () => screen.queryAllByRole('link', { name: /application/i })
  .find((a) => /^\/apply(?!\/settings)/.test(a.getAttribute('href'))) || null
const atApplication = () => /^\/apply(?!\/settings)/.test(location.pathname) || !!applicationLink()
const alertText = () => screen.queryAllByRole('alert').map((el) => el.textContent).join(' ')

// The fields of a job board vacancy, open
async function openFields(s) {
  if (!linkField()) await click(prepareButton())
  expect(s.posts(), 'the fields must show before a request').toEqual([])
  expect(linkField(), 'no field "Link to the form"').toBeTruthy()
  expect(employerField(), 'no field "Employer"').toBeTruthy()
}
async function fill(link = PASTED, employer = 'Initrode GmbH') {
  type(linkField(), link)
  type(employerField(), employer)
}

beforeEach(() => { localStorage.clear(); sessionStorage.clear(); location = null })
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('PrepareButton · a vacancy with its own form (AC-01)', () => {
  it.each([
    ['a career page', CAREER],
    ['an import with a link to an employer', vacancy(3, { source: 'manual' })],
  ])('%s: one click starts the preparation and leads to the Application', async (_, job) => {
    const s = server({ [`POST ${APPLICATIONS}`]: () => created(job) })
    await renderEntry(job)
    expect(linkField()).toBeNull()
    expect(employerField()).toBeNull()

    await click(prepareButton())

    expect(s.posts().map((c) => c.body)).toEqual([{ job_id: job.id }])
    expect(s.keys).toHaveLength(1)
    expect(s.keys[0]).toMatch(UUID)
    expect(atApplication(), 'no way to the Application').toBe(true)
  })

  it('200 (the Application exists already) leads to the Application also', async () => {
    server({ [`POST ${APPLICATIONS}`]: () => ok(applicationOf(CAREER, 50)) })
    await renderEntry(CAREER)
    await click(prepareButton())
    expect(atApplication(), 'no way to the Application').toBe(true)
    expect(alertText()).toBe('')
  })
})

describe('PrepareButton · a vacancy of a job board (AC-11, AC-37)', () => {
  it('asks for the link and the employer, and sends the two', async () => {
    const s = server({ [`POST ${APPLICATIONS}`]: () => created(BOARD) })
    await renderEntry(BOARD)
    await openFields(s)
    await fill()

    await click(prepareButton())

    expect(s.posts().map((c) => c.body)).toEqual([{ job_id: BOARD.id, form_url: PASTED, company: 'Initrode GmbH' }])
    expect(atApplication()).toBe(true)
  })

  it('without a link it says that the result is a Handoff, and sends no form_url', async () => {
    const s = server({
      [`POST ${APPLICATIONS}`]: () => created(BOARD, { status: 'handoff', reason_code: 'channel_unsupported' }),
    })
    await renderEntry(BOARD)
    await openFields(s)
    expect(document.body.textContent).toMatch(/hand ?off|apply (yourself|by hand)/i)
    type(linkField(), '')

    await click(prepareButton())

    expect(s.posts()).toHaveLength(1)
    const { body } = s.posts()[0]
    expect(body.job_id).toBe(BOARD.id)
    expect(body).not.toHaveProperty('form_url')
    if ('company' in body) expect(body.company).toBeTruthy()
    expect(atApplication()).toBe(true)
  })

  it('a board vacancy with an employer link still asks for the link: the server does not use that link', async () => {
    const job = vacancy(4, {
      source: 'linkedin', link_kind: 'direct', url: 'https://www.linkedin.com/jobs/view/4',
      apply_url: 'https://jobs.example.test/apply/4',
    })
    const s = server()
    await renderEntry(job)
    await openFields(s)
  })

  it('a link without an employer is not prepared, and the text names the employer', async () => {
    const s = server({
      [`POST ${APPLICATIONS}`]: (req) => (req.body.form_url && !req.body.company
        ? refused(422, 'apply.invalid_value', { details: { field: 'company' } }) : created(BOARD)),
    })
    await renderEntry(BOARD)
    await openFields(s)
    await fill(PASTED, '')

    await click(prepareButton())

    // the link is not dropped without a word to make a Handoff
    expect(s.posts().filter((c) => c.body.form_url !== PASTED)).toEqual([])
    expect(alertText()).toMatch(/employer/i)
    expect(atApplication()).toBe(false)
  })

  it('the fields and the button are native controls that the keyboard reaches', async () => {
    const s = server()
    await renderEntry(BOARD)
    await openFields(s)
    for (const el of [linkField(), employerField(), prepareButton()]) {
      expect(['INPUT', 'BUTTON']).toContain(el.tagName)
      expect(el.getAttribute('tabindex')).not.toBe('-1')
    }
  })
})

describe('PrepareButton · errors', () => {
  const submit = async (code, status, extra) => {
    const s = server({ [`POST ${APPLICATIONS}`]: () => refused(status, code, extra) })
    await renderEntry(BOARD)
    await openFields(s)
    await fill()
    await click(prepareButton())
    expect(s.posts()).toHaveLength(1)
    expect(atApplication()).toBe(false)
    expect(alertText(), 'the dashboard shows its own text').not.toContain('server text')
    return s
  }

  it('apply.form_url_not_allowed: names the job board problem and keeps the values', async () => {
    await submit('apply.form_url_not_allowed', 422)
    expect(alertText()).toMatch(/job board|public/i)
    expect(linkField().value).toBe(PASTED)
    expect(employerField().value).toBe('Initrode GmbH')
  })

  it('apply.master_cv_not_confirmed: links to the place that confirms the Master CV', async () => {
    await submit('apply.master_cv_not_confirmed', 409)
    expect(alertText()).toMatch(/master cv/i)
    expect(document.querySelector('a[href^="/apply/settings"]'), 'no link to /apply/settings').toBeTruthy()
  })

  it('apply.already_applied: says that an application exists', async () => {
    await submit('apply.already_applied', 409)
    expect(alertText()).toMatch(/already/i)
  })

  it('apply.invalid_value: says that a value is missing or not valid', async () => {
    await submit('apply.invalid_value', 422, { details: { field: 'company' } })
    expect(alertText()).toMatch(/employer|missing|not valid/i)
  })

  it('an unknown error shows a text, and the action can run again', async () => {
    let fail = true
    const s = server({ [`POST ${APPLICATIONS}`]: () => (fail ? { status: 503, data: { detail: 'busy' } } : created(CAREER)) })
    await renderEntry(CAREER)
    await click(prepareButton())
    expect(alertText()).not.toBe('')
    fail = false
    await click(prepareButton())
    expect(s.posts()).toHaveLength(2)
    expect(atApplication()).toBe(true)
    expect(alertText()).toBe('')
  })
})

describe('PrepareButton · one request and one key', () => {
  it('a second click makes no second request', async () => {
    const reply = deferred()
    const s = server({ [`POST ${APPLICATIONS}`]: () => reply.promise })
    await renderEntry(CAREER)
    const button = prepareButton()
    fireEvent.click(button)
    fireEvent.click(button)
    await settle()
    await click(button)
    expect(s.posts()).toHaveLength(1)
    await act(async () => reply.resolve(created(CAREER)))
    await settle()
    expect(s.posts()).toHaveLength(1)
    expect(atApplication()).toBe(true)
  })

  it('a retry after a network error uses the same Idempotency-Key', async () => {
    let fail = true
    const s = server({ [`POST ${APPLICATIONS}`]: () => (fail ? networkError() : created(CAREER)) })
    await renderEntry(CAREER)
    await click(prepareButton())
    expect(alertText()).not.toBe('')
    fail = false
    await click(prepareButton())
    expect(s.keys).toHaveLength(2)
    expect(s.keys[0]).toMatch(UUID)
    expect(s.keys[1]).toBe(s.keys[0])
    expect(atApplication()).toBe(true)
  })

  // the server refuses one key for two different requests
  it('a changed link gets a new Idempotency-Key', async () => {
    const s = server({ [`POST ${APPLICATIONS}`]: networkError })
    await renderEntry(BOARD)
    await openFields(s)
    await fill()
    await click(prepareButton())
    type(linkField(), 'https://jobs.example.test/apply/8')
    await click(prepareButton())
    expect(s.keys).toHaveLength(2)
    expect(s.keys[1]).not.toBe(s.keys[0])
  })
})

describe('PrepareButton · the vacancy has an Application', () => {
  it('shows the way to it in place of a new one', async () => {
    const s = server({}, [applicationOf(CAREER, 1)])
    await renderEntry(CAREER)
    expect(applicationLink(), 'no link to the Application').toBeTruthy()
    expect(screen.queryByRole('button', { name: PREPARE })).toBeNull()
    expect(s.posts()).toEqual([])
  })

  it('finds it on a later page of the list', async () => {
    const s = server({
      [`GET ${APPLICATIONS}`]: (req) => ok(req.query.get('after') === 'page-2'
        ? pageOf([applicationOf(CAREER, 2)]) : pageOf([appRow(1)], 'page-2')),
    })
    await renderEntry(CAREER)
    expect(applicationLink(), 'no link to the Application').toBeTruthy()
    expect(screen.queryByRole('button', { name: PREPARE })).toBeNull()
    expect(s.posts()).toEqual([])
  })

  it('the Application of another vacancy does not count', async () => {
    server({}, [appRow(7)])   // appRow(1) is the Application of CAREER
    await renderEntry(CAREER)
    expect(applicationLink()).toBeNull()
    expect(prepareButton()).toBeTruthy()
  })

  it('a Handoff takes a link that was found later, with "Prepare again" (AC-37)', async () => {
    const row = applicationOf(BOARD, 5, { status: 'handoff', reason_code: 'channel_unsupported' })
    const s = server({ [`POST ${prepareOf(5)}`]: () => ({ status: 202, data: { ...row, status: 'preparing' } }) }, [row])
    await renderEntry(BOARD)
    expect(applicationLink()).toBeTruthy()
    if (!linkField()) await click(againButton())
    expect(s.posts()).toEqual([])
    await fill()
    await click(againButton())
    expect(s.posts().map((c) => [c.path, c.body]))
      .toEqual([[prepareOf(5), { form_url: PASTED, company: 'Initrode GmbH' }]])
    expect(s.keys[0]).toMatch(UUID)
    expect(atApplication()).toBe(true)
  })

  it.each(['ready', 'needs_input', 'withdrawn'])('"%s" can be prepared again with the form that it has', async (status) => {
    const row = applicationOf(CAREER, 5, { status })
    const s = server({ [`POST ${prepareOf(5)}`]: () => ({ status: 202, data: { ...row, status: 'preparing' } }) }, [row])
    await renderEntry(CAREER)
    await click(againButton())
    expect(s.posts().map((c) => [c.path, c.body])).toEqual([[prepareOf(5), {}]])
    expect(s.keys[0]).toMatch(UUID)
  })

  it.each(['preparing', 'approved', 'submitted', 'unconfirmed', 'closed'])('"%s" has no "Prepare again"', async (status) => {
    server({}, [applicationOf(CAREER, 5, { status })])
    await renderEntry(CAREER)
    expect(applicationLink()).toBeTruthy()
    expect(screen.queryByRole('button', { name: AGAIN })).toBeNull()
  })

  it('"Prepare again" keeps its key after a network error, and shows apply.master_cv_not_confirmed', async () => {
    let fail = true
    const s = server(
      { [`POST ${prepareOf(5)}`]: () => (fail ? networkError() : refused(409, 'apply.master_cv_not_confirmed')) },
      [applicationOf(CAREER, 5)])
    await renderEntry(CAREER)
    await click(againButton())
    fail = false
    await click(againButton())
    expect(s.keys).toHaveLength(2)
    expect(s.keys[1]).toBe(s.keys[0])
    expect(alertText()).toMatch(/master cv/i)
    expect(document.querySelector('a[href^="/apply/settings"]')).toBeTruthy()
  })
})

// ── Jobs ─────────────────────────────────────────────────────────────────────

const stubBrowser = () => {
  vi.stubGlobal('__APP_VERSION__', '3.1')
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }))
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} unobserve() {} })
  Element.prototype.scrollIntoView = () => {}
}

describe('Jobs screen · the entry follows the open vacancy', () => {
  async function renderFeed(on = {}, rows = []) {
    stubBrowser()
    const jobs = [CAREER, BOARD]
    const s = server({
      'GET /jobs': () => ok({ jobs, total: jobs.length }),
      'GET /jobs/facets': () => ok({}),
      'GET /jobs/feed-stats': () => ok({}),
      'GET /persona': () => ok({}),
      'GET /settings': () => ok({}),
      ...Object.fromEntries(jobs.map((j) => [`GET /jobs/${j.id}`, () => ok(j)])),
      ...on,
    }, rows)
    const { default: JobFeed } = await import('../screens/JobFeed')
    render(<MemoryRouter initialEntries={['/feed']}><JobFeed /><Probe /></MemoryRouter>)
    await settle()
    return s
  }
  const openJob = (job) => click(screen.getAllByText(job.title)[0])

  it('prepares the open vacancy with one click', async () => {
    const s = await renderFeed({ [`POST ${APPLICATIONS}`]: () => created(CAREER) })
    await click(prepareButton())
    expect(s.posts().map((c) => c.body)).toEqual([{ job_id: CAREER.id }])
    expect(atApplication()).toBe(true)
  })

  it('keeps no link and no error of the vacancy before', async () => {
    await renderFeed({ [`POST ${APPLICATIONS}`]: () => refused(409, 'apply.already_applied') })
    await click(prepareButton())
    expect(alertText()).toMatch(/already/i)
    await openJob(BOARD)
    expect(alertText()).not.toMatch(/already/i)
  })

  it('shows the Application only for its own vacancy', async () => {
    await renderFeed({}, [applicationOf(CAREER, 1)])
    expect(applicationLink()).toBeTruthy()
    await openJob(BOARD)
    expect(applicationLink()).toBeNull()
    expect(prepareButton()).toBeTruthy()
  })
})

// ── Companies (AC-36) ────────────────────────────────────────────────────────

describe('Companies screen · trusted source', () => {
  const ID = 'c1'
  const HASH = 'b'.repeat(64)
  const company = {
    id: ID, name: 'Northwind GmbH', tier: 2, active: true, aliases: [], scrape_urls: ['https://nw.example.test/jobs'],
    selected_resume_ids: [], title_exclude_keywords: [], last_scraped_at: '2026-12-22T08:00:00Z',
  }
  const source = (confirmed) => ({
    company_id: ID, name: company.name, scrape_urls: company.scrape_urls, content_hash: HASH, confirmed,
    confirmed_at: confirmed ? '2026-11-05T12:00:00+00:00' : null,
  })
  const confirmation = `POST ${COMPANIES}/${ID}/confirmation`
  const confirmButton = () => screen.queryByRole('button', { name: /^confirm/i })
  const notConfirmed = () => /not confirmed/i.test(document.body.textContent)
  const confirmed = () => /confirmed/i.test(document.body.textContent) && !notConfirmed()

  async function renderCompanies(on = {}, sources = () => pageOf([source(false)])) {
    stubBrowser()
    const s = server({
      'GET /companies': () => ok([company]),
      'GET /health/entities': () => ok({ companies: [] }),
      'GET /persona': () => ok({}),
      [`GET ${COMPANIES}`]: (req) => ok(sources(req)),
      ...on,
    })
    const { default: Companies } = await import('../screens/Companies')
    render(<MemoryRouter initialEntries={['/companies']}><Companies /></MemoryRouter>)
    await settle()
    // the state can be on the row or in the drawer of the company
    if (!/confirmed/i.test(document.body.textContent)) await click(screen.getByText(company.name))
    return s
  }

  it('shows a company that is not confirmed, with the action', async () => {
    await renderCompanies()
    expect(notConfirmed(), 'no "Not confirmed"').toBe(true)
    expect(confirmButton()).toBeTruthy()
  })

  it('shows a confirmed company, also from a later page, without the action', async () => {
    await renderCompanies({}, (req) => (req.query.get('after') === 'page-2'
      ? pageOf([source(true)])
      : pageOf([{ ...source(false), company_id: 'c0', name: 'Contoso AG' }], 'page-2')))
    expect(confirmed(), 'no "Confirmed"').toBe(true)
    expect(confirmButton()).toBeNull()
  })

  it('asks for the PIN, then confirms the content that is on the screen', async () => {
    let open = false
    let done = false
    const s = await renderCompanies({
      [confirmation]: () => {
        if (!open) return refused(403, 'apply.pin_required')
        done = true
        return ok(source(true))
      },
      'POST /apply/unlock': () => { open = true; return ok({ has_pin: true, unlocked_until: '2026-12-23T10:15:00Z' }) },
    }, () => pageOf([source(done)]))

    await click(confirmButton())
    expect(dialog(), 'no PIN dialog').toBeTruthy()
    await typePin('4821')

    const sent = s.calls('POST', `${COMPANIES}/${ID}/confirmation`)
    expect(sent.map((c) => c.body)).toEqual([{ content_hash: HASH }, { content_hash: HASH }])
    expect(confirmed()).toBe(true)
  })

  it('apply.content_changed: loads the data again, says so, and does not confirm again by itself', async () => {
    const s = await renderCompanies({ [confirmation]: () => refused(409, 'apply.content_changed') })
    const reads = s.calls('GET', COMPANIES).length
    await click(confirmButton())
    expect(s.calls('POST', `${COMPANIES}/${ID}/confirmation`)).toHaveLength(1)
    expect(s.calls('GET', COMPANIES).length).toBeGreaterThan(reads)
    expect(alertText()).toMatch(/changed/i)
    expect(notConfirmed()).toBe(true)
  })
})

// ── Persona (AC-32) ──────────────────────────────────────────────────────────

describe('Persona screen · Verified Answers', () => {
  it('links to the Verified Answers and has no second list of them', async () => {
    stubBrowser()
    const s = server({ 'GET /persona': () => ok({ resume_content: {} }) })
    const { default: Persona } = await import('../screens/Persona')
    render(<MemoryRouter initialEntries={['/persona']}><Persona /></MemoryRouter>)
    await settle()

    const link = screen.queryByRole('link', { name: /verified answers?/i })
    expect(link, 'no link to the Verified Answers').toBeTruthy()
    expect(link.getAttribute('href')).toMatch(/^\/apply\/settings/)
    expect(s.calls('GET', '/apply/verified-answers')).toEqual([])
  })
})
