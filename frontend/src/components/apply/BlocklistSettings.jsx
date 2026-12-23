// The Blocklist and the current employer (AC-17, AC-18). This file also has the
// list and command parts that the three Apply settings sections share.
import React, { useCallback, useEffect, useRef, useState } from 'react'
import ConfirmDialog from '../../ConfirmDialog'
import {
  addBlocklistEntry, errorText, listBlocklist, removeBlocklistEntry, setCurrentEmployer,
} from '../../applyApi'
import { Button, Heading, Helper, Input, Notice, RemoveLink, Select, ShowMore, Tag, Textarea } from '../../ui'

export const day = (iso) =>
  new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
export const LINE = { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 10 }

const merge = (rows, more, keyOf) => [...new Map([...rows, ...more].map((r) => [keyOf(r), r])).values()]
const EMPTY = { items: [], next: null, extra: null, status: 'loading', error: '' }

// A list with pages by cursor. `locked` means that the person did not give the PIN.
export function usePagedList(fetchPage, keyOf, { guard, unlocks }) {
  const [state, setState] = useState(EMPTY)
  const latest = useRef(0)   // only the newest read writes its result
  const last = useRef(null)

  // Read pages from `after` until there are `wanted` rows or no more pages.
  const read = useCallback(async (after, wanted, append) => {
    const mine = ++latest.current
    last.current = [after, wanted, append]
    setState((s) => ({ ...s, status: 'loading', error: '' }))
    try {
      let rows = []
      let cursor = after
      let page
      do {
        const from = cursor
        page = await guard(() => fetchPage(from))
        if (mine !== latest.current) return
        if (!page) { setState((s) => ({ ...s, status: 'locked' })); return }
        rows = merge(rows, page.items, keyOf)
        cursor = page.next_cursor
      } while (cursor && rows.length < wanted)
      setState((s) => ({
        items: append ? merge(s.items, rows, keyOf) : rows, next: cursor, extra: page, status: 'ready', error: '',
      }))
    } catch (error) {
      if (mine !== latest.current) return
      setState((s) => ({ ...s, status: 'error', error: errorText(error, 'The list did not load.') }))
    }
  }, [fetchPage, keyOf, guard])

  const reload = () => read(undefined, state.items.length, false)
  useEffect(() => { read(undefined, 0, false) }, [read])
  useEffect(() => { if (unlocks && state.status === 'locked') reload() }, [unlocks])
  // the person removed all rows of the loaded pages, but the list has more
  const drained = state.status === 'ready' && !state.items.length && !!state.next
  useEffect(() => { if (drained) read(state.next, 0, true) }, [drained])

  return {
    ...state,
    reload,
    more: () => { if (state.status !== 'loading') read(state.next, 0, true) },
    retry: () => read(...last.current),
    add: (row) => setState((s) => ({ ...s, items: merge(s.items, [row], keyOf) })),
    replace: (row) => setState((s) => ({ ...s, items: s.items.map((r) => (keyOf(r) === keyOf(row) ? row : r)) })),
    drop: (key) => setState((s) => ({ ...s, items: s.items.filter((r) => keyOf(r) !== key) })),
  }
}

// One change at a time, through the PIN guard. `run` does nothing while another runs.
export function useCommand(guard) {
  const [error, setError] = useState('')
  const busy = useRef(false)
  const run = async (action, onDone, onError) => {
    if (busy.current) return
    busy.current = true
    setError('')
    try {
      const result = await guard(action)
      if (result !== undefined) await onDone(result)
    } catch (failure) {
      setError(errorText(failure, 'The change was not saved. Try again.'))
      await onError?.(failure)
    }
    busy.current = false
  }
  return { run, error, setError }
}

export function Part({ title, help, error, children }) {
  return (
    <section aria-label={title} style={{ display: 'flex', flexDirection: 'column', gap: 10, paddingTop: 18 }}>
      <Heading strong>{title}</Heading>
      <Helper>{help}</Helper>
      {error && <div role="alert"><Notice tone="bad"><Helper>{error}</Helper></Notice></div>}
      {children}
    </section>
  )
}

