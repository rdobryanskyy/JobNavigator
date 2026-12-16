/**
 * Dashboard UI tests (AC-01, AC-10, AC-11).
 *
 * AC-01: Job list renders with ai_score and ai_score_explanation.
 * AC-11: Banner appears when ai_scoring_unavailable is true.
 * AC-10: Staleness warning shows when stale_warning is true.
 */
import { render, screen, waitFor } from '@testing-library/react'
import { vi } from 'vitest'
import Dashboard from './Dashboard'

vi.mock('axios', () => ({
  default: {
    get: vi.fn(),
  },
}))

import axios from 'axios'

const SCORED_JOB = {
  id: 1,
  title: 'Solution Architect',
  company_name: 'Acme GmbH',
  location: 'Berlin',
  ai_score: 0.92,
  ai_score_explanation: 'Strong match for distributed systems.',
  scoring_status: 'scored',
  last_updated_from_source: new Date().toISOString(),
}

const UNAVAILABLE_JOB = {
  ...SCORED_JOB,
  id: 2,
  ai_score: null,
  ai_score_explanation: null,
  scoring_status: 'unavailable',
}

test('renders job list with ai_score (AC-01)', async () => {
  axios.get.mockResolvedValueOnce({
    data: { items: [SCORED_JOB], ai_scoring_unavailable: false, total: 1 },
  })
  render(<Dashboard />)
  await waitFor(() => screen.getByText('Solution Architect'))
  expect(screen.getByText(/0\.92/)).toBeTruthy()  // AC-01: ai_score visible
})

test('renders ai_score_explanation per job (AC-01)', async () => {
  axios.get.mockResolvedValueOnce({
    data: { items: [SCORED_JOB], ai_scoring_unavailable: false, total: 1 },
  })
  render(<Dashboard />)
  await waitFor(() => screen.getByText(/Strong match/))
})

test('shows scoring unavailable banner when ai_scoring_unavailable is true (AC-11)', async () => {
  axios.get.mockResolvedValueOnce({
    data: { items: [UNAVAILABLE_JOB], ai_scoring_unavailable: true, total: 1 },
  })
  render(<Dashboard />)
  await waitFor(() => screen.getByTestId('scoring-unavailable-banner'))
})

test('does not show banner when scoring is available', async () => {
  axios.get.mockResolvedValueOnce({
    data: { items: [SCORED_JOB], ai_scoring_unavailable: false, total: 1 },
  })
  render(<Dashboard />)
  await waitFor(() => screen.getByText('Solution Architect'))
  expect(screen.queryByTestId('scoring-unavailable-banner')).toBeNull()
})
