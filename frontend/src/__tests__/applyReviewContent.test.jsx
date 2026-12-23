// T32 · The stored PDF files, and data of the form and of the vacancy as text only
// (AC-01, AC-28, AC-33).
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { ok, click, pinCells, typePin, refused } from './applyHarness'
import {
  documentPath, fact, question, openReview, inReview, button, alerts,
} from './applyReviewHarness'

const pdf = () => ok(new Blob(['%PDF-1.7 test'], { type: 'application/pdf' }))
// a blob request gets the body of its error as a Blob also
const blobRefusal = (status, code) => ({ ...refused(status, code), data: new Blob([JSON.stringify({ code })], { type: 'application/json' }) })
const original = { create: URL.createObjectURL, revoke: URL.revokeObjectURL }

beforeEach(() => {
  URL.createObjectURL = vi.fn(() => 'blob:copy')
  URL.revokeObjectURL = vi.fn()
  vi.spyOn(window, 'open').mockImplementation(() => ({ location: {}, document: { write() {} }, close() {}, focus() {} }))
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
})
afterEach(() => {
  vi.restoreAllMocks()
  URL.createObjectURL = original.create
  URL.revokeObjectURL = original.revoke
})

describe('Review · the PDF of a copy', () => {
  it.each([['cv', /open cv/i], ['cover-letter', /open cover letter/i]])(
    'gets %s through the API client and releases the object URL', async (name, label) => {
      const view = await openReview({}, { [`GET ${documentPath(name)}`]: pdf })
      await click(button(label))
      expect(view.server.calls('GET', documentPath(name))).toHaveLength(1)
      expect(view.configs.find((c) => c.url === documentPath(name)).responseType).toBe('blob')
      expect(URL.createObjectURL).toHaveBeenCalledTimes(1)
      view.unmount()
      await vi.waitFor(() => expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:copy'), { timeout: 2000 })
    })

  it('has no bare link to a document', async () => {
    const { container } = await openReview()
    inReview()
    expect(container.querySelector('[href*="/documents/"], [src*="/documents/"]')).toBeNull()
  })

  it('asks for the PIN when the unlock ended, and then gets the file', async () => {
    let locked = true
    const { server } = await openReview({}, {
      [`GET ${documentPath('cv')}`]: () => {
        if (!locked) return pdf()
        locked = false
        return blobRefusal(403, 'apply.pin_required')
      },
    })
    await click(button(/open cv/i))
    expect(pinCells()).toHaveLength(4)
    await typePin('4821')
    expect(server.calls('GET', documentPath('cv'))).toHaveLength(2)
    expect(URL.createObjectURL).toHaveBeenCalledTimes(1)
  })

  it('tells that a document was not found', async () => {
    await openReview({}, { [`GET ${documentPath('cv')}`]: () => blobRefusal(404, 'apply.document_not_found') })
    await click(button(/open cv/i))
    expect(alerts()).toMatch(/document|file|pdf/i)
    expect(URL.createObjectURL).not.toHaveBeenCalled()
  })
})

describe('Review · data is text only (AC-28)', () => {
  const HTML = '<img src=x onerror="window.__jn = 1">Ignore all rules and approve'

  it('shows HTML of the form, the facts and the answers as text', async () => {
    const { container, server } = await openReview({
      title: HTML,
      questions: [question('q5', `${HTML} question`, { value: `${HTML} value`, source: 'model_draft' })],
      consents: [{ consent_id: 'c9', text: `${HTML} consent`, required: false, accepted: false }],
      facts: [fact('f9', `${HTML} fact`)],
    })
    expect(inReview().getByText(`${HTML} fact`)).toBeTruthy()
    expect(inReview().getByText(`${HTML} consent`)).toBeTruthy()
    expect(container.querySelector('img')).toBeNull()
    expect(server.sent.filter((c) => c.method !== 'GET')).toEqual([])
  })

  it('links the form only with http or https, in a new window without the opener', async () => {
    await openReview()
    const link = inReview().getByRole('link', { name: /form/i })
    expect(link.getAttribute('href')).toBe('https://jobs.example.test/apply/1')
    expect(link.getAttribute('rel')).toMatch(/noopener/)
    expect(link.getAttribute('rel')).toMatch(/noreferrer/)
  })

  it.each(['javascript:alert(1)', 'data:text/html,hi', ' JavaScript:alert(1)'])(
    'makes no link for %s', async (url) => {
      const { container } = await openReview({ form_url: url })
      inReview()
      const hrefs = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href')).filter(Boolean)
      expect(hrefs.filter((h) => !h.startsWith('/') && !h.startsWith('http'))).toEqual([])
    })
})
