// T34 · The Apply settings: Blocklist, Verified Answers and trusted sources
// (AC-02, AC-07, AC-17, AC-18, AC-32, AC-35, AC-36, AC-40). The accessible names
// are in applySettingsHarness.jsx.
import React from 'react'
import { render, screen, cleanup, within } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import axios from 'axios'
import {
  pageOf, ok, refused, fakeApi, renderApply, settle, click, dialog, pinCells, typePin,
} from './applyHarness'
import {
  BLOCKLIST, EMPLOYER, ANSWERS, CVS, COMPANIES, UNLOCK, PIN, hash, entry, answer, cv, company,
  server, renderSettings, blocklistPart, answersPart, sourcesPart, itemsOf, item, button, press,
  field, type, pick, isConfirmed, pageText,
} from './applySettingsHarness'

// 5 November 2026, in the usual formats
const CONFIRMED_ON = /2026-11-05|0?5 Nov(ember)? 2026|Nov(ember)? 0?5, 2026|0?5\.11\.2026|11\/0?5\/2026|05\/11\/2026/
const NONE_CONFIRMED = /confirmed[^.]*no current employer|no current employer[^.]*confirmed/i
const cancelled = (n) => new RegExp(
  `cancel[^.]*(?<!\\d)${n} (queued )?(application|submission)|(?<!\\d)${n} (queued )?(application|submission)s?[^.]*cancel`, 'i')
const PAST = '2020-04-01T12:00:00+00:00'
const FUTURE = '2099-01-01T12:00:00+00:00'

const BLOCKED = [
  entry('b1', 'Initech AG', 'current_employer'),
  entry('b2', 'Umbrella Holding SE', 'related'),
  entry('b3', 'Globex GmbH'),
]
const seeded = (over = {}) => ({
  blocklist: BLOCKED,
  answers: [answer('a1'), answer('a2', { kind: 'salary', country: null, value: '64000', expires_at: FUTURE })],
  cvs: [cv('r1', 'Base CV One')],
  companies: [company('c1', 'Northwind GmbH')],
  ...over,
})

beforeEach(() => { localStorage.clear(); sessionStorage.clear() })
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('Apply settings · route and link', () => {
  it('/apply/settings shows the screen in the app', async () => {
    vi.stubGlobal('__APP_VERSION__', '3.1')
    vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }))
    localStorage.setItem('jobnavigator_welcomed', '1')
    axios.defaults.adapter = async (config) => ({ status: 200, statusText: 'OK', data: {}, headers: {}, config })
    const s = server(seeded())
    window.history.pushState({}, '', '/apply/settings')
    const { default: App } = await import('../App')
    render(<App />)
    await settle()
    expect(window.location.pathname).toBe('/apply/settings')
    expect(blocklistPart()).toBeTruthy()
    expect(s.calls('GET', BLOCKLIST).length).toBeGreaterThan(0)
  })

  it('has a link from the Auto Apply screen', async () => {
    fakeApi(() => ok(pageOf([])))
    const { container } = await renderApply()
    expect(container.querySelector('a[href="/apply/settings"]'), 'no link to /apply/settings').toBeTruthy()
  })
})

