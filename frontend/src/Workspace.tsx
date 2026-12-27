import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { ApiError, changeConsent, getConsent, getProfile, saveProfile, sessionDenied } from './api/client'
import type { ConsentAction, ConsentChange, ConsentHistory, Profile, Role, Session, SessionDenied } from './api/client'
import { Arrow, Icon, Link, Messages, useRequestSignal, WorkflowSection } from './ui'
import type { Navigate } from './ui'
import { CarePanel } from './CarePanel'
import { Appointments } from './Appointments'
import { MonitoringPanel } from './Monitoring'
import { AdminOperations } from './features/admin/Operations'
import { SourcePackets } from './features/care/SourcePackets'
import { CredentialQueue, DoctorCredential } from './features/auth/DoctorCredentials'
import { ClinicalMemory } from './ClinicalMemory'
import { DocumentAttachment } from './DocumentAttachment'
import { ConversationNotifications, DoctorOverview, PatientOverview } from './features/workspace/Overview'
import { DedicatedAppointments, DedicatedDiscovery } from './features/workspace/DedicatedDiscovery'
import { CleanSchedule } from './features/workspace/Schedule'
import { workspaceTitle } from './features/workspace/navigation'
import { ImportedRecords } from './features/guest/ImportedRecords'
import { GuestReport } from './features/guest/PublicTools'

const roleLabels: Record<Role, string> = { patient: 'Patient', doctor: 'Doctor', admin: 'Admin', caregiver: 'Caregiver' }

const patientSections = {
  '/medical-history': ['Medical history', 'Medical record entry is unavailable.'],
  '/reports': ['Reports and prescriptions', 'Report uploads and prescription delivery are unavailable.'],
  '/report-viewer': ['Report viewer', 'Review the source and transcribed fields of an approved sample.'],
  '/health-tracker': ['Health tracker', 'Record and view health measurements.'],
  '/appointments': ['Appointments', 'Appointment booking and scheduling are unavailable.'],
  '/assigned-doctor': ['Assigned doctor', 'Doctor assignment is unavailable.'],
  '/care-plans': ['Care plans and reminders', 'Care plans and reminders are unavailable.'],
  '/notifications': ['Notifications', 'There are no available care notifications.'],
  '/medications': ['My medications', 'Medication records are unavailable.'],
  '/consultations': ['Messages', 'Consultation messaging is unavailable.'],
  '/discovery': ['Find doctors & hospitals', 'Search published healthcare listings.'],
} as const
const doctorSections = {
  '/assignments': ['Patient assignments', 'Patient assignment is unavailable.'],
  '/consultations': ['Consultations', 'Consultation messaging is unavailable.'],
  '/patient-records': ['Patient records', 'Access to clinical records requires an authorized assignment. Clinical records are unavailable.'],
  '/review': ['Review and approvals', 'Clinical review and approval are unavailable.'],
  '/appointments': ['Appointments', 'Appointment scheduling is unavailable.'],
  '/alerts': ['Alerts', 'Clinical monitoring and alerts are unavailable.'],
  '/professional-profile': ['Professional profile', 'View your professional credential review and due date.'],
  '/prescriptions': ['Prescriptions', 'Prescription workflows are unavailable.'],
  '/notifications': ['Notifications', 'Patient monitoring is unavailable.'],
} as const

export function productWorkspacePath(role: Role, path: string) {
  return path === '/chat' || Boolean(workspaceTitle(role, path)) && path !== '/security'
}

export function WorkspaceLayout({ role, path, go, profileReady, product, passwordAuth, children, sidebar }: {
  role: Role; path: string; go: Navigate; profileReady?: boolean; product?: boolean; passwordAuth?: boolean; children: ReactNode; sidebar?: ReactNode
}) {
  if (product) return <div className="portal-route">{sidebar && <details className="portal-history"><summary>Conversations</summary><div>{sidebar}</div></details>}{children}</div>
  const sections: Record<string, readonly [string, string]> = role === 'patient' ? patientSections : role === 'doctor' ? doctorSections : {}
  return <div className="workspace page-width">
    <aside className="workspace-side">
      <p className="workspace-role">{roleLabels[role]} workspace</p>
      <nav aria-label={`${roleLabels[role]} navigation`}>
        <Link to="/chat" go={go} current={path === '/chat'}><Icon shape="chat" />Chat</Link>
        <Link to="/workspace" go={go} current={path === '/workspace'}><Icon shape="grid" />Overview</Link>
        {product && Object.entries(sections).map(([to, [label]]) =>
          <Link key={to} to={to} go={go} current={path === to}>{label}</Link>
        )}
        {role === 'patient' && (profileReady || product) && <>
          {product && <Link to="/family" go={go} current={path === '/family'}><Icon shape="person" />Family profiles</Link>}
          <Link to="/profile" go={go} current={path === '/profile'}><Icon shape="person" />{product ? 'Account settings' : 'My profile'}</Link>
          <Link to="/consent" go={go} current={path === '/consent'}><Icon shape="lock" />{product ? 'Privacy and consent' : 'My consent'}</Link>
        </>}
        {passwordAuth && <Link to="/security" go={go} current={path === '/security'}><Icon shape="lock" />Account security</Link>}
      </nav>
      {sidebar}
    </aside>
    <div className="workspace-main">{children}</div>
  </div>
}

