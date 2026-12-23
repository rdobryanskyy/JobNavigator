// The way from a vacancy to its Application (AC-01, AC-11, AC-37). A vacancy of a career
// page or of an import has its own form. Other vacancies take a pasted link and the employer.
import React, { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../../api'
import { errorCode, errorText } from '../../applyApi'
import { Button, Card, Helper, Input, Label } from '../../ui'

const APPLICATIONS = '/apply/applications'
const IMPORTS = ['manual', 'extension']
export const CAN_PREPARE_AGAIN = ['needs_input', 'ready', 'handoff', 'withdrawn']

const hasOwnForm = (job) => job.source === 'direct' || (IMPORTS.includes(job.source) && job.link_kind === 'direct')

async function findApplication(jobId, wanted) {
  let after
  do {
    const { data } = await api.get(APPLICATIONS, { params: { limit: 100, after } })
    const found = data?.items?.find((row) => row.job_id === jobId)
    if (found) return found
    after = data?.next_cursor
  } while (after && wanted())
  return null
}

// randomUUID is not available on plain http, for example from another computer on the LAN
const newKey = () => crypto.randomUUID?.() || '10000000-1000-4000-8000-100000000000'.replace(/[018]/g,
  (c) => (c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (c / 4)))).toString(16))

// One request at a time. The same request keeps its Idempotency-Key until the server accepts it,
// so a retry after a network error makes no second Application. A key that the server refuses is dropped.
export function useIdempotentPost() {
  const busy = useRef(false)
  const last = useRef(null)   // { request, key }
  const [sending, setSending] = useState(false)
  const post = async (path, body) => {
    if (busy.current) return null
    busy.current = true
    setSending(true)
    const request = JSON.stringify([path, body])
    if (last.current?.request !== request) last.current = { request, key: newKey() }
    try {
      const { data } = await api.post(path, body, { headers: { 'Idempotency-Key': last.current.key } })
      last.current = null
      return data
    } catch (error) {
      if (error?.response?.data?.details?.field === 'Idempotency-Key') last.current = null
      throw error
    } finally {
      busy.current = false
      setSending(false)
    }
  }
  return { post, sending }
}

export function refusalText(error) {
  switch (errorCode(error)) {
    case 'apply.form_url_not_allowed':
      return 'This link is not allowed. Use the public page of the Employer Form, not a job board. '
        + 'If the site does not answer, try again later.'
    case 'apply.master_cv_not_confirmed':
      return 'No Master CV is confirmed.'
    case 'apply.already_applied':
      return 'You have already applied for this vacancy.'
    case 'apply.invalid_state':
      return 'The state of the Application does not allow this action.'
    case 'apply.invalid_value':
      if (error.response.data.details?.field === 'company') return 'Enter the name of the employer.'
      return errorText(error)
    default:
      return errorText(error, 'The preparation did not start. Try again.')
  }
}

const focus = (element) => element?.focus()

export default function PrepareButton({ job }) {
  const [application, setApplication] = useState()   // undefined: not known yet
  const [sent, setSent] = useState(false)
  const [open, setOpen] = useState(false)            // the two fields
  const [link, setLink] = useState('')
  const [employer, setEmployer] = useState('')
  const [failure, setFailure] = useState(null)       // null | { code, text }
  const { post, sending } = useIdempotentPost()
  const askForForm = !hasOwnForm(job)

  useEffect(() => {
    let wanted = true
    // without the list the button stays: the server gives the existing Application
    findApplication(job.id, () => wanted)
      .catch(() => null)
      .then((found) => { if (wanted) setApplication(found) })
    return () => { wanted = false }
  }, [job.id])

  const submit = async (event) => {
    event.preventDefault()
    if (askForForm && !open) { setOpen(true); return }
    const form = {
      ...(link.trim() && { form_url: link.trim() }),
      ...(employer.trim() && { company: employer.trim() }),
    }
    setFailure(null)
    try {
      const reply = application
        ? await post(`${APPLICATIONS}/${encodeURIComponent(application.id)}/prepare`, form)
        : await post(APPLICATIONS, { job_id: job.id, ...form })
      if (!reply) return
      setApplication(reply)
      setSent(true)
      setOpen(false)
    } catch (error) {
      setFailure({ code: errorCode(error), text: refusalText(error) })
    }
  }

  if (application === undefined) return null
  const canSubmit = !application || CAN_PREPARE_AGAIN.includes(application.status)
  return (
    <form onSubmit={submit} onKeyDown={(e) => { if (e.key === 'Escape' && open) { e.preventDefault(); setOpen(false) } }}
      style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: 8 }}>
      {application && <Link ref={sent ? focus : undefined} to="/apply">Open application</Link>}
      {canSubmit && (
        <Button as="button" type="submit" variant="secondary" size="sm" ariaBusy={sending || undefined}
          style={sending ? { opacity: 0.6 } : undefined}>
          {application ? 'Prepare again' : 'Prepare application'}
        </Button>
      )}
      {(open || failure) && (
        <Card style={{ position: 'absolute', top: '100%', right: 0, width: 320, zIndex: 20, display: 'flex', flexDirection: 'column', gap: 8 }}>
          {open && (
            <>
              <Label htmlFor="prepare-link">Link to the form</Label>
              <Input id="prepare-link" type="url" value={link} onChange={setLink} autoFocus />
              <Label htmlFor="prepare-employer">Employer</Label>
              <Input id="prepare-employer" value={employer} onChange={setEmployer} />
              <Helper>
                {application
                  ? 'Leave the two fields empty to keep the present form.'
                  : 'Without a link, the result is a Handoff: you apply yourself.'}
              </Helper>
            </>
          )}
          {failure && (
            <div role="alert">
              <Helper>{failure.text}</Helper>
              {failure.code === 'apply.master_cv_not_confirmed'
                && <> <Link to="/apply/settings">Confirm the Master CV</Link></>}
            </div>
          )}
        </Card>
      )}
    </form>
  )
}
