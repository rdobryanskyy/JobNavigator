// The questions of the form, with the answer and its source (AC-01, AC-07, AC-08).
// Text of the form and of the answers is text only.
import React, { useState } from 'react'
import { answerQuestion, updateDraft } from '../../applyApi'
import { Button, Helper, Input, Select, Textarea } from '../../ui'
import { LINE } from './BlocklistSettings'

// The PDF of the copy answers these questions
const UPLOADS = ['resume', 'cv', 'cover_letter']
const isUpload = (question) => UPLOADS.includes(question.question_id)
const UPLOAD_TEXT = 'The stored PDF answers this question.'
export const answerText = (question) => (isUpload(question) ? UPLOAD_TEXT : question.value || 'No answer')
const NEEDS_COUNTRY = ['work_permit', 'work_permit_type', 'visa_sponsorship_now', 'visa_sponsorship_future']
const SOURCE = {
  master_cv: 'From the Master CV',
  verified_answer: 'Verified Answer',
  model_draft: 'Model draft',
  job_seeker: 'You wrote this text',
}
const TO_CONFIRM = ['answer_to_confirm', 'answer_expired']
export const GROUP = { display: 'flex', flexDirection: 'column', gap: 6, padding: '8px 0' }

function AnswerField({ question, value, onType, disabled }) {
  const label = `Answer: ${question.text}`
  if (question.options.length) {
    return (
      <Select ariaLabel={label} value={value} onPick={onType} disabled={disabled} width="320px"
        placeholder="Choose an answer" options={question.options.map((o) => [o, o])} />
    )
  }
  return <Textarea ariaLabel={label} value={value} onChange={onType} disabled={disabled} rows={2} />
}

function Suggestion({ answer, onConfirm, disabled }) {
  return (
    <div style={LINE}>
      <Helper>{`Probable answer: ${answer.value}`}</Helper>
      <Button variant="secondary" size="sm" disabled={disabled} onClick={onConfirm}>Confirm this answer</Button>
    </div>
  )
}

function Question({ question, item, review }) {
  const { data, drafts, locked, change, type } = review
  const id = question.question_id
  const kind = question.kind || 'other'
  const value = drafts[id] ?? question.value ?? ''
  const [country, setCountry] = useState('')
  const askCountry = NEEDS_COUNTRY.includes(kind) && !question.country
  const code = question.country || country.trim()
  const answer = (body) => change(() => answerQuestion(data.id, id, body), { questionId: id })
  const saveVerified = () => answer({ kind, value: value.trim(), ...(code && { country: code }) })
  const saveHere = () => change(
    () => updateDraft(data.id, { open_answers: [{ question_id: id, value }] }), { questionId: id })
  const suggested = TO_CONFIRM.includes(item?.kind) && item.suggested_answer

  return (
    <div role="group" aria-label={question.text} style={GROUP}>
      <span>{question.text}</span>
      <Helper>{[question.required ? 'Required' : 'Optional',
        question.value ? SOURCE[question.source] : 'No answer yet'].filter(Boolean).join(' · ')}</Helper>
      <AnswerField question={question} value={value} disabled={locked} onType={(text) => type(id, text)} />
      {askCountry && (
        <Input ariaLabel="Country" placeholder="Country (DE)" value={country} maxLength={2} disabled={locked}
          onChange={(text) => setCountry(text.toUpperCase())} style={{ width: 120 }} />
      )}
      {suggested && (
        <Suggestion answer={suggested} disabled={locked}
          onConfirm={() => answer({ verified_answer_id: suggested.id })} />
      )}
      <div style={LINE}>
        {kind === 'other' && (
          <Button variant="secondary" size="sm" onClick={saveHere}
            disabled={locked || value === (question.value ?? '')}>Save for this Application</Button>
        )}
        <Button variant="secondary" size="sm" onClick={saveVerified}
          disabled={locked || !value.trim()}>Save as Verified Answer</Button>
      </div>
    </div>
  )
}

export default function QuestionList({ review, editable }) {
  const { questions, open_items: items } = review.data
  return questions.map((question) => {
    const id = question.question_id
    if (isUpload(question) || !editable) {
      return (
        <div key={id} role="group" aria-label={question.text} style={GROUP}>
          <span>{question.text}</span>
          <Helper>{[answerText(question), SOURCE[question.source]].filter(Boolean).join(' · ')}</Helper>
        </div>
      )
    }
    return (
      <Question key={id} question={question} review={review}
        item={items.find((i) => i.ref_id === id)} />
    )
  })
}
