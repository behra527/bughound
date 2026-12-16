import { Check, ChevronRight, Code2, FlaskConical, Loader2, Search, ShieldCheck, XCircle } from 'lucide-react'
import { Link } from 'react-router-dom'

export function StatusBadge({ status }) {
  const map = {
    'In Progress': 'b-progress',
    Investigating: 'b-invest',
    Resolved: 'b-resolved',
    Rejected: 'b-rejected',
    'Root Cause Unverified': 'b-rejected',
    'root cause unverified': 'b-rejected',
    'Tests Failed': 'b-rejected',
    'tests failed': 'b-rejected',
    'Testing Blocked': 'b-rejected',
    'Workflow Failed': 'b-rejected',
    'GitHub Blocked': 'b-rejected',
    'Ready for Approval': 'b-ready',
    'Verifying PR': 'b-progress',
    Running: 'b-run',
    Completed: 'b-resolved',
    Pending: 'b-progress',
    Active: 'b-resolved',
    Blocked: 'b-rejected',
    Invited: 'b-progress',
  }
  return <span className={`badge ${map[status] || 'b-progress'}`}>{status}</span>
}

export function Stats({ items }) {
  return (
    <div className="grid-4">
      {items.map((item) => (
        <div className={`stat ${item.tone}`} key={item.label}>
          <div className="ico">{item.icon}</div>
          <div>
            <b>{item.value}</b>
            <span>{item.label}</span>
          </div>
          {item.delta && <em className={item.delta.startsWith('-') || item.delta.startsWith('↓') ? 'down' : 'up'}>{item.delta}</em>}
        </div>
      ))}
    </div>
  )
}

const icons = [Search, ShieldCheck, Code2, FlaskConical, Check]

