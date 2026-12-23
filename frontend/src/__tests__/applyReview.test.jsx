// T32 · The review of one Application and its Approval: what the Job Seeker sees, what
// stops Approval, and which copy the Approval names (AC-01, AC-02, AC-04, AC-05, AC-19, AC-24).
import { fireEvent, within } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import { appId, ok, refused, deferred, settle, click, rowOf } from './applyHarness'
import {
  DETAIL, APPROVAL, SHA_1, SHA_2, PERMIT, WHY, SALARY, REQUIRED_CONSENT, TALENT_CONSENT, FACT, UNSOURCED,
  question, permit, openAnswer, unsourced, openItem, snapshot, detail, queued, openReview, inReview, group,
  textbox, button, approveButton, approve, type, isChecked, plainText, alerts, blockers,
} from './applyReviewHarness'

const approvals = (server) => server.calls('POST', APPROVAL)

describe('Review · what the Job Seeker sees (AC-01)', () => {
  it('shows each question with its answer, each fact and the two documents', async () => {
    await openReview()
    expect(group(PERMIT).textContent).toContain('Ja')
    expect(textbox(WHY).value).toBe('Draft text of the model')
    expect(group(FACT)).toBeTruthy()
    expect(button(/open cv/i)).toBeTruthy()
    expect(button(/open cover letter/i)).toBeTruthy()
  })

  it.each([
    ['model_draft', /model draft|draft (of|by) the (local )?(ai|model)|written by the (local )?(ai|model)/i],
    ['verified_answer', /verified answer/i],
    ['master_cv', /master cv/i],
    ['job_seeker', /(you (wrote|changed|typed|edited))|your (own )?(text|change)/i],
  ])('names the source %s of an answer', async (source, label) => {
    await openReview({ questions: [openAnswer('Some text', { source })] })
    expect(plainText(group(WHY))).toMatch(label)
  })

  it('does not mark a Verified Answer as text of the model', async () => {
    await openReview()
    expect(plainText(group(PERMIT))).not.toMatch(/model|draft/i)
    expect(plainText(group(WHY))).toMatch(/model|draft/i)
  })

  it('gives no answer control for the upload of the CV', async () => {
    await openReview({ questions: [question('resume', 'Resume/CV')] })
    expect(inReview().queryByRole('textbox')).toBeNull()
    expect(inReview().queryByRole('button', { name: /save as verified/i })).toBeNull()
  })

  it('has no cover letter button for a copy without a letter', async () => {
    await openReview({ current_snapshot: snapshot(SHA_1, { has_cover_letter: false }) })
    expect(button(/open cv/i)).toBeTruthy()
    expect(inReview().queryByRole('button', { name: /cover letter/i })).toBeNull()
  })

  it('warns that the employer is not known (AC-19)', async () => {
    await openReview({ company: null, reason_code: 'employer_unknown' })
    expect(inReview().getAllByText(/employer is (not known|unknown)|unknown employer/i).length).toBeGreaterThan(0)
  })

  it('has an accessible name for each control', async () => {
    const { container } = await openReview({ facts: [unsourced()] })
    inReview()
    const unnamed = [...container.querySelectorAll('button, input, textarea, select, [role="checkbox"], [role="button"]')]
      .filter((el) => !(el.getAttribute('aria-label') || el.textContent.trim() || el.labels?.length
        || el.getAttribute('aria-labelledby') || el.getAttribute('title')))
    expect(unnamed.map((el) => el.outerHTML.slice(0, 80))).toEqual([])
  })
})

