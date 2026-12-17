import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api from '../api/client'

export default function ClientWorkspacePage() {
  const { firmId, clientId } = useParams()
  const [client, setClient] = useState(null)
  const [docs, setDocs] = useState([])
  const [cacheStats, setCacheStats] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    const load = async () => {
      try {
        const [cRes, dRes, csRes] = await Promise.all([
          api.get(`/api/firms/${firmId}/clients/${clientId}`),
          api.get(`/api/firms/${firmId}/clients/${clientId}/documents`),
          api.get(`/api/firms/${firmId}/clients/${clientId}/cache/stats`),
        ])
        setClient(cRes.data)
        setDocs(dRes.data)
        setCacheStats(csRes.data)
      } catch (err) {
        setError(err.response?.data?.detail || 'Access denied or workspace not found')
      }
    }
    load()
  }, [firmId, clientId])

  if (error) {
    return (
      <div className="p-4 bg-red-50 border border-red-200 text-red-700 rounded-xl text-sm">
        {error}
      </div>
    )
  }

  if (!client) {
    return <p className="text-sm text-slate-500">Loading workspace...</p>
  }

  const readyCount = docs.filter((d) => d.status === 'Ready').length
  const failedCount = docs.filter((d) => d.status === 'Failed').length
  const pendingCount = docs.filter((d) => d.status === 'Queued' || d.status === 'Processing').length

  return (
    <div className="space-y-6 max-w-5xl">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">{client.name}</h1>
          <p className="text-sm text-slate-500 mt-0.5">
            {client.industry || 'Accounting Client'} {client.gstin ? `• GSTIN: ${client.gstin}` : ''} • Index v{client.index_version}
          </p>
        </div>
        <div className="flex gap-2">
          <Link
            to={`/firms/${firmId}/clients/${clientId}/upload`}
            className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium"
          >
            Upload Documents
          </Link>
          <Link
            to={`/firms/${firmId}/clients/${clientId}/chat`}
            className="bg-emerald-600 hover:bg-emerald-700 text-white px-4 py-2 rounded-lg text-sm font-medium"
          >
            Ask AI
          </Link>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-4">
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-xs text-slate-500 uppercase font-semibold">Total Documents</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{docs.length}</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-xs text-emerald-600 uppercase font-semibold">Ready (Searchable)</p>
          <p className="text-2xl font-bold text-emerald-700 mt-1">{readyCount}</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-xs text-amber-600 uppercase font-semibold">Queued / Processing</p>
          <p className="text-2xl font-bold text-amber-700 mt-1">{pendingCount}</p>
        </div>
        <div className="bg-white border border-slate-200 rounded-xl p-4">
          <p className="text-xs text-red-600 uppercase font-semibold">Failed</p>
          <p className="text-2xl font-bold text-red-700 mt-1">{failedCount}</p>
        </div>
      </div>

      {cacheStats && (
        <div className="bg-white border border-slate-200 rounded-xl p-4 text-sm text-slate-600 flex flex-wrap gap-6">
          <span>
            <strong>Index Version:</strong> v{cacheStats.index_version}
          </span>
          <span>
            <strong>Cached Queries:</strong> {cacheStats.cached_entries}
          </span>
          <span>
            <strong>Total Cache Hits:</strong> {cacheStats.total_cache_hits}
          </span>
        </div>
      )}
    </div>
  )
}
