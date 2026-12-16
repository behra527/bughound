import { useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { CheckCircle2, Clock3, Download, Eye, Play, RotateCcw, Search, Ticket, Trash2, X, XCircle } from 'lucide-react'
import Shell from '../../components/Shell'
import { LinePipeline, Pager, StatusBadge } from '../../components/ui'
import { useApp } from '../../context'

const DELETABLE_STATUSES = new Set(['pending_admin', 'rejected', 'root_cause_unverified', 'no_code_change', 'tests_failed', 'workflow_failed', 'testing_blocked', 'github_blocked', 'verification_blocked', 'verification_failed', 'resolved'])
const RESTARTABLE_STATUSES = new Set(['root_cause_unverified', 'no_code_change', 'tests_failed', 'workflow_failed', 'testing_blocked', 'github_blocked', 'verification_blocked', 'verification_failed', 'rejected'])
const APPROVABLE_STATUSES = new Set(['awaiting_approval', 'github_blocked'])

export default function AdminTickets() {
  const { tickets, rejectTicket, deleteTicket, restartTicket, connectRepositoryAndStart, notify } = useApp()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('All Status')
  const [page, setPage] = useState(1)
  const [picked, setPicked] = useState([])
  const [selected, setSelected] = useState('')
  const [panel, setPanel] = useState('Overview')
  const [repositoryUrl, setRepositoryUrl] = useState('')
  const [customToken, setCustomToken] = useState('')
  const [startingAgents, setStartingAgents] = useState(false)

  const filtered = useMemo(() => tickets.filter((t) => {
    const q = query.toLowerCase()
    const hit = !q || [t.id, t.title, t.customer, t.repo].join(' ').toLowerCase().includes(q)
    return hit && (status === 'All Status' || t.status === status)
  }), [tickets, query, status])

  const pages = Math.max(1, Math.ceil(filtered.length / 8))
  const rows = filtered.slice((page - 1) * 8, page * 8)
  const current = tickets.find((t) => t.id === selected) || rows[0]
  const counts = [
    [Ticket, 'purple', tickets.length, 'Total Tickets'],
    [Clock3, 'amber', tickets.filter((ticket) => !['Resolved', 'Rejected'].includes(ticket.status)).length, 'In Progress'],
    [CheckCircle2, 'green', tickets.filter((ticket) => ticket.status === 'Resolved').length, 'Resolved'],
    [XCircle, 'red', tickets.filter((ticket) => ticket.status === 'Rejected' || ticket.backend_status === 'root_cause_unverified').length, 'Rejected / Stopped'],
  ]

  const toggle = (id) => setPicked((list) => list.includes(id) ? list.filter((x) => x !== id) : [...list, id])

  const reject = async () => {
    try {
      await rejectTicket(current.apiId)
      notify(`${current.id} rejected`)
    } catch (error) {
      notify(error.message)
    }
  }

  const remove = async () => {
    if (!window.confirm(`Delete ticket ${current.id}? This cannot be undone.`)) return
    try {
      await deleteTicket(current.apiId)
      setSelected('')
      notify(`${current.id} deleted`)
    } catch (error) {
      notify(error.message)
    }
  }

  const restart = async () => {
    try {
      await restartTicket(current.apiId)
      notify(`Pipeline restarted for ${current.id}.`)
    } catch (error) {
      notify(error.message)
    }
  }

  const connectAndStart = async () => {
    setStartingAgents(true)
    try {
      await connectRepositoryAndStart(current.apiId, repositoryUrl, customToken)
      setRepositoryUrl('')
      setCustomToken('')
      notify('Repository connected; ticket queued for the agent worker')
    } catch (error) {
      notify(error.message)
    } finally {
      setStartingAgents(false)
    }
  }

  const exportCsv = () => {
    const header = 'id,title,customer,repository,status,stage\n'
    const body = filtered.map((t) => [t.id, t.title, t.customer, t.repo, t.status, t.stage].join(',')).join('\n')
    const blob = new Blob([header + body], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `bughound-tickets-${Date.now()}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <Shell title="Tickets" subtitle="Attach a repository, read the evidence, and approve or reject the patch.">
      <div className="grid-4" style={{ marginBottom: 14 }}>
        {counts.map(([Icon, color, num, label]) => (
          <div key={label} className={`stat ${color}`}><div><b>{num}</b><span>{label}</span></div><div className="stat-icon"><Icon size={20} /></div></div>
        ))}
      </div>

      <div className="filter-bar">
        <label className="search"><Search size={14} /><input value={query} onChange={(e) => { setQuery(e.target.value); setPage(1) }} placeholder="Search tickets by title, customer, or repository..." /></label>
        <select className="select" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1) }}>
          {['All Status', 'Pending Admin Review', 'Investigating', 'In Progress', 'Root Cause Unverified', 'Tests Failed', 'Ready for Approval', 'Resolved', 'Rejected'].map((s) => <option key={s}>{s}</option>)}
        </select>
        <button className="btn btn-ghost" onClick={exportCsv}><Download size={14} /> Export CSV</button>
      </div>

      <div className="split wide">
        <div className="card">
          <table>
            <thead>
              <tr>
                <th style={{ width: 34 }}><input type="checkbox" checked={picked.length === rows.length && rows.length > 0} onChange={() => setPicked(picked.length === rows.length ? [] : rows.map((r) => r.id))} /></th>
                <th>Ticket ID</th><th>Bug Title</th><th>Customer</th><th>Repository</th><th>Status</th><th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((ticket) => (
                <tr key={ticket.id} className={current?.id === ticket.id ? 'current-row' : ''} onClick={() => setSelected(ticket.id)} style={{ cursor: 'pointer' }}>
                  <td onClick={(e) => e.stopPropagation()}><input type="checkbox" checked={picked.includes(ticket.id)} onChange={() => toggle(ticket.id)} /></td>
                  <td><b>{ticket.id}</b></td>
                  <td><b>{ticket.title}</b><div className="hint">{ticket.created}</div></td>
                  <td>{ticket.customer || <span className="hint">—</span>}</td>
                  <td><span className="repo-chip">{ticket.repo}</span></td>
                  <td><StatusBadge status={ticket.status} /></td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <button className="icon-btn" title="View details" onClick={() => setSelected(ticket.id)}><Eye size={15} /></button>
                  </td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan={6} style={{ textAlign: 'center', padding: 24, color: '#6b7280' }}>No tickets match the selected filters.</td></tr>}
            </tbody>
          </table>
          <Pager page={Math.min(page, pages)} pages={Math.min(pages, 5)} total={filtered.length} label="tickets" onPage={setPage} />
        </div>
        {current && (
          <div className="card">
            <div className="card-head"><h3>This ticket</h3><button className="linkish" onClick={() => navigate(`/admin/tickets/${current.id}`)}>Open</button></div>
            <div className="banner-top"><b className="id-accent">{current.id}</b> <b>{current.title}</b> <StatusBadge status={current.status} /></div>
            <div className="meta"><span className="repo-chip">{current.repo}</span><span className="repo-chip">{current.branch}</span><span className="repo-chip">{current.commit}</span></div>
            {current.backend_status === 'pending_admin' && (
              <div className="card" style={{ margin: '12px 0', background: 'var(--surface)' }}>
                <h3>Attach a repository</h3>
                <p className="hint">The run starts after this URL is saved. Leave the token blank to use the one in Settings.</p>
                <div className="field">
                  <label>Repository URL <span className="req">*</span></label>
                  <input value={repositoryUrl} onChange={(event) => setRepositoryUrl(event.target.value)} placeholder="https://github.com/owner/repository" />
                </div>
                <div className="field">
                  <label>Access token</label>
                  <input type="password" value={customToken} onChange={(event) => setCustomToken(event.target.value)} placeholder="Optional. Blank uses the Settings token." />
                </div>
                <button className="btn btn-primary" onClick={connectAndStart} disabled={startingAgents || !repositoryUrl.trim()}><Play size={14} /> {startingAgents ? 'Starting…' : 'Save and start'}</button>
              </div>
            )}
            <div className="tabs">
              {['Overview', 'Agents', 'Code Changes', 'Testing', 'GitHub'].map((name) => (
                <button key={name} className={panel === name ? 'on' : ''} onClick={() => setPanel(name)}>{name}</button>
              ))}
            </div>
            {panel === 'Overview' && (
              <>
                <h3>Pipeline</h3>
                <LinePipeline ticket={current} compact />
                {current.backend_status === 'no_code_change' && (
                  <div className="card" style={{ margin: '12px 0', background: '#f0fdf4', borderColor: '#bbf7d0' }}>
                    <h4 style={{ color: '#166534', margin: '0 0 6px 0' }}>Pipeline finished</h4>
                    <p style={{ margin: 0, color: '#166534', fontSize: 13, lineHeight: 1.5 }}>
                      Agents 1–3 finished. The repository already matches the report, so no patch was sent to GitHub.
                    </p>
                  </div>
                )}
                {current.backend_status === 'root_cause_unverified' && (
                  <div className="card" style={{ margin: '12px 0', background: '#fff5f5', borderColor: '#fecaca' }}>
                    <h4 style={{ color: '#dc2626', margin: '0 0 6px 0', display: 'flex', alignItems: 'center', gap: 6 }}>
                      <XCircle size={16} /> Cause not confirmed
                    </h4>
                    <p style={{ margin: 0, color: '#991b1b', fontSize: 13, lineHeight: 1.5 }}>
                      <b>Rationale:</b> {current.validation_report?.rationale || 'The root cause hypothesis could not be confirmed against the codebase.'}
                    </p>
                    {current.validation_report?.rejection_reason && (
                      <div className="hint" style={{ marginTop: 6, color: '#b91c1c' }}>
                        Rejection Code: <code>{current.validation_report.rejection_reason}</code>
                      </div>
                    )}
                  </div>
                )}
                {current.error_message && (
                  <div className="card" style={{ margin: '12px 0', background: '#fff5f5', borderColor: '#fecaca' }}>
                    <h4 style={{ color: '#dc2626', margin: '0 0 6px 0' }}>Workflow Error</h4>
                    <p style={{ margin: 0, color: '#991b1b', fontSize: 13 }}>{current.error_message}</p>
                  </div>
                )}
                <div className="kv" style={{ marginTop: 10 }}>
                  <span>Bug Description</span><b>{current.description}</b>
                  <span>Root Cause</span><b>{current.validation_report?.root_cause || (current.backend_status === 'root_cause_unverified' ? 'Rejected / Unverified by Agent 2' : current.investigation_report?.suspected_root_cause || 'Not available yet')}</b>
                  <span>Proposed Fix</span><b>{current.investigation_report?.summary || 'Not available yet'}</b>
                </div>
              </>
            )}
            {panel === 'Agents' && <pre className="code">{JSON.stringify(current.investigation_report && current.validation_report ? { investigation: current.investigation_report, validation: current.validation_report } : { stage: current.stage }, null, 2)}</pre>}
            {panel === 'Code Changes' && <pre className="code">{current.patch_diff || 'No generated diff is available.'}</pre>}
            {panel === 'Testing' && (
              <>
                <div className="kv">
                  <span>Patch tests</span><b>{current.test_status}</b>
                  <span>Pull request check</span><b>{current.verification_status}</b>
                </div>
                {current.verification_status === 'passed' && <p className="hint">The approved commit passed the pull request check.</p>}
                <pre className="code">{JSON.stringify(current.test_report || { status: current.test_status }, null, 2)}</pre>
              </>
            )}
            {panel === 'GitHub' && <div>{current.pr_url ? <a href={current.pr_url} target="_blank" rel="noreferrer">{current.pr_url}</a> : <p className="hint">No pull request has been created.</p>}</div>}
            <div className="actions-bar">
              <button className="btn btn-soft" onClick={() => navigate(`/admin/tickets/${current.id}`)}><Play size={14} /> Open Workflow</button>
              {RESTARTABLE_STATUSES.has(current.backend_status) && (
                <button className="btn btn-primary" onClick={restart}><RotateCcw size={14} /> Re-run Agents</button>
              )}
              <button className="btn btn-primary" disabled={!APPROVABLE_STATUSES.has(current.backend_status)} onClick={() => navigate('/admin/github')}><CheckCircle2 size={14} /> Review Patch</button>
              <button className="btn btn-danger" disabled={current.backend_status !== 'awaiting_approval'} onClick={reject}><X size={14} /> Reject</button>
              <button className="btn btn-danger" disabled={!DELETABLE_STATUSES.has(current.backend_status)} onClick={remove} title="Delete ticket permanently"><Trash2 size={14} /> Delete</button>
            </div>
          </div>
        )}
      </div>
    </Shell>
  )
}
