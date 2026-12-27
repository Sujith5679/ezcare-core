import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { getCareState, getProfile, sessionDenied } from '../../api/client'
import type { Session, SessionDenied } from '../../api/client'
import { appointmentRequest } from '../../api/appointments'
import { Icon, Link } from '../../ui'
import type { Navigate } from '../../ui'
import { EmergencyHelp } from '../safety/EmergencyHelp'
import { roleTitle, workspaceNavigation, workspaceTitle } from './navigation'
import { WorkspaceIcon } from './WorkspaceIcon'
import './workspace.css'

type SearchItem = { path: string; label: string; detail?: string }

function WorkspaceSearch({ session, go, end }: { session: Session; go: Navigate; end: SessionDenied }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [query, setQuery] = useState('')
  const [shown, setShown] = useState(false)
  const [state, setState] = useState<{ rows: SearchItem[]; failed: boolean } | null>(null)
  function open() { dialog.current?.showModal(); setShown(true) }
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); open() }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])
  useEffect(() => {
    if (!shown) return
    const controller = new AbortController()
    const role = session.account.role
    const reads: Promise<SearchItem[]>[] = []
    if (session.care_enabled && (role === 'patient' || role === 'doctor')) {
      reads.push(getCareState(session, controller.signal).then(value => value.cases
        .filter(entry => entry.state === 'assigned' && entry.consent && (role === 'doctor' ? entry.doctor_id === value.actor_id : entry.patient_id === value.actor_id))
        .map(entry => ({ path: role === 'doctor' ? '/review' : '/assigned-doctor', label: `Case ${entry.id.slice(0, 8)}`, detail: 'Shared case' }))))
    }
    if (session.appointments_enabled && role === 'patient') {
      reads.push(appointmentRequest(session, controller.signal).then(value => [...value.upcoming, ...value.past]
        .slice(0, 12).map(entry => ({ path: '/appointments', label: entry.provider_name, detail: 'Appointment' }))))
    }
    void Promise.allSettled(reads).then(results => {
      if (controller.signal.aborted) return
      const failed = results.filter(result => result.status === 'rejected')
      if (failed.some(result => sessionDenied(result.reason, end))) return
      setState({ rows: results.flatMap(result => result.status === 'fulfilled' ? result.value : []), failed: Boolean(failed.length) })
    })
    return () => controller.abort()
  }, [shown, session, end])
  const term = query.trim().toLocaleLowerCase()
  const matches = [...workspaceNavigation[session.account.role], ...(state?.rows ?? [])]
    .filter(item => item.label.toLocaleLowerCase().includes(term)).slice(0, 10)
  return <>
    <button type="button" onClick={open} className="portal-search" aria-label="Search your workspace"><WorkspaceIcon name="search" /><span>Search your workspace</span><kbd>Ctrl K</kbd></button>
    <dialog ref={dialog} className="portal-search-dialog" aria-labelledby="portal-search-title" onClose={() => { setShown(false); setQuery(''); setState(null) }}>
      <header><h2 id="portal-search-title">Search your workspace</h2><button type="button" onClick={() => dialog.current?.close()}>Close</button></header>
      <input aria-label="Search pages and authorized items" type="search" value={query} onChange={event => setQuery(event.currentTarget.value)} maxLength={80} autoFocus />
      {shown && !state && <p role="status">Checking available records…</p>}
      {state?.failed && <p role="alert">Some records could not be searched.</p>}
      {state && !matches.length && <p>No matching pages or records.</p>}
      <ul>{matches.map((item, index) => <li key={`${item.path}-${item.label}-${index}`}><Link to={item.path} go={path => { dialog.current?.close(); go(path) }}><span>{item.label}</span>{'detail' in item && item.detail && <small>{item.detail}</small>}<WorkspaceIcon name="chevron" /></Link></li>)}</ul>
    </dialog>
  </>
}

