import { useState } from 'react'
import { Link } from 'react-router-dom'
import api from '../api/client'
import { useAuth } from '../context/AuthContext'

export default function FirmDashboardPage() {
  const { firms, clients, refreshMe } = useAuth()
  const [newFirmName, setNewFirmName] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  const handleCreateFirm = async (e) => {
    e.preventDefault()
    if (!newFirmName.trim()) return
    setCreating(true)
    setError('')
    try {
      await api.post('/api/firms', { name: newFirmName.trim() })
      setNewFirmName('')
      await refreshMe()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to create firm')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Firm Dashboard</h1>
        <p className="text-sm text-slate-500 mt-1">
          Select an accounting practice and client workspace, or create a new practice.
        </p>
      </div>

      <form
        onSubmit={handleCreateFirm}
        className="bg-white border border-slate-200 rounded-xl p-4 flex flex-wrap items-end gap-3"
      >
        <div className="flex-1 min-w-[220px]">
          <label className="block text-xs font-semibold uppercase text-slate-500 mb-1">
            Create New Accounting Practice
          </label>
          <input
            type="text"
            value={newFirmName}
            onChange={(e) => setNewFirmName(e.target.value)}
            placeholder="e.g. Apex Tax Advisory"
            className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
        </div>
        <button
          type="submit"
          disabled={creating}
          className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-50"
        >
          {creating ? 'Creating...' : 'Create Firm'}
        </button>
      </form>

      {error && (
        <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
          {error}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {firms.map((firm) => {
          const firmClients = clients.filter((c) => c.firm_id === firm.firm_id)
          return (
            <div
              key={firm.firm_id}
              className="bg-white border border-slate-200 rounded-xl p-5 flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold text-slate-900">{firm.firm_name}</h2>
                  <span className="px-2 py-0.5 text-xs font-medium rounded-full bg-indigo-50 text-indigo-700 capitalize">
                    {firm.role}
                  </span>
                </div>
                <p className="text-xs text-slate-400 mt-0.5">Slug: {firm.firm_slug}</p>

                <div className="mt-4">
                  <p className="text-xs font-semibold uppercase text-slate-400 mb-2">
                    Authorized Client Workspaces ({firmClients.length})
                  </p>
                  {firmClients.length === 0 ? (
                    <p className="text-sm text-slate-500">No client workspaces yet.</p>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {firmClients.map((c) => (
                        <Link
                          key={c.client_id}
                          to={`/firms/${firm.firm_id}/clients/${c.client_id}`}
                          className="px-3 py-1.5 text-xs font-medium bg-slate-100 hover:bg-indigo-50 hover:text-indigo-700 rounded-lg"
                        >
                          {c.client_name}
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>

              <div className="mt-5 pt-3 border-t border-slate-100 flex gap-3 text-xs font-medium">
                <Link
                  to={`/firms/${firm.firm_id}/clients`}
                  className="text-indigo-600 hover:underline"
                >
                  Manage Clients
                </Link>
                <Link
                  to={`/firms/${firm.firm_id}/team`}
                  className="text-slate-600 hover:underline"
                >
                  Team & Members
                </Link>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
