// @vitest-environment jsdom
// T37 (AC-09, AC-32): the US work permit answers fill only a question that names the US,
// and an option matches on whole words, never on a part of a word.
import { describe, it, expect, beforeAll } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

let M, F

beforeAll(() => {
  // The extension files are classic content scripts: run them as the browser does.
  globalThis.chrome = {
    storage: { sync: { get: () => {} }, onChanged: { addListener: () => {} } },
  }
  for (const file of ['lib/autofill_match.js', 'content_autofill_fill.js']) {
    new Function(readFileSync(resolve(__dirname, '../../../extension', file), 'utf8'))()
  }
  M = window.__autofillMatch
  F = window.__autofillFill
})

// The shape of GET /api/autofill/config. The first three patterns are the seeded ones,
// plus German synonyms that a user can add in Settings.
const PATTERNS = {
  authorized_us: ['authorized to work', 'legally authorized', 'work authorization', 'arbeitserlaubnis', 'arbeiten'],
  requires_sponsorship_now: ['require sponsorship', 'need sponsorship', 'visa sponsorship', 'visum'],
  requires_sponsorship_future: ['future sponsorship', 'sponsorship in the future'],
  over_18: ['over 18'],
  country: ['country'],
}
const US_BOOL = { node: 'work_auth', kind: 'bool', country: 'US' }
const SCHEMA = {
  authorized_us: US_BOOL,
  requires_sponsorship_now: US_BOOL,
  requires_sponsorship_future: US_BOOL,
  over_18: { node: 'work_auth', kind: 'bool' },
  country: { node: 'contact', kind: 'text' },
}
const SYNONYMS = {
  _bool: { true: ['yes'], false: ['no'] },
  gender: { male: ['male', 'man'], female: ['female', 'woman'] },
  veteran_status: { not_protected_veteran: ['not a protected veteran', 'not a veteran', 'no'] },
}
const ANSWERS = {
  authorized_us: true,
  requires_sponsorship_now: false,
  requires_sponsorship_future: false,
  over_18: true,
}
const config = (answers = ANSWERS) => ({
  field_patterns: PATTERNS, option_synonyms: SYNONYMS, schema: SCHEMA, answers,
})

const YES_NO = ['Select...', 'Yes', 'No']

function textField(signature) {
  return { el: document.createElement('input'), kind: 'text', signature }
}

function selectField(signature, optionTexts = YES_NO) {
  const el = document.createElement('select')
  optionTexts.forEach(t => el.add(new Option(t, t)))
  return { el, kind: 'select', signature, optionEls: Array.from(el.options), optionTexts }
}

// What the extension writes: every plan item that puts a value into the form.
const writes = (fields, cfg = config()) =>
  F.buildPlan(fields, cfg).filter(p => p.action === 'fill' || p.action === 'combobox')

const NOT_US = [
  ['Germany, work permit', 'Are you authorized to work in Germany?'],
  ['Germany, sponsorship', 'Do you require sponsorship to work in Germany?'],
  ['Germany, future sponsorship', 'Will you need future sponsorship in Germany?'],
  ['Germany, German words', 'Haben Sie eine Arbeitserlaubnis für Deutschland?'],
  ['Germany, German visa question', 'Benötigen Sie ein Visum für Deutschland?'],
  ['Canada', 'Are you legally authorized to work in Canada?'],
  ['no country, work permit', 'Are you legally authorized to work?'],
  ['no country, sponsorship', 'Do you require sponsorship?'],
  ['no country, German words', 'Haben Sie eine gültige Arbeitserlaubnis?'],
  ['no country, job location', 'Are you authorized to work in the country where this job is located?'],
  ['pronoun "us", no country', 'Do you require sponsorship to work with us?'],
  ['pronoun "us", Germany', 'Are you authorized to work for us in Germany?'],
  ['Germany, US company', 'Are you authorized to work in Germany? This role is with a US company.'],
  ['Germany, not the US', 'Are you authorized to work in Germany, not the US?'],
  ['Austria, US company', 'Arbeitserlaubnis für Österreich (US Unternehmen)'],
  ['outside the US', 'Are you authorized to work outside the United States?'],
  ['other than the US', 'Are you authorized to work in a country other than the U.S.?'],
  ['German "u.s.w."', 'Haben Sie eine Arbeitserlaubnis (Blaue Karte, Visum u.s.w.)?'],
  ['German "u. s. w."', 'Haben Sie eine Arbeitserlaubnis (Blaue Karte, Visum u. s. w.)?'],
  ['pronoun in capitals', 'ARE YOU AUTHORIZED TO WORK FOR US?'],
]

describe('work permit questions that do not name the US (AC-09)', () => {
  it.each(NOT_US)('%s: a select stays empty', (_, question) => {
    const field = selectField(question)
    F.applyPlan(F.buildPlan([field], config()))
    expect(field.el.value).toBe('Select...')
    expect(writes([field])).toEqual([])
  })

  it.each(NOT_US)('%s: a text input stays empty', (_, question) => {
    const field = textField(question)
    F.applyPlan(F.buildPlan([field], config()))
    expect(field.el.value).toBe('')
    expect(writes([field])).toEqual([])
  })

  it.each(['checkbox', 'radioGroup', 'customDropdown'])('a %s about Germany gets no value', (kind) => {
    const field = {
      el: document.createElement('input'),
      kind,
      signature: 'Are you authorized to work in Germany?',
      optionTexts: ['Yes', 'No'],
    }
    expect(writes([field])).toEqual([])
  })
})

