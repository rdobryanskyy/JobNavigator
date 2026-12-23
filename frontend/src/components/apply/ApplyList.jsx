// The list of Applications: status filter, rows and pages by cursor (AC-01, AC-14).
import React, { useCallback, useEffect, useRef, useState } from 'react'
import { errorText, listApplications } from '../../applyApi'
import { Button, Helper, Notice, Select, ShowMore, TableRow, Tag } from '../../ui'

// code → [label, tag tone]
const STATUS = {
  preparing: ['Preparing', 'neutral'],
  paused: ['Paused', 'warn'],
  needs_input: ['Needs your input', 'warn'],
  ready: ['Ready for approval', 'accent'],
  approved: ['Approved', 'accent'],
  submitted: ['Submitted', 'good'],
  unconfirmed: ['Not confirmed', 'warn'],
  handoff: ['Finish by hand', 'warn'],
  closed: ['Vacancy closed', 'neutral'],
  withdrawn: ['Withdrawn', 'neutral'],
}
const REASON = {
  channel_unsupported: 'This application channel is not supported',
  form_unreadable: 'The form cannot be read',
  captcha_required: 'The form has a CAPTCHA',
  login_required: 'The form needs a login',
  form_structure_unknown: 'The form structure is unknown',
  value_rejected: 'The form rejected a value',
  technical_failure: 'A technical failure occurred',
  content_changed: 'The content changed after approval',
  approval_expired: 'The approval expired',
  vacancy_closed: 'The employer closed the vacancy',
  blocklist_match: 'The company is on the Blocklist',
  company_similar: 'The company name is similar to a blocked one',
  employer_unknown: 'The employer is not known',
  role_similar: 'A similar role already has an Application',
  answer_not_verified: 'An answer is not verified',
  score_below_minimum: 'The score is below your minimum',
  ats_not_allowed: 'This recruitment system is not allowed',
  consent_not_allowed: 'A consent is not allowed',
  source_not_trusted: 'The vacancy source is not trusted',
  daily_limit_reached: 'The daily limit is used up',
  sending_stopped: 'All sending is stopped',
  unattended_off: 'Unattended Mode is off',
  removed_from_queue: 'Removed from the queue',
  not_received: 'The employer did not receive it',
  ai_unavailable: 'The local AI Provider is not available',
  answer_removed: 'A Verified Answer was changed or removed',
  hidden: 'Reason hidden until you enter the PIN',
}
// An unknown code (a newer server) gets a neutral text, never a blank.
export const statusLabel = (code) => STATUS[code]?.[0] || 'Unknown status'
export const reasonLabel = (code) => (code ? REASON[code] || 'Other reason' : '')

const FILTERS = [['', 'All statuses'], ...Object.entries(STATUS).map(([code, [label]]) => [code, label])]
const EMPTY = { items: [], next: null, loading: true, error: '' }
const CELL = { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }

// A row that moved between two pages shows one time, with its newest data.
const merge = (rows, page) => [...new Map([...rows, ...page].map((r) => [r.id, r])).values()]

function usePages(status, refreshKey) {
  const [state, setState] = useState(EMPTY)
  const filter = useRef(0)   // an answer of an old filter is dropped
  const busy = useRef(false)

  const load = useCallback(async (after) => {
    const mine = filter.current
    busy.current = true
    setState((s) => ({ ...s, loading: true, error: '' }))
    try {
      const page = await listApplications({ status, after })
      if (mine !== filter.current) return
      setState((s) => ({ items: merge(s.items, page.items), next: page.next_cursor, loading: false, error: '' }))
    } catch (error) {
      if (mine !== filter.current) return
      setState((s) => ({ ...s, loading: false, error: errorText(error, 'The list did not load.') }))
    }
    busy.current = false
  }, [status])

  useEffect(() => {
    setState(EMPTY)
    load()
    return () => { filter.current += 1 }
  }, [load])

  // Read the loaded pages again. The rows stay on the screen, so the focus stays too.
  const refresh = useRef(null)
  refresh.current = async () => {
    const mine = (filter.current += 1)
    const wanted = state.items.length
    busy.current = true
    try {
      let rows = []
      let after
      do {
        const page = await listApplications({ status, after })
        if (mine !== filter.current) return
        rows = merge(rows, page.items)
        after = page.next_cursor
      } while (after && rows.length < wanted)
      setState({ items: rows, next: after, loading: false, error: '' })
    } catch (error) {
      if (mine !== filter.current) return
      setState((s) => ({ ...s, loading: false, error: errorText(error, 'The list did not load.') }))
    }
    busy.current = false
  }
  useEffect(() => { if (refreshKey) refresh.current() }, [refreshKey])

  return {
    ...state,
    retry: () => load(state.next),
    more: () => { if (!busy.current) load(state.next) },
  }
}

function ApplicationRow({ row, onOpen }) {
  return (
    <TableRow height={44} onClick={() => onOpen(row.id)} style={{ gap: 12 }}>
      <span style={{ ...CELL, flex: '2 1 0' }}>{row.title}</span>
      <span style={{ ...CELL, flex: '1 1 0' }}>{row.company || <Helper>Unknown employer</Helper>}</span>
      <Tag tone={STATUS[row.status]?.[1]}>{statusLabel(row.status)}</Tag>
      <Helper title={reasonLabel(row.reason_code)} style={{ ...CELL, flex: '2 1 0' }}>{reasonLabel(row.reason_code)}</Helper>
    </TableRow>
  )
}

export default function ApplyList({ onOpen, refreshKey = 0 }) {
  const [status, setStatus] = useState('')
  const { items, next, loading, error, retry, more } = usePages(status, refreshKey)
  return (
    <>
      <div style={{ display: 'flex', padding: '10px 20px' }}>
        <Select ariaLabel="Filter by status" value={status} options={FILTERS} onPick={setStatus} width="220px" />
      </div>
      {items.map((row) => <ApplicationRow key={row.id} row={row} onOpen={onOpen} />)}
      {loading && !next && (
        <div role="status" style={{ padding: '24px 20px', textAlign: 'center' }}>
          <Helper>Loading Applications…</Helper>
        </div>
      )}
      {error && (
        <div role="alert" style={{ padding: '12px 20px' }}>
          <Notice tone="bad" action={<Button variant="secondary" size="sm" onClick={retry}>Retry</Button>}>
            <Helper>{error}</Helper>
          </Notice>
        </div>
      )}
      {!loading && !error && !items.length && (
        <div style={{ padding: '32px 20px', textAlign: 'center' }}>
          <Helper>{status ? 'No Applications with this status.' : 'No Applications yet.'}</Helper>
        </div>
      )}
      {/* it stays during the load, so the keyboard focus stays */}
      {next && !error && <ShowMore label={loading ? 'Loading…' : 'Load more'} onClick={more} />}
    </>
  )
}
