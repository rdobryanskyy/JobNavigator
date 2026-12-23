// T35 · Unattended Mode: the state, the Trial Run, the Send Limits and the switch
// (AC-12, AC-14, AC-16, AC-25, AC-38, AC-39). The accessible names are in
// applyUnattendedHarness.jsx. The refusals are in applyUnattendedErrors.test.jsx.
import { screen, cleanup, within } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { ok, deferred, click, settle, dialog } from './applyHarness'
import {
  PATH, SYSTEMS, state, enabled, trial, open, part, text, modeSwitch, isOn, score, limit, typeIn,
  boxes, system, isTicked, save, flip, inDialog, turnOn,
} from './applyUnattendedHarness'

beforeEach(() => { localStorage.clear(); sessionStorage.clear() })
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

const NO_TERMS = /no recruitment system[^.]*(confirmed|terms)/i
const NO_REVIEW = /without (your |a |any )?(review|approval)|(not|no longer) review/i

describe('Unattended Mode · state (AC-12, AC-25)', () => {
  it('reads without the PIN and shows the saved limits and the use of today', async () => {
    const s = await open(state({ min_score: 85, daily_limit: 7, used_today: 2 }))
    expect(s.calls('GET', PATH).length).toBeGreaterThan(0)
    expect(dialog()).toBeNull()
    expect(score().value).toBe('85')
    expect(limit().value).toBe('7')
    expect(text()).toMatch(/(?<!\d)2 of 7(?!\d)/)
    expect(isOn()).toBe(false)
  })

  it('blocks the mode before 20 confirmed Submissions and shows how many remain', async () => {
    const s = await open(state({ trial_run: trial(12), allowed_ats: ['alpha_ats'] }))
    const meter = within(part()).getByRole('meter', { name: /trial run/i })
    expect(meter.getAttribute('aria-valuenow')).toBe('60')
    expect(text()).toMatch(/12 of 20/)
    expect(text()).toMatch(/(?<!\d)8 (more |confirmed )?(Submissions? )?(remain|left|to go|more)|remaining: 8/i)
    await flip()
    expect(dialog()).toBeNull()
    expect(isOn()).toBe(false)
    expect(s.changes()).toEqual([])
  })

  it('shows a complete Trial Run', async () => {
    await open(state())
    expect(within(part()).getByRole('meter', { name: /trial run/i }).getAttribute('aria-valuenow')).toBe('100')
    expect(text()).toMatch(/20 of 20/)
  })

  it.each([
    ['before the Trial Run ends', trial(3)],
    ['after the Trial Run', trial(20)],
  ])('explains an empty supported_ats and shows no system, %s (AC-39)', async (_when, run) => {
    const s = await open(state({ supported_ats: [], trial_run: run }))
    expect(text()).toMatch(NO_TERMS)
    expect(text()).toMatch(/can(no|')t be turned on|cannot turn/i)
    expect(boxes()).toEqual([])
    if (run.remaining) expect(text()).toMatch(/(?<!\d)17(?!\d)/)   // AC-12: how many remain
    expect(text()).not.toMatch(/greenhouse|personio|workday|lever|alpha|beta/i)
    await flip()
    expect(dialog()).toBeNull()
    expect(isOn()).toBe(false)
    expect(s.changes()).toEqual([])
  })

  it('shows the systems of the API only, and selects none', async () => {
    await open(state())
    expect(boxes()).toHaveLength(SYSTEMS.length)
    expect(isTicked('alpha')).toBe(false)
    expect(isTicked('beta')).toBe(false)
    expect(text()).not.toMatch(NO_TERMS)
    expect(text()).not.toMatch(/greenhouse|personio/i)
  })

  it('selects the saved systems only', async () => {
    await open(state({ allowed_ats: ['beta_ats'] }))
    expect(isTicked('alpha')).toBe(false)
    expect(isTicked('beta')).toBe(true)
  })

  it('does not turn on without a system, and says why', async () => {
    const s = await open(state())
    expect(text()).toMatch(/(allow|select|choose)[^.]*(one|a) [^.]*system/i)
    await flip()
    expect(dialog()).toBeNull()
    expect(isOn()).toBe(false)
    expect(s.changes()).toEqual([])
  })
})

const REASONS = {
  three_failures: /(three|3) [^.]*(failed|not confirmed|unconfirmed)/i,
  marked_error: /(you )?marked [^.]*(wrong|error)/i,
  sending_stopped: /(you )?stopped (all )?sending|sending (was|is) stopped/i,
  turned_off: /you turned (it|the mode|Unattended Mode) off|turned off by you/i,
}

describe('Unattended Mode · off_reason (AC-16, AC-38)', () => {
  it.each(Object.keys(REASONS))('says %s in plain words', async (reason) => {
    await open(state({ off_reason: reason }))
    expect(text()).toMatch(REASONS[reason])
    expect(text()).not.toContain(reason)
    for (const other of Object.keys(REASONS).filter((r) => r !== reason)) {
      expect(text()).not.toMatch(REASONS[other])
    }
  })

  it('says that a marked error starts a new Trial Run', async () => {
    await open(state({ off_reason: 'marked_error', trial_run: trial(0) }))
    expect(text()).toMatch(/new Trial Run|Trial Run (starts|started) again/i)
  })

  it.each([['off', state()], ['on', enabled()]])('gives no reason for a null off_reason, mode %s', async (_m, s) => {
    await open(s)
    expect(modeSwitch()).toBeTruthy()
    for (const pattern of Object.values(REASONS)) expect(text()).not.toMatch(pattern)
    expect(text()).not.toMatch(/\bnull\b/)
  })
})

describe('Unattended Mode · switch (AC-25, AC-38)', () => {
  it('asks for a clear confirmation before the mode goes on', async () => {
    const s = await open(state())
    await click(system('alpha'))
    await flip()
    expect(screen.getByRole('dialog').textContent).toMatch(NO_REVIEW)
    expect(screen.getByRole('dialog').textContent).toMatch(/alpha_ats/)
    expect(screen.getByRole('dialog').textContent).toMatch(/score[^.]*80/i)
    expect(s.changes()).toEqual([])
    expect(isOn()).toBe(false)
    await inDialog(/cancel/i)
    expect(dialog()).toBeNull()
    expect(s.changes()).toEqual([])
    expect(isOn()).toBe(false)
  })

  it('sends the selected system and the limits after the confirmation', async () => {
    const s = await open(state())
    await click(system('beta'))
    typeIn(score(), '90')
    typeIn(limit(), '3')
    await turnOn()
    expect(s.changes().map((c) => [c.method, c.body])).toEqual(
      [['PUT', { allowed_ats: ['beta_ats'], min_score: 90, daily_limit: 3 }]])
    expect(isOn()).toBe(true)
  })

  it('changes the switch only after the reply', async () => {
    const reply = deferred()
    await open(state({ allowed_ats: ['alpha_ats'] }), { PUT: () => reply.promise })
    await turnOn()
    expect(isOn()).toBe(false)
    reply.resolve(ok(enabled()))
    await settle()
    expect(isOn()).toBe(true)
  })

  it('turns off at once, without a question', async () => {
    const reply = deferred()
    const s = await open(enabled(), { DELETE: () => reply.promise })
    expect(isOn()).toBe(true)
    await flip()
    expect(dialog()).toBeNull()
    expect(s.changes().map((c) => c.method)).toEqual(['DELETE'])
    expect(isOn()).toBe(true)
    await flip()
    expect(s.changes()).toHaveLength(1)
    reply.resolve(ok(state({ off_reason: 'turned_off' })))
    await settle()
    expect(isOn()).toBe(false)
    expect(text()).toMatch(REASONS.turned_off)
  })

  it('can turn off when the API has no supported system', async () => {
    const s = await open(enabled({ supported_ats: [] }))
    await flip()
    expect(s.changes().map((c) => c.method)).toEqual(['DELETE'])
    expect(isOn()).toBe(false)
  })
})

describe('Unattended Mode · Send Limits (AC-25)', () => {
  it('saves the limits and the systems, and does not turn the mode on', async () => {
    const s = await open(state())
    await click(system('alpha'))
    typeIn(score(), '75')
    typeIn(limit(), '10')
    await save()
    expect(s.changes().map((c) => c.method)).toEqual(['PATCH'])
    expect(s.changes()[0].body).toEqual({ allowed_ats: ['alpha_ats'], min_score: 75, daily_limit: 10 })
    expect(isOn()).toBe(false)
  })

  it('sends only the value that the person changed', async () => {
    const s = await open(enabled({ allowed_ats: SYSTEMS }))
    s.box.state = enabled({ allowed_ats: ['alpha_ats'], min_score: 95 })   // another tab
    typeIn(limit(), '3')
    await save()
    expect(s.changes()[0].body).toEqual({ daily_limit: 3 })
    expect(isTicked('beta')).toBe(false)
    expect(score().value).toBe('95')
  })

  it('sends nothing without a changed value', async () => {
    const s = await open(state())
    await save()
    expect(s.changes()).toEqual([])
  })

  it.each([['70', '1'], ['100', '10']])('sends the border values %s and %s', async (min, max) => {
    const s = await open(state())
    typeIn(score(), min)
    typeIn(limit(), max)
    await save()
    expect(s.changes()[0].body).toMatchObject({ min_score: Number(min), daily_limit: Number(max) })
  })

  const RANGE = { score: /70 (to|and|–|-) ?100/, limit: /(?<!\d)1 (to|and|–|-) ?10(?!\d)/ }
  it.each([
    ['score', '69'], ['score', '101'], ['score', ''], ['score', '80.5'], ['score', 'abc'],
    ['limit', '0'], ['limit', '11'], ['limit', ''], ['limit', '2.5'],
  ])('shows the range and sends nothing for the %s "%s"', async (name, value) => {
    const s = await open(state({ allowed_ats: ['alpha_ats'] }))
    typeIn(name === 'score' ? score() : limit(), value)
    await save()
    expect(within(part()).getByRole('alert').textContent).toMatch(RANGE[name])
    await flip()
    if (dialog()) await inDialog(/turn on/i)
    expect(s.changes()).toEqual([])
    expect(isOn()).toBe(false)
  })
})
