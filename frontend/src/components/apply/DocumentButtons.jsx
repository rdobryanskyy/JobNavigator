// The PDF files of an Application. The API client gets them: they need the unlock and the headers.
import React, { useState } from 'react'
import { errorText, getDocument, getSnapshotDocument } from '../../applyApi'
import { Button, Helper } from '../../ui'
import { LINE } from './BlocklistSettings'

const RELEASE_AFTER_MS = 1000   // the browser reads the object URL after the click

function save(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), RELEASE_AFTER_MS)
}

// The files of the stored copy: exactly what goes to the employer.
export default function DocumentButtons({ snapshot, guard }) {
  return (
    <Buttons guard={guard} cv={() => getSnapshotDocument(snapshot.id, 'cv')}
      letter={snapshot.has_cover_letter && (() => getSnapshotDocument(snapshot.id, 'cover-letter'))} />
  )
}

// A Handoff of the preparation has no copy, thus the documents of the Application show.
export function ApplicationDocuments({ application, guard }) {
  const { current_snapshot: snapshot, resume_id: cv, cover_letter_id: letter } = application
  if (snapshot) return <DocumentButtons snapshot={snapshot} guard={guard} />
  if (!cv && !letter) return <Helper>This Application has no documents.</Helper>
  return (
    <Buttons guard={guard} cv={cv && (() => getDocument('resumes', cv))}
      letter={letter && (() => getDocument('cover-letters', letter))} />
  )
}

// `cv`, `letter`: a function that gets the file, or a false value without a file.
function Buttons({ cv, letter, guard }) {
  const [error, setError] = useState('')
  const open = async (name, read) => {
    setError('')
    try {
      const blob = await guard(read)
      if (blob) save(blob, `${name}.pdf`)
    } catch (failure) {
      setError(errorText(failure, 'The document did not open. Try again.'))
    }
  }
  return (
    <>
      <div style={LINE}>
        {cv && <Button variant="secondary" size="sm" onClick={() => open('cv', cv)}>Open CV</Button>}
        {letter && (
          <Button variant="secondary" size="sm" onClick={() => open('cover-letter', letter)}>Open cover letter</Button>
        )}
      </div>
      {error && <div role="alert"><Helper>{error}</Helper></div>}
    </>
  )
}
