import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { AuthProvider, useAuth } from './context/AuthContext'
import ChatPage from './pages/ChatPage'
import ClientManagementPage from './pages/ClientManagementPage'
import ClientWorkspacePage from './pages/ClientWorkspacePage'
import DocumentExtractionPage from './pages/DocumentExtractionPage'
import DocumentListPage from './pages/DocumentListPage'
import DocumentUploadPage from './pages/DocumentUploadPage'
import FirmDashboardPage from './pages/FirmDashboardPage'
import InvoiceViewerPage from './pages/InvoiceViewerPage'
import LoginPage from './pages/LoginPage'
import ProcessingStatusPage from './pages/ProcessingStatusPage'
import SignupPage from './pages/SignupPage'
import TeamManagementPage from './pages/TeamManagementPage'

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-500">
        Loading Practice Desk...
      </div>
    )
  }
  if (!user) return <Navigate to="/login" replace />
  return children
}

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />

        <Route
          path="/"
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<FirmDashboardPage />} />
          <Route path="firms/:firmId/clients" element={<ClientManagementPage />} />
          <Route path="firms/:firmId/team" element={<TeamManagementPage />} />
          <Route path="firms/:firmId/clients/:clientId" element={<ClientWorkspacePage />} />
          <Route path="firms/:firmId/clients/:clientId/upload" element={<DocumentUploadPage />} />
          <Route path="firms/:firmId/clients/:clientId/documents" element={<DocumentListPage />} />
          <Route path="firms/:firmId/clients/:clientId/jobs" element={<ProcessingStatusPage />} />
          <Route
            path="firms/:firmId/clients/:clientId/documents/:docId/extraction"
            element={<DocumentExtractionPage />}
          />
          <Route
            path="firms/:firmId/clients/:clientId/documents/:docId/invoice"
            element={<InvoiceViewerPage />}
          />
          <Route path="firms/:firmId/clients/:clientId/chat" element={<ChatPage />} />
        </Route>
      </Routes>
    </AuthProvider>
  )
}
