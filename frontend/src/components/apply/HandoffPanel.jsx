// The Handoff: the Job Seeker sends the application by hand (AC-10, AC-26, AC-30).
import React, { useState } from 'react'
import ConfirmDialog from '../../ConfirmDialog'
import { markSubmittedManually } from '../../applyApi'
import { Button, Card, CopyGlyph, Helper, Link, Notice, SectionHead } from '../../ui'
import { reasonLabel } from './ApplyList'
import { LINE, useCommand } from './BlocklistSettings'
import { ApplicationDocuments } from './DocumentButtons'
import { answerText } from './QuestionList'

// Only a web address becomes a link: the value comes from outside.
export function FormLink({ url }) {
  if (!/^https?:\/\//i.test(url || '')) return null
  return <Link href={url} target="_blank" rel="noopener noreferrer">Open the Employer Form</Link>
}

function Answer({ question }) {
  const [result, setResult] = useState('')
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(question.value)
      setResult('Copied ✓')
    } catch {
      setResult('The browser did not allow the copy. Select the text and copy it.')
    }
  }
  return (
    <li style={{ ...LINE, padding: '4px 0' }}>
      <span style={{ flex: '1 1 0', minWidth: 0, display: 'flex', flexDirection: 'column' }}>
        <Helper>{question.text}</Helper>
        <span style={{ whiteSpace: 'pre-wrap' }}>{answerText(question)}</span>
      </span>
      {question.value && (
        <Button variant="secondary" size="sm" onClick={copy} ariaLabel={`Copy the answer: ${question.text}`}>
          <CopyGlyph />Copy
        </Button>
      )}
      <span aria-live="polite"><Helper>{result}</Helper></span>
    </li>
  )
}

export default function HandoffPanel({ application, guard, onSent }) {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const { run, error } = useCommand(guard)

  const send = async () => {
    setAsking(false)
    setBusy(true)
    await run(() => markSubmittedManually(application.id), onSent)
    setBusy(false)
  }

  return (
    <Card>
      <section aria-label="Handoff" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <SectionHead>Handoff</SectionHead>
        <Helper>{`Send this application yourself. Reason: ${reasonLabel(application.reason_code) || 'Not given'}.`}</Helper>
        {application.reason_detail && <Helper style={{ whiteSpace: 'pre-wrap' }}>{application.reason_detail}</Helper>}
        <FormLink url={application.form_url} />
        <ApplicationDocuments application={application} guard={guard} />
        <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
          {application.questions.map((q) => <Answer key={q.question_id} question={q} />)}
        </ul>
        {error && <div role="alert"><Notice tone="bad"><Helper>{error}</Helper></Notice></div>}
        <div style={LINE}>
          <Button size="sm" onClick={() => { if (!busy) setAsking(true) }}>I submitted it myself</Button>
        </div>
      </section>
      {asking && (
        <ConfirmDialog title="You sent this application?" label="Mark as submitted"
          body="The system records it as sent by you, and does not send it."
          onCancel={() => setAsking(false)} onConfirm={send} />
      )}
    </Card>
  )
}
