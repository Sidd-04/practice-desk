import { Link, Outlet, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  Building2,
  FileText,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  MessageSquareText,
  RefreshCw,
  UploadCloud,
  Users,
} from 'lucide-react'
import { useAuth } from '../context/AuthContext'

export default function Layout() {
  const { user, firms, clients, logout } = useAuth()
  const { firmId, clientId } = useParams()
  const navigate = useNavigate()
  const location = useLocation()

  const activeFirm = firms.find((f) => f.firm_id === firmId) || firms[0]
  const firmClients = activeFirm
    ? clients.filter((c) => c.firm_id === activeFirm.firm_id)
    : []
  const activeClient = firmClients.find((c) => c.client_id === clientId) || null

  const handleFirmChange = (e) => {
    const nextFirmId = e.target.value
    if (nextFirmId) {
      navigate(`/firms/${nextFirmId}/clients`)
    }
  }

  const handleClientChange = (e) => {
    const nextClientId = e.target.value
    if (nextClientId && activeFirm) {
      navigate(`/firms/${activeFirm.firm_id}/clients/${nextClientId}`)
    }
  }

  const navLinkClass = (path) =>
    `flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
      location.pathname === path
        ? 'bg-indigo-600 text-white'
        : 'text-slate-700 hover:bg-slate-100'
    }`

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Sidebar */}
      <aside className="w-64 bg-white border-r border-slate-200 flex flex-col">
        <div className="p-4 border-b border-slate-200">
          <Link to="/" className="flex items-center gap-2 text-indigo-700 font-bold text-lg">
            <Building2 className="w-6 h-6" />
            <span>Practice Desk</span>
          </Link>
          <p className="text-xs text-slate-500 mt-0.5">Document Intelligence SaaS</p>
        </div>

        <nav className="flex-1 p-3 space-y-5 overflow-y-auto">
          <div>
            <p className="px-3 text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
              Practice
            </p>
            <div className="space-y-1">
              <Link to="/" className={navLinkClass('/')}>
                <LayoutDashboard className="w-4 h-4" />
                Firm Dashboard
              </Link>
              {activeFirm && (
                <>
                  <Link
                    to={`/firms/${activeFirm.firm_id}/clients`}
                    className={navLinkClass(`/firms/${activeFirm.firm_id}/clients`)}
                  >
                    <FolderKanban className="w-4 h-4" />
                    Client Workspaces
                  </Link>
                  <Link
                    to={`/firms/${activeFirm.firm_id}/team`}
                    className={navLinkClass(`/firms/${activeFirm.firm_id}/team`)}
                  >
                    <Users className="w-4 h-4" />
                    Team & Members
                  </Link>
                </>
              )}
            </div>
          </div>

          {activeFirm && activeClient && (
            <div>
              <p className="px-3 text-xs font-semibold text-slate-400 uppercase tracking-wider mb-1.5">
                Active Client
              </p>
              <div className="space-y-1">
                <Link
                  to={`/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}`}
                  className={navLinkClass(
                    `/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}`
                  )}
                >
                  <LayoutDashboard className="w-4 h-4" />
                  Workspace Overview
                </Link>
                <Link
                  to={`/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/upload`}
                  className={navLinkClass(
                    `/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/upload`
                  )}
                >
                  <UploadCloud className="w-4 h-4" />
                  Upload Documents
                </Link>
                <Link
                  to={`/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/documents`}
                  className={navLinkClass(
                    `/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/documents`
                  )}
                >
                  <FileText className="w-4 h-4" />
                  Documents
                </Link>
                <Link
                  to={`/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/jobs`}
                  className={navLinkClass(
                    `/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/jobs`
                  )}
                >
                  <RefreshCw className="w-4 h-4" />
                  Processing Status
                </Link>
                <Link
                  to={`/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/chat`}
                  className={navLinkClass(
                    `/firms/${activeFirm.firm_id}/clients/${activeClient.client_id}/chat`
                  )}
                >
                  <MessageSquareText className="w-4 h-4" />
                  AI Search & Chat
                </Link>
              </div>
            </div>
          )}
        </nav>

        <div className="p-3 border-t border-slate-200">
          <div className="text-xs text-slate-600 mb-2 truncate">
            <span className="font-semibold">{user?.full_name}</span>
            <div className="text-slate-400 truncate">{user?.email}</div>
          </div>
          <button
            onClick={() => {
              logout()
              navigate('/login')
            }}
            className="w-full flex items-center justify-center gap-2 px-3 py-1.5 text-xs font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 rounded-md"
          >
            <LogOut className="w-3.5 h-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Tenant & Workspace Bar */}
        <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 flex-wrap">
            <div className="flex items-center gap-2">
              <span className="text-xs font-semibold uppercase text-slate-400">Firm:</span>
              {firms.length > 0 ? (
                <select
                  value={activeFirm?.firm_id || ''}
                  onChange={handleFirmChange}
                  className="text-sm font-medium border border-slate-300 rounded-md px-2.5 py-1 bg-white"
                >
                  {firms.map((f) => (
                    <option key={f.firm_id} value={f.firm_id}>
                      {f.firm_name} ({f.role})
                    </option>
                  ))}
                </select>
              ) : (
                <span className="text-sm text-slate-500">No firm yet</span>
              )}
            </div>

            {activeFirm && (
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold uppercase text-slate-400">Client:</span>
                <select
                  value={activeClient?.client_id || ''}
                  onChange={handleClientChange}
                  className="text-sm font-medium border border-slate-300 rounded-md px-2.5 py-1 bg-white"
                >
                  <option value="">-- Select client workspace --</option>
                  {firmClients.map((c) => (
                    <option key={c.client_id} value={c.client_id}>
                      {c.client_name}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {activeClient && (
            <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200">
              Isolated Workspace: {activeClient.client_name}
            </span>
          )}
        </header>

        <main className="flex-1 p-6 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