describe('work permit questions that name the US (AC-32)', () => {
  it.each([
    'Are you authorized to work in the United States?',
    'Are you legally authorized to work in the U.S.?',
    'Are you authorized to work in the US?',
    'Work authorization (USA)',
    'Haben Sie eine Arbeitserlaubnis für die USA?',
    'Haben Sie eine Arbeitserlaubnis für die Vereinigten Staaten?',
    'Are you authorized to work in the U.S?',
    'ARE YOU AUTHORIZED TO WORK IN US?',
    'U.S. work authorization',
    'Are you authorized to work in the US (New Mexico)?',
  ])('%s gets the stored "yes"', (question) => {
    const field = selectField(question)
    F.applyPlan(F.buildPlan([field], config()))
    expect(field.el.value).toBe('Yes')
  })

  it.each([
    'Do you require sponsorship to work in the United States?',
    'Will you need future sponsorship in the U.S.?',
  ])('%s gets the stored "no"', (question) => {
    const field = selectField(question)
    F.applyPlan(F.buildPlan([field], config()))
    expect(field.el.value).toBe('No')
  })

  it('does not limit a field that has no country', () => {
    const field = selectField('Are you over 18?')
    F.applyPlan(F.buildPlan([field], config()))
    expect(field.el.value).toBe('Yes')
  })
})

describe('option choice uses whole words', () => {
  it('"no" does not pick "Yes, from now on"', () => {
    expect(M.boolToOption(false, ['Yes, from now on'], SYNONYMS._bool)).toBeNull()
  })

  it('"no" picks "No" after "Yes, from now on"', () => {
    expect(M.boolToOption(false, ['Yes, from now on', 'No'], SYNONYMS._bool)).toEqual({ index: 1, text: 'No' })
  })

  it('"no" does not pick "I don\'t know"', () => {
    expect(M.boolToOption(false, ["I don't know"], SYNONYMS._bool)).toBeNull()
  })

  it('a US sponsorship select is not set to "Yes, from now on"', () => {
    const field = selectField(
      'Do you require sponsorship to work in the United States?',
      ['Select...', 'Yes, from now on'],
    )
    F.applyPlan(F.buildPlan([field], config()))
    expect(field.el.value).toBe('Select...')
  })

  it.each([
    ['Yes, but no transfer is needed', 'No'],
    ['Yes, with no restrictions', 'No'],
    ['Yes, with no restrictions', 'No, I need a visa'],
  ])('"no" with "%s" first picks "%s"', (yes, no) => {
    expect(M.boolToOption(false, [yes, no], SYNONYMS._bool)).toEqual({ index: 1, text: no })
    expect(M.boolToOption(true, [no, yes], SYNONYMS._bool)).toEqual({ index: 1, text: yes })
  })

  it('"no" alone does not pick an option that starts with "Yes"', () => {
    expect(M.boolToOption(false, ['Yes, with no restrictions'], SYNONYMS._bool)).toBeNull()
  })

  it('an exact option wins over its negation', () => {
    const syn = { yes: ['hispanic or latino', 'yes'], no: ['not hispanic or latino', 'no'] }
    const options = ['Not Hispanic or Latino', 'Hispanic or Latino']
    expect(M.matchOption('yes', options, syn).index).toBe(1)
    expect(M.matchOption('no', options, syn).index).toBe(0)
    expect(M.matchOption('yes', ['Not Hispanic or Latino'], syn)).toBeNull()
  })

  it('"male" picks "Male", not "Female"', () => {
    expect(M.matchOption('male', ['Female', 'Male'], SYNONYMS.gender)).toEqual({ index: 1, text: 'Male' })
  })

  it('"male" does not pick "Woman"', () => {
    expect(M.matchOption('male', ['Woman'], SYNONYMS.gender)).toBeNull()
  })

  it('a phrase inside a longer option still matches', () => {
    const options = ['I identify as a protected veteran', 'I am not a protected veteran']
    expect(M.matchOption('not_protected_veteran', options, SYNONYMS.veteran_status).index).toBe(1)
  })

  const pickCountry = (answer, options) => {
    const field = { el: document.createElement('input'), kind: 'customDropdown', signature: 'Country' }
    return writes([field], config({ country: answer }))[0].pick(options)
  }

  it('a typeahead does not pick "Romania" for "Oman"', () => {
    expect(pickCountry('Oman', ['Romania'])).toBeNull()
    expect(pickCountry('Oman', ['Romania', 'Oman'])).toBe(1)
  })

  it('a typeahead prefers the exact option', () => {
    expect(pickCountry('Guinea', ['Equatorial Guinea', 'Guinea Bissau', 'Guinea'])).toBe(2)
    expect(pickCountry('Guinea', ['Equatorial Guinea', 'Guinea Bissau'])).toBe(1)
  })

  it('a typeahead still picks a longer option that has the answer words', () => {
    expect(pickCountry('United States', ['Germany', 'United States of America'])).toBe(1)
  })
})
