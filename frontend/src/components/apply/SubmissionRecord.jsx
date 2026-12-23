// The record of one Submission: the exact copy that went out (AC-03, AC-20), the actual
// result (AC-21), the error mark (AC-16) and the deletion of the copies (AC-31).
// Text of the employer and of the form shows as text only.
import React, { useCallback, useEffect, useRef, useState } from 'react'
import ConfirmDialog from '../../ConfirmDialog'
import { errorText, getSubmission, markSubmissionError, resolveSubmissionResult } from '../../applyApi'
import { Button, Card, Helper, Notice, SectionHead } from '../../ui'
import { reasonLabel } from './ApplyList'
import { day, LINE, useCommand } from './BlocklistSettings'
import DeleteCopies from './DeleteCopies'
import DocumentButtons from './DocumentButtons'
import { FormLink } from './HandoffPanel'
import { answerText } from './QuestionList'
import { stateLabel } from './SubmissionQueue'

const ACTIVE = ['queued', 'running', 'clicking']
const MARKABLE = ['confirmed', 'unconfirmed', 'failed']
const METHOD = { approval: 'Approval', unattended: 'Unattended Mode' }
const TIMES = [['created_at', 'Queued'], ['approved_at', 'Approved'], ['clicked_at', 'Send button pressed'],
  ['finished_at', 'Finished'], ['resolved_at', 'Result given by you']]
const COLUMN = { display: 'flex', flexDirection: 'column', gap: 8 }
const TEXT = { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }

const when = (iso) => `${day(iso)}, ${new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })}`

const direct = (action) => action()

// A new `refreshKey` reads the record again. This read does not ask for the PIN: nobody
// pressed a button. If it fails, the old record stays with a message and a Retry.
function useRecord(id, guard, refreshKey) {
  const [view, setView] = useState({ record: null, error: '' })
  const latest = useRef(0)
  const load = useCallback(async (ask = guard) => {
    const mine = ++latest.current
    try {
      const record = await ask(() => getSubmission(id))
      if (record && mine === latest.current) setView({ record, error: '' })
    } catch (error) {
      if (mine !== latest.current) return
      setView((v) => ({ ...v, error: errorText(error, 'The record did not load. It can be old.') }))
    }
  }, [id, guard])
  useEffect(() => { load() }, [load])
  const seen = useRef(refreshKey)
  useEffect(() => {
    if (seen.current === refreshKey) return
    seen.current = refreshKey
    load(direct)
  }, [refreshKey, load])
  return { ...view, load }
}

function Summary({ record }) {
  const marked = record.marked_error_at
  return (
    <>
      <span>{`${record.title} · ${record.company || 'Unknown employer'}`}</span>
      <Helper>{[stateLabel(record.status), reasonLabel(record.reason_code)].filter(Boolean).join(' · ')}</Helper>
      <Helper>{`Method: ${METHOD[record.mode] || record.mode}`}</Helper>
      {TIMES.filter(([field]) => record[field]).map(([field, label]) => (
        <Helper key={field}>{`${label}: ${when(record[field])}`}</Helper>
      ))}
      {marked && <Helper>{`Marked as wrong on ${day(marked)}.`}</Helper>}
      {record.reason_detail && <Helper style={TEXT}>{record.reason_detail}</Helper>}
      {record.confirmation_text && (
        <>
          <SectionHead>Confirmation of the employer</SectionHead>
          <span style={TEXT}>{record.confirmation_text}</span>
        </>
      )}
    </>
  )
}

function Items({ title, items, keyOf, children }) {
  if (!items.length) return null
  return (
    <>
      <SectionHead>{title}</SectionHead>
      <ul style={{ margin: 0, paddingLeft: 18 }}>
        {items.map((item) => <li key={keyOf(item)} style={TEXT}>{children(item)}</li>)}
      </ul>
    </>
  )
}

function Copy({ content, guard }) {
  return (
    <>
      <FormLink url={content.form_url} />
      {content.snapshot && <DocumentButtons snapshot={content.snapshot} guard={guard} />}
      <Items title="Answers" items={content.questions} keyOf={(q) => q.question_id}>
        {(q) => <><Helper>{q.text}</Helper> <div>{answerText(q)}</div></>}
      </Items>
      <Items title="Consents" items={content.consents} keyOf={(c) => c.consent_id}>
        {(c) => <>{c.text} <Helper>{c.accepted ? '· Accepted' : '· Not accepted'}</Helper></>}
      </Items>
      <Items title="Facts" items={content.facts} keyOf={(f) => f.fact_id}>{(f) => f.text}</Items>
    </>
  )
}

function Unconfirmed({ onResult }) {
  return (
    <Notice>
      <Helper>
        First look for a confirmation of the employer in your email or on the form. Then say what occurred.
        The system does not try again by itself.
      </Helper>
      <div style={LINE}>
        <Button variant="secondary" size="sm" onClick={() => onResult(true)}>It was received</Button>
        <Button variant="secondary" size="sm" onClick={() => onResult(false)}>It was not received</Button>
      </div>
    </Notice>
  )
}

export default function SubmissionRecord({ submissionId, refreshKey, guard, onChanged }) {
  const { record, error: loadError, load } = useRecord(submissionId, guard, refreshKey)
  const { run, error } = useCommand(guard)
  const [asking, setAsking] = useState(false)
  const command = (action) => run(action, async () => { await load(); onChanged() }, () => load())
  const confirm = () => {
    setAsking(false)
    command(() => markSubmissionError(record.id))
  }
  if (!record && !loadError) return null

  return (
    <Card>
      <section aria-label="Submission record" style={COLUMN}>
        <SectionHead>Submission record</SectionHead>
        {loadError && (
          <div role="alert">
            <Notice tone="bad" action={<Button variant="secondary" size="sm" onClick={() => load()}>Retry</Button>}>
              <Helper>{loadError}</Helper>
            </Notice>
          </div>
        )}
        {error && <div role="alert"><Notice tone="bad"><Helper>{error}</Helper></Notice></div>}
        {record && (
          <>
            <Summary record={record} />
            {record.status === 'unconfirmed' && (
              <Unconfirmed onResult={(received) => command(() => resolveSubmissionResult(record.id, received))} />
            )}
            {record.content
              ? <Copy content={record.content} guard={guard} />
              : <Helper>The copies are deleted.</Helper>}
            <div style={LINE}>
              {MARKABLE.includes(record.status) && !record.marked_error_at && (
                <Button variant="secondary" size="sm" onClick={() => setAsking(true)}>Mark as wrong</Button>
              )}
              {record.content && !ACTIVE.includes(record.status) && (
                <DeleteCopies applicationId={record.package_id} command={command} />
              )}
            </div>
          </>
        )}
      </section>
      {asking && (
        <ConfirmDialog title="Mark as wrong?" label="Mark as wrong"
          body="Unattended Mode goes off. The Trial Run starts again from zero."
          danger onCancel={() => setAsking(false)} onConfirm={confirm} />
      )}
    </Card>
  )
}
