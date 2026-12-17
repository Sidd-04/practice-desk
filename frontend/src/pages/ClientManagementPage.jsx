import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import api from '../api/client'
import { useAuth } from '../context/AuthContext'

export default function ClientManagementPage() {
  const { firmId } = useParams()
  const { refreshMe } = useAuth()
  const [clients, setClients] = useState([])
  const [name, setName] = useState('')
  const [industry, setIndustry] = useState('')
  const [gstin, setGstin] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadClients = async () => {
    setLoading(true)
    try {
      const { data } = await api.get(`/api/firms/${firmId}/clients`)
      setClients(data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load clients')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    loadClients()
  }, [firmId])

  const handleCreate = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api.post(`/api/firms/${firmId}/clients`, {
        name,
        industry: industry || null,
        gstin: gstin || null,
      })
      setName('')
      setIndustry('')
      setGstin('')
      await loadClients()
      await refreshMe()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create client workspace')
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Client Workspaces</h1>
        <p className="text-sm text-slate-500 mt-1">
          Create and manage isolated client workspaces within your firm.
        </p>
      </div>

      {error && (
        <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
          {error}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="bg-white border border-slate-200 rounded-xl p-4 grid gap-3 sm:grid-cols-4 items-end"
      >
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Client Name *</label>
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Juniper Transit"
            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">Industry</label>
          <input
            type="text"
            value={industry}
            onChange={(e) => setIndustry(e.target.value)}
            placeholder="Logistics"
            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-600 mb-1">GSTIN</label>
          <input
            type="text"
            value={gstin}
            onChange={(e) => setGstin(e.target.value)}
            placeholder="Optional"
            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium"
        >
          Add Client
        </button>
      </form>

      {loading ? (
        <p className="text-sm text-slate-500">Loading client workspaces...</p>
      ) : (
        <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Client</th>
                <th className="px-4 py-3">Industry</th>
                <th className="px-4 py-3">Index Version</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {clients.map((c) => (
                <tr key={c.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-medium text-slate-900">{c.name}</td>
                  <td className="px-4 py-3 text-slate-600">{c.industry || '—'}</td>
                  <td className="px-4 py-3 text-slate-600">v{c.index_version}</td>
                  <td className="px-4 py-3 text-right space-x-3">
                    <Link
                      to={`/firms/${firmId}/clients/${c.id}`}
                      className="text-indigo-600 font-medium hover:underline"
                    >
                      Open Workspace
                    </Link>
                    <Link
                      to={`/firms/${firmId}/clients/${c.id}/chat`}
                      className="text-emerald-600 font-medium hover:underline"
                    >
                      AI Chat
                    </Link>
                  </td>
                </tr>
              ))}
              {clients.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-slate-500">
                    No client workspaces found.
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