export function PrivilegedWorkspace({ role, go, path, session, end, start }: { role: 'doctor' | 'admin'; go: Navigate; path: string; session: Session; end: SessionDenied; start: (question: string) => void }) {
  const doctor = role === 'doctor'
  if (session.product_mode) {
    if (doctor && path === '/workspace') return <DoctorOverview session={session} end={end} go={go} start={start} />
    const selected = doctorSections[path as keyof typeof doctorSections]
    const cases = doctor && session.care_enabled && ['/assignments', '/consultations', '/patient-records', '/review', '/professional-profile', '/prescriptions'].includes(path)
    const monitoring = doctor && session.monitoring_enabled && ['/alerts', '/notifications'].includes(path)
    return <WorkspaceLayout role={role} path={path} go={go} product passwordAuth={session.password_auth}>
      <section className="portal-page-heading">
        <h1>{doctor && selected ? selected[0] : workspaceTitle(role, path) ?? `${roleLabels[role]} dashboard`}</h1>
        <p>{cases ? 'Review the cases shared with you and manage consultations.' : monitoring ? 'Review authorized follow-ups and progress alerts.' : doctor && path === '/appointments' && !session.test_workflows ? 'Manage your published times and local practice bookings.' : doctor && selected ? selected[1] : 'Your approved role and authenticator are active for this session.'}</p>
      </section>
      {doctor && !selected && <section className="panel workspace-panel"><h2>Professional profile</h2><p>Check your application access and credential-verification status.</p><Link to="/professional-profile" go={go} className="button secondary">View status</Link></section>}
      {doctor && path === '/professional-profile' && !session.test_workflows && <DoctorCredential session={session} />}
      {doctor && path === '/appointments' && !session.test_workflows && <CleanSchedule session={session} end={end} />}
      {cases && <>{session.retained_sources_enabled && path !== '/consultations' && <SourcePackets session={session} end={end} />}<CarePanel session={session} end={end} messages={path === '/consultations'} /></>}
      {monitoring && <MonitoringPanel session={session} end={end} />}
      {doctor && path === '/notifications' && session.test_workflows && <ConversationNotifications session={session} end={end} go={go} />}
      {!doctor && session.operational_admin_enabled && <>{path !== '/operations' && (session.test_workflows && session.care_enabled ? <CarePanel session={session} end={end} /> : <CredentialQueue session={session} />)}{path !== '/credentials' && <AdminOperations session={session} end={end} />}</>}
    </WorkspaceLayout>
  }
  return <WorkspaceLayout role={role} path="/workspace" go={go} passwordAuth={session.password_auth}>
    <section className="workspace-welcome">
      <p className="eyebrow">{roleLabels[role]} workspace</p>
      <h1>{roleLabels[role]} dashboard</h1>
      <p>{doctor ? 'Your authorized cases, evidence and review queue.' : 'Manage fictional onboarding and protected account operations.'}</p>
    </section>
    <section className="panel workspace-panel">
      <span className="icon-tile"><Icon shape="lock" /></span>
      <h2>{doctor ? 'Clinical review' : 'Account operations'}</h2>
      <p>{session.care_enabled ? doctor ? 'Review exact versions, request clarification and confirm explicitly simulated releases. All clinical outputs are invalid for medical use.' : 'Review simulated doctor credentials. Patient records, conversations and private clinical drafts remain restricted.' : doctor ? 'Patient records and review actions are unavailable in this launch mode.' : 'Verification and account operations require a database-backed launch.'}</p>
      <Link to="/chat" go={go} className="button secondary">Open chat <Arrow /></Link>
    </section>
    {session.retained_sources_enabled && doctor && <SourcePackets session={session} end={end} />}
    {session.care_enabled && <CarePanel session={session} end={end} />}
    {session.account.role === 'admin' && session.operational_admin_enabled && <AdminOperations session={session} end={end} />}
    {session.monitoring_enabled && session.account.role === 'doctor' && <MonitoringPanel session={session} end={end} />}
  </WorkspaceLayout>
}

