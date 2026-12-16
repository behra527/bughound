import { useNavigate } from 'react-router-dom'
import { CheckCircle2, Clock3, Eye, Plus, Ticket, XCircle } from 'lucide-react'
import Shell from '../../components/Shell'
import { LinePipeline, StatusBadge } from '../../components/ui'
import { useApp } from '../../context'

export default function CustomerDashboard() {
  const { tickets, user } = useApp()
  const navigate = useNavigate()
  const mine = tickets.slice(0, 8)
  const ongoing = mine.find((t) => t.status === 'In Progress') || mine[0]
  const counts = {
    total: tickets.length,
    progress: tickets.filter((t) => t.status === 'In Progress' || t.status === 'Investigating').length,
    resolved: tickets.filter((t) => t.status === 'Resolved').length,
    rejected: tickets.filter((t) => t.status === 'Rejected').length,
  }

  return (
    <Shell title="Home" subtitle="Your tickets, and the stage each one is in.">
      <div className="welcome">
        <div>
          <h3>Hello, {user?.name || 'there'}</h3>
          <span style={{ color: 'var(--muted)' }}>{counts.progress ? `${counts.progress} still in progress.` : 'Nothing is running right now.'}</span>
        </div>
        <button className="btn btn-primary" onClick={() => navigate('/customer/create')}><Plus size={16} /> New ticket</button>
      </div>
      <StatsRow counts={counts} />
      <div className="split" style={{ marginTop: 14 }}>
        {ongoing ? (
          <div className="card">
            <div className="card-head">
              <h3>{ongoing.backend_status === 'pending_admin' ? 'Waiting on an admin' : `In progress · ${ongoing.id}`}</h3>
              <button className="linkish" onClick={() => navigate(`/customer/tickets/${ongoing.id}`)}>Open</button>
            </div>
            <b>{ongoing.title}</b>
            <div className="meta">
              <span className="repo-chip">{ongoing.url}</span>
              <span className="repo-chip">{ongoing.branch} ({ongoing.commit})</span>
            </div>
            {ongoing.backend_status === 'pending_admin'
              ? <p className="hint">An admin still needs to attach a repository and start the run.</p>
              : <LinePipeline ticket={ongoing} />}
          </div>
        ) : (
          <div className="card"><h3>No tickets yet</h3><p className="hint">Describe the bug. An admin connects the repository before any agent runs.</p><button className="btn btn-primary" onClick={() => navigate('/customer/create')}><Plus size={14} /> New ticket</button></div>
        )}
        <div className="side-stack">
          <div className="card">
            <h3>Shortcuts</h3>
            <button className="btn btn-soft btn-block" style={{ marginBottom: 8 }} onClick={() => navigate('/customer/create')}><Plus size={14} /> New ticket</button>
            <button className="btn btn-ghost btn-block" onClick={() => navigate('/customer/tickets')}>All tickets</button>
          </div>
          <div className="card">
            <h3>How a ticket moves</h3>
            <ol className="ol">
              {['You write what broke, and how to see it again.', 'An admin attaches a repository and starts the run.', 'The patch waits until that admin approves it.', 'Approval opens a pull request. Nothing merges by itself.'].map((text, i) => (
                <li key={text}><span className="num">{i + 1}</span>{text}</li>
              ))}
            </ol>
          </div>
        </div>
      </div>
      <div className="card" style={{ marginTop: 14 }}>
        <div className="card-head">
          <h3>Recent tickets</h3>
          <button className="linkish" onClick={() => navigate('/customer/tickets')}>All tickets</button>
        </div>
        <table>
          <thead><tr><th>Ticket ID</th><th>Title</th><th>Repository</th><th>Status</th><th>Updated At</th><th>Action</th></tr></thead>
          <tbody>
            {mine.slice(0, 3).map((t) => (
              <tr key={t.id}>
                <td><button className="id-link" onClick={() => navigate(`/customer/tickets/${t.id}`)}>{t.id}</button></td>
                <td>{t.title}</td>
                <td><span className="repo-chip">{t.repo}</span></td>
                <td><StatusBadge status={t.status} /></td>
                <td>{t.updated}</td>
                <td><button className="btn btn-ghost" onClick={() => navigate(`/customer/tickets/${t.id}`)}><Eye size={14} /> View</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Shell>
  )
}

function StatsRow({ counts }) {
  const items = [
    [Ticket, 'purple', counts.total, 'Total Tickets'],
    [Clock3, 'amber', counts.progress, 'In Progress'],
    [CheckCircle2, 'green', counts.resolved, 'Resolved'],
    [XCircle, 'red', counts.rejected, 'Rejected'],
  ]
  return (
    <div className="grid-4">
      {items.map(([Icon, tone, value, label]) => (
        <div className={`stat ${tone}`} key={label}>
          <div className="ico"><Icon size={18} /></div>
          <div><b>{value}</b><span>{label}</span></div>
        </div>
      ))}
    </div>
  )
}
