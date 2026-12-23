// T32 · Answers, the open answer, facts, withdrawal and a new preparation
// (AC-02, AC-07, AC-08, AC-38). A failed call keeps the typed text.
import { within } from '@testing-library/react'
import { describe, it, expect, vi, afterEach } from 'vitest'
import { appId, ok, refused, click, dialog } from './applyHarness'
import {
  DETAIL, PERMIT, WHY, SALARY, FACT, UNSOURCED, answerPath, factPath, question, permit, openAnswer,
  unsourced, openItem, verified, detail, openReview, inReview, group, textbox, button, type, choose,
  plainText, alerts, inDialog,
} from './applyReviewHarness'

afterEach(() => vi.restoreAllMocks())

const salary = (over = {}) => question('q3', SALARY, { kind: 'salary', ...over })
const missingSalary = (item = openItem('answer_missing', 'q3')) =>
  ({ status: 'needs_input', questions: [salary()], open_items: [item] })

describe('Review · answers (AC-07, AC-09)', () => {
  it('offers no guess for a missing answer and saves the typed one as a Verified Answer', async () => {
    const { server } = await openReview(missingSalary(), {
      [`POST ${answerPath('q3')}`]: (req, state) => {
        state.detail = detail({ questions: [salary({ value: '80000', source: 'verified_answer' })] })
        return ok(state.detail)
      },
    })
    expect(textbox(SALARY).value).toBe('')
    await type(textbox(SALARY), '80000')
    await click(button(/save as verified answer/i))
    expect(server.calls('POST', answerPath('q3'))[0].body).toMatchObject({ kind: 'salary', value: '80000' })
    expect(textbox(SALARY).value).toBe('80000')
    expect(plainText(group(SALARY))).toMatch(/verified answer/i)
  })

  it('takes a choice of the form and sends the country of the question', async () => {
    const empty = permit({ value: null, source: null, verified_answer_id: null })
    const { server } = await openReview(
      { status: 'needs_input', questions: [empty], open_items: [openItem('answer_missing', 'q1')] },
      { [`POST ${answerPath('q1')}`]: () => ok(detail()) })
    await choose(within(group(PERMIT)), /answer/i, /^ja$/i)
    await click(button(/save as verified answer/i))
    expect(server.calls('POST', answerPath('q1'))[0].body).toEqual({ kind: 'work_permit', country: 'DE', value: 'Ja' })
  })

  it('asks for the country when the form names none', async () => {
    const visa = question('q4', 'Do you need a visa?', { kind: 'visa_sponsorship_now' })
    const { server } = await openReview(
      { status: 'needs_input', questions: [visa], open_items: [openItem('answer_missing', 'q4')] },
      { [`POST ${answerPath('q4')}`]: () => ok(detail()) })
    await type(textbox('Do you need a visa?'), 'no')
    await type(inReview().getByRole('textbox', { name: /country/i }), 'US')
    await click(button(/save as verified answer/i))
    expect(server.calls('POST', answerPath('q4'))[0].body).toEqual({ kind: 'visa_sponsorship_now', country: 'US', value: 'no' })
  })

  it.each(['answer_to_confirm', 'answer_expired'])('shows the probable answer of %s and confirms it on one click', async (kind) => {
    const { server } = await openReview(missingSalary(openItem(kind, 'q3', verified())),
      { [`POST ${answerPath('q3')}`]: () => ok(detail()) })
    expect(group(SALARY).textContent).toContain('70000 EUR')
    expect(server.calls('POST', answerPath('q3'))).toEqual([])
    await click(button(/confirm this answer/i))
    expect(server.calls('POST', answerPath('q3'))[0].body).toEqual({ verified_answer_id: appId(50) })
  })

  it.each([
    [422, 'apply.country_mismatch', /another country/i],
    [422, 'apply.invalid_value', /not valid|missing/i],
    [404, 'apply.answer_not_found', /not found|does not exist|removed/i],
    [409, 'apply.invalid_state', /state/i],
    [503, 'apply.copy_failed', /pdf|nothing was saved|not saved/i],
  ])('keeps the typed answer after %i %s', async (status, code, text) => {
    await openReview(missingSalary(), { [`POST ${answerPath('q3')}`]: () => refused(status, code) })
    await type(textbox(SALARY), '90000')
    await click(button(/save as verified answer/i))
    expect(alerts()).toMatch(text)
    expect(alerts()).not.toContain('server text')
    expect(textbox(SALARY).value).toBe('90000')
  })
})

