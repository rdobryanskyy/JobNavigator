// Trusted sources: the person confirms the Master CV and the companies (AC-35, AC-36).
import React from 'react'
import { Link } from 'react-router-dom'
import {
  confirmApplyCompany, confirmMasterCv, errorCode, listApplyCompanies, listMasterCvs,
} from '../../applyApi'
import { Button, Helper, Label, Tag } from '../../ui'
import { LINE, PagedRows, Part, day, useCommand, usePagedList } from './BlocklistSettings'

const cvId = (cv) => cv.resume_id
const companyId = (company) => company.company_id

function stateNote({ confirmed, confirmed_at: at }) {
  if (confirmed) return at ? day(at) : ''
  return at ? `The content changed after your confirmation on ${day(at)}.` : ''
}

function SourceRow({ row, to, links = [], onConfirm }) {
  return (
    <li style={{ ...LINE, padding: '6px 0' }}>
      <span style={{ flex: '1 1 0', minWidth: 0, display: 'flex', flexDirection: 'column' }}>
        {to ? <Link to={to}>{row.name}</Link> : <span>{row.name}</span>}
        {links.map((link) => <Helper key={link} style={{ overflowWrap: 'anywhere' }}>{link}</Helper>)}
      </span>
      <Tag tone={row.confirmed ? 'good' : 'warn'}>{row.confirmed ? 'Confirmed' : 'Not confirmed'}</Tag>
      <Helper>{stateNote(row)}</Helper>
      {!row.confirmed && <Button size="sm" onClick={onConfirm}>Confirm</Button>}
    </li>
  )
}

// The confirmation sends the hash of the content that is on the screen.
function useSources(fetchPage, keyOf, confirm, access, run) {
  const list = usePagedList(fetchPage, keyOf, access)
  const send = (row) => run(
    () => confirm(keyOf(row), row.content_hash),
    // the server decides which other rows lose their confirmation
    () => list.reload(),
    (failure) => (errorCode(failure) === 'apply.content_changed' ? list.reload() : undefined),
  )
  return { list, send }
}

export default function SourceSettings(access) {
  const { run, error } = useCommand(access.guard)
  const cvs = useSources(listMasterCvs, cvId, confirmMasterCv, access, run)
  const companies = useSources(listApplyCompanies, companyId, confirmApplyCompany, access, run)

  return (
    <Part title="Trusted sources" error={error}
      help="A confirmation covers only the content that you see. A change removes it.">
      <Label>Master CV</Label>
      <PagedRows list={cvs.list} empty="No base CVs yet.">
        {(row) => (
          <SourceRow key={row.resume_id} row={row} to={`/resumes/${row.resume_id}`} onConfirm={() => cvs.send(row)} />
        )}
      </PagedRows>
      <Label>Company career pages</Label>
      <PagedRows list={companies.list} empty="No companies yet.">
        {(row) => (
          <SourceRow key={row.company_id} row={row} links={row.scrape_urls} onConfirm={() => companies.send(row)} />
        )}
      </PagedRows>
    </Part>
  )
}
