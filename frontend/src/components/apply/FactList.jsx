// The facts of the documents and the consents of the form (AC-02, AC-24).
import React from 'react'
import { confirmFact, updateDraft } from '../../applyApi'
import { Button, Check, Helper } from '../../ui'
import { LINE } from './BlocklistSettings'
import { GROUP } from './QuestionList'

const DOCUMENT = { cv: 'CV', cover_letter: 'Cover letter', answer: 'Answer' }
const SOURCE = { master_cv: 'Master CV', verified_answer: 'Verified Answer' }
const sourced = (fact) => !!(fact.source && fact.source_ref)

export function FactList({ review, editable }) {
  const { data, locked, change } = review
  const confirm = (fact) => change(() => confirmFact(data.id, fact.fact_id, fact.text))
  const remove = (fact) => change(
    () => updateDraft(data.id, { fact_edits: [{ fact_id: fact.fact_id, new_text: null }] }))

  return data.facts.map((fact) => (
    <div key={fact.fact_id} role="group" aria-label={fact.text} style={GROUP}>
      <span>{fact.text}</span>
      <Helper>{`${DOCUMENT[fact.document] || 'Document'} · ${sourced(fact)
        ? `Source: ${SOURCE[fact.source] || fact.source}` : 'No source'}`}</Helper>
      {editable && (
        <div style={LINE}>
          {!sourced(fact) && (
            <Button variant="secondary" size="sm" disabled={locked} onClick={() => confirm(fact)}>Confirm fact</Button>
          )}
          <Button variant="secondary" size="sm" disabled={locked} onClick={() => remove(fact)}>Remove fact</Button>
        </div>
      )}
    </div>
  ))
}

const need = (required) => {
  if (required === null) return 'It is not clear if this consent is necessary'
  return required ? 'Required' : 'Optional'
}

// Only a click of the Job Seeker changes a consent
export function ConsentList({ review, editable }) {
  const { data, locked, change } = review
  const choose = (consent, accepted) => change(
    () => updateDraft(data.id, { consents: [{ consent_id: consent.consent_id, accepted }] }))

  return data.consents.map((consent) => (
    <div key={consent.consent_id} role="group" aria-label={consent.text} style={GROUP}>
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
        <Check ariaLabel={consent.text} checked={consent.accepted} disabled={locked || !editable}
          onChange={(accepted) => choose(consent, accepted)} />
        <span>{consent.text}</span>
      </div>
      <Helper>{need(consent.required)}</Helper>
    </div>
  ))
}
