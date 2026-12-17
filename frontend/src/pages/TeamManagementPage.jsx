import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import api from '../api/client'

export default function TeamManagementPage() {
  const { firmId } = useParams()
  const [members, setMembers] = useState([])
  const [clients, setClients] = useState([])
  const [email, setEmail] = useState('')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState('accountant')

  const [assignClientId, setAssignClientId] = useState('')
  const [assignUserId, setAssignUserId] = useState('')
  const [assignRole, setAssignRole] = useState('accountant')

  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const loadData = async () => {
    try {
      const [mRes, cRes] = await Promise.all([
        api.get(`/api/firms/${firmId}/members`),
        api.get(`/api/firms/${firmId}/clients`),
      ])
      setMembers(mRes.data)
      setClients(cRes.data)
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to load team data')
    }
  }

  useEffect(() => {
    loadData()
  }, [firmId])

  const handleInvite = async (e) => {
    e.preventDefault()
    setError('')
    setMessage('')
    try {
      await api.post(`/api/firms/${firmId}/members`, {
        email,
        full_name: fullName || null,
        password: password || null,
        role,
      })
      setEmail('')
      setFullName('')
      setPassword('')
      setMessage('Member added/updated successfully.')
      await loadData()
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to invite member')
    }
  }

  const handleAssignClient = async (e) => {
    e.preventDefault()
    if (!assignClientId || !assignUserId) return
    setError('')
    setMessage('')
    try {
      await api.post(`/api/firms/${firmId}/clients/${assignClientId}/members`, {
        user_id: assignUserId,
        role: assignRole,
      })
      setMessage('Client workspace assignment saved.')
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to assign user to client')
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">Team & Membership Management</h1>
        <p className="text-sm text-slate-500 mt-1">
          Invite team members and assign accountants or client users to specific client workspaces.
        </p>
      </div>

      {error && (
        <div className="p-3 bg-red-50 border border-red-200 text-red-700 rounded-lg text-sm">
          {error}
        </div>
      )}
      {message && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-700 rounded-lg text-sm">
          {message}
        </div>
      )}

      <form
        onSubmit={handleInvite}
        className="bg-white border border-slate-200 rounded-xl p-4 space-y-3"
      >
        <h2 className="text-sm font-semibold text-slate-800">Invite / Add Firm Member</h2>
        <div className="grid gap-3 sm:grid-cols-4">
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="Email"
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
          <input
            type="text"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Full Name (if new)"
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password (if new)"
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm"
          />
          <select
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white"
          >
            <option value="accountant">Accountant</option>
            <option value="admin">Admin</option>
            <option value="client">Client</option>
            <option value="owner">Owner</option>
          </select>
        </div>
        <button
          type="submit"
          className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-medium"
        >
          Add Member
        </button>
      </form>

      <form
        onSubmit={handleAssignClient}
        className="bg-white border border-slate-200 rounded-xl p-4 space-y-3"
      >
        <h2 className="text-sm font-semibold text-slate-800">Assign Member to Client Workspace</h2>
        <div className="grid gap-3 sm:grid-cols-4">
          <select
            required
            value={assignUserId}
            onChange={(e) => setAssignUserId(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white"
          >
            <option value="">Select member...</option>
            {members.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.full_name} ({m.role})
              </option>
            ))}
          </select>
          <select
            required
            value={assignClientId}
            onChange={(e) => setAssignClientId(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white"
          >
            <option value="">Select client...</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
          <select
            value={assignRole}
            onChange={(e) => setAssignRole(e.target.value)}
            className="border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white"
          >
            <option value="accountant">Accountant</option>
            <option value="client">Client</option>
          </select>
          <button
            type="submit"
            className="bg-slate-800 hover:bg-slate-900 text-white px-4 py-2 rounded-lg text-sm font-medium"
          >
            Assign Access
          </button>
        </div>
      </form>

      <div className="bg-white border border-slate-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th className="px-4 py-3">Email</th>
              <th className="px-4 py-3">Firm Role</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {members.map((m) => (
              <tr key={m.id}>
                <td className="px-4 py-3 font-medium text-slate-900">{m.full_name}</td>
                <td className="px-4 py-3 text-slate-600">{m.email}</td>
                <td className="px-4 py-3 capitalize">{m.role}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
