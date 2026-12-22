/**
 * Translator feature — structural tests.
 *
 * These tests read the source files and verify the structural guarantees
 * that the translator feature requires:
 *   - AC-07: LANGUAGES array has all 10 required codes.
 *   - AC-01/AC-05: TranslateButton is imported and rendered in JobFeed.
 *   - AC-02: "Show original" button exists in TranslateButton.
 *   - AC-03: Error message path exists for 503.
 *   - AC-08: originalText is stored to re-translate from the original.
 *   - AC-05/AC-06: Button is disabled when description is empty.
 */
import { describe, it, expect } from 'vitest'
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const btnSrc = readFileSync(
  resolve(__dirname, '../components/TranslateButton.jsx'),
  'utf-8',
)

const feedSrc = readFileSync(
  resolve(__dirname, '../screens/JobFeed.jsx'),
  'utf-8',
)

// ---------------------------------------------------------------------------
// AC-07: language dropdown has all 10 required codes
// ---------------------------------------------------------------------------
describe('TranslateButton — LANGUAGES array (AC-07)', () => {
  const requiredCodes = ['en', 'de', 'uk', 'es', 'fr', 'pl', 'tr', 'ar', 'zh-CN', 'pt']

  it.each(requiredCodes)('contains language code "%s"', (code) => {
    expect(btnSrc).toContain(`['${code}',`)
  })

  it('has at least 10 entries', () => {
    const matches = btnSrc.match(/\['.+?',\s+'.+?'\]/g)
    expect(matches.length).toBeGreaterThanOrEqual(10)
  })
})

// ---------------------------------------------------------------------------
// AC-01 / AC-05: TranslateButton is integrated in JobFeed detail panel
// ---------------------------------------------------------------------------
describe('JobFeed — TranslateButton integration (AC-01)', () => {
  it('imports TranslateButton', () => {
    expect(feedSrc).toContain("import TranslateButton")
  })

  it('renders <TranslateButton in the detail panel', () => {
    expect(feedSrc).toContain('<TranslateButton')
  })

  it('passes jobId prop', () => {
    expect(feedSrc).toMatch(/jobId=\{d\.id\}/)
  })

  it('passes description prop', () => {
    expect(feedSrc).toMatch(/description=\{d\.description\}/)
  })

  it('passes onTranslated callback', () => {
    expect(feedSrc).toContain('onTranslated=')
  })
})

// ---------------------------------------------------------------------------
// AC-02: "Show original" toggle exists
// ---------------------------------------------------------------------------
describe('TranslateButton — Show original (AC-02)', () => {
  it('has a Show original button', () => {
    expect(btnSrc).toContain('Show original')
  })

  it('calls onTranslated with originalText and null lang', () => {
    expect(btnSrc).toContain('onTranslated(originalText, null)')
  })
})

// ---------------------------------------------------------------------------
// AC-03: 503 error message
// ---------------------------------------------------------------------------
describe('TranslateButton — error handling (AC-03)', () => {
  it('shows error message on 503', () => {
    expect(btnSrc).toContain('status === 503')
    expect(btnSrc).toContain('Translation temporarily unavailable')
  })

  it('shows error message on 422', () => {
    expect(btnSrc).toContain('status === 422')
    expect(btnSrc).toContain('No text to translate')
  })
})

// ---------------------------------------------------------------------------
// AC-08: re-translate from original, not from current translation
// ---------------------------------------------------------------------------
describe('TranslateButton — re-translate from original (AC-08)', () => {
  it('stores originalText on first translation', () => {
    expect(btnSrc).toContain('setOriginalText(description)')
  })

  it('uses originalText for subsequent translations', () => {
    expect(btnSrc).toContain('originalText !== null ? originalText : description')
  })
})

// ---------------------------------------------------------------------------
// AC-05 / AC-06: disabled when description is empty or null
// ---------------------------------------------------------------------------
describe('TranslateButton — disabled state (AC-05, AC-06)', () => {
  it('computes isEmpty from description', () => {
    expect(btnSrc).toContain('!description || !String(description).trim()')
  })

  it('disables button when isEmpty', () => {
    expect(btnSrc).toContain('disabled={loading || isEmpty}')
  })

  it('shows tooltip when empty', () => {
    expect(btnSrc).toContain("title={isEmpty ? 'No text to translate' : undefined}")
  })
})

// ---------------------------------------------------------------------------
// BUG FIX: LANGUAGES must use [value, label] tuples, not {value, label} objects.
// The Select component (ui.jsx) indexes options as o[0] and o[1].
// ---------------------------------------------------------------------------
describe('TranslateButton — LANGUAGES tuple format (AC-07 fix)', () => {
  it('uses tuple format [value, label] not object format {value, label}', () => {
    // The Select component reads o[0] for the value and o[1] for the label.
    // Object format { value: 'en' } makes o[0] undefined → empty dropdown.
    expect(btnSrc).toContain("['en',")
    expect(btnSrc).not.toMatch(/\{ value: 'en'/)
  })
})

// ---------------------------------------------------------------------------
// BUG FIX: description box must preserve line breaks for readability.
// ---------------------------------------------------------------------------
describe('JobFeed — description formatting in translate strip', () => {
  it('has whiteSpace style on the description div', () => {
    // Without whiteSpace: 'pre-line', plain-text newlines collapse
    // into a wall of text that is hard to read.
    expect(feedSrc).toMatch(/whiteSpace:\s*'pre-line'/)
  })
})

// ---------------------------------------------------------------------------
// JobFeed — translation state resets on job change
// ---------------------------------------------------------------------------
describe('JobFeed — translation state reset', () => {
  it('resets displayedDescription on job change', () => {
    expect(feedSrc).toContain('setDisplayedDescription(null)')
  })

  it('resets displayedLang on job change', () => {
    expect(feedSrc).toContain('setDisplayedLang(null)')
  })

  it('shows language label after translation', () => {
    expect(feedSrc).toContain('Translated to:')
    expect(feedSrc).toContain('LANG_LABELS')
  })
})
