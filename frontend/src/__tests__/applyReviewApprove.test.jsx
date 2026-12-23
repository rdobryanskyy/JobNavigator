// T32 · Each error code of `approveApplication`, and each confirmation that the Job Seeker
// must give himself (AC-02, AC-04, AC-05, AC-17, AC-18, AC-23).
import { screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import { appId, refused, ok, click, dialog, pinCells, typePin } from './applyHarness'
import {
  APPROVAL, SHA_1, PERMIT, UNSOURCED, queued, openReview, inReview, button, approve, approveButton, type,
  alerts, blockers, inDialog, detail, permit, unsourced, openItem, group,
} from './applyReviewHarness'

const approvals = (server) => server.calls('POST', APPROVAL)
const inTurn = (...replies) => ({ [`POST ${APPROVAL}`]: () => replies.shift() || queued() })
const ENTRIES = [{ id: appId(40), name: 'Exemple Group' }, { id: appId(41), name: 'Exampel AG' }]
const similarCompany = () => refused(409, 'apply.company_similar', { details: { entries: ENTRIES } })
const PREVIOUS = [
  { package_id: appId(21), application_id: null, title: 'Senior Role number 1', submitted_at: '2026-11-01T09:00:00Z' },
  { package_id: null, application_id: appId(22), title: 'Role number 1 (m/w/d)', submitted_at: null },
]
const similarRole = () => refused(409, 'apply.role_similar', { details: { previous: PREVIOUS } })
const refs = (list) => list.map((r) => Object.fromEntries(Object.entries(r).filter(([, v]) => v !== null)))

describe('Approval · each refusal has its own text', () => {
  it.each([
    [409, 'apply.invalid_state', { status: 'preparing' }, /state/i],
    [409, 'apply.vacancy_closed', undefined, /closed/i],
    [409, 'apply.submission_exists', { submission_id: appId(30) }, /submission|already (in the queue|sent)/i],
    [409, 'apply.already_applied', undefined, /already applied/i],
    [409, 'apply.blocklist_match', { entries: [ENTRIES[0]] }, /blocklist.*Exemple Group|Exemple Group.*blocklist/i],
    [403, 'apply.human_only', undefined, /only a person/i],
    [404, 'apply.application_not_found', undefined, /not found/i],
  ])('%i %s', async (status, code, details, text) => {
    const { server } = await openReview({}, inTurn(refused(status, code, details ? { details } : {})))
    await approve()
    expect(alerts()).toMatch(text)
    expect(document.body.textContent).not.toContain('server text')
    expect(dialog()).toBeNull()
    expect(approvals(server)).toHaveLength(1)
  })

  it('409 apply.snapshot_outdated loads the Application again and sends nothing more', async () => {
    const { server } = await openReview({}, inTurn(refused(409, 'apply.snapshot_outdated')))
    await approve()
    expect(alerts()).toMatch(/changed/i)
    expect(server.calls('GET', `/apply/applications/${appId(1)}`)).toHaveLength(2)
    expect(approvals(server)).toHaveLength(1)
  })

  it('422 apply.incomplete names what is missing', async () => {
    await openReview({}, inTurn(refused(422, 'apply.incomplete',
      { details: { open_items: [{ kind: 'answer_expired', ref_id: 'q1' }] } })))
    await approve()
    expect(`${alerts()} ${blockers()}`).toContain(PERMIT)
  })

  it('422 apply.fact_without_source names the fact', async () => {
    await openReview({}, inTurn(refused(422, 'apply.fact_without_source',
      { details: { facts: [{ fact_id: 'f9', text: 'Speaks fluent French' }] } })))
    await approve()
    expect(`${alerts()} ${blockers()}`).toContain('Speaks fluent French')
    expect(`${alerts()} ${blockers()}`).toMatch(/source/i)
  })

  // The server names the state and the content before the old copy, thus an old screen gets these codes
  it.each([
    ['apply.incomplete', { open_items: [{ kind: 'answer_missing', ref_id: 'q1' }] },
      { status: 'needs_input', questions: [permit({ value: null, source: null })], open_items: [openItem('answer_missing', 'q1')] },
      () => expect(group(PERMIT).textContent).toMatch(/no answer/i)],
    ['apply.fact_without_source', { facts: [{ fact_id: 'f2', text: UNSOURCED }] },
      { status: 'needs_input', facts: [unsourced()], open_items: [openItem('fact_without_source', 'f2')] },
      () => expect(button(/confirm fact/i)).toBeTruthy()],
    ['apply.invalid_state', { status: 'preparing' }, { status: 'preparing' },
      () => expect(approveButton()).toBeNull()],
  ])('%s shows the current content and keeps its message', async (code, details, next, look) => {
    const { server } = await openReview({}, {
      [`POST ${APPROVAL}`]: (req, state) => { state.detail = detail(next); return refused(409, code, { details }) },
    })
    await approve()
    look()
    expect(alerts()).not.toBe('')
    expect(approvals(server)).toHaveLength(1)
  })

  it('422 apply.invalid_value of a reused Idempotency-Key uses a new key the next time', async () => {
    const { keys } = await openReview({}, inTurn(
      refused(422, 'apply.invalid_value', { details: { field: 'Idempotency-Key' } })))
    await approve()
    expect(alerts()).toMatch(/try again/i)
    await approve()
    expect(keys()).toHaveLength(2)
    expect(keys()[1]).not.toBe(keys()[0])
  })

  it('403 apply.pin_required asks for the PIN and then approves the same copy', async () => {
    const { server } = await openReview({}, inTurn(refused(403, 'apply.pin_required')))
    await approve()
    expect(pinCells()).toHaveLength(4)
    await typePin('4821')
    expect(approvals(server).map((c) => c.body.snapshot_sha256)).toEqual([SHA_1, SHA_1])
  })

  it('403 apply.pin_not_set asks to set a PIN', async () => {
    const { server } = await openReview({}, inTurn(refused(403, 'apply.pin_not_set')))
    await approve()
    expect(inDialog().getByRole('link', { name: /pin/i })).toBeTruthy()
    expect(approvals(server)).toHaveLength(1)
  })

  it('gives no confirmation for an exact Blocklist match or a repeated application', async () => {
    for (const code of ['apply.blocklist_match', 'apply.already_applied']) {
      const view = await openReview({}, inTurn(refused(409, code, { details: { entries: ENTRIES } })))
      await approve()
      expect(screen.queryByRole('button', { name: /another|anyway|different/i })).toBeNull()
      view.unmount()
    }
  })
})

describe('Approval · similar company (AC-17)', () => {
  it('shows the entries in a dialog and sends nothing without a choice', async () => {
    const { server } = await openReview({}, inTurn(similarCompany()))
    await approve()
    expect(dialog().textContent).toContain('Exemple Group')
    expect(dialog().textContent).toContain('Exampel AG')
    await click(button(/cancel/i, inDialog()))
    expect(dialog()).toBeNull()
    expect(approvals(server)).toHaveLength(1)
  })

  it('sends all entry ids with a new key after the explicit choice', async () => {
    const { server, keys } = await openReview({}, inTurn(similarCompany()))
    await approve()
    await click(button(/another company|different company/i, inDialog()))
    expect(approvals(server)[1].body).toMatchObject({
      snapshot_sha256: SHA_1, different_company_entry_ids: [appId(40), appId(41)],
    })
    expect(keys()[1]).not.toBe(keys()[0])
    expect(dialog()).toBeNull()
  })
})

describe('Approval · similar role (AC-23)', () => {
  it('shows the earlier applications and sends nothing without a choice', async () => {
    const { server } = await openReview({}, inTurn(similarRole()))
    await approve()
    expect(dialog().textContent).toContain('Senior Role number 1')
    expect(dialog().textContent).toContain('Role number 1 (m/w/d)')
    await click(button(/cancel/i, inDialog()))
    expect(approvals(server)).toHaveLength(1)
  })

  it('sends one id for each earlier application after the explicit choice', async () => {
    const { server } = await openReview({}, inTurn(similarRole()))
    await approve()
    await click(button(/another role|different role/i, inDialog()))
    expect(refs(approvals(server)[1].body.different_role_from))
      .toEqual([{ package_id: appId(21) }, { application_id: appId(22) }])
  })

  it('asks for the two confirmations one after the other and keeps the first', async () => {
    const { server } = await openReview({}, inTurn(similarCompany(), similarRole()))
    await approve()
    await click(button(/another company|different company/i, inDialog()))
    expect(approvals(server)).toHaveLength(2)
    await click(button(/another role|different role/i, inDialog()))
    const last = approvals(server)[2].body
    expect(last.different_company_entry_ids).toEqual([appId(40), appId(41)])
    expect(refs(last.different_role_from)).toHaveLength(2)
  })
})

describe('Approval · current employer (AC-18)', () => {
  const EMPLOYER = '/apply/current-employer'
  const missing = () => ({
    ...inTurn(refused(422, 'apply.current_employer_missing')),
    [`PUT ${EMPLOYER}`]: () => ok({}),
  })

  it('opens a dialog and saves nothing without a choice', async () => {
    const { server } = await openReview({}, missing())
    await approve()
    await click(button(/cancel/i, inDialog()))
    expect(server.calls('PUT', EMPLOYER)).toEqual([])
    expect(approvals(server)).toHaveLength(1)
  })

  it('confirms that there is none only after the click, and does not approve by itself', async () => {
    const { server } = await openReview({}, missing())
    await approve()
    await click(button(/no current employer/i, inDialog()))
    expect(server.calls('PUT', EMPLOYER).map((c) => c.body)).toEqual([{ no_current_employer: true }])
    expect(approvals(server)).toHaveLength(1)
    expect(approveButton()).toBeTruthy()
  })

  it('asks for the related companies, one on each line', async () => {
    const { server } = await openReview({}, missing())
    await approve()
    await type(inDialog().getByRole('textbox', { name: /current employer/i }), 'Old Employer SE')
    await type(inDialog().getByRole('textbox', { name: /related companies/i }), 'Old Labs GmbH\n\n Old Cloud AG ')
    await click(button(/save employer/i, inDialog()))
    expect(server.calls('PUT', EMPLOYER)[0].body)
      .toEqual({ name: 'Old Employer SE', related: ['Old Labs GmbH', 'Old Cloud AG'] })
  })

  it('saves the name of the current employer', async () => {
    const { server } = await openReview({}, missing())
    await approve()
    await type(inDialog().getByRole('textbox', { name: /current employer/i }), 'Old Employer SE')
    await click(button(/save employer/i, inDialog()))
    expect(server.calls('PUT', EMPLOYER)[0].body).toEqual({ name: 'Old Employer SE', related: [] })
    expect(inReview()).toBeTruthy()
  })
})