describe('Apply settings · PIN', () => {
  it('shows no Blocklist and no answer before the PIN, and both after one PIN', async () => {
    const s = server(seeded({ locked: true }))
    await renderSettings()
    expect(screen.getAllByRole('dialog')).toHaveLength(1)
    expect(pinCells()).toHaveLength(4)
    expect(pageText()).not.toMatch(/Initech|Umbrella|Globex|64000/)
    // the lists of the sources need no PIN
    expect(item(sourcesPart(), 'Base CV One')).toBeTruthy()
    expect(item(sourcesPart(), 'Northwind GmbH')).toBeTruthy()
    await typePin(PIN)
    await settle()
    expect(s.calls('POST', UNLOCK).map((c) => c.body)).toEqual([{ pin: PIN }])
    expect(item(blocklistPart(), 'Initech AG')).toBeTruthy()
    expect(item(answersPart(), '64000')).toBeTruthy()
  })

  it('claims no empty list after Cancel, and lets the person try again', async () => {
    server(seeded({ locked: true }))
    await renderSettings()
    await click(within(dialog()).getByRole('button', { name: /cancel/i }))
    expect(pageText()).not.toMatch(/Initech|64000/)
    expect(pageText()).not.toMatch(/no (verified )?answers|no companies on|blocklist is empty/i)
    await click(screen.getAllByRole('button', { name: /pin|unlock|show|retry/i })[0])
    expect(pinCells()).toHaveLength(4)
    await typePin(PIN)
    await settle()
    expect(item(blocklistPart(), 'Initech AG')).toBeTruthy()
    expect(item(answersPart(), '64000')).toBeTruthy()
  })

  it('repeats a change that was refused for the PIN, with the same body', async () => {
    const s = server(seeded())
    await renderSettings()
    s.db.open = false   // the unlock of 15 minutes ended
    type(blocklistPart(), /company name/i, 'Hooli GmbH')
    await press(blocklistPart(), /add company/i)
    await typePin(PIN)
    await settle()
    expect(s.calls('POST', BLOCKLIST).map((c) => c.body))
      .toEqual([{ name: 'Hooli GmbH', kind: 'other' }, { name: 'Hooli GmbH', kind: 'other' }])
    expect(item(blocklistPart(), 'Hooli GmbH')).toBeTruthy()
  })
})

describe('Apply settings · Blocklist and current employer', () => {
  it('shows each entry with its kind', async () => {
    server(seeded())
    await renderSettings()
    expect(item(blocklistPart(), 'Initech AG').textContent).toMatch(/current employer/i)
    expect(item(blocklistPart(), 'Umbrella Holding SE').textContent).toMatch(/related/i)
    expect(item(blocklistPart(), 'Globex GmbH')).toBeTruthy()
  })

  it('names the current employer with its related companies, one per line', async () => {
    const s = server()
    await renderSettings()
    type(blocklistPart(), /^current employer/i, 'Initech AG')
    type(blocklistPart(), /related companies/i, 'Umbrella Holding SE\n\nAcme, Inc.\n')
    await press(blocklistPart(), /save employer/i)
    expect(s.calls('PUT', EMPLOYER).map((c) => c.body))
      .toEqual([{ name: 'Initech AG', related: ['Umbrella Holding SE', 'Acme, Inc.'] }])
    expect(item(blocklistPart(), 'Initech AG')).toBeTruthy()
    expect(item(blocklistPart(), 'Acme, Inc.')).toBeTruthy()
  })

  it('confirms that there is no current employer', async () => {
    const s = server()
    await renderSettings()
    expect(blocklistPart().textContent).not.toMatch(NONE_CONFIRMED)
    await press(blocklistPart(), /no current employer/i)
    if (dialog()) await click(within(dialog()).getByRole('button', { name: /confirm|no current employer/i }))
    expect(s.calls('PUT', EMPLOYER).map((c) => c.body)).toEqual([{ no_current_employer: true }])
    expect(blocklistPart().textContent).toMatch(NONE_CONFIRMED)
  })

  it('adds another company with its kind, and tells about a duplicate', async () => {
    let duplicate = false
    const s = server({}, { [`POST ${BLOCKLIST}`]: () => duplicate && refused(409, 'apply.blocklist_duplicate') })
    await renderSettings()
    await press(blocklistPart(), /add company/i)
    expect(s.writes()).toEqual([])
    await pick(blocklistPart(), /kind/i, /related/i)
    type(blocklistPart(), /company name/i, 'Hooli GmbH')
    await press(blocklistPart(), /add company/i)
    expect(s.calls('POST', BLOCKLIST).map((c) => c.body)).toEqual([{ name: 'Hooli GmbH', kind: 'related' }])
    expect(item(blocklistPart(), 'Hooli GmbH')).toBeTruthy()
    duplicate = true
    type(blocklistPart(), /company name/i, 'Hooli AG')
    await press(blocklistPart(), /add company/i)
    expect(blocklistPart().textContent).toMatch(/already/i)
    expect(pageText()).not.toMatch(/server text/)
  })

  it('removes an entry only after the confirmation', async () => {
    const s = server(seeded())
    await renderSettings()
    await press(item(blocklistPart(), 'Globex GmbH'), /remove/i)
    await click(within(dialog()).getByRole('button', { name: /cancel/i }))
    expect(s.writes()).toEqual([])
    await press(item(blocklistPart(), 'Globex GmbH'), /remove/i)
    await click(within(dialog()).getByRole('button', { name: /remove|delete/i }))
    expect(s.calls('DELETE', `${BLOCKLIST}/b3`)).toHaveLength(1)
    expect(itemsOf(blocklistPart(), 'Globex GmbH')).toHaveLength(0)
  })
})

