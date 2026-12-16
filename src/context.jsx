import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { apiRequest, getAccessToken, setAccessToken, toUiTicket } from './api'

const AppContext = createContext(null)

export function AppProvider({ children }) {
  const [user, setUser] = useState(null)
  const [tickets, setTickets] = useState([])
  const [ticketsLoaded, setTicketsLoaded] = useState(false)
  const [people, setPeople] = useState([])
  const [profile, setProfile] = useState(null)
  const [toast, setToast] = useState(null)

  const notify = (message) => {
    setToast(message)
    setTimeout(() => setToast(null), 3500)
  }

  const refreshProfile = async () => {
    const current = await apiRequest('/auth/me')
    setUser(current)
    setProfile(current)
    return current
  }

  const refreshTickets = async () => {
    const list = await apiRequest('/tickets')
    setTickets(list.map(toUiTicket))
    setTicketsLoaded(true)
  }

  const refreshCustomers = async () => {
    if (user?.role === 'admin') {
      const list = await apiRequest('/admin/customers')
      setPeople(list)
    }
  }

  useEffect(() => {
    if (!user) return undefined
    const active = new Set([
      'queued',
      'queued_worker',
      'investigating',
      'validating',
      'patching',
      'testing',
      'verifying',
    ])
    if (!tickets.some((ticket) => active.has(ticket.backend_status))) return undefined
    const timer = setInterval(() => {
      refreshTickets().catch(() => {})
    }, 4000)
    return () => clearInterval(timer)
  }, [user, tickets])

  useEffect(() => {
    if (!getAccessToken()) {
      setUser(null)
      setProfile(null)
      return
    }
    refreshProfile()
      .then(() => Promise.all([refreshTickets(), refreshCustomers()]))
      .catch(() => {
        setAccessToken(null)
        setUser(null)
        setProfile(null)
      })
  }, [])

  const login = async (email, password) => {
    const response = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    })
    setAccessToken(response.access_token)
    setUser(response.user)
    setProfile(response.user)
    await Promise.all([refreshTickets(), refreshCustomers()])
    return response.user
  }

  const logout = () => {
    setAccessToken(null)
    setUser(null)
    setProfile(null)
    setTickets([])
    setPeople([])
  }

  const addTicket = async ({ title, description, steps }) => {
    const created = await apiRequest('/tickets', {
      method: 'POST',
      body: JSON.stringify({ title, description, steps_to_reproduce: steps }),
    })
    const next = toUiTicket(created)
    setTickets((list) => [next, ...list])
    return next
  }

  const connectRepositoryAndStart = async (id, repositoryUrl, githubToken = null) => {
    const payload = { repository_url: repositoryUrl }
    if (githubToken && githubToken.trim()) {
      payload.github_token = githubToken.trim()
    }
    const result = await apiRequest(`/admin/tickets/${id}/repository`, {
      method: 'POST',
      body: JSON.stringify(payload),
    })
    const next = toUiTicket(result)
    setTickets((list) => list.map((item) => item.apiId === id ? next : item))
    return next
  }

  const approveTicket = async (id) => {
    const result = await apiRequest(`/admin/tickets/${id}/approve`, { method: 'POST' })
    const next = toUiTicket(result)
    setTickets((list) => list.map((item) => item.apiId === id ? next : item))
    return next
  }

  const rejectTicket = async (id) => {
    const result = await apiRequest(`/admin/tickets/${id}/reject`, { method: 'POST' })
    const next = toUiTicket(result)
    setTickets((list) => list.map((item) => item.apiId === id ? next : item))
    return next
  }

  const deleteTicket = async (id) => {
    await apiRequest(`/admin/tickets/${id}`, { method: 'DELETE' })
    setTickets((list) => list.filter((item) => item.apiId !== id))
  }

  const restartTicket = async (id) => {
    const result = await apiRequest(`/admin/tickets/${id}/restart`, { method: 'POST' })
    const next = toUiTicket(result)
    setTickets((list) => list.map((item) => item.apiId === id ? next : item))
    return next
  }

  const updateProfile = async (data) => {
    const updated = await apiRequest('/auth/profile', {
      method: 'PATCH',
      body: JSON.stringify(data),
    })
    setUser(updated)
    setProfile(updated)
    return updated
  }

  const changePassword = async (current_password, new_password) => {
    await apiRequest('/auth/change-password', {
      method: 'POST',
      body: JSON.stringify({ current_password, new_password }),
    })
  }

  const createCustomer = async (data) => {
    const created = await apiRequest('/admin/customers', {
      method: 'POST',
      body: JSON.stringify(data),
    })
    await refreshCustomers()
    return created
  }

  const value = useMemo(() => ({
    user, login, logout, tickets, ticketsLoaded, addTicket, refreshTickets, connectRepositoryAndStart, approveTicket, rejectTicket, deleteTicket, restartTicket,
    profile, setProfile, updateProfile, changePassword, people, setPeople, createCustomer, refreshCustomers, notify, toast,
  }), [user, tickets, profile, people, toast])

  return (
    <AppContext.Provider value={value}>
      {children}
      {toast && <div className="toast">{toast}</div>}
    </AppContext.Provider>
  )
}

export function useApp() {
  const context = useContext(AppContext)
  if (!context) throw new Error('useApp must be used inside AppProvider')
  return context
}
