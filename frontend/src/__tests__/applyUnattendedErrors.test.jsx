// T35 · Unattended Mode: each refusal of the server, the PIN and the new read of the
// values (AC-12, AC-14, AC-25). The accessible names are in applyUnattendedHarness.jsx.
import { screen, cleanup, within } from '@testing-library/react'
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest'
import { refused, click, settle, dialog, pinCells, typePin } from './applyHarness'
import { PIN, blocklistPart } from './applySettingsHarness'
import {
  PATH, state, enabled, trial, refuse, open, part, text, isOn, score, limit, typeIn,
  system, isTicked, save, flip, turnOn,
} from './applyUnattendedHarness'

beforeEach(() => { localStorage.clear(); sessionStorage.clear() })
afterEach(() => { cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks() })

const alertText = () => within(part()).getByRole('alert').textContent

const ENABLE_REFUSALS = [
  [409, 'apply.trial_run_incomplete', { confirmed: 17, required: 20, remaining: 3 }, /Trial Run[\s\S]*(?<!\d)3(?!\d)|(?<!\d)3(?!\d)[\s\S]*Trial Run/i],
  [409, 'apply.sending_stopped', null, /resume sending|sending is stopped/i],
  [409, 'apply.master_cv_not_confirmed', null, /confirm [^.]*Master CV|Master CV [^.]*(not )?confirm/i],
  [422, 'apply.no_allowed_ats', null, /(allow|select|choose)[^.]*(one|a) [^.]*system/i],
  [422, 'apply.ats_not_supported', { ats: ['alpha_ats'] }, /alpha[\s\S]*not supported|not supported[\s\S]*alpha/i],
  [422, 'apply.out_of_range', { field: 'min_score', minimum: 75, maximum: 95 }, /score[^.]*75 (to|and|–|-) ?95/i],
  [422, 'apply.out_of_range', { field: 'daily_limit', minimum: 2, maximum: 4 }, /limit[^.]*(?<!\d)2 (to|and|–|-) ?4(?!\d)/i],
]

describe('Unattended Mode · refusals', () => {
  it.each(ENABLE_REFUSALS)('turn on: %i %s', async (status, code, details, message) => {
    const s = await open(state(), { PUT: refuse(status, code, details) })
    await click(system('alpha'))
    typeIn(score(), '98')
    typeIn(limit(), '9')
    await turnOn()
    expect(s.changes()).toHaveLength(1)
    expect(alertText()).toMatch(message)
    expect(alertText()).not.toMatch(/server text|apply\./)
    expect(isOn()).toBe(false)
    expect(score().value).toBe('98')
    expect(limit().value).toBe('9')
    expect(isTicked('alpha')).toBe(true)
  })

  it.each(ENABLE_REFUSALS.filter(([status]) => status === 422))(
    'save limits: %i %s', async (status, code, details, message) => {
      await open(enabled(), { PATCH: refuse(status, code, details) })
      typeIn(score(), '98')
      typeIn(limit(), '9')
      await save()
      expect(alertText()).toMatch(message)
      expect(isOn()).toBe(true)
      expect(score().value).toBe('98')
      expect(limit().value).toBe('9')
    })

  it('keeps the mode on when the turn off fails', async () => {
    await open(enabled(), { DELETE: refuse(500, 'server_error') })
    await flip()
    expect(alertText()).toMatch(/not saved|try again/i)
    expect(isOn()).toBe(true)
  })

  it('shows a load error with Retry, and loads again', async () => {
    let fail = true
    await open(state({ min_score: 85 }), { GET: () => (fail ? refused(500, 'server_error') : null) })
    expect(alertText()).toMatch(/did not load|could not (be )?load/i)
    expect(within(part()).queryByRole('switch', { checked: true })).toBeNull()
    fail = false
    await click(within(part()).getByRole('button', { name: /retry/i }))
    expect(score().value).toBe('85')
  })
})

describe('Unattended Mode · PIN (AC-33)', () => {
  const needsPin = () => {
    let open = false
    return () => {
      if (open) return null
      open = true
      return refused(403, 'apply.pin_required')
    }
  }

  it.each([
    ['PUT', state({ allowed_ats: ['alpha_ats'] }), () => turnOn(), true],
    ['PATCH', state(), () => { typeIn(limit(), '9'); return save() }, false],
    ['DELETE', enabled(), () => flip(), false],
  ])('asks for the PIN, then sends %s again', async (method, initial, act, onAfter) => {
    const s = await open(initial, { [method]: needsPin() })
    await act()
    expect(pinCells()).toHaveLength(4)
    await typePin(PIN)
    await settle()
    expect(s.changes().map((c) => c.method)).toEqual([method, method])
    expect(isOn()).toBe(onAfter)
  })

  it('changes nothing after Cancel of the PIN dialog', async () => {
    const s = await open(state({ allowed_ats: ['alpha_ats'] }), { PUT: needsPin() })
    typeIn(score(), '90')
    await turnOn()
    await click(within(screen.getByRole('dialog')).getByRole('button', { name: /cancel/i }))
    expect(s.changes()).toHaveLength(1)
    expect(isOn()).toBe(false)
    expect(score().value).toBe('90')
  })
})

describe('Unattended Mode · new read of the values', () => {
  it('loads again after an unlock, and keeps the typed values', async () => {
    const s = await open(state(), {}, { locked: true })
    await click(within(dialog()).getByRole('button', { name: /cancel/i }))
    typeIn(limit(), '9')
    await click(system('beta'))
    s.box.state = state({ min_score: 91, daily_limit: 2, used_today: 1 })   // another tab
    const reads = s.calls('GET', PATH).length
    await click(within(blocklistPart()).getByRole('button', { name: /show with pin/i }))
    await typePin(PIN)
    await settle()
    expect(s.calls('GET', PATH).length).toBeGreaterThan(reads)
    expect(score().value).toBe('91')
    expect(limit().value).toBe('9')
    expect(isTicked('beta')).toBe(true)
  })

  it.each([
    ['the focus of the window', () => window.dispatchEvent(new Event('focus'))],
    ['a visible document', () => document.dispatchEvent(new Event('visibilitychange'))],
  ])('shows an automatic stop after %s, and keeps the typed values', async (_name, send) => {
    const s = await open(enabled())
    typeIn(limit(), '9')
    s.box.state = state({ off_reason: 'three_failures', min_score: 91 })   // the worker
    send()
    await settle()
    expect(isOn()).toBe(false)
    expect(text()).toMatch(/three Submissions/i)
    expect(score().value).toBe('91')
    expect(limit().value).toBe('9')
  })

  it('does not listen after the screen closes', async () => {
    const s = await open(enabled())
    cleanup()
    const reads = s.calls('GET', PATH).length
    window.dispatchEvent(new Event('focus'))
    await settle()
    expect(s.calls('GET', PATH)).toHaveLength(reads)
  })

  it('loads again after a refusal, and keeps the typed values', async () => {
    const s = await open(state({ allowed_ats: ['alpha_ats'] }), {
      PUT: (req, db, box) => {
        box.state = state({ trial_run: trial(0), off_reason: 'marked_error', min_score: 91 })
        return refused(409, 'apply.trial_run_incomplete', { details: { confirmed: 0, required: 20, remaining: 20 } })
      },
    })
    typeIn(limit(), '9')
    await turnOn()
    expect(s.calls('GET', PATH).length).toBeGreaterThan(1)
    expect(text()).toMatch(/0 of 20/)
    expect(score().value).toBe('91')
    expect(limit().value).toBe('9')
  })
})