export function getPipelineSteps(ticket, activeProp) {
  if (!ticket && typeof activeProp === 'number') {
    return [
      ['Agent 1', 'Investigator', activeProp > 0 ? 'done' : activeProp === 0 ? 'run' : '', activeProp > 0 ? 'Completed' : activeProp === 0 ? 'In Progress' : 'Pending'],
      ['Agent 2', 'Validator', activeProp > 1 ? 'done' : activeProp === 1 ? 'run' : '', activeProp > 1 ? 'Completed' : activeProp === 1 ? 'In Progress' : 'Pending'],
      ['Agent 3', 'Patch Generator', activeProp > 2 ? 'done' : activeProp === 2 ? 'run' : '', activeProp > 2 ? 'Completed' : activeProp === 2 ? 'In Progress' : 'Pending'],
      ['Agent 4', 'Testing', activeProp > 3 ? 'done' : activeProp === 3 ? 'run' : '', activeProp > 3 ? 'Completed' : activeProp === 3 ? 'In Progress' : 'Pending'],
      ['Resolution', 'Awaiting Approval', activeProp >= 5 ? 'done' : activeProp === 4 ? 'run' : '', activeProp >= 5 ? 'Resolved' : activeProp === 4 ? 'Awaiting Approval' : 'Pending'],
    ]
  }

  const status = ticket?.backend_status || ticket?.status || ''

  if (status === 'resolved') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'done', 'Completed'],
      ['Agent 4', 'Testing', 'done', 'Completed'],
      ['Resolution', 'Pull Request', 'done', 'Resolved'],
    ]
  }

  if (status === 'no_code_change') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'done', 'No change'],
      ['Agent 4', 'Testing', '', 'Skipped'],
      ['Resolution', 'Approval', 'done', 'Finished'],
    ]
  }

  if (status === 'workflow_failed') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'fail', 'Failed'],
      ['Agent 4', 'Testing', '', 'Skipped'],
      ['Resolution', 'Approval', '', 'Stopped'],
    ]
  }

  if (status === 'root_cause_unverified') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'fail', 'Unverified'],
      ['Agent 3', 'Patch Generator', '', 'Skipped'],
      ['Agent 4', 'Testing', '', 'Skipped'],
      ['Resolution', 'Approval', '', 'Stopped'],
    ]
  }

  if (status === 'tests_failed' || status === 'testing_blocked') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'done', 'Completed'],
      ['Agent 4', 'Testing', 'fail', 'Test Failed'],
      ['Resolution', 'Approval', '', 'Blocked'],
    ]
  }

  if (status === 'github_blocked' || status === 'verification_failed' || status === 'verification_blocked') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'done', 'Completed'],
      ['Agent 4', 'Testing', 'done', 'Passed'],
      ['Resolution', 'Pull Request', 'fail', 'GitHub Blocked'],
    ]
  }

  if (status === 'awaiting_approval') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'done', 'Completed'],
      ['Agent 4', 'Testing', 'done', 'Passed'],
      ['Resolution', 'Admin Approval', 'run', 'Ready for Review'],
    ]
  }

  if (status === 'verifying') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'done', 'Completed'],
      ['Agent 4', 'Testing', 'done', 'Passed'],
      ['Resolution', 'PR Verification', 'run', 'Verifying PR'],
    ]
  }

  if (status === 'rejected') {
    if (ticket?.patch_files || ticket?.patch_diff) {
      return [
        ['Agent 1', 'Investigator', 'done', 'Completed'],
        ['Agent 2', 'Validator', 'done', 'Completed'],
        ['Agent 3', 'Patch Generator', 'done', 'Completed'],
        ['Agent 4', 'Testing', 'done', 'Completed'],
        ['Resolution', 'Approval', 'fail', 'Rejected'],
      ]
    }
    return [
      ['Agent 1', 'Investigator', 'fail', 'Rejected'],
      ['Agent 2', 'Validator', '', 'Skipped'],
      ['Agent 3', 'Patch Generator', '', 'Skipped'],
      ['Agent 4', 'Testing', '', 'Skipped'],
      ['Resolution', 'Approval', '', 'Rejected'],
    ]
  }

  if (status === 'pending_admin') {
    return [
      ['Agent 1', 'Investigator', '', 'Pending Admin'],
      ['Agent 2', 'Validator', '', 'Pending'],
      ['Agent 3', 'Patch Generator', '', 'Pending'],
      ['Agent 4', 'Testing', '', 'Pending'],
      ['Resolution', 'Approval', '', 'Pending'],
    ]
  }

  if (status === 'queued' || status === 'queued_worker' || status === 'investigating') {
    return [
      ['Agent 1', 'Investigator', 'run', 'Investigating'],
      ['Agent 2', 'Validator', '', 'Pending'],
      ['Agent 3', 'Patch Generator', '', 'Pending'],
      ['Agent 4', 'Testing', '', 'Pending'],
      ['Resolution', 'Approval', '', 'Pending'],
    ]
  }

  if (status === 'validating') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'run', 'Validating'],
      ['Agent 3', 'Patch Generator', '', 'Pending'],
      ['Agent 4', 'Testing', '', 'Pending'],
      ['Resolution', 'Approval', '', 'Pending'],
    ]
  }

  if (status === 'patching') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'run', 'Patching'],
      ['Agent 4', 'Testing', '', 'Pending'],
      ['Resolution', 'Approval', '', 'Pending'],
    ]
  }

  if (status === 'testing') {
    return [
      ['Agent 1', 'Investigator', 'done', 'Completed'],
      ['Agent 2', 'Validator', 'done', 'Completed'],
      ['Agent 3', 'Patch Generator', 'done', 'Completed'],
      ['Agent 4', 'Testing', 'run', 'Testing'],
      ['Resolution', 'Approval', '', 'Pending'],
    ]
  }

  return [
    ['Agent 1', 'Investigator', 'done', 'Completed'],
    ['Agent 2', 'Validator', 'done', 'Completed'],
    ['Agent 3', 'Patch Generator', 'run', 'In Progress'],
    ['Agent 4', 'Testing', '', 'Pending'],
    ['Resolution', 'Approval', '', 'Pending'],
  ]
}

