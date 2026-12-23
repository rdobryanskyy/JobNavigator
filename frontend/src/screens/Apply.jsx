// Automatic application: the Applications that the system prepares (T31).
import React, { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorText, getApplication } from '../applyApi'
import ApplicationReview from '../components/apply/ApplicationReview'
import ApplyList from '../components/apply/ApplyList'
import { usePinUnlock } from '../components/apply/PinUnlock'
import { Button, HeaderRow, Helper, Notice, PageTitle } from '../ui'
import { useTitle } from '../useTitle'

export default function Apply() {
  useTitle('Auto Apply')
  const [refresh, setRefresh] = useState(0)   // a new value loads the list again
  const reloadList = () => setRefresh((n) => n + 1)
  const { guard, pinDialog } = usePinUnlock(reloadList)   // the PIN shows the hidden reasons
  const [opened, setOpened] = useState(null)   // null | { application } | { error }
  const latest = useRef(0)

  // The detail needs the PIN. The last row that the user picked wins.
  const open = async (id) => {
    const mine = ++latest.current
    const show = (next) => { if (mine === latest.current) setOpened(next) }
    setOpened(null)
    try {
      const application = await guard(() => getApplication(id))
      if (application) show({ application })
    } catch (error) {
      show({ error: errorText(error, 'The Application did not open.') })
    }
  }

  return (
    <div className="jn-v2" style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
      <HeaderRow variant="screen">
        <PageTitle>Auto Apply</PageTitle>
        <Link to="/apply/settings" style={{ marginLeft: 'auto' }}>Apply settings</Link>
      </HeaderRow>
      {opened?.error && <OpenError text={opened.error} onClose={() => setOpened(null)} />}
      {opened?.application && (
        <ApplicationReview key={opened.application.id} application={opened.application}
          guard={guard} onChanged={reloadList} onClose={() => setOpened(null)} />
      )}
      <div className="v2-scroll" style={{ flex: 1, overflowY: 'auto' }}>
        <ApplyList onOpen={open} refreshKey={refresh} />
      </div>
      {pinDialog}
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
