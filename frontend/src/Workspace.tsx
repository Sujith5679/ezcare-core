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

const roleLabels: Record<Role, string> = { patient: 'Patient', doctor: 'Doctor', admin: 'Admin', caregiver: 'Caregiver' }

export function WorkspaceLayout({ role, path, go, profileReady, children, sidebar }: {
  role: Role; path: string; go: Navigate; profileReady?: boolean; children: ReactNode; sidebar?: ReactNode
}) {
  return <div className="workspace page-width">
    <aside className="workspace-side">
      <p className="workspace-role">{roleLabels[role]} workspace</p>
      <nav aria-label={`${roleLabels[role]} navigation`}>
        <Link to="/chat" go={go} current={path === '/chat'}><Icon shape="chat" />Chat</Link>
        <Link to="/workspace" go={go} current={path === '/workspace'}><Icon shape="grid" />Overview</Link>
        {role === 'patient' && profileReady && <>
          <Link to="/profile" go={go} current={path === '/profile'}><Icon shape="person" />My profile</Link>
          <Link to="/consent" go={go} current={path === '/consent'}><Icon shape="lock" />My consent</Link>
        </>}
      </nav>
      {sidebar}
    </aside>
    <div className="workspace-main">{children}</div>
  </div>
}

export function PrivilegedWorkspace({ role, go, session, end }: { role: 'doctor' | 'admin'; go: Navigate; session: Session; end: SessionDenied }) {
  const doctor = role === 'doctor'
  return <WorkspaceLayout role={role} path="/workspace" go={go}>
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

export function PatientWorkspace({ session, path, go, end }: {
  session: Session; path: string; go: Navigate; end: SessionDenied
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
  if (profile === undefined) {
    view = <section className="panel workspace-panel">
      <h1>Your workspace</h1>
      <Messages error={error} notice={error ? undefined : 'Loading your profile…'} />
      {error && <button className="button secondary" onClick={() => { setError(''); setAttempt(attempt + 1) }}>Try again</button>}
    </section>
  } else if (!profile || path === '/profile') {
    view = <ProfileForm key={profile?.id ?? 'new'} profile={profile} session={session} saved={saved} end={end} />
  } else if (path === '/consent') {
    view = <ConsentPanel session={session} end={end} />
  } else {
    view = <>
      <section className="workspace-welcome">
        <p className="eyebrow">Patient workspace</p>
        <h1>Welcome, {profile.display_name}</h1>
        <p>Your questions, records and next steps, with privacy choices that stay in your hands.</p>
        <Link to="/chat" go={go} className="button primary"><Icon shape="chat" />Open EzCare chat</Link>
      </section>
      <div className="workspace-cards">
        <section className="panel workspace-panel">
          <span className="icon-tile"><Icon shape="person" /></span>
          <h2>My profile</h2><p>View or update your demo details.</p>
          <Link to="/profile" go={go} className="text-link">Open my profile <Arrow /></Link>
        </section>
        <section className="panel workspace-panel">
          <span className="icon-tile"><Icon shape="lock" /></span>
          <h2>My consent</h2><p>Review, give or withdraw consent for demo records.</p>
          <Link to="/consent" go={go} className="text-link">Manage my consent <Arrow /></Link>
        </section>
      </div>
      {session.care_enabled && <WorkflowSection title="My care team" description="Doctor selection, case status and consultation"><CarePanel session={session} end={end} /></WorkflowSection>}
      {session.appointments_enabled && <WorkflowSection title="My appointments" description="Upcoming and past sandbox bookings"><Appointments session={session} end={end} disabled={false} /></WorkflowSection>}
      {session.monitoring_enabled && <WorkflowSection title="Recovery & follow-ups" description="Your plans, reminders and reported progress"><MonitoringPanel session={session} end={end} /></WorkflowSection>}
      {session.product_preview && <WorkflowSection title="Medical reports and records" description="No reports or records yet"><p>Report uploads and clinical record entry are currently unavailable in this preview.</p></WorkflowSection>}
    </>
  }
  return <WorkspaceLayout role="patient" path={path} go={go} profileReady={Boolean(profile)}>{view}</WorkspaceLayout>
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
    if (!displayName) { setError('Enter a made-up display name.'); return }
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
    <h1>{profile ? 'My profile' : 'Set up your demo profile'}</h1>
    <p>Use a made-up name and date of birth.</p>
    <Messages error={error} notice={notice} />
    <form onSubmit={submit} className="form-stack">
      <label htmlFor="display-name">Display name</label>
      <input id="display-name" required maxLength={120} value={name} onChange={(event) => setName(event.currentTarget.value)} />
      <label htmlFor="birth-date">Date of birth</label>
      <input id="birth-date" type="date" required min="0001-01-01" max="9999-12-31" value={birthDate}
        onChange={(event) => setBirthDate(event.currentTarget.value)} aria-describedby="birth-help" />
      <p id="birth-help" className="field-help">Use any made-up date that is today or earlier.</p>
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
    <h2>Store and access demo records</h2>
    <p>Your choice controls whether this sandbox may keep and access sample records for your profile. It’s optional and you can withdraw it here at any time.</p>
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
