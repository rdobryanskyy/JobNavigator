// The record of an Application that the Job Seeker sent by hand, without a Submission (AC-26, AC-31).
import React from 'react'
import { Card, Helper, Notice, SectionHead } from '../../ui'
import { day, LINE, useCommand } from './BlocklistSettings'
import DeleteCopies from './DeleteCopies'

export default function ManualRecord({ application, guard, onChanged }) {
  const { run, error } = useCommand(guard)
  const { submitted_at: sentAt, copies_purged_at: deletedAt } = application
  return (
    <Card>
      <section aria-label="Submission record" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <SectionHead>Submission record</SectionHead>
        <Helper>{`Method: sent by you${sentAt ? `, ${day(sentAt)}` : ''}`}</Helper>
        {error && <div role="alert"><Notice tone="bad"><Helper>{error}</Helper></Notice></div>}
        {deletedAt
          ? <Helper>The copies are deleted.</Helper>
          : (
            <div style={LINE}>
              <DeleteCopies applicationId={application.id} command={(action) => run(action, onChanged)} />
            </div>
          )}
      </section>
    </Card>
  )
}
