// Automatic application: the Applications that the system prepares (T31).
import React, { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorText, getApplication } from '../applyApi'
import ApplicationReview from '../components/apply/ApplicationReview'
import ApplyList from '../components/apply/ApplyList'
import HandoffPanel from '../components/apply/HandoffPanel'
import ManualRecord from '../components/apply/ManualRecord'
import { usePinUnlock } from '../components/apply/PinUnlock'
import SendingBar from '../components/apply/SendingBar'
import SubmissionQueue from '../components/apply/SubmissionQueue'
import SubmissionRecord from '../components/apply/SubmissionRecord'
import { ToastStack, useToasts } from '../Toast'
import { Button, HeaderRow, Helper, Notice, PageTitle } from '../ui'
import { useTitle } from '../useTitle'

// What the Job Seeker opened: an Application (review) or a picked Submission (record).
// null | { key, application?, submissionId?, handoff?, error? }
function useOpened(guard) {
  const [opened, setOpened] = useState(null)
  const latest = useRef(0)   // the last pick of the user wins

  // The detail needs the PIN.
  const load = async (id, mine, show) => {
    try {
      const application = await guard(() => getApplication(id))
      if (application && mine === latest.current) show(application)
    } catch (error) {
      if (mine !== latest.current) return
      setOpened((o) => ({ ...o, error: errorText(error, 'The Application did not open.') }))
    }
  }
  const handoffOf = (application) => (application.status === 'handoff' ? application : null)
  const newestOf = (application) => application.submissions?.[0]?.id

  const open = (id) => {
    const mine = ++latest.current
    setOpened(null)
    return load(id, mine, (application) => setOpened({
      key: mine, application, handoff: handoffOf(application), submissionId: newestOf(application),
    }))
  }
  const pick = (row) => {
    const mine = ++latest.current
    setOpened({ key: mine, submissionId: row.id })
    if (['handoff', 'failed'].includes(row.status)) {
      load(row.package_id, mine, (application) => setOpened((o) => ({ ...o, handoff: handoffOf(application) })))
    }
  }
  // the open review has new data: the Handoff and the record follow it
  const reviewChanged = (application) => setOpened((o) => o?.application?.id === application.id
    ? { ...o, handoff: handoffOf(application), submissionId: newestOf(application) } : o)
  // a decision changed the data: the open review is old
  const decided = () => {
    if (opened?.application) return open(opened.application.id)
    if (!opened?.handoff) return
    return load(opened.handoff.id, latest.current,
      (application) => setOpened((o) => o && { ...o, handoff: handoffOf(application) }))
  }
  const close = () => {
    latest.current += 1   // a late reply does not open it again
    setOpened(null)
  }
  return { opened, open, pick, reviewChanged, decided, close }
}

export default function Apply() {
  useTitle('Auto Apply')
  const [refresh, setRefresh] = useState(0)   // a new value loads the lists again
  const reloadList = () => setRefresh((n) => n + 1)
  const { guard, pinDialog } = usePinUnlock(reloadList)   // the PIN shows the hidden reasons
  const { toasts, push, dismiss } = useToasts()
  const { opened, open, pick, reviewChanged, decided, close } = useOpened(guard)

  const changed = () => { reloadList(); decided() }
  const sentByHand = () => { push({ kind: 'success', msg: 'Marked as submitted by you.' }); changed() }

  return (
    <div className="jn-v2" style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
      <HeaderRow variant="screen">
        <PageTitle>Auto Apply</PageTitle>
        <Link to="/apply/settings" style={{ marginLeft: 'auto' }}>Apply settings</Link>
      </HeaderRow>
      <SendingBar guard={guard} onActivity={reloadList} />
      {opened?.error && <OpenError text={opened.error} onClose={close} />}
      {(opened?.application || opened?.submissionId) && (
        <Detail opened={opened} refreshKey={refresh} guard={guard} onClose={close} onChanged={changed} onSent={sentByHand}
          onReviewChanged={(application) => { reloadList(); reviewChanged(application) }} />
      )}
      <div className="v2-scroll" style={{ flex: 1, overflowY: 'auto' }}>
        <ApplyList onOpen={open} refreshKey={refresh} />
        <SubmissionQueue onPick={pick} refreshKey={refresh} />
      </div>
      <ToastStack toasts={toasts} onClose={dismiss} />
      {pinDialog}
    </div>
  )
}

// The review, the Handoff and the record of what the Job Seeker opened
function Detail({ opened, refreshKey, guard, onClose, onChanged, onReviewChanged, onSent }) {
  const { key, application, handoff, submissionId } = opened
  return (
    <div style={{ flex: '3 1 0', minHeight: 0, overflowY: 'auto' }}>
      {handoff && (
        <div style={{ padding: '12px 20px 0' }}>
          <HandoffPanel key={`handoff-${key}`} application={handoff} guard={guard} onSent={onSent} />
        </div>
      )}
      {application && (
        <ApplicationReview key={key} application={application} guard={guard}
          onChanged={onReviewChanged} onClose={onClose} />
      )}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 10, padding: '0 20px 12px' }}>
        {!application && (
          <Button variant="secondary" size="sm" onClick={onClose} style={{ alignSelf: 'flex-end' }}>Close</Button>
        )}
        {submissionId && (
          <SubmissionRecord key={`record-${key}-${submissionId}`} submissionId={submissionId} refreshKey={refreshKey}
            guard={guard} onChanged={onChanged} />
        )}
        {!submissionId && application?.submitted_via === 'manual' && (
          <ManualRecord application={application} guard={guard} onChanged={onChanged} />
        )}
      </div>
    </div>
  )
}

function OpenError({ text, onClose }) {
  return (
    <div role="alert" style={{ padding: '12px 20px 0' }}>
      <Notice tone="bad" glyph={null}
        action={<Button variant="secondary" size="sm" onClick={onClose}>Close</Button>}>
        <Helper>{text}</Helper>
      </Notice>
    </div>
  )
}