describe('Apply settings · Verified Answers', () => {
  it('shows each answer with its country, value, date and validity', async () => {
    server({ answers: [
      answer('a1'),
      answer('a2', { kind: 'salary', country: null, value: '64000', expires_at: FUTURE }),
      answer('a3', { kind: 'notice_period', country: null, value: '3 months', expires_at: PAST }),
    ] })
    await renderSettings()
    const permit = item(answersPart(), 'DE').textContent
    expect(permit).toMatch(/work permit/i)
    expect(permit).toMatch(/yes/i)
    expect(permit).toMatch(CONFIRMED_ON)
    expect(item(answersPart(), '64000').textContent).toMatch(/2099/)
    expect(item(answersPart(), '64000').textContent).not.toMatch(/expired/i)
    expect(permit).not.toMatch(/expired/i)
    expect(item(answersPart(), '3 months').textContent).toMatch(/expired/i)
  })

  it('confirms an expired answer again with the same value', async () => {
    const s = server({ answers: [answer('a3', { kind: 'salary', country: null, value: '64000', expires_at: PAST })] })
    await renderSettings()
    await press(item(answersPart(), '64000'), /confirm again/i)
    expect(s.calls('PATCH', `${ANSWERS}/a3`).map((c) => c.body)).toEqual([{ value: '64000' }])
    expect(item(answersPart(), '64000').textContent).not.toMatch(/expired/i)
  })

  it('adds a work permit for a new country and keeps the other answers', async () => {
    const s = server({ answers: [answer('a1', { country: 'US' })] })
    await renderSettings()
    await pick(answersPart(), /kind/i, /^work permit$/i)
    type(answersPart(), /^country/i, 'PT')
    type(answersPart(), /^answer$/i, 'no')
    await press(answersPart(), /add answer/i)
    expect(s.calls('POST', ANSWERS).map((c) => c.body)).toEqual([{ kind: 'work_permit', country: 'PT', value: 'no' }])
    expect(item(answersPart(), 'PT')).toBeTruthy()
    expect(item(answersPart(), 'US')).toBeTruthy()
  })

  it.each([
    [/^work permit$/i], [/work permit type/i], [/sponsorship.*now/i], [/sponsorship.*(future|later)/i],
  ])('does not send %s without a country', async (kind) => {
    const s = server()
    await renderSettings()
    await pick(answersPart(), /kind/i, kind)
    type(answersPart(), /^answer$/i, 'yes')
    await press(answersPart(), /add answer/i)
    expect(s.writes()).toEqual([])
    expect(answersPart().textContent).toMatch(/country/i)
  })

  it('sends a salary without a country, and keeps no answer in storage or a log', async () => {
    const logs = ['log', 'info', 'warn', 'error', 'debug'].map((m) => vi.spyOn(console, m))
    const s = server()
    await renderSettings()
    await pick(answersPart(), /kind/i, /salary/i)
    type(answersPart(), /^answer$/i, '71500')
    await press(answersPart(), /add answer/i)
    const [{ body }] = s.calls('POST', ANSWERS)
    expect([body.kind, body.value, body.country ?? null]).toEqual(['salary', '71500', null])
    const kept = JSON.stringify([{ ...localStorage }, { ...sessionStorage }, logs.flatMap((l) => l.mock.calls).map(String)])
    expect(kept).not.toContain('71500')
  })

  it('tells that the answer exists already', async () => {
    server({}, { [`POST ${ANSWERS}`]: () => refused(409, 'apply.answer_exists', { details: { verified_answer_id: 'a1' } }) })
    await renderSettings()
    await pick(answersPart(), /kind/i, /salary/i)
    type(answersPart(), /^answer$/i, '71500')
    await press(answersPart(), /add answer/i)
    expect(answersPart().textContent).toMatch(/already/i)
    expect(pageText()).not.toMatch(/server text/)
  })

  it('changes an answer and tells how many queued applications were cancelled', async () => {
    const s = server(seeded({ cancels: ['s1', 's2', 's3'] }))
    await renderSettings()
    await press(item(answersPart(), 'DE'), /change/i)
    expect(field(answersPart(), /new value/i).value).toBe('yes')
    type(answersPart(), /new value/i, 'no')
    await press(answersPart(), /^save/i)
    expect(s.calls('PATCH', `${ANSWERS}/a1`).map((c) => c.body)).toEqual([{ value: 'no' }])
    expect(item(answersPart(), 'DE').textContent).toMatch(/no/)
    expect(pageText()).toMatch(cancelled(3))
  })

  it('warns about the queue before a removal, then tells how many were cancelled', async () => {
    const s = server(seeded({ cancels: ['s1', 's2'] }))
    await renderSettings()
    await press(item(answersPart(), 'DE'), /remove/i)
    expect(dialog().textContent).toMatch(/queue/i)
    expect(dialog().textContent).toMatch(/cancels|cancelled|will (be )?cancel/i)
    await click(within(dialog()).getByRole('button', { name: /cancel/i }))
    expect(s.writes()).toEqual([])
    await press(item(answersPart(), 'DE'), /remove/i)
    await click(within(dialog()).getByRole('button', { name: /remove|delete/i }))
    expect(s.calls('DELETE', `${ANSWERS}/a1`)).toHaveLength(1)
    expect(itemsOf(answersPart(), 'DE')).toHaveLength(0)
    expect(pageText()).toMatch(cancelled(2))
  })
})

