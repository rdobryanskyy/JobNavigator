// The deletion of the copies of one Application, with its question (AC-31).
import React, { useState } from 'react'
import ConfirmDialog from '../../ConfirmDialog'
import { deleteApplicationCopies } from '../../applyApi'
import { Button } from '../../ui'

const WARNING = 'The system deletes the documents, the answers and the consent texts of this Application. '
  + 'You cannot undo this. Old database backups can still contain them for a time. '
  + 'Delete old pre_upgrade_* backups yourself.'

// `command` runs the request, for example `run` of useCommand.
export default function DeleteCopies({ applicationId, command }) {
  const [asking, setAsking] = useState(false)
  const confirm = () => {
    setAsking(false)
    command(() => deleteApplicationCopies(applicationId))
  }
  return (
    <>
      <Button variant="danger" size="sm" onClick={() => setAsking(true)}>Delete copies</Button>
      {asking && (
        <ConfirmDialog title="Delete the copies?" label="Delete copies" body={WARNING}
          danger onCancel={() => setAsking(false)} onConfirm={confirm} />
      )}
    </>
  )
}
