import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { checkBackendHealth, signOut } from './api/client'
import type { Session } from './api/client'
import { Landing, Privacy, SignIn, VerifyCode } from './EntryPages'
import { PatientChat } from './PatientChat'
import { PatientWorkspace, PrivilegedWorkspace, productWorkspacePath } from './Workspace'
import { Arrow, Icon, Link } from './ui'
import { Family } from './Family'
import { LocalAuth } from './features/auth/LocalAuth'
import { request } from './api/transport'
import { EmergencyHelp } from './features/safety/EmergencyHelp'
import { FamilyProfiles } from './features/family/FamilyProfiles'
import { PasswordSettings } from './features/auth/PasswordSettings'
import { WorkspaceLayout } from './Workspace'
import { ApplicationShell } from './features/workspace/ApplicationShell'
import { AccountType, GuestWorkspace, guestPath } from './features/guest/GuestWorkspace'

const backendStates = {
  checking: { label: 'Checking connection…', color: 'bg-slate-500' },
  connected: { label: 'Application server connected', color: 'bg-emerald-700' },
  unavailable: { label: 'Backend unavailable', color: 'bg-rose-700' },
}

function HealthStatus({ onMode, hidden = false }: { onMode: (mode: 'local_supabase' | undefined) => void; hidden?: boolean }) {
  const [attempt, setAttempt] = useState(0)
  const [status, setStatus] = useState<keyof typeof backendStates>('checking')

  useEffect(() => {
    const controller = new AbortController()

    void checkBackendHealth(controller.signal).then(
      (mode) => {
        if (!controller.signal.aborted) { setStatus('connected'); onMode(mode) }
      },
      () => {
        if (!controller.signal.aborted) { setStatus('unavailable'); onMode(undefined) }
      },
    )

    return () => controller.abort()
  }, [attempt, onMode])

  function retry() {
    if (status === 'checking') return
    setStatus('checking')
    setAttempt((previous) => previous + 1)
  }

  const current = backendStates[status]
  if (hidden) return null

  return <div className="health">
    <p role="status"><span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${current.color}`} />{current.label}</p>
    {status !== 'connected' && <button type="button" className="text-button" aria-disabled={status === 'checking'} onClick={retry}>Check again</button>}
  </div>
}

export function App({ development = import.meta.env.VITE_EZCARE_DEVELOPMENT === '1' }: { development?: boolean } = {}) {
  const [route, setRoute] = useState(() => window.location.pathname + window.location.search)
  const path = route.split('?')[0] ?? '/'
  const [rawSession, setSession] = useState<Session | null>(null)
  const session = useMemo(() => {
    if (!rawSession || development || rawSession.product_mode || rawSession.test_workflows) return rawSession
    return { ...rawSession, product_mode: true, care_enabled: false, appointments_enabled: false, monitoring_enabled: false, retained_sources_enabled: false }
  }, [rawSession, development])
  const [challengeEmail, setChallengeEmail] = useState('')
  const [notice, setNotice] = useState('')
  const [localAuth, setLocalAuth] = useState(false)
  const [otpAuth, setOtpAuth] = useState(false)
  const [sessionChecked, setSessionChecked] = useState(false)
  const [initialMessage, setInitialMessage] = useState<{ question: string; scope: string } | null>(null)
  const restoreAttempted = useRef(false)
  const authMode = useCallback((mode: 'local_supabase' | undefined) => {
    if (mode === 'local_supabase') setLocalAuth(true)
    else setSessionChecked(true)
  }, [setLocalAuth, setSessionChecked])
  const generation = useRef(0)
  const main = useRef<HTMLElement>(null)
  const publicView = !development && (guestPath(path) || path === '/account-type')
  const view = path === '/privacy' || publicView ? path : session
    ? (path === '/security' && session.password_auth || (session.product_mode ? productWorkspacePath(session.account.role, path) : path === '/chat' || session.account.role === 'patient' && ['/profile', '/consent'].includes(path))) ? path : '/workspace'
    : path === '/' || ['/register', '/register/doctor'].includes(path) || path === '/recover' && otpAuth || path === '/verify' && challengeEmail ? path : '/sign-in'
  const oldView = useRef(view)

  useEffect(() => {
    if (!localAuth || restoreAttempted.current) return
    restoreAttempted.current = true
    const c = new AbortController()
    const started = generation.current
    void request<Session>('/auth/local/session', { signal: c.signal }).then(restored => {
      if (!c.signal.aborted && started === generation.current) setSession(restored)
    }).catch(() => { /* Sign in again after expiry or server restart. */ }).finally(() => { if (!c.signal.aborted) setSessionChecked(true) })
    void request<{ method: string }>('/auth/local/options', { signal: c.signal }).then(options => {
      if (!c.signal.aborted) setOtpAuth(options.method === 'otp')
    }).catch(() => {})
    return () => c.abort()
  }, [localAuth])

  const navigate = useCallback((target: string, replace = false) => {
    const address = new URL(target, window.location.origin)
    if (address.origin !== window.location.origin) return
    const destination = address.pathname + address.search
    if (window.location.pathname + window.location.search !== destination || window.location.hash) {
      if (replace) window.history.replaceState(null, '', destination)
      else window.history.pushState(null, '', destination)
      document.documentElement.scrollTop = 0
    }
    setRoute(destination)
  }, [])

  useEffect(() => {
    const readPath = () => setRoute(window.location.pathname + window.location.search)
    window.addEventListener('popstate', readPath)
    return () => window.removeEventListener('popstate', readPath)
  }, [])

  useEffect(() => {
    if (!development && !session && !sessionChecked && path !== view) return
    if (window.location.pathname !== view) window.history.replaceState(null, '', view)
    if (oldView.current !== view) main.current?.focus({ preventScroll: true })
    oldView.current = view
  }, [path, view, session, sessionChecked, development])

  const end = useCallback((message: string) => {
    const next = ++generation.current
    setSession(null)
    setInitialMessage(null)
    setChallengeEmail('')
    setNotice(message)
    navigate('/sign-in', true)
    return next
  }, [navigate, setSession, setInitialMessage, setChallengeEmail, setNotice])

  useEffect(() => {
    if (!session) return
    const expiry = session.expires_at * 1000
    function expire() { end('Your session expired. Sign in again to continue.') }
    function checkExpiry() { if (Date.now() >= expiry) expire() }
    function onPageShow(event: PageTransitionEvent) {
      if (event.persisted) end('Sign in again to reopen your workspace.')
      else checkExpiry()
    }
    const timer = window.setTimeout(expire, Math.max(0, expiry - Date.now()))
    document.addEventListener('visibilitychange', checkExpiry)
    window.addEventListener('pageshow', onPageShow)
    return () => {
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', checkExpiry)
      window.removeEventListener('pageshow', onPageShow)
    }
  }, [session, end])

  function startVerification(email: string) {
    setChallengeEmail(email)
    setNotice('')
    navigate('/verify')
  }

  function startSession(value: Session) {
    generation.current++
    setSession(value)
    setChallengeEmail('')
    setNotice('')
    const fromGuest = new URLSearchParams(window.location.search).get('from') === 'guest'
    navigate(fromGuest && value.account.role === 'patient' ? '/guest/transfer' : '/workspace', true)
  }

  const scope = session ? `${session.account.account_id}:${session.family_context}:${session.family_revision}` : ''
  function startChat(question: string) { setInitialMessage({ question, scope }); navigate('/chat') }

  async function logout() {
    if (!session) return
    const ended = end('Signed out on this page. Confirming session removal…')
    try {
      if (localAuth) await request('/auth/local/logout', { method: 'POST', body: {} })
      else await signOut(session)
      if (generation.current === ended) setNotice('You’re signed out.')
    } catch {
      if (generation.current === ended) setNotice('Signed out on this page. The server could not confirm session removal.')
    }
  }

  const workspace = session && (view === '/security'
    ? <WorkspaceLayout role={session.account.role} product={session.product_mode} passwordAuth path={view} go={navigate}><PasswordSettings end={end} /></WorkspaceLayout>
    : view === '/chat'
    ? <PatientChat key={scope} session={session} go={navigate} end={end} initialMessage={initialMessage?.scope === scope ? initialMessage.question : ''} clearInitial={() => setInitialMessage(null)} />
    : session.account.role === 'patient'
      ? <PatientWorkspace key={`${session.account.account_id}:${session.family_context}:${session.family_revision}`} session={session} path={view} go={navigate} end={end} start={startChat} family={session.test_workflows ? <Family session={session} changed={setSession}><></></Family> : <FamilyProfiles session={session} changed={setSession} end={end} />} />
      : session.account.role === 'caregiver'
        ? <div className="page-width"><h2>Application tools</h2><p>Only explicitly granted patient-safe information is shown above.</p><Link to="/chat" go={navigate} className="button secondary">Open application chat</Link></div>
        : <PrivilegedWorkspace role={session.account.role} path={view} go={navigate} session={session} end={end} start={startChat} />)

  if (!development && (view === '/' || guestPath(view))) {
    return <><HealthStatus onMode={authMode} hidden /><GuestWorkspace path={view} go={navigate} session={session} /></>
  }

  if (session?.product_mode && view !== '/privacy' && view !== '/account-type') {
    return <ApplicationShell key={`${session.account.account_id}:${session.family_context}:${session.family_revision}`} session={session} path={view} go={navigate} end={end} logout={() => void logout()}>
      {session.family_enabled && (session.account.role === 'caregiver' || session.test_workflows && session.account.role === 'patient' && view === '/chat')
        ? <Family session={session} changed={setSession} visible={session.account.role === 'caregiver'}>{workspace}</Family> : workspace}
    </ApplicationShell>
  }

  return <>
    <a href="#main" className="skip-link">Skip to main content</a>
    <header className="site-header">
      <div className="page-width header-inner">
        <Link to={session ? '/workspace' : '/'} go={navigate} className="brand"><Icon shape="mark" />EzCare<span className="sr-only"> home</span></Link>
        {development && <span className="sandbox"><span aria-hidden="true" />Sandbox mode</span>}
        <nav aria-label="Main navigation" className="header-nav">
          <EmergencyHelp development={development} />
          {session ? <button className="button secondary" onClick={() => void logout()}>Sign out</button> : <>
            {view === '/' && <a href="#about" className="about-link">About EzCare</a>}
            {view !== '/sign-in' && <Link to="/sign-in" go={navigate} className="button secondary">Sign in <Arrow /></Link>}
          </>}
        </nav>
      </div>
    </header>
    <main id="main" tabIndex={-1} ref={main} className="main-content">
      {view === '/privacy' ? <Privacy go={navigate} /> : view === '/account-type' ? <AccountType go={navigate} />
        : session ? session.family_enabled && (!session.product_mode || session.account.role === 'caregiver' || session.test_workflows && session.account.role === 'patient' && view === '/chat') ? <Family session={session} changed={setSession} visible={!session.product_mode || session.account.role === 'caregiver'}>{workspace}</Family> : workspace
        : view === '/' ? <Landing go={navigate} development={development} />
        : development && view === '/verify' ? <VerifyCode email={challengeEmail} go={navigate} onVerified={startSession} />
        : localAuth || !development ? <LocalAuth key={`${view}:${otpAuth}`} notice={notice} complete={startSession} doctorRegistration={view === '/register/doctor'} register={view === '/register'} recovery={view === '/recover'} otp={otpAuth} go={navigate} /> : <SignIn notice={notice} onSent={startVerification} onStaff={startSession} />}
    </main>
    <footer className="site-footer"><div className="page-width footer-inner">
      <p><strong>EzCare</strong><span> · </span><Link to="/privacy" go={navigate}>Privacy and consent</Link></p>
      <HealthStatus onMode={authMode} />
    </div></footer>
  </>
}