describe('Apply settings · trusted sources', () => {
  const changed = { confirmed: false, confirmed_at: '2026-11-05T12:00:00+00:00' }

  it('shows a changed CV and a changed company as not confirmed', async () => {
    server({
      cvs: [cv('r1', 'Base CV One', changed), cv('r2', 'Base CV Two', { confirmed: true, confirmed_at: FUTURE })],
      companies: [company('c1', 'Northwind GmbH', changed), company('c2', 'Contoso AG', { confirmed: true, confirmed_at: FUTURE })],
    })
    await renderSettings()
    for (const name of ['Base CV One', 'Northwind GmbH']) {
      expect(item(sourcesPart(), name).textContent).toMatch(/not confirmed/i)
      expect(button(item(sourcesPart(), name), /^confirm/i)).toBeTruthy()
    }
    for (const name of ['Base CV Two', 'Contoso AG']) expect(isConfirmed(item(sourcesPart(), name))).toBe(true)
    // the person sees the link that the confirmation covers
    expect(item(sourcesPart(), 'Northwind GmbH').textContent).toContain('https://c1.example.test/jobs')
  })

  it.each([
    ['Base CV One', `${CVS}/r1/confirmation`, hash('a')],
    ['Northwind GmbH', `${COMPANIES}/c1/confirmation`, hash('b')],
  ])('confirms %s with the hash that the person sees, after the PIN', async (name, path, seen) => {
    const s = server(seeded())
    await renderSettings()
    s.db.open = false
    await press(item(sourcesPart(), name), /^confirm/i)
    await typePin(PIN)
    await settle()
    expect(s.calls('POST', path).map((c) => c.body)).toEqual([{ content_hash: seen }, { content_hash: seen }])
    expect(isConfirmed(item(sourcesPart(), name))).toBe(true)
  })

  it('keeps only one Master CV confirmed on the screen', async () => {
    server({ cvs: [cv('r1', 'Base CV One', { confirmed: true, confirmed_at: FUTURE }), cv('r2', 'Base CV Two')] })
    await renderSettings()
    await press(item(sourcesPart(), 'Base CV Two'), /^confirm/i)
    expect(isConfirmed(item(sourcesPart(), 'Base CV Two'))).toBe(true)
    expect(item(sourcesPart(), 'Base CV One').textContent).toMatch(/not confirmed/i)
  })

  it.each([
    ['cvs', 'Base CV One', 'Base CV Renamed', `${CVS}/r1/confirmation`],
    ['companies', 'Northwind GmbH', 'Northwind Renamed', `${COMPANIES}/c1/confirmation`],
  ])('loads a changed row of %s again and asks to examine it', async (list, name, renamed, path) => {
    const s = server(seeded())
    await renderSettings()
    s.db[list] = s.db[list].map((r) => ({ ...r, name: renamed, content_hash: hash('c') }))
    await press(item(sourcesPart(), name), /^confirm/i)
    expect(sourcesPart().textContent).toMatch(/examine|check it again/i)
    expect(pageText()).not.toMatch(/server text/)
    expect(item(sourcesPart(), renamed).textContent).toMatch(/not confirmed/i)
    expect(s.calls('POST', path)).toHaveLength(1)
    await press(item(sourcesPart(), renamed), /^confirm/i)
    expect(s.calls('POST', path)[1].body).toEqual({ content_hash: hash('c') })
    expect(isConfirmed(item(sourcesPart(), renamed))).toBe(true)
  })
})