describe('Review · consents (AC-24)', () => {
  it('leaves an optional consent empty and accepts nothing by itself', async () => {
    const { server } = await openReview()
    expect(isChecked(inReview().getByRole('checkbox', { name: (n) => n.includes(TALENT_CONSENT) }))).toBe(false)
    expect(server.sent.filter((c) => c.method !== 'GET')).toEqual([])
  })

  it('shows the full text of a required consent, without a cut', async () => {
    await openReview()
    let node = inReview().getByText(REQUIRED_CONSENT)
    for (; node && node !== document.body; node = node.parentElement) {
      expect(node.style.textOverflow).not.toBe('ellipsis')
    }
  })

  it('sends an optional consent only after the choice of the Job Seeker', async () => {
    const { server } = await openReview({}, { [`PATCH ${DETAIL}`]: () => ok(detail()) })
    await click(inReview().getByRole('checkbox', { name: (n) => n.includes(TALENT_CONSENT) }))
    const [call] = server.calls('PATCH', DETAIL)
    expect(call.body.consents).toEqual([{ consent_id: 'c2', accepted: true }])
  })
})

describe('Review · what stops Approval (AC-02, AC-04)', () => {
  const blocked = {
    status: 'needs_input',
    questions: [permit({ value: null, source: null }), question('q3', SALARY, { kind: 'salary' }), openAnswer()],
    facts: [unsourced()],
  }
  it.each([
    ['answer_missing', 'q3', SALARY],
    ['answer_to_confirm', 'q3', SALARY],
    ['answer_expired', 'q1', PERMIT],
    ['fact_without_source', 'f2', UNSOURCED],
    ['document_missing', 'cv', 'CV'],
    ['document_missing', 'cover_letter', 'over letter'],
  ])('names the open item %s of %s and sends no Approval', async (kind, ref, name) => {
    const { server } = await openReview({ ...blocked, open_items: [openItem(kind, ref)] })
    expect(blockers()).toContain(name)
    const found = approveButton()
    if (found) await click(found)
    expect(approvals(server)).toEqual([])
  })

  it('names all open items at one time', async () => {
    await openReview({ ...blocked, open_items: [openItem('answer_missing', 'q3'), openItem('fact_without_source', 'f2')] })
    expect(blockers()).toContain(SALARY)
    expect(blockers()).toContain(UNSOURCED)
  })

  it('shows that a fact has no source and offers to confirm or remove it', async () => {
    await openReview({ status: 'needs_input', facts: [unsourced()], open_items: [openItem('fact_without_source', 'f2')] })
    expect(plainText(group(UNSOURCED))).toMatch(/no source/i)
    expect(button(/confirm/i, within(group(UNSOURCED)))).toBeTruthy()
    expect(button(/remove|delete/i, within(group(UNSOURCED)))).toBeTruthy()
  })

  it.each(['preparing', 'approved', 'submitted', 'unconfirmed', 'withdrawn', 'closed'])(
    'sends no Approval in the state %s', async (status) => {
      const { server } = await openReview({ status })
      const found = approveButton()
      if (found) await click(found)
      expect(approvals(server)).toEqual([])
    })

  it('sends no Approval without a copy', async () => {
    const { server } = await openReview({ current_snapshot: null })
    const found = approveButton()
    if (found) await click(found)
    expect(approvals(server)).toEqual([])
  })
})

