// The Submissions: the history with a state in plain words, and the queue that a
// resume continues (AC-05, AC-15, AC-21). The list has no content, thus it needs no PIN.
import React, { useCallback, useEffect, useState } from 'react'
import { cancelSubmission, listSubmissions, resumeSending } from '../../applyApi'
import { Button, Card, Helper, Notice, SectionHead, ShowMore } from '../../ui'
import { reasonLabel } from './ApplyList'
import { day, LINE, useCommand, usePagedList } from './BlocklistSettings'

const STATE = {
  queued: 'Waits in the queue',
  running: 'The system fills the form now',
  clicking: 'Waits for the result of the send button',
  confirmed: 'Confirmed by the employer',
  unconfirmed: 'Not confirmed: the result is unknown',
  failed: 'Failed',
  handoff: 'Finish by hand',
  cancelled: 'Cancelled: not sent',
}
export const stateLabel = (status) => STATE[status] || 'Unknown status'

const ROWS = { listStyle: 'none', margin: 0, padding: 0 }
const rowId = (row) => row.id
const direct = (action) => action()   // a read without the PIN
const fetchPage = async (after) => {
  const page = await listSubmissions({ after })
  return { ...page, items: page.items || [] }   // a reply without rows is an empty page
}

function Name({ row }) {
  return (
    <span style={{ flex: '1 1 0', minWidth: 0 }}>
      <span>{row.title}</span> <Helper>{row.company || 'Unknown employer'}</Helper>
    </span>
  )
}

export default function SubmissionQueue({ onPick, refreshKey }) {
  const list = usePagedList(fetchPage, rowId, { guard: direct })
  useEffect(() => { if (refreshKey) list.reload() }, [refreshKey])
  const { items, next, status, error } = list
  return (
    <section aria-label="Submissions" style={{ padding: '12px 20px' }}>
      <SectionHead>Submissions</SectionHead>
      <ul style={ROWS}>
        {items.map((row) => (
          <li key={row.id} style={{ ...LINE, padding: '6px 0' }}>
            <Name row={row} />
            <Helper>
              {[stateLabel(row.status), reasonLabel(row.reason_code), row.marked_error_at && 'Marked as wrong']
                .filter(Boolean).join(' · ')}
            </Helper>
            <Button variant="secondary" size="sm" onClick={() => onPick(row)}>Show record</Button>
          </li>
        ))}
      </ul>
      {status === 'error' && (
        <Notice tone="bad" action={<Button variant="secondary" size="sm" onClick={list.retry}>Retry</Button>}>
          <Helper>{error}</Helper>
        </Notice>
      )}
      {status === 'ready' && !items.length && !next && <Helper>No Submissions yet.</Helper>}
      {next && status !== 'error' && <ShowMore label="Load more" onClick={list.more} />}
    </section>
  )
}

// All pages: the Job Seeker sees the whole queue before sending continues.
function useWholeQueue() {
  const [queue, setQueue] = useState({ items: null, failed: false })
  const load = useCallback(async () => {
    setQueue({ items: null, failed: false })
    try {
      let items = []
      let after
      do {
        const page = await listSubmissions({ status: 'queued', after })
        items = [...items, ...page.items]
        after = page.next_cursor
      } while (after)
      setQueue({ items, failed: false })
    } catch {
      setQueue({ items: null, failed: true })
    }
  }, [])
  useEffect(() => { load() }, [load])
  const drop = (id) => setQueue((q) => ({ ...q, items: q.items.filter((row) => row.id !== id) }))
  return { ...queue, load, drop }
}

function approvalText(row) {
  if (!row.approved_at) return 'Queued by Unattended Mode'
  const approved = `Approved ${day(row.approved_at)}`
  return Date.parse(row.approval_expires_at) <= Date.now()
    ? `${approved} · Approval expired on ${day(row.approval_expires_at)}: the system does not send it`
    : `${approved} · Valid until ${day(row.approval_expires_at)}`
}

export function ResumePanel({ guard, onResumed, onRemoved, onClose }) {
  const queue = useWholeQueue()
  const { run, error } = useCommand(guard)
  const remove = (row) => run(() => cancelSubmission(row.id), () => { queue.drop(row.id); onRemoved() })

  return (
    <Card>
      <section aria-label="Resume sending" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
        <SectionHead>Resume sending</SectionHead>
        <Helper>
          These Submissions continue. An Approval is valid for 72 hours. Unattended Mode stays off until you turn it on.
        </Helper>
        {queue.items && (
          <ul style={ROWS}>
            {queue.items.map((row) => (
              <li key={row.id} style={{ ...LINE, padding: '4px 0' }}>
                <Name row={row} />
                <Helper>{approvalText(row)}</Helper>
                <Button variant="secondary" size="sm" onClick={() => remove(row)}>Remove from queue</Button>
              </li>
            ))}
          </ul>
        )}
        {queue.items?.length === 0 && <Helper>The queue is empty.</Helper>}
        {!queue.items && !queue.failed && <Helper>The system reads the queue.</Helper>}
        {queue.failed && (
          <div role="alert">
            <Notice tone="bad" action={<Button variant="secondary" size="sm" onClick={queue.load}>Retry</Button>}>
              <Helper>The queue did not load. Try again.</Helper>
            </Notice>
          </div>
        )}
        {error && <div role="alert"><Notice tone="bad"><Helper>{error}</Helper></Notice></div>}
        <div style={LINE}>
          {queue.items && <Button size="sm" onClick={() => run(resumeSending, onResumed)}>Continue sending</Button>}
          <Button variant="secondary" size="sm" onClick={onClose}>Cancel</Button>
        </div>
      </section>
    </Card>
  )
}
