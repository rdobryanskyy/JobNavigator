// Automatic application: the Applications that the system prepares (T31).
import React, { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { errorText, getApplication } from '../applyApi'
import ApplyList, { reasonLabel, statusLabel } from '../components/apply/ApplyList'
import { usePinUnlock } from '../components/apply/PinUnlock'
import { Button, HeaderRow, Helper, Notice, PageTitle } from '../ui'
import { useTitle } from '../useTitle'

export default function Apply() {
  useTitle('Auto Apply')
  const [unlocks, setUnlocks] = useState(0)   // a new value loads the hidden reasons
  const { guard, pinDialog } = usePinUnlock(() => setUnlocks((n) => n + 1))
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
      {opened && <Opened {...opened} onClose={() => setOpened(null)} />}
      <div className="v2-scroll" style={{ flex: 1, overflowY: 'auto' }}>
        <ApplyList onOpen={open} refreshKey={unlocks} />
      </div>
      {pinDialog}
    </div>
  )
}

function Opened({ application, error, onClose }) {
  return (
    <div role={error ? 'alert' : 'status'} style={{ padding: '12px 20px 0' }}>
      <Notice tone={error ? 'bad' : 'quiet'} glyph={null}
        action={<Button variant="secondary" size="sm" onClick={onClose}>Close</Button>}>
        {error ? <Helper>{error}</Helper> : (
          <>
            <span>{`${application.title} · ${application.company || 'Unknown employer'}`}</span>
            <Helper>{[statusLabel(application.status), reasonLabel(application.reason_code)].filter(Boolean).join(' · ')}</Helper>
          </>
        )}
      </Notice>
    </div>
  )
}
