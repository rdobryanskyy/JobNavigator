// T34 · What the person sees before a confirmation or a removal (AC-02, AC-17, AC-32, AC-35).
import React from 'react'
import { cleanup, within } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { pageOf, ok, refused, dialog } from './applyHarness'
import {
  BLOCKLIST, ANSWERS, CVS, COMPANIES, entry, answer, cv, company, server, renderSettings,
  blocklistPart, answersPart, sourcesPart, item, press, type, pick,
} from './applySettingsHarness'

beforeEach(() => { localStorage.clear() })
afterEach(() => { cleanup(); vi.restoreAllMocks() })

const asked = (id, text) => answer(id, {
  kind: 'other', country: null, value: 'Yes', phrasings: [{ id: `p-${id}`, text, lang: 'en' }],
})

describe('Apply settings · the question of an answer', () => {
  it('tells two equal answers apart, also in the removal dialog', async () => {
    const s = server({ answers: [asked('a1', 'Do you have a driving licence?'), asked('a2', 'Did you work here before?')] })
    await renderSettings()
    await press(item(answersPart(), 'Did you work here before?'), /remove/i)
    expect(dialog().textContent).toContain('Did you work here before?')
    expect(dialog().textContent).not.toContain('driving licence')
    await press(dialog(), /remove/i)
    expect(s.writes().map((c) => c.path)).toEqual([`${ANSWERS}/a2`])
    expect(item(answersPart(), 'Do you have a driving licence?')).toBeTruthy()
  })
})

describe('Apply settings · the content of a source', () => {
  it('has a link to each Master CV, because the person confirms its content', async () => {
    server({ cvs: [cv('r1', 'Base CV One'), cv('r2', 'Base CV Two')] })
    await renderSettings()
    const link = within(item(sourcesPart(), 'Base CV Two')).getByRole('link')
    expect(link.getAttribute('href')).toBe('/resumes/r2')
  })

  it('shows the error of the last confirmation only', async () => {
    server({ cvs: [cv('r1', 'Base CV One')], companies: [company('c1', 'Northwind GmbH'), company('c2', 'Contoso AG')] }, {
      [`POST ${CVS}/r1/confirmation`]: () => refused(500, 'server_error'),
      [`POST ${COMPANIES}/c1/confirmation`]: () => refused(409, 'apply.content_changed'),
    })
    await renderSettings()
    await press(item(sourcesPart(), 'Base CV One'), /^confirm/i)
    await press(item(sourcesPart(), 'Northwind GmbH'), /^confirm/i)
    expect(within(sourcesPart()).getByRole('alert').textContent).toMatch(/examine/i)
    await press(item(sourcesPart(), 'Contoso AG'), /^confirm/i)
    expect(within(sourcesPart()).queryByRole('alert')).toBeNull()
  })
})

describe('Apply settings · pages after a removal', () => {
  it('loads the next page, and does not say that the list is empty', async () => {
    const s = server({ blocklist: [entry('b1', 'First Firm')] }, {
      [`GET ${BLOCKLIST}`]: (req, db) => ok({
        ...(req.query.get('after') === 'next-1' ? pageOf([entry('b2', 'Second Firm')]) : pageOf(db.blocklist, 'next-1')),
        no_current_employer_confirmed_at: null,
      }),
    })
    await renderSettings()
    await press(item(blocklistPart(), 'First Firm'), /remove/i)
    await press(dialog(), /remove/i)
    expect(s.writes()).toHaveLength(1)
    expect(blocklistPart().textContent).not.toMatch(/is empty/i)
    expect(item(blocklistPart(), 'Second Firm')).toBeTruthy()
  })
})

describe('Apply settings · country', () => {
  const add = async (country) => {
    await pick(answersPart(), /kind/i, /^work permit$/i)
    type(answersPart(), /country/i, country)
    type(answersPart(), /^answer$/i, 'no')
    await press(answersPart(), /add answer/i)
  }

  it('saves "UK" with the code of the system, and shows the name of the country', async () => {
    const s = server()
    await renderSettings()
    await add('uk')
    expect(s.writes().map((c) => c.body)).toEqual([{ kind: 'work_permit', country: 'GB', value: 'no' }])
    expect(item(answersPart(), 'GB').textContent).toContain('United Kingdom')
  })

  it('refuses a code that no country has', async () => {
    const s = server()
    await renderSettings()
    await add('XQ')
    expect(s.writes()).toEqual([])
    expect(within(answersPart()).getByRole('alert').textContent).toMatch(/country/i)
  })
})
