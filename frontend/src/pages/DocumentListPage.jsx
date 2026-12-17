import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api from '../api/client'

const STATUS_BADGE = {
  Queued: 'bg-slate-100 text-slate-700',
  Processing: 'bg-amber-50 text-amber-700',
  Ready: 'bg-emerald-50 text-emerald-700',
  Failed: 'bg-red-50 text-red-700',
}

export default function DocumentListPage() {
  const { firmId, clientId } = useParams()
  const [docs, setDocs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadDocs = async () => {
    try {
      const { data } = await api.get(`/api/firms/${firmId}/clients/${clientId}/documents`)
      setDocs(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load documents')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadDocs()
  }, [firmId, clientId])

  const handleRetry = async (docId) => {
    try {
      await api.post(`/api/firms/${firmId}/clients/${clientId}/documents/${docId}/retry`)
      await loadDocs()
    } catch (err) {
      setError(err.response?.data?.detail || 'Retry failed')
    }
  }

  return (
    <div className="space-y-5 max-w-6xl">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Documents</h1>
          <p className="text-sm text-slate-500 mt-1">
            Inspect extracted transcriptions, structured invoice data, and retry failed jobs.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={loadDocs}
            className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white hover:bg-slate-50"
          >
            Refresh
          </button>
          <Link
            to={`/firms/${firmId}/clients/${clientId}/upload`}
            className="px-4 py-1.5 text-sm font-medium bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
          >
            Upload
          </Link>
        </div>
      </div>

      {error && (
        <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Loading documents...</p>
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Filename</th>
                <th className="px-4 py-3">Pages</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Failure Info</th>
                <th className="px-4 py-3 text-right">Inspect</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {docs.map((d) => (
                <tr key={d.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-slate-900">
                    {d.filename}
                    <div className="text-xs text-slate-400 font-normal">
                      SHA-256: {d.sha256_hash.slice(0, 12)}...
                    </div>
                  </td>
                  <td className="px-4 py-3 text-slate-600">{d.page_count ?? '—'}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`px-2 py-0.5 rounded-full text-xs font-medium ${
                        STATUS_BADGE[d.status] || 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      {d.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-xs text-red-600 max-w-xs truncate">
                    {d.failure_stage ? `[${d.failure_stage}] ` : ''}
                    {d.error_message || '—'}
                  </td>
                  <td className="px-4 py-3 text-right space-x-3 whitespace-nowrap">
                    {d.status === 'Ready' && (
                      <>
                        <Link
                          to={`/firms/${firmId}/clients/${clientId}/documents/${d.id}/extraction`}
                          className="text-indigo-600 font-medium hover:underline"
                        >
                          Transcription
                        </Link>
                        <Link
                          to={`/firms/${firmId}/clients/${clientId}/documents/${d.id}/invoice`}
                          className="text-emerald-600 font-medium hover:underline"
                        >
                          Invoice Data
                        </Link>
                      </>
                    )}
                    {d.status === 'Failed' && (
                      <button
                        onClick={() => handleRetry(d.id)}
                        className="text-amber-700 font-medium hover:underline"
                      >
                        Retry Job
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {docs.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                    No documents uploaded in this workspace yet.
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
