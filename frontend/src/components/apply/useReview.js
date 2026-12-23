// The data of one open Application and the typed text that is not saved (AC-05).
// `stale`: the screen can show an old copy, thus no Approval and no change is possible.
import { useRef, useState } from 'react'
import { errorText, getApplication } from '../../applyApi'

const without = (map, key) => Object.fromEntries(Object.entries(map).filter(([k]) => k !== key))

export function useReview(application, guard, onChanged) {
  const [data, setData] = useState(application)
  const [drafts, setDrafts] = useState({})   // question_id → typed text
  const [failure, setFailure] = useState('')
  const [busy, setBusy] = useState(false)
  const [stale, setStale] = useState(false)
  const [loadFailed, setLoadFailed] = useState(false)
  const running = useRef(false)
  const saved = useRef(null)   // the question whose text the server has, but the screen does not show yet

  const show = (next) => {
    setData(next)
    setStale(false)
    const done = saved.current
    saved.current = null
    if (done) setDrafts((d) => without(d, done))
    onChanged?.(next)
  }

  const reload = async () => {
    setStale(true)
    setLoadFailed(false)
    try {
      const next = await guard(() => getApplication(data.id))
      if (next) show(next)
      else setLoadFailed(true)   // the Job Seeker closed the PIN dialog
    } catch {
      setLoadFailed(true)   // the screen tells it, and `stale` stays
    }
  }

  // One change at a time. A reply without the detail, or a failure, loads the Application again.
  const change = async (action, { questionId, fallback, describe } = {}) => {
    if (running.current) return
    running.current = true
    setBusy(true)
    setFailure('')
    setStale(true)
    try {
      const reply = await guard(action)
      if (reply === undefined) { setStale(false); return }
      saved.current = questionId || null
      if (reply?.questions) show(reply)
      else await reload()
    } catch (error) {
      setFailure(describe ? describe(error) : errorText(error, fallback || 'Nothing was saved. Try again.'))
      await reload()
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  const type = (questionId, text) => setDrafts((d) => ({ ...d, [questionId]: text }))
  const unsaved = data.questions.some((q) =>
    drafts[q.question_id] !== undefined && drafts[q.question_id] !== (q.value ?? ''))

  return { data, drafts, type, unsaved, failure, loadFailed, locked: busy || stale, change, reload, guard }
}