export function LinePipeline({ ticket, active = 2, compact = false }) {
  const steps = getPipelineSteps(ticket, active)
  return (
    <div className={compact ? 'pipeline compact' : 'pipeline'}>
      {steps.map(([name, role, state, label], i) => {
        const Icon = state === 'fail' ? XCircle : (icons[i] || Check)
        const dotSize = compact ? 14 : (state === 'done' || state === 'fail' ? 16 : 15)
        return (
          <div className={`pipe-step ${state}`} key={name}>
            <div className="dot">
              {state === 'done' ? <Check size={dotSize} /> : state === 'fail' ? <XCircle size={dotSize} /> : <Icon size={dotSize} />}
            </div>
            <b>{name}</b>
            <span>{role}</span>
            <div className="ok">{label}</div>
          </div>
        )
      })}
    </div>
  )
}

export function AgentCards({ active = 2, compact = false, complete = false }) {
  const agents = [
    ['Agent 1', 'Investigator', '1m 24s', Search],
    ['Agent 2', 'Validator', '1m 10s', ShieldCheck],
    ['Agent 3', 'Patch Generator', compact ? '44s' : '45s', Code2],
    ['Agent 4', 'Testing', '1m 32s', FlaskConical],
  ]
  return (
    <div className="agent-row">
      {agents.map(([name, role, time, Icon], i) => {
        const state = complete ? (i <= active ? 'done' : '') : i < active ? 'done' : i === active ? 'run' : ''
        return (
          <div key={name} style={{ display: 'contents' }}>
            <div className={`agent-card ${state}`}>
              <div className="big">{state === 'done' ? <Check size={16} color="#16a34a" /> : state === 'run' ? <Icon size={16} color="#1d4ed8" /> : <Icon size={16} />}</div>
              <b>{name}</b>
              <span>{role}</span>
              <div className="ok" style={{ marginTop: 6, fontSize: 12, fontWeight: 600, color: state === 'done' ? '#16a34a' : state === 'run' ? '#1d4ed8' : '#8a849f' }}>
                {state === 'done' ? `Completed (${time})` : state === 'run' ? `In Progress (${time})` : 'Pending'}
              </div>
            </div>
            {i < agents.length - 1 && <div className="arrow-gap"><ChevronRight size={16} /></div>}
          </div>
        )
      })}
    </div>
  )
}

export function TicketBanner({ ticket, extra }) {
  return (
    <div className="banner">
      <div className="banner-top">
        <b className="id-accent">{ticket.id}</b>
        <h3>{ticket.title}</h3>
        <StatusBadge status={ticket.status} />
        {extra}
      </div>
      <div className="meta">
        <span><Search size={13} /> {ticket.repo}</span>
        <span>⎇ {ticket.branch}</span>
        <span>&lt;/&gt; {ticket.commit}</span>
        <span>Created: {ticket.created}</span>
        <span>Updated: {ticket.updated}</span>
      </div>
    </div>
  )
}

export function Pager({ page, pages, total, label, onPage }) {
  return (
    <div className="pager">
      <span>Showing {(page - 1) * 6 + 1}–{Math.min(page * 6, total)} of {total} {label}</span>
      <div className="pages">
        <button onClick={() => onPage(Math.max(1, page - 1))}>&lt;</button>
        {Array.from({ length: pages }, (_, i) => (
          <button key={i} className={page === i + 1 ? 'on' : ''} onClick={() => onPage(i + 1)}>{i + 1}</button>
        ))}
        <button onClick={() => onPage(Math.min(pages, page + 1))}>&gt;</button>
      </div>
    </div>
  )
}

export function BackLink({ to, children }) {
  return <Link to={to} className="linkish" style={{ display: 'inline-flex', alignItems: 'center', gap: 4, marginBottom: 8 }}>{children}</Link>
}

export function Spinner() {
  return <Loader2 size={16} className="spin" />
}
