// Approval of the copy on the screen, and what stops it (AC-02, AC-04, AC-05).
import React, { useState } from 'react'
import { applicationPath, errorCode, errorText } from '../../applyApi'
import { Button, Helper, Notice } from '../../ui'
import { CurrentEmployerDialog, SimilarCompanyDialog, SimilarRoleDialog } from './ApproveDialogs'
import { useIdempotentPost } from './PrepareButton'

const OPEN_ITEM = {
  answer_missing: 'No answer',
  answer_to_confirm: 'Confirm the answer',
  answer_expired: 'The answer is expired',
  fact_without_source: 'A fact has no source',
  document_missing: 'A document is missing',
}
const DOCUMENTS = { cv: 'CV', cover_letter: 'Cover letter' }

function itemName(data, { kind, ref_id: ref }) {
  const found = kind === 'fact_without_source'
    ? data.facts.find((f) => f.fact_id === ref) : data.questions.find((q) => q.question_id === ref)
  const name = kind === 'document_missing' ? DOCUMENTS[ref] : found?.text
  return `${OPEN_ITEM[kind] || 'Missing'}: ${name || DOCUMENTS[ref] || ref}`
}

function refusalText(error, data) {
  const details = error?.response?.data?.details || {}
  const list = (items, name) => (items || []).map(name).join('; ')
  switch (errorCode(error)) {
    case 'apply.snapshot_outdated':
      return 'The content changed. Examine it again before you approve.'
    case 'apply.vacancy_closed':
      return 'The employer closed the vacancy.'
    case 'apply.submission_exists':
      return 'This Application has a Submission already.'
    case 'apply.already_applied':
      return 'You have already applied for this vacancy.'
    case 'apply.blocklist_match':
      return `The company is on the Blocklist: ${list(details.entries, (e) => e.name)}`
    case 'apply.incomplete':
      return `The Application is not complete. ${list(details.open_items, (i) => itemName(data, i))}`
    case 'apply.fact_without_source':
      return `A fact has no source: ${list(details.facts, (f) => f.text)}`
    case 'apply.invalid_value':
      if (details.field === 'Idempotency-Key') return 'The request was not accepted. Try again.'
      return errorText(error)
    default:
      return errorText(error, 'The Application was not approved. Try again.')
  }
}

// The Approval request. A confirmation opens a dialog and adds its ids to the next request.
function useApproval({ data, guard, reload }) {
  const [message, setMessage] = useState('')
  const [asked, setAsked] = useState(null)   // null | { code, details, extra }
  const { post, sending } = useIdempotentPost()

  const approve = async (extra = {}) => {
    setMessage('')
    setAsked(null)
    const body = { snapshot_sha256: data.current_snapshot.sha256, ...extra }
    try {
      if (await guard(() => post(`${applicationPath(data.id)}/approval`, body))) await reload()
    } catch (error) {
      const code = errorCode(error)
      if (['apply.company_similar', 'apply.role_similar', 'apply.current_employer_missing'].includes(code)) {
        setAsked({ code, details: error.response.data.details, extra })
        return
      }
      setMessage(refusalText(error, data))
      await reload()   // the content or the state on the screen can be old
    }
  }

  return { approve, asked, message, sending, close: () => setAsked(null) }
}

function Confirmation({ approval, guard, onSaved }) {
  const { asked, approve, close } = approval
  if (asked?.code === 'apply.company_similar') {
    return (
      <SimilarCompanyDialog entries={asked.details.entries} onCancel={close}
        onConfirm={(ids) => approve({ ...asked.extra, different_company_entry_ids: ids })} />
    )
  }
  if (asked?.code === 'apply.role_similar') {
    return (
      <SimilarRoleDialog previous={asked.details.previous} onCancel={close}
        onConfirm={(refs) => approve({ ...asked.extra, different_role_from: refs })} />
    )
  }
  return asked ? <CurrentEmployerDialog guard={guard} onSaved={onSaved} onCancel={close} /> : null
}

export default function ApproveBar({ review }) {
  const { data, unsaved, locked, guard } = review
  const approval = useApproval(review)
  const [saved, setSaved] = useState(false)
  const shown = ['ready', 'needs_input'].includes(data.status)
  const blockers = [
    ...data.open_items.map((item) => itemName(data, item)),
    ...data.consents.filter((c) => c.required && !c.accepted)
      .map((c) => `Accept the required consent: ${c.text}`),
    ...(unsaved ? ['Save the text that you typed'] : []),
    ...(data.current_snapshot ? [] : ['There is no copy of the documents']),
  ]
  const ready = data.status === 'ready' && !blockers.length && !locked

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {approval.message && <div role="alert"><Notice tone="bad"><Helper>{approval.message}</Helper></Notice></div>}
      {saved && <Helper>The employer is saved. Examine the Application and approve it again.</Helper>}
      {shown && (
        <>
          {blockers.length > 0 && (
            <ul aria-label="Missing before approval" style={{ margin: 0, paddingLeft: 18 }}>
              {blockers.map((text) => <li key={text}><Helper>{text}</Helper></li>)}
            </ul>
          )}
          <Button as="button" disabled={!ready} busy={approval.sending} style={{ alignSelf: 'flex-start' }}
            onClick={() => { setSaved(false); approval.approve() }}>Approve</Button>
        </>
      )}
      <Confirmation approval={approval} guard={guard}
        onSaved={() => { approval.close(); setSaved(true) }} />
    </div>
  )
}