describe('Apply settings · pages', () => {
  const two = (first, second, extra = {}) => (req) => ok({
    ...(req.query.get('after') === 'next-1' ? pageOf([second]) : pageOf([first], 'next-1')), ...extra,
  })

  it.each([
    [BLOCKLIST, blocklistPart, entry('b1', 'First Firm'), entry('b2', 'Second Firm'), 'First Firm', 'Second Firm'],
    [ANSWERS, answersPart, answer('a1', { value: 'alpha' }), answer('a2', { country: 'AT', value: 'bravo' }), 'alpha', 'bravo'],
    [CVS, sourcesPart, cv('r1', 'First CV'), cv('r2', 'Second CV'), 'First CV', 'Second CV'],
    [COMPANIES, sourcesPart, company('c1', 'First Co'), company('c2', 'Second Co'), 'First Co', 'Second Co'],
  ])('loads the next page of %s', async (path, part, first, second, a, b) => {
    const extra = path === BLOCKLIST ? { no_current_employer_confirmed_at: null } : {}
    server({}, { [`GET ${path}`]: two(first, second, extra) })
    await renderSettings()
    expect(itemsOf(part(), b)).toHaveLength(0)
    await press(part(), /load more/i)
    expect(item(part(), a)).toBeTruthy()
    expect(item(part(), b)).toBeTruthy()
  })

  it('shows a list that did not load, and not the text of the server', async () => {
    server({}, { [`GET ${CVS}`]: () => refused(500, 'server_error') })
    await renderSettings()
    expect(within(sourcesPart()).getByRole('alert')).toBeTruthy()
    expect(pageText()).not.toMatch(/server text/)
  })
})