describe('Review · Approval of the copy on the screen (AC-05)', () => {
  it('sends the hash of the shown copy with an Idempotency-Key, and shows the queue', async () => {
    const { server, keys } = await openReview({}, {
      [`POST ${APPROVAL}`]: (req, state) => { state.detail = detail({ status: 'approved' }); return queued() },
    })
    await approve()
    expect(approvals(server).map((c) => c.body.snapshot_sha256)).toEqual([SHA_1])
    expect(approvals(server)[0].body.different_company_entry_ids || []).toEqual([])
    expect(approvals(server)[0].body.different_role_from || []).toEqual([])
    expect(keys()[0]).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i)
    expect(inReview().getAllByText(/queue|approved/i).length).toBeGreaterThan(0)
    const found = approveButton()
    if (found) await click(found)
    expect(approvals(server)).toHaveLength(1)
  })

  it('sends one Approval for a double click', async () => {
    const slow = deferred()
    const { server } = await openReview({}, { [`POST ${APPROVAL}`]: () => slow.promise })
    const found = button(/^approve/i)
    fireEvent.click(found)
    fireEvent.click(found)
    await settle()
    expect(approvals(server)).toHaveLength(1)
    slow.resolve(queued())
    await settle()
  })

  it('keeps the key for the same request after a failed call', async () => {
    let fail = true
    const { keys } = await openReview({}, {
      [`POST ${APPROVAL}`]: () => (fail ? { status: 500, data: {} } : queued()),
    })
    await approve()
    expect(alerts()).toMatch(/try again|did not|not approved|failed/i)
    fail = false
    await approve()
    expect(keys()).toHaveLength(2)
    expect(keys()[1]).toBe(keys()[0])
  })

  it('after apply.snapshot_outdated shows the new copy and approves only after a new click', async () => {
    let stale = true
    const { server, keys } = await openReview({}, {
      [`POST ${APPROVAL}`]: (req, state) => {
        if (!stale) return queued()
        stale = false
        state.detail = detail({ questions: [openAnswer('Text of the new copy')], current_snapshot: snapshot(SHA_2, { version: 2 }) })
        return refused(409, 'apply.snapshot_outdated')
      },
    })
    await approve()
    expect(server.calls('GET', DETAIL)).toHaveLength(2)
    expect(textbox(WHY).value).toBe('Text of the new copy')
    expect(alerts()).toMatch(/(look|examine|check|review|read)[^|]*again/i)
    expect(approvals(server)).toHaveLength(1)
    await approve()
    expect(approvals(server).map((c) => c.body.snapshot_sha256)).toEqual([SHA_1, SHA_2])
    expect(keys()[1]).not.toBe(keys()[0])
  })

  it('never sends the old hash after a change of the draft', async () => {
    const slow = deferred()
    let changed = false
    const { server } = await openReview({}, {
      [`PATCH ${DETAIL}`]: () => { changed = true; return ok(detail()) },
      [`GET ${DETAIL}`]: () => (changed ? slow.promise : null),
      [`POST ${APPROVAL}`]: () => queued(),
    })
    await type(textbox(WHY), 'My own text')
    await click(button(/save for this application/i, within(group(WHY))))
    const early = approveButton()
    if (early) await click(early)
    expect(approvals(server)).toEqual([])
    slow.resolve(ok(detail({ questions: [openAnswer('My own text', { source: 'job_seeker' })], current_snapshot: snapshot(SHA_2) })))
    await settle()
    expect(textbox(WHY).value).toBe('My own text')
    await approve()
    expect(approvals(server).map((c) => c.body.snapshot_sha256)).toEqual([SHA_2])
  })

  it('sends no old hash when the new copy does not load', async () => {
    let changed = false
    const { server } = await openReview({}, {
      [`PATCH ${DETAIL}`]: () => { changed = true; return ok(detail()) },
      [`GET ${DETAIL}`]: () => (changed ? { status: 500, data: {} } : null),
    })
    await type(textbox(WHY), 'My own text')
    await click(button(/save for this application/i, within(group(WHY))))
    const found = approveButton()
    if (found) await click(found)
    expect(approvals(server)).toEqual([])
    expect(alerts()).toMatch(/load|try again/i)
    expect(textbox(WHY).value).toBe('My own text')
  })

  it('names a required consent that is not accepted', async () => {
    await openReview({
      status: 'needs_input', reason_code: 'consent_not_allowed',
      consents: [
        { consent_id: 'c1', text: REQUIRED_CONSENT, required: true, accepted: false },
        { consent_id: 'c2', text: TALENT_CONSENT, required: false, accepted: false },
      ],
    })
    expect(blockers()).toContain(REQUIRED_CONSENT)
    expect(blockers()).not.toContain(TALENT_CONSENT)
  })

  it('sends no Approval while a typed text is not saved', async () => {
    const { server } = await openReview()
    await type(textbox(WHY), 'Not saved yet')
    const found = approveButton()
    if (found) await click(found)
    expect(approvals(server)).toEqual([])
  })

  it('does not put the text of one Application into the next one', async () => {
    await openReview()
    await type(textbox(WHY), 'Text for the first employer')
    await click(rowOf('Role number 2'))
    expect(textbox(WHY).value).toBe('Second draft')
    expect(appId(2)).not.toBe(appId(1))
  })
})