export function PagedRows({ list, empty, children }) {
  const { items, next, status, error } = list
  return (
    <>
      {items.length > 0 && (
        <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
          {items.map(children)}
        </ul>
      )}
      {status === 'loading' && !next && <div role="status"><Helper>Loading…</Helper></div>}
      {status === 'locked' && (
        <div style={LINE}>
          <Helper>This list is hidden until you enter the PIN.</Helper>
          <Button variant="secondary" size="sm" onClick={list.reload}>Show with PIN</Button>
        </div>
      )}
      {status === 'error' && (
        <div role="alert">
          <Notice tone="bad" action={<Button variant="secondary" size="sm" onClick={list.retry}>Retry</Button>}>
            <Helper>{error}</Helper>
          </Notice>
        </div>
      )}
      {status === 'ready' && !items.length && !next && <Helper>{empty}</Helper>}
      {next && status !== 'error' && status !== 'locked' && (
        <ShowMore label={status === 'loading' ? 'Loading…' : 'Load more'} onClick={list.more} />
      )}
    </>
  )
}

const KIND_LABEL = { current_employer: 'Current employer', related: 'Related company', other: 'Other company' }
const KINDS = [['related', KIND_LABEL.related], ['other', KIND_LABEL.other]]
const entryId = (entry) => entry.id

// One company on each line
export const companyLines = (text) => text.split('\n').map((line) => line.trim()).filter(Boolean)

function EmployerForm({ confirmedAt, onSave, onNone, onInvalid }) {
  const [name, setName] = useState('')
  const [related, setRelated] = useState('')
  const [asking, setAsking] = useState(false)

  const save = () => {
    if (!name.trim()) return onInvalid('Enter the name of your current employer.')
    return onSave({ name: name.trim(), related: companyLines(related) }, () => { setName(''); setRelated('') })
  }

  return (
    <>
      <Input ariaLabel="Current employer" placeholder="Current employer" value={name} onChange={setName} />
      <Textarea ariaLabel="Related companies" placeholder="Related companies, one on each line" value={related} onChange={setRelated} />
      <div style={LINE}>
        <Button size="sm" onClick={save}>Save employer</Button>
        <Button variant="secondary" size="sm" onClick={() => setAsking(true)}>I have no current employer</Button>
      </div>
      {confirmedAt && <Helper>{`You confirmed that you have no current employer on ${day(confirmedAt)}.`}</Helper>}
      {asking && (
        <ConfirmDialog title="No current employer?" label="Confirm"
          body="The Blocklist then has no current employer."
          onCancel={() => setAsking(false)}
          onConfirm={() => { setAsking(false); onNone({ no_current_employer: true }) }} />
      )}
    </>
  )
}

function AddCompany({ onAdd, onInvalid }) {
  const [name, setName] = useState('')
  const [kind, setKind] = useState('other')
  const add = () => {
    if (!name.trim()) return onInvalid('Enter the company name.')
    return onAdd({ name: name.trim(), kind }, () => setName(''))
  }
  return (
    <div style={LINE}>
      <Input ariaLabel="Company name" placeholder="Company name" value={name} onChange={setName} style={{ flex: '1 1 0' }} />
      <Select ariaLabel="Kind" value={kind} options={KINDS} onPick={setKind} width="180px" />
      <Button size="sm" onClick={add}>Add company</Button>
    </div>
  )
}

export default function BlocklistSettings(access) {
  const list = usePagedList(listBlocklist, entryId, access)
  const { run, error, setError } = useCommand(access.guard)
  const [removal, setRemoval] = useState(null)

  const saveEmployer = (employer, reset) =>
    run(() => setCurrentEmployer(employer), () => { reset?.(); return list.reload() })
  const addCompany = (entry, reset) =>
    run(() => addBlocklistEntry(entry), (row) => { reset(); list.add(row) })
  const remove = () => {
    const { id } = removal
    setRemoval(null)
    run(() => removeBlocklistEntry(id), () => list.drop(id))
  }

  return (
    <Part title="Blocklist" help="The system sends no application to these companies." error={error}>
      <EmployerForm confirmedAt={list.extra?.no_current_employer_confirmed_at}
        onSave={saveEmployer} onNone={saveEmployer} onInvalid={setError} />
      <AddCompany onAdd={addCompany} onInvalid={setError} />
      <PagedRows list={list} empty="The Blocklist is empty.">
        {(entry) => (
          <li key={entry.id} style={{ ...LINE, padding: '6px 0' }}>
            <span style={{ flex: '1 1 0' }}>{entry.name}</span>
            <Tag>{KIND_LABEL[entry.kind] || entry.kind}</Tag>
            <RemoveLink onClick={() => setRemoval(entry)} />
          </li>
        )}
      </PagedRows>
      {removal && (
        <ConfirmDialog title="Remove this company?" label="Remove" danger
          body={`The system can then send applications to ${removal.name}.`}
          onCancel={() => setRemoval(null)} onConfirm={remove} />
      )}
    </Part>
  )
}
