import { useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import {
  BarChart3, Bell, Bot, ChevronDown, Cpu, FlaskConical, FolderGit2,
  GitPullRequest, Home, LogOut, Menu, Plus, Settings, Ticket,
  User, Users, X,
} from 'lucide-react'
import { useApp } from '../context'

const customerNav = [
  { to: '/customer',         label: 'Home',          icon: Home,  end: true },
  { to: '/customer/create',  label: 'New ticket',    icon: Plus },
  { to: '/customer/tickets', label: 'Tickets',       icon: Ticket },
  { to: '/customer/profile', label: 'Account',       icon: User },
]

const adminNav = [
  { to: '/admin',             label: 'Overview',      icon: Home,           end: true },
  { to: '/admin/tickets',     label: 'Tickets',       icon: Ticket },
  { to: '/admin/customers',   label: 'Customers',     icon: Users },
  { to: '/admin/repositories',label: 'Repositories',  icon: FolderGit2 },
  { to: '/admin/agents',      label: 'Agent runs',    icon: Cpu },
  { to: '/admin/testing',     label: 'Testing',       icon: FlaskConical },
  { to: '/admin/github',      label: 'Pull requests', icon: GitPullRequest },
  { to: '/admin/reports',     label: 'Reports',       icon: BarChart3 },
  { to: '/admin/settings',    label: 'Settings',      icon: Settings },
]

const notifications = [
  { id: 1, title: 'Agent 3 generated a patch',    sub: 'T-102 · just now' },
  { id: 2, title: 'T-100 resolved on GitHub',     sub: 'Nov 09, 05:20 PM' },
  { id: 3, title: 'New ticket needs admin review', sub: 'T-111 · Nov 10, 09:40 AM' },
]

export default function Shell({ title, subtitle, children }) {
  const { user, logout } = useApp()
  const navigate = useNavigate()
  const [openMenu,  setOpenMenu]  = useState(false)
  const [openNotes, setOpenNotes] = useState(false)
  const [openSide,  setOpenSide]  = useState(false)

  const items  = user?.role === 'admin' ? adminNav : customerNav
  const letter = (user?.name || (user?.role === 'admin' ? 'Admin' : 'Customer')).slice(0, 1).toUpperCase()
  const name   = user?.name  || (user?.role === 'admin' ? 'Admin' : 'Customer')
  const email  = user?.email || ''

  const closeAll = () => { setOpenMenu(false); setOpenNotes(false) }

  return (
    <div className="app-shell" onClick={closeAll}>
      {/* ── Sidebar ── */}
      {openSide && <button className="scrim show" aria-label="Close menu" onClick={() => setOpenSide(false)} />}
      <aside className={`sidebar ${openSide ? 'open' : ''}`} onClick={(e) => e.stopPropagation()}>
        <div className="brand">
          <div className="brand-mark"><Bot size={18} /></div>
          <div className="brand-text">
            <h1>BugHound</h1>
            <p>Bug reports to reviewed patches</p>
          </div>
        </div>

        <nav className="nav">
          {items.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) => isActive ? 'active' : ''}
              onClick={() => setOpenSide(false)}
            >
              <item.icon size={16} /> {item.label}
            </NavLink>
          ))}
        </nav>

        <div className="side-user">
          <div className="avatar sm">{letter}</div>
          <div style={{ overflow: 'hidden' }}>
            <strong>{name}</strong>
            <span>{email}</span>
          </div>
          <button
            className="icon-btn"
            title="Sign out"
            onClick={() => { logout(); navigate('/login') }}
          >
            <LogOut size={15} />
          </button>
        </div>
      </aside>

      {/* ── Main area ── */}
      <section className="main">
        <header className="topbar" onClick={(e) => e.stopPropagation()}>
          <div className="topbar-left">
            <button
              className="menu-toggle"
              onClick={() => setOpenSide((v) => !v)}
              aria-label="Toggle sidebar"
            >
              {openSide ? <X size={18} /> : <Menu size={18} />}
            </button>
            <div className="topbar-title">
              <h2>{title}</h2>
              {subtitle && <p>{subtitle}</p>}
            </div>
          </div>

          <div className="top-actions">
            {/* Notifications */}
            <button
              className="bell"
              onClick={(e) => { e.stopPropagation(); setOpenNotes((v) => !v); setOpenMenu(false) }}
              aria-label="Notifications"
            >
              <Bell size={17} />
              <i />
            </button>

            {/* User menu */}
            <button
              className="who"
              onClick={(e) => { e.stopPropagation(); setOpenMenu((v) => !v); setOpenNotes(false) }}
            >
              <span className="avatar sm">{letter}</span>
              <span className="name-label">{name}</span>
              <ChevronDown size={15} />
            </button>

            {/* Notification panel */}
            {openNotes && (
              <div className="note-pop" onClick={(e) => e.stopPropagation()}>
                <div style={{ padding: '8px 12px 6px', fontWeight: 700, fontSize: 13, color: 'var(--ink)', borderBottom: '1px solid var(--line)', marginBottom: 4 }}>
                  Notifications
                </div>
                {notifications.map((n) => (
                  <div className="note" key={n.id}>
                    <b>{n.title}</b>
                    <span>{n.sub}</span>
                  </div>
                ))}
              </div>
            )}

            {/* User dropdown */}
            {openMenu && (
              <div className="menu-pop" onClick={(e) => e.stopPropagation()}>
                <div style={{ padding: '8px 12px 10px', borderBottom: '1px solid var(--line)', marginBottom: 4 }}>
                  <div style={{ fontWeight: 700, fontSize: 13 }}>{name}</div>
                  <div style={{ color: 'var(--muted)', fontSize: 12 }}>{email}</div>
                </div>
                {user?.role === 'customer' && (
                  <button onClick={() => { navigate('/customer/profile'); closeAll() }}>
                    <User size={14} style={{ marginRight: 6 }} /> Profile
                  </button>
                )}
                {user?.role === 'admin' && (
                  <button onClick={() => { navigate('/admin/settings'); closeAll() }}>
                    <Settings size={14} style={{ marginRight: 6 }} /> System Settings
                  </button>
                )}
                <button
                  onClick={() => { logout(); navigate('/login') }}
                  style={{ color: 'var(--red)', marginTop: 2 }}
                >
                  <LogOut size={14} style={{ marginRight: 6 }} /> Sign Out
                </button>
              </div>
            )}
          </div>
        </header>

        <div className="content">{children}</div>
      </section>
    </div>
  )
}
