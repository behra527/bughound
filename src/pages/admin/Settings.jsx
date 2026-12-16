import { useEffect, useState } from 'react'
import { Eye, Key, Plus, RefreshCw, Search } from 'lucide-react'
import Shell from '../../components/Shell'
import { Pager, StatusBadge } from '../../components/ui'
import { useApp } from '../../context'
import { apiRequest } from '../../api'

const sections = ['Integrations', 'Model', 'GitHub', 'Access', 'General', 'Audit log']

export default function Settings() {
  const { people, createCustomer, refreshCustomers, notify } = useApp()
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [section, setSection] = useState('Integrations')
  const [showAdd, setShowAdd] = useState(false)
  const [form, setForm] = useState({ name: '', company: '', email: '', password: '' })
  const [view, setView] = useState(null)
  const [integrations, setIntegrations] = useState(null)
  const [audit, setAudit] = useState([])
  const [githubToken, setGithubToken] = useState('')
  const [savingToken, setSavingToken] = useState(false)
  const [openrouterKey, setOpenrouterKey] = useState('')
  const [openrouterModel, setOpenrouterModel] = useState('')
  const [savingOrKey, setSavingOrKey] = useState(false)

  useEffect(() => {
    apiRequest('/admin/integrations').then(setIntegrations).catch((error) => setIntegrations({ error: error.message }))
    apiRequest('/admin/audit').then(setAudit).catch(() => setAudit([]))
  }, [])

  const filtered = people.filter((p) => `${p.name} ${p.email} ${p.company}`.toLowerCase().includes(query.toLowerCase()))
  const pages = Math.max(1, Math.ceil(filtered.length / 5))
  const rows = filtered.slice((page - 1) * 5, page * 5)

  const add = async (e) => {
    e.preventDefault()
    if (!form.name || !form.email.includes('@') || form.password.length < 12) {
      notify('Name, valid email, and a password of at least 12 characters are required')
      return
    }
    try {
      await createCustomer(form)
      setForm({ name: '', company: '', email: '', password: '' })
      setShowAdd(false)
      notify('Customer account created')
    } catch (requestError) {
      notify(requestError.message)
    }
  }

  const saveOpenRouterKey = async (e) => {
    e.preventDefault()
    if (!openrouterKey.trim()) {
      notify('Please enter an OpenRouter API Key')
      return
    }
    setSavingOrKey(true)
    try {
      const body = { api_key: openrouterKey.trim() }
      if (openrouterModel.trim()) body.model = openrouterModel.trim()
      const res = await apiRequest('/admin/settings/openrouter-key', {
        method: 'POST',
        body: JSON.stringify(body),
      })
      notify(`OpenRouter key updated (${res.masked_value})`)
      setOpenrouterKey('')
      setOpenrouterModel('')
      const updated = await apiRequest('/admin/integrations')
      setIntegrations(updated)
    } catch (err) {
      notify(err.message)
    } finally {
      setSavingOrKey(false)
    }
  }

  const saveGitHubToken = async (e) => {
    e.preventDefault()
    if (!githubToken.trim()) {
      notify('Please enter a GitHub Personal Access Token')
      return
    }
    setSavingToken(true)
    try {
      const res = await apiRequest('/admin/settings/github-token', {
        method: 'POST',
        body: JSON.stringify({ token: githubToken.trim() }),
      })
      notify(`GitHub Token updated successfully (${res.masked_value})`)
      setGithubToken('')
      const updated = await apiRequest('/admin/integrations')
      setIntegrations(updated)
    } catch (err) {
      notify(err.message)
    } finally {
      setSavingToken(false)
    }
  }

  return (
    <Shell title="Settings" subtitle="Customers, model access, and the GitHub token.">
      <div className="card" style={{ marginBottom: 14 }}>
        <div className="card-head">
          <div><h3>Customers</h3><p className="hint">Only an admin can create an account. Customers can’t sign themselves up.</p></div>
          <div className="toolbar">
            <label className="search"><Search size={14} /><input value={query} onChange={(e) => { setQuery(e.target.value); setPage(1) }} placeholder="Search by name, email, or company..." /></label>
            <button className="btn btn-ghost" title="Refresh customers" onClick={() => refreshCustomers().catch((error) => notify(error.message))}><RefreshCw size={14} /></button>
            <button className="btn btn-primary" onClick={() => setShowAdd(true)}><Plus size={14} /> Add customer</button>
          </div>
        </div>
        <div className="grid-4">
          <div className="stat purple"><div><b>{people.length}</b><span>Total Customers</span></div></div>
          <div className="stat green"><div><b>{people.filter((p) => p.status === 'Active').length}</b><span>Active</span></div></div>
          <div className="stat amber"><div><b>{people.filter((p) => p.status === 'Invited').length}</b><span>Invited</span></div></div>
          <div className="stat red"><div><b>{people.filter((p) => p.status === 'Blocked').length}</b><span>Blocked</span></div></div>
        </div>
        {showAdd && (
          <form onSubmit={add} className="two-col" style={{ marginTop: 12 }}>
            <input placeholder="Full name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input placeholder="Company" value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
            <input placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <input type="password" minLength={12} placeholder="Initial password (12+ characters)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            <button className="btn btn-primary" type="submit">Create account</button>
          </form>
        )}
        <table>
          <thead><tr><th>#</th><th>Customer Name</th><th>Company</th><th>Email</th><th>Projects</th><th>Tickets</th><th>Joined At</th><th>Status</th><th>Actions</th></tr></thead>
          <tbody>
            {rows.map((p, i) => (
              <tr key={p.id}>
                <td>{(page - 1) * 5 + i + 1}</td>
                <td><b className="avatar sm" style={{ display: 'inline-grid', marginRight: 8 }}>{p.initials}</b>{p.name}</td>
                <td>{p.company}</td><td>{p.email}</td><td>{p.projects}</td><td>{p.tickets}</td><td>{p.joined}</td>
                <td><StatusBadge status={p.status} /></td>
                <td>
                  <button className="icon-btn" onClick={() => setView(p)}><Eye size={15} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <Pager page={page} pages={pages} total={filtered.length} label="customers" onPage={setPage} />
        {view && <div className="info-box"><div><b>{view.name}</b><div>{view.email} · {view.company} · {view.status}</div></div><button className="btn btn-ghost" onClick={() => setView(null)}>Close</button></div>}
      </div>

      <div className="card">
        <h3>Workspace</h3>
        <p className="hint">Keys stay on the server. Saving one here does not edit a file on disk.</p>
        <div className="split settings-layout">
          <div className="subnav">
            {sections.map((name) => <button key={name} className={section === name ? 'on' : ''} onClick={() => setSection(name)}>{name}</button>)}
          </div>
          <div>
            <div className="card-head"><h3>Integrations</h3><span className={`badge ${integrations?.error ? 'b-rejected' : 'b-progress'}`}>{integrations?.error || (integrations ? 'Live configuration status' : 'Loading status…')}</span></div>
            {(section === 'Integrations' || section === 'Model' || section === 'GitHub') && (
              <div className="two-col">
                <div className="card">
                  <div className="card-head"><h3>Model provider</h3><span className={`badge ${integrations?.openrouter_configured ? 'b-resolved' : 'b-rejected'}`}>{integrations?.openrouter_configured ? 'Configured' : 'Missing key'}</span></div>
                  <div className="field"><label>Current Model</label><input type="text" readOnly value={integrations?.openrouter_model || 'Not configured'} /></div>
                  <form onSubmit={saveOpenRouterKey} style={{ marginTop: 10 }}>
                    <div className="field">
                      <label>OpenRouter API key</label>
                      <input type="password" value={openrouterKey} onChange={(e) => setOpenrouterKey(e.target.value)} placeholder="sk-or-..." />
                    </div>
                    <div className="field">
                      <label>Model override</label>
                      <input type="text" value={openrouterModel} onChange={(e) => setOpenrouterModel(e.target.value)} placeholder={integrations?.openrouter_model || 'e.g. openai/gpt-4o'} />
                    </div>
                    <button className="btn btn-primary" type="submit" disabled={savingOrKey || !openrouterKey.trim()} style={{ marginTop: 6 }}>
                      <Key size={14} style={{ marginRight: 6 }} /> {savingOrKey ? 'Saving…' : 'Save key'}
                    </button>
                  </form>
                  <p className="hint" style={{ marginTop: 8 }}>Replaces the active key. The backend does not need a restart.</p>
                </div>
                <div className="card">
                  <div className="card-head"><h3>GitHub</h3><span className={`badge ${integrations?.github_write_configured ? 'b-resolved' : 'b-progress'}`}>{integrations?.github_write_configured ? 'Can open pull requests' : 'Read only'}</span></div>
                  <div className="field"><label>Current Active Token</label><input type="text" readOnly value={integrations?.github_token_masked || (integrations?.github_write_configured ? 'Configured' : 'Not configured')} /></div>
                  <form onSubmit={saveGitHubToken} style={{ marginTop: 10 }}>
                    <div className="field">
                      <label>Personal access token</label>
                      <input type="password" value={githubToken} onChange={(e) => setGithubToken(e.target.value)} placeholder="ghp_... or github_pat_..." />
                    </div>
                    <button className="btn btn-primary" type="submit" disabled={savingToken || !githubToken.trim()} style={{ marginTop: 6 }}>
                      <Key size={14} style={{ marginRight: 6 }} /> {savingToken ? 'Saving…' : 'Save token'}
                    </button>
                  </form>
                  <p className="hint" style={{ marginTop: 8 }}>Used only to open a pull request after approval. Merges stay manual.</p>
                </div>
              </div>
            )}
            {section === 'Access' && <div className="card"><p>Customers don’t register themselves. Create the account here and send them the password a different way.</p></div>}
            {section === 'General' && <div className="card"><p>Runs start only after an admin attaches a repository. Nothing merges on its own.</p></div>}
            {section === 'Audit log' && <div className="card">{audit.map((entry) => <p key={entry.id}><b>{entry.action.replaceAll('_', ' ')}</b><br /><span className="hint">Ticket {entry.ticket_id ?? 'system'} · {entry.created_at}</span></p>)}{!audit.length && <p className="hint">No audit events have been recorded.</p>}</div>}
            <div className="two-col" style={{ marginTop: 12 }}>
              <div className="card">
                <h3>Pipeline</h3>
                <p>Read, confirm, then write the patch. Tests run on the external runner, not in this app.</p>
              </div>
              <div className="card">
                <h3>GitHub Safety</h3>
                <p>Pull requests are created only after admin approval and configured GitHub write authorization. The production branch is never modified directly; merges remain manual.</p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </Shell>
  )
}
