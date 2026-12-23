// The review of one Application: documents, questions, facts, consents and Approval (T32).
import React from 'react'
import { Button, Card, Helper, Link, Notice, SectionHead } from '../../ui'
import ApproveBar from './ApproveBar'
import { reasonLabel, statusLabel } from './ApplyList'
import DocumentButtons from './DocumentButtons'
import { ConsentList, FactList } from './FactList'
import QuestionList from './QuestionList'
import ReviewActions from './ReviewActions'
import { useReview } from './useReview'

// the states in which the server accepts a change of the draft
const EDITABLE = ['needs_input', 'ready']
const isWebLink = (url) => /^https?:\/\//i.test(url || '')
const COLUMN = { display: 'flex', flexDirection: 'column', gap: 10 }

// The one status element of the screen
function Header({ data, onClose }) {
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
      <div role="status" style={{ ...COLUMN, gap: 2, flex: 1 }}>
        <span>{`${data.title} · ${data.company || 'Unknown employer'}`}</span>
        <Helper>{[statusLabel(data.status), reasonLabel(data.reason_code)].filter(Boolean).join(' · ')}</Helper>
      </div>
      <Button variant="secondary" size="sm" onClick={onClose}>Close</Button>
    </div>
  )
}

function Section({ title, show, children }) {
  if (!show) return null
  return (
    <Card>
      <SectionHead>{title}</SectionHead>
      {children}
    </Card>
  )
}

export default function ApplicationReview({ application, guard, onChanged, onClose }) {
  const review = useReview(application, guard, onChanged)
  const { data, failure, loadFailed, reload } = review
  const editable = EDITABLE.includes(data.status)

  return (
    <section aria-label="Application review"
      style={{ ...COLUMN, flex: '3 1 0', minHeight: 0, overflowY: 'auto', padding: '12px 20px' }}>
      <Header data={data} onClose={onClose} />
      {!data.company && (
        <Notice><Helper>The employer is not known. Make sure that you want to apply.</Helper></Notice>
      )}
      {failure && <div role="alert"><Notice tone="bad"><Helper>{failure}</Helper></Notice></div>}
      {loadFailed && (
        <div role="alert">
          <Notice tone="bad" action={<Button variant="secondary" size="sm" onClick={reload}>Retry</Button>}>
            <Helper>The Application did not load again. Try again.</Helper>
          </Notice>
        </div>
      )}
      {isWebLink(data.form_url) && (
        <Link href={data.form_url} target="_blank" rel="noopener noreferrer">Open the Employer Form</Link>
      )}
      {data.current_snapshot && <DocumentButtons snapshot={data.current_snapshot} guard={guard} />}
      <Section title="Questions" show={data.questions.length > 0}>
        <QuestionList review={review} editable={editable} />
      </Section>
      <Section title="Facts" show={data.facts.length > 0}>
        <FactList review={review} editable={editable} />
      </Section>
      <Section title="Consents" show={data.consents.length > 0}>
        <ConsentList review={review} editable={editable} />
      </Section>
      <ApproveBar review={review} />
      <ReviewActions review={review} />
    </section>
  )
}
