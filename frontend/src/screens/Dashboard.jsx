/**
 * Dashboard — job list with AI scores, filters, and scoring unavailable banner.
 *
 * AC-01: Shows ai_score and ai_score_explanation per job card.
 * AC-11: Shows a banner when ai_scoring_unavailable is true.
 * AC-10: Staleness warning is handled by the generate-documents flow (T21).
 */
import { useEffect, useState } from 'react'
import axios from 'axios'

export default function Dashboard() {
  const [jobs, setJobs] = useState([])
  const [scoringUnavailable, setScoringUnavailable] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    axios.get('/api/jobs')
      .then(res => {
        setJobs(res.data.items)
        setScoringUnavailable(res.data.ai_scoring_unavailable)
      })
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <p>Loading jobs...</p>

  return (
    <div>
      <h1>Job Dashboard</h1>

      {scoringUnavailable && (
        <div data-testid="scoring-unavailable-banner" role="alert" style={{ background: '#fff3cd', padding: '0.75rem', marginBottom: '1rem', borderRadius: 4 }}>
          AI scoring is temporarily unavailable. Jobs are shown without scores.
        </div>
      )}

      {jobs.length === 0 && <p>No jobs found.</p>}

      {jobs.map(job => (
        <div key={job.id} style={{ border: '1px solid #ddd', borderRadius: 4, padding: '1rem', marginBottom: '1rem' }}>
          <h2 style={{ margin: '0 0 0.25rem' }}>{job.title}</h2>
          <p style={{ margin: 0, color: '#555' }}>{job.company_name} — {job.location}</p>
          {job.ai_score != null && (
            <p><strong>AI Score:</strong> {job.ai_score}</p>
          )}
          {job.ai_score_explanation && (
            <p><em>{job.ai_score_explanation}</em></p>
          )}
          <p><small>Status: {job.scoring_status}</small></p>
        </div>
      ))}
    </div>
  )
}
