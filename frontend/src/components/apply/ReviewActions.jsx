// Withdrawal and a new preparation (AC-37, AC-38). A new preparation makes the content again,
// thus the two actions ask first.
import React, { useState } from 'react'
import ConfirmDialog from '../../ConfirmDialog'
import { applicationPath, withdrawApplication } from '../../applyApi'
import { Button } from '../../ui'
import { LINE } from './BlocklistSettings'
import { CAN_PREPARE_AGAIN, refusalText, useIdempotentPost } from './PrepareButton'

const QUESTION = {
  prepare: {
    title: 'Prepare again?', label: 'Prepare again',
    body: 'The system makes the documents, answers and consents again. Your changes to this Application are lost. '
      + 'The Verified Answers stay.',
  },
  withdraw: {
    title: 'Withdraw this Application?', label: 'Withdraw',
    body: 'The system does not send it. You can prepare it again later, but your changes to it are then lost.',
  },
}
// not possible after the click
const CAN_WITHDRAW = ['preparing', 'paused', 'needs_input', 'ready', 'approved', 'handoff']

export default function ReviewActions({ review }) {
  const { data, locked, change } = review
  const { post } = useIdempotentPost()
  const [asked, setAsked] = useState(null)   // null | 'prepare' | 'withdraw'

  const run = {
    prepare: () => change(
      () => post(`${applicationPath(data.id)}/prepare`, {}), { describe: refusalText }),
    withdraw: () => change(
      () => withdrawApplication(data.id), { fallback: 'The Application was not withdrawn. Try again.' }),
  }

  return (
    <div style={LINE}>
      {CAN_PREPARE_AGAIN.includes(data.status) && (
        <Button variant="secondary" size="sm" disabled={locked} onClick={() => setAsked('prepare')}>Prepare again</Button>
      )}
      {CAN_WITHDRAW.includes(data.status) && (
        <Button variant="secondary" size="sm" disabled={locked} onClick={() => setAsked('withdraw')}>Withdraw</Button>
      )}
      {asked && (
        <ConfirmDialog {...QUESTION[asked]} onCancel={() => setAsked(null)}
          onConfirm={() => { setAsked(null); run[asked]() }} />
      )}
    </div>
  )
}