export function PatientWorkspace({ session, path, go, end, family, start }: {
  session: Session; path: string; go: Navigate; end: SessionDenied; family?: ReactNode; start: (question: string) => void
}) {
  const [profile, setProfile] = useState<Profile | null | undefined>(undefined)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    void getProfile(session, controller.signal).then((value) => {
      if (!controller.signal.aborted) setProfile(value)
    }, (failure) => {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) setError('We couldn’t load your profile. Try again.')
    })
    return () => controller.abort()
  }, [session, attempt, end])

  function saved(value: Profile) {
    setProfile(value)
    if (!profile) go('/workspace', true)
  }

  let view: ReactNode
  const selected = patientSections[path as keyof typeof patientSections]
  if (session.product_mode && path === '/workspace') {
    return <PatientOverview session={session} end={end} profile={profile} profileError={error} go={go} start={start} />
  } else if (session.product_mode && selected) {
    const content = ['/assigned-doctor', '/consultations'].includes(path) && session.care_enabled ? <CarePanel session={session} end={end} messages={path === '/consultations'} />
      : path === '/discovery' ? <><DedicatedDiscovery session={session} end={end} go={go} /><div className="portal-route-actions">{session.care_enabled ? <Link to="/assigned-doctor" className="portal-action" go={go}>Manage my care team</Link> : <Link to="/appointments" className="portal-action" go={go}>View published EzCare doctor availability</Link>}</div></>
      : path === '/appointments' && session.appointments_enabled ? <DedicatedAppointments session={session} end={end} go={go} />
      : path === '/appointments' && !session.test_workflows ? <CleanSchedule session={session} end={end} />
      : ['/care-plans', '/notifications'].includes(path) && session.monitoring_enabled ? <>{path === '/care-plans' && session.test_workflows && <details className="portal-card portal-collapsible"><summary>Record a health measurement</summary><ClinicalMemory session={session} end={end} disabled={false} initialCategory="observation" /></details>}{path === '/notifications' && session.test_workflows && <ConversationNotifications session={session} end={end} go={go} />}<MonitoringPanel session={session} end={end} /></>
      : path === '/medical-history' ? <>{session.test_workflows && session.family_storage_allowed && <ClinicalMemory session={session} end={end} disabled={false} initialCategory="medical_history" />}<ImportedRecords session={session} end={end} /><Link to="/guest/transfer" go={go} className="portal-action">Transfer guest records</Link></>
      : path === '/health-tracker' ? <>{session.test_workflows && session.family_storage_allowed && <ClinicalMemory session={session} end={end} disabled={false} initialCategory="observation" />}<ImportedRecords session={session} end={end} /></>
      : path === '/medications' && session.test_workflows ? <ClinicalMemory session={session} end={end} disabled={false} initialCategory="current_medications" />
      : path === '/report-viewer' ? <GuestReport go={go} />
      : path === '/reports' ? <>{session.test_workflows ? <section className="portal-card portal-document"><DocumentAttachment session={session} end={end} ready={() => {}} removed={() => {}} disabled={false} transcriptionOnly /></section> : <p>Account report storage is unavailable. The viewer can review approved samples.</p>}<p><Link to="/report-viewer" go={go} className="portal-action">Open report viewer</Link> <Link to="/medical-history" go={go} className="portal-action">View saved history</Link> {session.care_enabled && <Link to="/assigned-doctor" go={go} className="portal-action">View simulated releases</Link>}</p></>
      : <p>{selected[1]}</p>
    view = <><section className="portal-page-heading"><h1>{selected[0]}</h1></section>{content}</>
  } else if (session.product_mode && path === '/family') {
    view = session.test_workflows ? <><h1>Family profiles</h1>{family}</> : family
  } else if (session.product_mode && path === '/consent') {
    view = <section className="panel workspace-panel">
      <h1>Privacy and consent</h1>
      <p>Conversation storage is {session.family_storage_allowed ? 'permitted' : 'off'} for the active profile.</p>
      <p>Choose or withdraw permission in Family profiles. When storage is permitted, you can manage saved conversations in Chat.</p>
      <Link to="/family" go={go} className="button secondary">Manage profile permission</Link>
    </section>
  } else if (profile === undefined) {
    view = <section className="panel workspace-panel">
      <h1>Your workspace</h1>
      <Messages error={error} notice={error ? undefined : 'Loading your profile…'} />
      {error && <button className="button secondary" onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try again</button>}
    </section>
  } else if (path === '/profile' || !profile && !session.product_mode) {
    view = <ProfileForm key={profile?.id ?? 'new'} profile={profile} session={session} saved={saved} end={end} />
  } else if (path === '/consent') {
    view = <ConsentPanel session={session} end={end} />
  } else {
    view = <>
      <section className="workspace-welcome">
        <p className="eyebrow">Patient workspace</p>
        <h1>{profile ? `Welcome, ${profile.display_name}` : 'Your health workspace'}</h1>
        <p>{profile ? 'Manage your appointments, conversations and privacy settings.' : 'Set up your profile and choose how your information is stored.'}</p>
        {!profile && <Link to="/profile" go={go} className="button secondary">Set up profile <Arrow /></Link>}
        <Link to="/chat" go={go} className="button primary"><Icon shape="chat" />Open EzCare chat</Link>
      </section>
      <div className="workspace-cards">
        <section className="panel workspace-panel">
          <span className="icon-tile"><Icon shape="person" /></span>
          <h2>My profile</h2><p>View or update your profile settings.</p>
          <Link to="/profile" go={go} className="text-link">Open my profile <Arrow /></Link>
        </section>
        <section className="panel workspace-panel">
          <span className="icon-tile"><Icon shape="lock" /></span>
          <h2>My consent</h2><p>Review your choices and withdraw consent at any time.</p>
          <Link to="/consent" go={go} className="text-link">Manage my consent <Arrow /></Link>
        </section>
      </div>
      {session.care_enabled && <WorkflowSection title="My care team" description="Doctor selection, case status and consultation"><CarePanel session={session} end={end} /></WorkflowSection>}
      {session.appointments_enabled && <WorkflowSection title="My appointments" description="Upcoming and past simulated bookings"><Appointments session={session} end={end} disabled={false} /></WorkflowSection>}
      {session.monitoring_enabled && <WorkflowSection title="Recovery & follow-ups" description="Your plans, reminders and reported progress"><MonitoringPanel session={session} end={end} /></WorkflowSection>}
      {session.product_preview && <WorkflowSection title="Medical reports and records" description="No reports or records yet"><p>Report uploads and clinical record entry are currently unavailable for this account.</p></WorkflowSection>}
    </>
  }
  return <WorkspaceLayout role="patient" path={path} go={go} profileReady={Boolean(profile)} product={session.product_mode} passwordAuth={session.password_auth}>{view}</WorkspaceLayout>
}

