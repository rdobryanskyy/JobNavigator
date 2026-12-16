/**
 * Source Registry — list sources with health status, enable/disable, and add form.
 *
 * AC-04: Validates non-empty URL before submitting.
 * AC-12: Shows health_status badge, last_success_at, last_error per source.
 * AC-13: Enable/disable toggle calls PATCH /api/sources/{id}/enable immediately.
 */
import { useEffect, useState } from 'react'
import axios from 'axios'

const HEALTH_COLORS = {
  working: '#28a745',
  error: '#dc3545',
  rate_limited: '#fd7e14',
}

export default function Sources() {
  const [sources, setSources] = useState([])
  const [showAddForm, setShowAddForm] = useState(false)
  const [form, setForm] = useState({ name: '', adapter_type: 'arbeitsagentur', url: '' })
  const [formError, setFormError] = useState('')

  useEffect(() => {
    axios.get('/api/sources').then(res => setSources(res.data))
  }, [])

  const handleToggle = async (source) => {
    const newEnabled = !source.is_enabled
    const res = await axios.patch(`/api/sources/${source.id}/enable`, { is_enabled: newEnabled })
    setSources(prev => prev.map(s => s.id === source.id ? res.data : s))
  }

  const handleAdd = async (e) => {
    e.preventDefault()
    if (!form.url.trim()) {
      setFormError('URL must not be empty (AC-04)')
      return
    }
    try {
      const res = await axios.post('/api/sources', form)
      setSources(prev => [...prev, res.data])
      setShowAddForm(false)
      setForm({ name: '', adapter_type: 'arbeitsagentur', url: '' })
      setFormError('')
    } catch (err) {
      setFormError(err.response?.data?.detail || 'Error adding source.')
    }
  }

  return (
    <div>
      <h1>Source Registry</h1>
      <button onClick={() => setShowAddForm(v => !v)}>
        {showAddForm ? 'Cancel' : 'Add Source'}
      </button>

      {showAddForm && (
        <form onSubmit={handleAdd} style={{ margin: '1rem 0', border: '1px solid #ddd', padding: '1rem', borderRadius: 4 }}>
          <div>
            <input
              placeholder="Name"
              value={form.name}
              onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
              style={{ marginRight: 8 }}
            />
            <input
              placeholder="URL"
              value={form.url}
              onChange={e => setForm(f => ({ ...f, url: e.target.value }))}
              style={{ marginRight: 8 }}
            />
            <select
              value={form.adapter_type}
              onChange={e => setForm(f => ({ ...f, adapter_type: e.target.value }))}
              style={{ marginRight: 8 }}
            >
              <option value="arbeitsagentur">Arbeitsagentur</option>
              <option value="stepstone">StepStone</option>
              <option value="xing">XING</option>
              <option value="monster_de">Monster DE</option>
              <option value="linkedin_de">LinkedIn DE</option>
            </select>
            <button type="submit">Save</button>
          </div>
          {formError && <p role="alert" style={{ color: '#dc3545' }}>{formError}</p>}
        </form>
      )}

      {sources.map(source => (
        <div key={source.id} style={{ border: '1px solid #ddd', borderRadius: 4, padding: '1rem', marginBottom: '1rem', display: 'flex', alignItems: 'flex-start', gap: '1rem' }}>
          <input
            type="checkbox"
            checked={source.is_enabled}
            onChange={() => handleToggle(source)}
            aria-label={`Enable ${source.name}`}
          />
          <div style={{ flex: 1 }}>
            <strong>{source.name}</strong>
            <span style={{ marginLeft: 8, padding: '2px 6px', borderRadius: 3, background: HEALTH_COLORS[source.health_status] || '#6c757d', color: '#fff', fontSize: '0.8em' }}>
              {source.health_status || 'unknown'}
            </span>
            <p style={{ margin: '0.25rem 0 0', fontSize: '0.85em', color: '#555' }}>
              {source.adapter_type} · {source.url}
            </p>
            {source.last_success_at && (
              <p style={{ margin: '0.25rem 0 0', fontSize: '0.8em', color: '#888' }}>
                Last success: {source.last_success_at.substring(0, 16).replace('T', ' ')} UTC
              </p>
            )}
            {source.last_error && (
              <p style={{ margin: '0.25rem 0 0', fontSize: '0.8em', color: '#dc3545' }}>
                Error: {source.last_error}
              </p>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
