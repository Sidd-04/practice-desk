import { createContext, useContext, useEffect, useState } from 'react'
import api from '../api/client'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [firms, setFirms] = useState([])
  const [clients, setClients] = useState([])
  const [loading, setLoading] = useState(true)

  const refreshMe = async () => {
    const token = localStorage.getItem('pd_token')
    if (!token) {
      setUser(null)
      setFirms([])
      setClients([])
      setLoading(false)
      return
    }
    try {
      const { data } = await api.get('/api/auth/me')
      setUser(data.user)
      setFirms(data.firms || [])
      setClients(data.clients || [])
    } catch {
      localStorage.removeItem('pd_token')
      setUser(null)
      setFirms([])
      setClients([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refreshMe()
  }, [])

  const login = async (email, password) => {
    const { data } = await api.post('/api/auth/login', { email, password })
    localStorage.setItem('pd_token', data.access_token)
    await refreshMe()
    return data
  }

  const register = async (payload) => {
    const { data } = await api.post('/api/auth/register', payload)
    localStorage.setItem('pd_token', data.access_token)
    await refreshMe()
    return data
  }

  const logout = () => {
    localStorage.removeItem('pd_token')
    setUser(null)
    setFirms([])
    setClients([])
  }

  return (
    <AuthContext.Provider value={{ user, firms, clients, loading, login, register, logout, refreshMe }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}
