// Apply settings: Blocklist, Verified Answers and trusted sources (T34).
import React, { useState } from 'react'
import { Link } from 'react-router-dom'
import AnswerSettings from '../components/apply/AnswerSettings'
import BlocklistSettings from '../components/apply/BlocklistSettings'
import { usePinUnlock } from '../components/apply/PinUnlock'
import SourceSettings from '../components/apply/SourceSettings'
import { HeaderRow, PageTitle } from '../ui'
import { useTitle } from '../useTitle'

export default function ApplySettings() {
  useTitle('Apply settings')
  const [unlocks, setUnlocks] = useState(0)   // a new value loads the locked lists
  const { guard, pinDialog } = usePinUnlock(() => setUnlocks((n) => n + 1))
  const access = { guard, unlocks }

  return (
    <div className="jn-v2" style={{ flex: 1, display: 'flex', flexDirection: 'column', minHeight: 0 }}>
      <HeaderRow variant="screen">
        <PageTitle>Apply settings</PageTitle>
        <Link to="/apply" style={{ marginLeft: 'auto' }}>Back to Auto Apply</Link>
      </HeaderRow>
      <div className="v2-scroll" style={{ flex: 1, overflowY: 'auto', padding: '0 20px 24px' }}>
        <BlocklistSettings {...access} />
        <AnswerSettings {...access} />
        <SourceSettings {...access} />
      </div>
      {pinDialog}
    </div>
  )
}
