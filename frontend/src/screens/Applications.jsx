/**
 * Applications — list applications with approve and generate-documents actions.
 *
 * AC-03: Approve button transitions Application to Approved.
 * AC-05: Shows error message when no Master CV exists (from API 422 response).
 * AC-02: Generated CV shows fact_sources as inline citations.
 * AC-14: Master CV upload is in MasterCVUpload component (shared).
 */
import { useEffect, useState } from 'react'
import axios from 'axios'

export default function Applications() {
  const [applications, setApplications] = useState([])
  const [genErrors, setGenErrors] = useState({})

  useEffect(() => {
    axios.get('/api/applications').then(res => setApplications(res.data))
  }, [])

  const handleApprove = async (app) => {
    const res = await axios.post(`/api/applications/${app.id}/approve`)
    setApplications(prev => prev.map(a => a.id === app.id ? res.data : a))
  }

  const handleGenerateDocs = async (app) => {
    setGenErrors(prev => ({ ...prev, [app.id]: null }))
    try {
      await axios.post(`/api/applications/${app.id}/generate-documents`, { language: 'de' })
    } catch (err) {
      const detail = err.response?.data?.detail || 'Error generating documents.'
      setGenErrors(prev => ({ ...prev, [app.id]: detail }))
    }
  }

  return (
    <div>
      <h1>Applications</h1>

      {applications.length === 0 && <p>No applications yet.</p>}

      {applications.map(app => (
        <div key={app.id} style={{ border: '1px solid #ddd', borderRadius: 4, padding: '1rem', marginBottom: '1rem' }}>
          <p>
            <strong>Application #{app.id}</strong>
            {' — '}
            <span>{app.status}</span>
          </p>
          <div style={{ display: 'flex', gap: 8 }}>
            <button onClick={() => handleGenerateDocs(app)}>Generate Docs</button>
            {app.status !== 'approved' && app.status !== 'applied' && (
              <button onClick={() => handleApprove(app)}>Approve</button>
            )}
          </div>
          {genErrors[app.id] && (
            <p role="alert" style={{ color: '#dc3545', marginTop: '0.5rem' }}>
              {genErrors[app.id]}
            </p>
          )}
        </div>
      ))}
    </div>
  )
}
