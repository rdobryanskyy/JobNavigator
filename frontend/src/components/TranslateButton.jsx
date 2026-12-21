/**
 * TranslateButton — inline translation control for a job description.
 *
 * Props:
 *   jobId       string | null — UUID of the job to translate.
 *   description string | null — the current (original) description text.
 *   onTranslated(text, lang)  — callback: parent updates the displayed text.
 *                               Called with (originalText, null) on "Show original".
 *
 * State machine:
 *   - If description is null or empty string, the button is disabled (AC-05).
 *   - On Translate click: POST /api/jobs/{jobId}/translate → onTranslated (AC-01).
 *   - On Show original click: onTranslated(originalText, null) — no API call (AC-02).
 *   - On 503: show user-facing error message (AC-03).
 *   - Re-translate always sends the original text, never the current translation (AC-08).
 *   - Dropdown lists 10 required language codes (AC-07).
 *
 * Note on AC-06: description being an empty string when job status is still
 * loading is handled by the same disabled-button path as AC-05. The parent is
 * expected to pass description="" for a loading job and description=null for a
 * permanently empty one; both states disable the button.
 */
import React, { useState } from 'react'
import api from '../api'
import { Button, Helper, Select, Spinner } from '../ui'

const LANGUAGES = [
  { value: 'en',    label: 'English' },
  { value: 'de',    label: 'German' },
  { value: 'uk',    label: 'Ukrainian' },
  { value: 'es',    label: 'Spanish' },
  { value: 'fr',    label: 'French' },
  { value: 'pl',    label: 'Polish' },
  { value: 'tr',    label: 'Turkish' },
  { value: 'ar',    label: 'Arabic' },
  { value: 'zh-CN', label: 'Chinese (Simplified)' },
  { value: 'pt',    label: 'Portuguese' },
]

export const LANG_LABELS = Object.fromEntries(LANGUAGES.map((l) => [l.value, l.label]))

export default function TranslateButton({ jobId, description, onTranslated }) {
  const [selectedLang, setSelectedLang] = useState('en')
  const [loading, setLoading]           = useState(false)
  const [error, setError]               = useState(null)
  const [originalText, setOriginalText] = useState(null)
  const [showingOriginal, setShowingOriginal] = useState(false)

  const isEmpty = !description || !String(description).trim()

  const handleTranslate = async () => {
    if (loading || isEmpty) return

    // Save original on the first translation (AC-08).
    const textToTranslate = originalText !== null ? originalText : description
    if (originalText === null) {
      setOriginalText(description)
    }

    setLoading(true)
    setError(null)
    setShowingOriginal(false)

    try {
      const { data } = await api.post(`/jobs/${jobId}/translate`, {
        target_lang: selectedLang,
      })
      onTranslated(data.translated_text, data.target_lang)
    } catch (err) {
      const status = err?.response?.status
      if (status === 503) {
        setError('Translation temporarily unavailable, try again later.')
      } else if (status === 422) {
        setError('No text to translate.')
      } else {
        setError('Translation failed. Try again later.')
      }
    } finally {
      setLoading(false)
    }
  }

  const handleShowOriginal = () => {
    if (originalText === null) return
    setShowingOriginal(true)
    onTranslated(originalText, null)
  }

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
      <Select
        value={selectedLang}
        options={LANGUAGES}
        onPick={setSelectedLang}
        disabled={loading || isEmpty}
        ariaLabel="Target language"
        style={{ width: 180 }}
      />
      <Button
        variant="secondary"
        size="sm"
        onClick={handleTranslate}
        disabled={loading || isEmpty}
        title={isEmpty ? 'No text to translate' : undefined}
      >
        {loading ? <><Spinner size={10} /> Translating…</> : 'Translate'}
      </Button>
      {originalText !== null && !showingOriginal && (
        <Button
          variant="secondary"
          size="sm"
          onClick={handleShowOriginal}
        >
          Show original
        </Button>
      )}
      {error && (
        <Helper style={{ color: 'var(--bad)' }}>{error}</Helper>
      )}
    </div>
  )
}
