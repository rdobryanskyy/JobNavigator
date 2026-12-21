/**
 * Pinning test: "Add feedback…" must appear in BOTH the row menu (left rail)
 * and the detail-panel head menu (right side ⋯ dropdown).
 *
 * Bug: the item was added only to the row menu. Users who view a job on the
 * detail panel cannot find the button.
 *
 * SDD-Fix: 2026-12-18-feedback-trigger-gap
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const src = readFileSync(
  resolve(__dirname, '../screens/JobFeed.jsx'),
  'utf-8',
)

describe('JobFeed — feedback trigger placement', () => {
  it('has "Add feedback" in the row menu (left rail)', () => {
    // The row menu is the section that opens when clicking ⋯ on a row.
    // It uses rowMenu state and contains MenuItem with "Add feedback".
    const rowMenuBlock = src.slice(
      src.indexOf('rowMenu?.id === j.id'),
      src.indexOf('</Menu>', src.indexOf('rowMenu?.id === j.id')) + 7,
    )
    expect(rowMenuBlock).toContain('Add feedback')
  })

  it('has "Add feedback" in the detail-panel head menu (right side)', () => {
    // The head menu is the ⋯ dropdown on the detail panel.
    // It uses headMenu state and contains MenuItem items.
    const headMenuBlock = src.slice(
      src.indexOf('{headMenu && ('),
      src.indexOf('</Menu>', src.indexOf('{headMenu && (')) + 7,
    )
    expect(headMenuBlock).toContain('Add feedback')
  })
})
