import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import api from '../api/client'

export default function ProcessingStatusPage() {
  const { firmId, clientId } = useParams()
  const [jobs, setJobs] = useState([])
  const [loading, setLoading] = useState(true)

  const loadJobs = async () => {
    try {
      const { data } = await api.get(`/api/firms/${firmId}/clients/${clientId}/jobs`)
      setJobs(data)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadJobs()
    const timer = setInterval(loadJobs, 3000)
    return () => clearInterval(timer)
  }, [firmId, clientId])

  return (
    <div className="space-y-5 max-w-6xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Background Processing Status</h1>
          <p className="text-sm text-slate-500 mt-1">
            PostgreSQL-backed persistent job queue (auto-refreshes every 3 seconds).
          </p>
        </div>
        <button
          onClick={loadJobs}
          className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white hover:bg-slate-50"
        >
          Refresh Now
        </button>
      </div>

      {loading ? (
        <p className="text-sm text-slate-500">Loading jobs...</p>
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Job ID</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Attempts</th>
                <th className="px-4 py-3">Stage</th>
                <th className="px-4 py-3">Worker Lock</th>
                <th className="px-4 py-3">Last Error</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="px-4 py-3 font-mono text-xs text-slate-600">
                    {j.id.slice(0, 8)}...
                  </td>
                  <td className="px-4 py-3 capitalize font-medium">{j.status}</td>
                  <td className="px-4 py-3">
                    {j.attempt_count} / {j.max_attempts}
                  </td>
                  <td className="px-4 py-3">{j.failure_stage || '—'}</td>
                  <td className="px-4 py-3 text-xs text-slate-500">{j.locked_by || '—'}</td>
                  <td className="px-4 py-3 text-xs text-red-600 max-w-sm truncate">
                    {j.last_error || '—'}
                  </td>
                </tr>
              ))}
              {jobs.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center text-slate-500">
                    No background jobs yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
