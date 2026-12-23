// The Verified Answers: add, change, confirm again, remove (AC-02, AC-07, AC-32, AC-40).
import React, { useState } from 'react'
import ConfirmDialog from '../../ConfirmDialog'
import { addAnswer, changeAnswer, listAnswers, removeAnswer } from '../../applyApi'
import { Button, Helper, Input, RemoveLink, Select, Tag } from '../../ui'
import { LINE, PagedRows, Part, day, useCommand, usePagedList } from './BlocklistSettings'

const KINDS = [
  ['work_permit', 'Work permit'],
  ['work_permit_type', 'Work permit type'],
  ['visa_sponsorship_now', 'Visa sponsorship needed now'],
  ['visa_sponsorship_future', 'Visa sponsorship needed in the future'],
  ['salary', 'Salary'],
  ['notice_period', 'Notice period'],
  ['start_date', 'Start date'],
  ['language_level', 'Language level'],
  ['fact', 'Fact'],
  ['other', 'Other'],
]
const KIND_LABEL = Object.fromEntries(KINDS)
const NEEDS_COUNTRY = ['work_permit', 'work_permit_type', 'visa_sponsorship_now', 'visa_sponsorship_future']
const answerId = (answer) => answer.id
const REGIONS = new Intl.DisplayNames(['en'], { type: 'region', fallback: 'none' })
const CODES = { UK: 'GB' }   // the code of the system is the ISO code

// The name of a country, or undefined if no country has this code.
const countryName = (code) => (/^[A-Z]{2}$/.test(code) ? REGIONS.of(code) : undefined)
const questionsOf = (answer) => (answer.phrasings || []).map((phrasing) => phrasing.text)

const cancelledText = (count) =>
  `${count} queued ${count === 1 ? 'application was' : 'applications were'} cancelled.`

const removalText = (answer) => [
  `${KIND_LABEL[answer.kind] || answer.kind}: ${answer.value}.`, ...questionsOf(answer),
  'The system cancels each application in the queue that uses this answer.',
].join(' ')

function AddAnswer({ onAdd, onInvalid }) {
  const [kind, setKind] = useState('work_permit')
  const [country, setCountry] = useState('')
  const [value, setValue] = useState('')

  const add = () => {
    if (NEEDS_COUNTRY.includes(kind) && !country) return onInvalid('This kind of answer needs a country code.')
    const code = CODES[country] || country
    if (code && !countryName(code)) return onInvalid('Enter the country as a code of 2 letters, for example DE.')
    if (!value.trim()) return onInvalid('Enter the answer.')
    const answer = { kind, value: value.trim(), ...(code && { country: code }) }
    return onAdd(answer, () => { setCountry(''); setValue('') })
  }

  return (
    <div style={LINE}>
      <Select ariaLabel="Kind" value={kind} options={KINDS} onPick={setKind} width="220px" />
      <Input ariaLabel="Country" placeholder="Country (DE)" value={country} maxLength={2}
        onChange={(text) => setCountry(text.toUpperCase())} style={{ width: 120 }} />
      <Input ariaLabel="Answer" placeholder="Answer" value={value} onChange={setValue} style={{ flex: '1 1 0' }} />
      <Button size="sm" onClick={add}>Add answer</Button>
    </div>
  )
}

function AnswerRow({ answer, onSave, onRemove }) {
  const [draft, setDraft] = useState(null)   // null | the new value
  const expired = !!answer.expires_at && new Date(answer.expires_at) < new Date()
  const save = () => {
    if (draft.trim()) onSave(answer.id, draft.trim(), () => setDraft(null))
  }

  return (
    <li style={{ ...LINE, padding: '6px 0' }}>
      <span>{KIND_LABEL[answer.kind] || answer.kind}</span>
      {answer.country && <Tag>{[answer.country, countryName(answer.country)].filter(Boolean).join(' · ')}</Tag>}
      <span style={{ flex: '1 1 0', minWidth: 0, overflowWrap: 'anywhere' }}>
        {answer.value}
        {questionsOf(answer).map((text) => <Helper key={text}>{text}</Helper>)}
      </span>
      <Helper>{`Confirmed ${day(answer.confirmed_at)}`}</Helper>
      {expired && <Tag tone="warn">{`Expired ${day(answer.expires_at)}`}</Tag>}
      {!expired && answer.expires_at && <Helper>{`Valid until ${day(answer.expires_at)}`}</Helper>}
      {draft === null ? (
        <>
          {expired && <Button size="sm" onClick={() => onSave(answer.id, answer.value)}>Confirm again</Button>}
          <Button variant="secondary" size="sm" onClick={() => setDraft(answer.value)}>Change</Button>
          <RemoveLink onClick={() => onRemove(answer)} />
        </>
      ) : (
        <>
          <Input ariaLabel="New value" value={draft} onChange={setDraft} />
          <Button size="sm" onClick={save}>Save</Button>
          <Button variant="secondary" size="sm" onClick={() => setDraft(null)}>Cancel</Button>
        </>
      )}
    </li>
  )
}

export default function AnswerSettings(access) {
  const list = usePagedList(listAnswers, answerId, access)
  const { run, error, setError } = useCommand(access.guard)
  const [removal, setRemoval] = useState(null)   // null | the answer
  const [cancelled, setCancelled] = useState(0)

  const add = (answer, reset) => {
    setCancelled(0)
    run(() => addAnswer(answer), (row) => { reset(); list.add(row) })
  }
  const save = (id, value, close) => {
    setCancelled(0)
    run(() => changeAnswer(id, value), (reply) => {
      close?.()
      list.replace(reply.answer)
      setCancelled(reply.cancelled_submission_ids.length)
    })
  }
  const remove = () => {
    const { id } = removal
    setRemoval(null)
    setCancelled(0)
    run(() => removeAnswer(id), (reply) => {
      list.drop(id)
      setCancelled(reply.cancelled_submission_ids.length)
    })
  }

  return (
    <Part title="Verified Answers" help="The system puts only these answers into an Employer Form." error={error}>
      <AddAnswer onAdd={add} onInvalid={setError} />
      {cancelled > 0 && <div role="status"><Helper>{cancelledText(cancelled)}</Helper></div>}
      <PagedRows list={list} empty="No Verified Answers yet.">
        {(answer) => <AnswerRow key={answer.id} answer={answer} onSave={save} onRemove={setRemoval} />}
      </PagedRows>
      {removal && (
        <ConfirmDialog title="Remove this answer?" label="Remove" danger
          body={removalText(removal)}
          onCancel={() => setRemoval(null)} onConfirm={remove} />
      )}
    </Part>
  )
}
