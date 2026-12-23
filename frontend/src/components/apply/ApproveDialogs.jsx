// The confirmations that only the Job Seeker gives (AC-17, AC-18, AC-23).
import React, { useState } from 'react'
import { errorText, setCurrentEmployer } from '../../applyApi'
import { Button, ChoiceModal, Helper, Input, Textarea } from '../../ui'
import { companyLines } from './BlocklistSettings'

export function SimilarCompanyDialog({ entries, onConfirm, onCancel }) {
  return (
    <ChoiceModal title="Similar company" action="It is another company" onClose={onCancel}
      onAction={() => onConfirm(entries.map((entry) => entry.id))}>
      <Helper>The name of the employer is similar to these Blocklist entries:</Helper>
      {entries.map((entry) => <span key={entry.id}>{entry.name}</span>)}
    </ChoiceModal>
  )
}

const day = (value) => (value ? new Date(value).toLocaleDateString() : 'not sent yet')
const reference = (previous) => (previous.package_id
  ? { package_id: previous.package_id } : { application_id: previous.application_id })

export function SimilarRoleDialog({ previous, onConfirm, onCancel }) {
  return (
    <ChoiceModal title="Similar role" action="It is another role" onClose={onCancel}
      onAction={() => onConfirm(previous.map(reference))}>
      <Helper>You have these earlier applications at this company:</Helper>
      {previous.map((p) => (
        <span key={p.package_id || p.application_id}>{`${p.title} · ${day(p.submitted_at)}`}</span>
      ))}
    </ChoiceModal>
  )
}

export function CurrentEmployerDialog({ guard, onSaved, onCancel }) {
  const [name, setName] = useState('')
  const [related, setRelated] = useState('')
  const [error, setError] = useState('')

  const save = async (employer) => {
    setError('')
    try {
      if (await guard(() => setCurrentEmployer(employer)) !== undefined) onSaved()
    } catch (failure) {
      setError(errorText(failure, 'The employer was not saved. Try again.'))
    }
  }

  return (
    <ChoiceModal title="Current employer" action="Save employer" actionDisabled={!name.trim()}
      onAction={() => save({ name: name.trim(), related: companyLines(related) })} onClose={onCancel}>
      <Helper>The system sends no application to your current employer or to its related companies. The system does not find
        related companies: add them here.</Helper>
      <Input ariaLabel="Current employer" value={name} onChange={setName} />
      <Textarea ariaLabel="Related companies" placeholder="Related companies, one on each line" rows={3}
        value={related} onChange={setRelated} />
      <Button variant="secondary" size="sm" onClick={() => save({ no_current_employer: true })}>
        I have no current employer
      </Button>
      {error && <div role="alert"><Helper>{error}</Helper></div>}
    </ChoiceModal>
  )
}