function ProfileForm({ profile, session, saved, end }: {
  profile: Profile | null; session: Session; saved: (profile: Profile) => void; end: SessionDenied
}) {
  const [name, setName] = useState(profile?.display_name ?? '')
  const [birthDate, setBirthDate] = useState(profile?.date_of_birth ?? '')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const begin = useRequestSignal()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const displayName = name.trim()
    if (!displayName) { setError('Enter a display name.'); return }
    const signal = begin()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const updated = await saveProfile(session, { display_name: displayName, date_of_birth: birthDate, preferred_language: 'en' }, signal)
      if (!signal.aborted) {
        setName(updated.display_name)
        setNotice('Profile saved.')
        saved(updated)
      }
    } catch (failure) {
      if (!signal.aborted && !sessionDenied(failure, end)) {
        setError(failure instanceof ApiError && failure.status === 422
          ? 'Enter a display name and a valid date of birth that is today or earlier.'
          : 'We couldn’t confirm the profile was saved. Try again.')
      }
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  return <section className="panel workspace-panel form-panel">
    <span className="icon-tile"><Icon shape="person" /></span>
    <h1>{session.product_mode ? 'Account settings' : profile ? 'My profile' : 'Set up your demo profile'}</h1>
    <p>{session.product_mode ? 'Use a nickname and a placeholder date. Keep real patient details out of this workspace.' : 'Use a made-up name and date of birth.'}</p>
    <Messages error={error} notice={notice} />
    <form onSubmit={submit} className="form-stack">
      <label htmlFor="display-name">Display name</label>
      <input id="display-name" required maxLength={120} value={name} onChange={(event) => setName(event.currentTarget.value)} />
      <label htmlFor="birth-date">Date of birth</label>
      <input id="birth-date" type="date" required min="0001-01-01" max="9999-12-31" value={birthDate}
        onChange={(event) => setBirthDate(event.currentTarget.value)} aria-describedby="birth-help" />
      <p id="birth-help" className="field-help">Choose a placeholder date that is today or earlier.</p>
      <div className="profile-language"><strong>Preferred language</strong><span>English</span></div>
      <button className="button primary" disabled={busy}>{busy ? 'Saving…' : profile ? 'Save changes' : 'Save profile and continue'} <Arrow /></button>
    </form>
  </section>
}

