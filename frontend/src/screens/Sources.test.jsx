/**
 * Source Registry UI tests (AC-04, AC-12, AC-13).
 *
 * AC-04: Validation error shown when URL is empty or adapter_type is unsupported.
 * AC-12: health_status badge, last_success_at, and last_error are shown per source.
 * AC-13: Enable/disable toggle calls PATCH and updates the row immediately.
 */
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { vi } from 'vitest'
import Sources from './Sources'

vi.mock('axios', () => ({
  default: {
    get: vi.fn(),
    patch: vi.fn(),
    post: vi.fn(),
  },
}))

import axios from 'axios'

const SAMPLE_SOURCE = {
  id: 1,
  name: 'Arbeitsagentur',
  adapter_type: 'arbeitsagentur',
  url: 'https://rest.arbeitsagentur.de/jobs',
  health_status: 'working',
  last_success_at: '2026-12-16T12:00:00Z',
  last_error: null,
  is_enabled: true,
}

test('renders source list with health_status badge (AC-12)', async () => {
  axios.get.mockResolvedValueOnce({ data: [SAMPLE_SOURCE] })
  render(<Sources />)
  await waitFor(() => screen.getByText('Arbeitsagentur'))
  expect(screen.getByText(/working/i)).toBeTruthy()  // AC-12
})

test('renders last_success_at per source (AC-12)', async () => {
  axios.get.mockResolvedValueOnce({ data: [SAMPLE_SOURCE] })
  render(<Sources />)
  await waitFor(() => screen.getByText(/2026-12-16/))
})

test('enable/disable toggle calls PATCH endpoint (AC-13)', async () => {
  axios.get.mockResolvedValueOnce({ data: [SAMPLE_SOURCE] })
  axios.patch.mockResolvedValueOnce({ data: { ...SAMPLE_SOURCE, is_enabled: false } })
  render(<Sources />)
  await waitFor(() => screen.getByText('Arbeitsagentur'))
  const toggle = screen.getByRole('checkbox')
  fireEvent.click(toggle)
  await waitFor(() => expect(axios.patch).toHaveBeenCalledWith('/api/sources/1/enable', { is_enabled: false }))
})

test('shows validation error when URL is empty (AC-04)', async () => {
  axios.get.mockResolvedValueOnce({ data: [] })
  render(<Sources />)
  await waitFor(() => screen.getByRole('button', { name: /add source/i }))
  fireEvent.click(screen.getByRole('button', { name: /add source/i }))
  const urlInput = screen.getByPlaceholderText(/url/i)
  fireEvent.change(urlInput, { target: { value: '' } })
  fireEvent.submit(urlInput.closest('form'))
  expect(screen.getByText(/url.*required|url must not be empty/i)).toBeTruthy()  // AC-04
})
