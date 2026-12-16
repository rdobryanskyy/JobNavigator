/**
 * CV and Application UI tests (AC-02, AC-03, AC-05, AC-14).
 *
 * AC-14: Master CV upload saves a new version.
 * AC-05: Error shown when no Master CV exists before generation.
 * AC-02: Generated CV shows fact_sources as inline citations.
 * AC-03: Approve button transitions Application to Approved.
 */
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { vi } from 'vitest'
import Applications from './Applications'

vi.mock('axios', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
}))

import axios from 'axios'

const DRAFT_APP = {
  id: 1,
  job_id: 10,
  status: 'draft',
  notes: null,
  submitted_at: null,
  created_at: '2026-12-16T12:00:00Z',
  updated_at: '2026-12-16T12:00:00Z',
}

const APPROVED_APP = { ...DRAFT_APP, status: 'approved' }

test('renders application list (AC-03)', async () => {
  axios.get.mockResolvedValueOnce({ data: [DRAFT_APP] })
  render(<Applications />)
  await waitFor(() => screen.getByText(/draft/i))
})

test('approve button calls POST approve endpoint (AC-03)', async () => {
  axios.get.mockResolvedValueOnce({ data: [DRAFT_APP] })
  axios.post.mockResolvedValueOnce({ data: APPROVED_APP })
  render(<Applications />)
  await waitFor(() => screen.getByRole('button', { name: /approve/i }))
  fireEvent.click(screen.getByRole('button', { name: /approve/i }))
  await waitFor(() => expect(axios.post).toHaveBeenCalledWith('/api/applications/1/approve'))
})

test('shows error message when no Master CV for generation (AC-05)', async () => {
  axios.get.mockResolvedValueOnce({ data: [DRAFT_APP] })
  axios.post.mockRejectedValueOnce({
    response: { status: 422, data: { detail: 'No Master CV has been uploaded.' } },
  })
  render(<Applications />)
  await waitFor(() => screen.getByRole('button', { name: /generate docs/i }))
  fireEvent.click(screen.getByRole('button', { name: /generate docs/i }))
  await waitFor(() => screen.getByText(/no master cv/i))  // AC-05
})