type Decision = { action: ConsentAction; change: ConsentChange }

function ConsentPanel({ session, end }: { session: Session; end: SessionDenied }) {
  const [loaded, setLoaded] = useState<ConsentHistory | null>(null)
  const [attempt, setAttempt] = useState(0)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [uncertain, setUncertain] = useState<Decision | null>(null)
  const begin = useRequestSignal()

  useEffect(() => {
    const controller = new AbortController()
    void getConsent(session, controller.signal).then((value) => {
      if (!controller.signal.aborted) setLoaded(value)
    }, (failure) => {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) setError('We couldn’t load your consent choice. Try again.')
    })
    return () => controller.abort()
  }, [session, attempt, end])

  function reload() {
    setLoaded(null)
    setUncertain(null)
    setAttempt((value) => value + 1)
  }

  async function decide(decision: Decision) {
    if (busy) return
    const signal = begin()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await changeConsent(session, decision.action, decision.change, signal)
      if (!signal.aborted) { setNotice('Consent choice saved.'); reload() }
    } catch (failure) {
      if (signal.aborted || sessionDenied(failure, end)) return
      if (failure instanceof ApiError && [409, 422].includes(failure.status)) {
        setNotice('Your choice could not be applied. Review the current status before trying again.')
        reload()
      } else {
        setUncertain(decision)
        setError('We couldn’t confirm your change. Retry the same choice or check the current status.')
      }
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  const state = loaded?.state
  const action = state?.latest_event?.action === 'grant' ? 'revoke' : 'grant'
  const knownNotice = state?.current_notice_version === 'v1'
  return <section className="panel workspace-panel consent-panel">
    <span className="icon-tile"><Icon shape="lock" /></span>
    <h1>My consent</h1>
    <h2>Storage and access permission</h2>
    <p>This optional scope applies to sample records for your profile. Real patient records are unavailable. To manage saved conversations, use the separate history controls in Chat.</p>
    <Messages error={error} notice={notice} />
    {loaded && state ? <>
      <p className="consent-state"><strong>Current consent</strong><span>{state.granted ? 'Allowed' : 'Not allowed'}</span></p>
      {uncertain ? <div className="entry-links">
        <button className="button primary" disabled={busy} onClick={() => void decide(uncertain)}>{busy ? 'Saving…' : 'Retry same choice'}</button>
        <button className="button secondary" disabled={busy} onClick={() => { setError(''); reload() }}>Check current status</button>
      </div> : knownNotice ? <button className="button primary" disabled={busy} onClick={() => void decide({
        action, change: { operation_id: crypto.randomUUID(), expected_revision: state.revision, notice_version: state.current_notice_version },
      })}>{busy ? 'Saving…' : action === 'revoke' ? 'Withdraw consent' : 'Allow demo record storage and access'}</button>
        : <p role="status">The current consent notice is unavailable in this version.</p>}
      <h2 className="history-title">Recent consent history</h2>
      {loaded.history.length ? <ul className="history-list">
        {loaded.history.map((item) => <li key={item.id}>
          <strong>{item.action === 'grant' ? 'Consent given' : 'Consent withdrawn'}</strong>
          <time dateTime={item.occurred_at}>{new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.occurred_at))}</time>
        </li>)}
      </ul> : <p>No consent changes yet.</p>}
    </> : error
      ? <button className="button secondary" onClick={() => { setError(''); reload() }}>Try again</button>
      : <p role="status">Loading your consent choice…</p>}
  </section>
}