export function ApplicationShell({ session, path, go, end, logout, children }: {
  session: Session; path: string; go: Navigate; end: SessionDenied; logout: () => void; children: ReactNode
}) {
  const role = session.account.role
  const [expanded, setExpanded] = useState(false)
  const [displayName, setDisplayName] = useState('')
  const main = useRef<HTMLElement>(null)
  useEffect(() => {
    if (role !== 'patient') return
    const controller = new AbortController()
    void getProfile(session, controller.signal).then(value => { if (!controller.signal.aborted) setDisplayName(value?.display_name ?? '') }, () => {})
    return () => controller.abort()
  }, [role, session, path])
  const name = displayName || (role === 'doctor' ? 'Doctor account' : role === 'admin' ? 'Administrator' : role === 'caregiver' ? 'Caregiver' : 'Patient account')
  const initials = displayName.split(/\s+/).filter(Boolean).slice(0, 2).map(word => word.charAt(0)).join('').toUpperCase() || name.charAt(0)
  const settings = role === 'patient' ? '/profile' : role === 'doctor' ? '/professional-profile' : '/workspace'
  const current = workspaceTitle(role, path) ?? 'Overview'
  const navigate: Navigate = (target, replace) => { setExpanded(false); go(target, replace); if (target !== path) requestAnimationFrame(() => main.current?.focus({ preventScroll: true })) }
  const [today] = useState(() => new Intl.DateTimeFormat(undefined, { dateStyle: 'full' }).format(new Date()))
  return <div className="portal-shell" onKeyDown={event => { if (event.key === 'Escape') setExpanded(false) }}>
    <a href="#main" className="skip-link">Skip to main content</a>
    <aside className={`portal-sidebar${expanded ? ' portal-sidebar-open' : ''}`} id="portal-navigation">
      <Link to="/workspace" go={navigate} className="portal-brand"><Icon shape="mark" /><span><strong>EzCare</strong><small>{roleTitle[role]}</small></span></Link>
      <nav aria-label={`${role.charAt(0).toUpperCase() + role.slice(1)} navigation`}>
        {workspaceNavigation[role].map(entry => <Link key={entry.path} to={entry.path} go={navigate} current={path === entry.path}><WorkspaceIcon name={entry.icon} /><span>{entry.label}</span></Link>)}
      </nav>
      <div className="portal-sidebar-account"><span className="portal-avatar" aria-hidden="true">{initials}</span><span><strong>{name}</strong><small>{session.test_workflows ? 'Sample account' : roleTitle[role]}</small></span></div>
    </aside>
    <div className="portal-body">
      <header className="portal-topbar">
        <button type="button" className="portal-menu" aria-label="Workspace navigation" aria-expanded={expanded} aria-controls="portal-navigation" onClick={() => setExpanded(value => !value)}><WorkspaceIcon name="menu" /></button>
        <div className="portal-location"><p>{roleTitle[role]} <span aria-hidden="true">/</span> <strong>{current}</strong></p><time>{today}</time></div>
        <WorkspaceSearch session={session} go={navigate} end={end} />
        <div className="portal-top-actions">
          {role === 'patient' && <EmergencyHelp development={false} />}
          {(role === 'patient' || role === 'doctor') && <Link to="/notifications" go={navigate} className="portal-bell" current={path === '/notifications'}><WorkspaceIcon name="bell" /><span className="sr-only">Notifications</span></Link>}
          <details className="portal-account"><summary aria-label="Account menu"><span className="portal-avatar" aria-hidden="true">{initials}</span><span>{name}</span></summary><div>
            <Link to={settings} go={navigate}>Profile & settings</Link>
            {session.password_auth && <Link to="/security" go={navigate}>Account security</Link>}
            {role === 'patient' && <Link to="/consent" go={navigate}>Privacy & consent</Link>}
            <button type="button" onClick={logout}>Sign out</button>
          </div></details>
        </div>
      </header>
      <main className={`portal-main${path === '/chat' ? ' portal-main-chat' : ''}`} id="main" tabIndex={-1} ref={main}>{children}</main>
    </div>
  </div>
}
