// The stored PDF files of the copy. The API client gets them: they need the unlock and the headers.
import React, { useState } from 'react'
import { errorText, getSnapshotDocument } from '../../applyApi'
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

export default function DocumentButtons({ snapshot, guard }) {
  const [error, setError] = useState('')
  const open = async (name) => {
    setError('')
    try {
      const blob = await guard(() => getSnapshotDocument(snapshot.id, name))
      if (blob) save(blob, `${name}.pdf`)
    } catch (failure) {
      setError(errorText(failure, 'The document did not open. Try again.'))
    }
  }
  return (
    <>
      <div style={LINE}>
        <Button variant="secondary" size="sm" onClick={() => open('cv')}>Open CV</Button>
        {snapshot.has_cover_letter && (
          <Button variant="secondary" size="sm" onClick={() => open('cover-letter')}>Open cover letter</Button>
        )}
      </div>
      {error && <div role="alert"><Helper>{error}</Helper></div>}
    </>
  )
}