describe('Review · the open answer (AC-08)', () => {
  it('saves a change only for this Application', async () => {
    const { server } = await openReview({}, { [`PATCH ${DETAIL}`]: () => ok(detail()) })
    await type(textbox(WHY), 'Because of the product')
    await click(button(/save for this application/i, within(group(WHY))))
    expect(server.calls('PATCH', DETAIL)[0].body.open_answers).toEqual([{ question_id: 'q2', value: 'Because of the product' }])
    expect(server.calls('POST', answerPath('q2'))).toEqual([])
  })

  it('makes a Verified Answer only with its own action', async () => {
    const { server } = await openReview({}, { [`POST ${answerPath('q2')}`]: () => ok(detail()) })
    await click(button(/save as verified answer/i, within(group(WHY))))
    expect(server.calls('POST', answerPath('q2'))[0].body).toMatchObject({ kind: 'other', value: 'Draft text of the model' })
    expect(server.calls('PATCH', DETAIL)).toEqual([])
  })

  it.each([
    [503, 'apply.copy_failed', /pdf|nothing was saved|not saved/i],
    [422, 'apply.verified_answer_required', /verified answer/i],
    [409, 'apply.invalid_state', /state/i],
    [403, 'apply.human_only', /only a person/i],
  ])('keeps the typed text after %i %s, and logs none of it', async (status, code, text) => {
    const logs = ['log', 'info', 'warn', 'error', 'debug'].map((name) => vi.spyOn(console, name))
    await openReview({}, { [`PATCH ${DETAIL}`]: () => refused(status, code) })
    await type(textbox(WHY), 'My private reason')
    await click(button(/save for this application/i, within(group(WHY))))
    expect(alerts()).toMatch(text)
    expect(textbox(WHY).value).toBe('My private reason')
    expect(logs.flatMap((l) => l.mock.calls).map((a) => a.map(String).join(' ')).join(' ')).not.toContain('My private reason')
  })
})

describe('Review · facts without a source (AC-02)', () => {
  const blocked = { status: 'needs_input', facts: [unsourced()], open_items: [openItem('fact_without_source', 'f2')] }
  const confirmFact = () => button(/confirm/i, inReview())

  it('confirms the fact with its exact text', async () => {
    const { server } = await openReview(blocked, { [`POST ${factPath('f2')}`]: () => ok(detail()) })
    await click(confirmFact())
    expect(server.calls('POST', factPath('f2'))[0].body).toEqual({ text: UNSOURCED })
    expect(group(FACT)).toBeTruthy()
  })

  it('removes the fact with a draft change', async () => {
    const { server } = await openReview(blocked, { [`PATCH ${DETAIL}`]: () => ok(detail()) })
    await click(button(/remove|delete/i))
    if (dialog()) await click(button(/remove|delete/i, within(dialog())))
    expect(server.calls('PATCH', DETAIL)[0].body.fact_edits).toEqual([{ fact_id: 'f2', new_text: null }])
  })

  it('loads the Application again after apply.fact_changed', async () => {
    const { server } = await openReview(blocked, { [`POST ${factPath('f2')}`]: () => refused(409, 'apply.fact_changed') })
    await click(confirmFact())
    expect(alerts()).toMatch(/changed/i)
    expect(server.calls('GET', DETAIL)).toHaveLength(2)
    expect(server.calls('POST', factPath('f2'))).toHaveLength(1)
  })
})

describe('Review · withdraw and prepare again (AC-38)', () => {
  it('withdraws the Application and then offers no Approval', async () => {
    const { server } = await openReview({}, {
      [`POST ${DETAIL}/withdraw`]: (req, state) => { state.detail = detail({ status: 'withdrawn' }); return ok(state.detail) },
    })
    await click(button(/^withdraw/i))
    await click(button(/^withdraw/i, inDialog()))
    expect(server.calls('POST', `${DETAIL}/withdraw`)).toHaveLength(1)
    expect(inReview().getAllByText(/withdrawn/i).length).toBeGreaterThan(0)
    expect(inReview().queryByRole('button', { name: /^approve|^withdraw/i })).toBeNull()
  })

  it.each(['submitted', 'unconfirmed'])('offers no withdrawal in the state %s', async (status) => {
    await openReview({ status })
    expect(inReview().queryByRole('button', { name: /^withdraw/i })).toBeNull()
  })

  it('prepares again with an Idempotency-Key', async () => {
    const path = `${DETAIL}/prepare`
    const { server, configs } = await openReview({}, {
      [`POST ${path}`]: () => ({ status: 202, data: detail({ status: 'preparing' }) }),
    })
    await click(button(/prepare again/i))
    await click(button(/prepare again/i, inDialog()))
    expect(server.calls('POST', path).map((c) => c.body)).toEqual([{}])
    expect(configs.find((c) => c.url === path).headers['Idempotency-Key']).toBeTruthy()
  })

  it('tells why a new preparation did not start', async () => {
    await openReview({}, { [`POST ${DETAIL}/prepare`]: () => refused(409, 'apply.master_cv_not_confirmed') })
    await click(button(/prepare again/i))
    await click(button(/prepare again/i, inDialog()))
    expect(alerts()).toMatch(/master cv/i)
  })

  it.each([['withdraw', /^withdraw/i], ['prepare', /prepare again/i]])(
    'says before "%s" that the changes are lost, and Cancel sends nothing', async (path, name) => {
      const { server } = await openReview()
      await type(textbox(WHY), 'Not saved yet')
      await click(button(name))
      expect(dialog().textContent).toMatch(/changes[^.]*lost/i)
      await click(button(/cancel/i, inDialog()))
      expect(dialog()).toBeNull()
      expect(server.calls('POST', `${DETAIL}/${path}`)).toEqual([])
      expect(textbox(WHY).value).toBe('Not saved yet')
    })

  it('shows the permit answer as text of its own group', async () => {
    await openReview({ questions: [permit(), openAnswer()] })
    expect(group(PERMIT).textContent).not.toContain(WHY)
  })
})
