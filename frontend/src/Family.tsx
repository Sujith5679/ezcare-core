import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiError, familyRequest } from './api/client'
import type { Session } from './api/client'
import { emergencyGuidance, localEmergency } from './safety'

const scopes = ['appointments.read', 'followups.read', 'checkins.write', 'emergency.notify', 'contacts.inbox'] as const
type Active = { profile_id: string; revision: number; context: string }
type Profile = { id: string; label: string; kind: string; consented: boolean; revision: number; owned: boolean }
type Grant = { id: string; profile_id: string; caregiver: string; scopes: string[]; active: boolean; revision: number; basis: string }
type Guardian = { id: string; profile_id: string; caregiver: string; state: string; revision: number; scopes: string[] }
type State = { actor_id: string; role: string; selection_revision?: number; active: Active | null; profiles: Profile[]; grants: Grant[]; guardians: Guardian[] }
type Plan = { id: string; revision: number; state: string; in_app_reminders: boolean; schedule: { timezone: string; questions: string[] }; jobs: { id: string; due_at: number; state: string; delivered_at: string | null }[] }
type Workspace = { profile_id: string; context: string; appointments: { id: string; provider_name: string; slot: string; state: string; label: string }[]; plans: Plan[]; records: { id: string; wording: string; origin: string; verification: string }[]; notifications: { id: string; label: string; recorded_at: string }[]; contacts: { id: string; label: string; opted_in: boolean; in_app: boolean }[] }

export function Family({ session, changed, children, visible = true }: { session: Session; changed: (s: Session) => void; children: ReactNode; visible?: boolean }) {
  const [state, setState] = useState<State | null>(null), [workspace, setWorkspace] = useState<Workspace | null>(null)
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState(''), [urgent, setUrgent] = useState(false)
  const [expanded, setExpanded] = useState(session.account.role === 'caregiver')
  const [label, setLabel] = useState('SYNTHETIC Dependent'), [caregiver, setCaregiver] = useState(''), [requested, setRequested] = useState<string[]>(['appointments.read'])
  const [confirmed, setConfirmed] = useState(false), [opted, setOpted] = useState(false), [inApp, setInApp] = useState(false)
  const [note, setNote] = useState('SYNTHETIC family note'), [guardianProfile, setGuardianProfile] = useState(''), [emergency, setEmergency] = useState('')
  const controller = useRef<AbortController | null>(null)
  const selected = state?.profiles.find(p => p.id === state.active?.profile_id)
  const owner = session.account.role === 'patient', caregiverRole = session.account.role === 'caregiver'
  const activeScopes = state?.grants.filter(g => g.active && g.profile_id === selected?.id).flatMap(g => g.scopes) ?? []

  async function read(signal: AbortSignal) {
    const next = await familyRequest<State>(session, '/state', signal)
    if (signal.aborted) return
    setState(next)
    if (next.active?.context !== (session.family_context ?? undefined)) {
      setWorkspace(null)
      changed({ ...session, family_context: next.active?.context ?? null, family_revision: (session.family_revision ?? 0) + 1,
        family_storage_allowed: next.profiles.some(p => p.id === next.active?.profile_id && p.consented) })
      return
    }
    if (visible && expanded && next.active && (owner || caregiverRole)) {
      const data = await familyRequest<Workspace>(session, '/workspace', signal)
      if (data.profile_id !== next.active.profile_id || data.context !== next.active.context) throw new Error('Profile changed')
      if (!signal.aborted) setWorkspace(data)
    } else setWorkspace(null)
  }

  useEffect(() => {
    const c = new AbortController()
    const refresh = async () => {
      if (controller.current || document.visibilityState === 'hidden') return
      controller.current = c
      try { await read(c.signal); if (!c.signal.aborted) setError('') }
      catch { if (!c.signal.aborted) { setWorkspace(null); setState(null); setError('Access could not be revalidated. Refresh family access or sign in again.') } }
      finally { if (controller.current === c) controller.current = null }
    }
    void refresh()
    const timer = visible ? setInterval(() => void refresh(), 5000) : undefined
    window.addEventListener('focus', refresh)
    return () => { c.abort(); controller.current?.abort(); controller.current = null; clearInterval(timer); window.removeEventListener('focus', refresh) }
    // The session object changes whenever the active profile/consent changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session, expanded, visible])

  async function action(path: string, body: object) {
    if (busy) return
    controller.current?.abort()
    const c = new AbortController(); controller.current = c
    setBusy(true); setError(''); setWorkspace(null)
    try {
      const next = await familyRequest<State>(session, path, c.signal, body)
      if (c.signal.aborted) return
      setState(next); setConfirmed(false); setNotice('Synthetic action recorded. Access is rechecked before display.')
      if (path === '/select' || path === '/consent') {
        setExpanded(false)
        setUrgent(false); setEmergency(''); setNote('SYNTHETIC family note'); setCaregiver(''); setOpted(false); setInApp(false); setRequested(['appointments.read'])
        changed({ ...session, family_context: next.active?.context ?? null, family_revision: (session.family_revision ?? 0) + 1,
          family_storage_allowed: next.profiles.some(p => p.id === next.active?.profile_id && p.consented) })
      } else await read(c.signal)
    } catch (e) { if (!c.signal.aborted) setError(e instanceof ApiError && e.status === 409 ? 'The profile or revision changed. Refresh before confirming again.' : 'Action denied or not confirmed. Refresh current scopes and consent.') }
    finally { if (controller.current === c) { controller.current = null; setBusy(false) } }
  }

  async function refreshNow() {
    controller.current?.abort(); const c = new AbortController(); controller.current = c
    setWorkspace(null); setState(null); setError('')
    try { await read(c.signal) } catch { if (!c.signal.aborted) setError('Access is unavailable or revoked. No previous profile content is shown.') }
    finally { if (controller.current === c) controller.current = null }
  }

  function emergencyNow(text: string) {
    if (urgent) return true
    if (!localEmergency(text).urgent) return false
    setUrgent(true); setWorkspace(null); setNotice('Emergency guidance is immediate. No external contact or dispatch has occurred.')
    controller.current?.abort(); window.dispatchEvent(new Event('ezcare:case-emergency'))
    const c = new AbortController(); controller.current = c
    if (state?.active) void familyRequest<{ notification: string }>(session, '/emergency', c.signal, { operation_id: crypto.randomUUID(), profile_id: state.active.profile_id, context: state.active.context, message: text }).then(v => {
      if (!c.signal.aborted) { setNotice(v.notification === 'simulated_in_app_only' ? 'Simulated in-app notification processing completed. No external contact or dispatch.' : 'Contact notification was not confirmed. Do not wait for this application.'); void read(c.signal).catch(() => setWorkspace(null)) }
    }).catch(() => { if (!c.signal.aborted) setNotice('Notification was not confirmed. Emergency guidance remains available.') }).finally(() => { if (controller.current === c) controller.current = null })
    return true
  }

  useEffect(() => {
    const interrupted = (event: Event) => {
      const text: unknown = (event as CustomEvent).detail
      if (typeof text === 'string') emergencyNow(text)
    }
    window.addEventListener('ezcare:case-emergency', interrupted)
    return () => window.removeEventListener('ezcare:case-emergency', interrupted)
  })

  if (!visible) return children

  return <>
    <section className="panel workspace-panel page-width family-toolbar" aria-label="Synthetic family workspace">
      {caregiverRole && <><h1>Caregiver workspace</h1><p>Select an explicitly granted fictional profile to view its permitted information. Without a current grant, patient information and check-ins remain unavailable.</p></>}
      <div className="section-heading"><h2>Profile & family</h2><span>Fictional records · Isolated access</span></div>
      {urgent && <p role="alert" className="error">{emergencyGuidance}</p>}
      {error && <p role="alert">{error}</p>}<p role="status">{notice}</p>
      <button className="button secondary" disabled={busy} onClick={() => void refreshNow()}>Refresh family access</button>
      {state && <>
        {(owner || caregiverRole) && <div><label>Active fictional profile<select aria-label="Active fictional profile" value={state.active?.profile_id ?? ''} disabled={busy} onChange={e => { if (e.target.value) void action('/select', { profile_id: e.target.value, expected_revision: state.selection_revision ?? state.active?.revision ?? 0, confirmed: true }) }}><option value="" disabled>Select an authorized profile</option>{state.profiles.map(p => <option key={p.id} value={p.id}>{p.label} — {p.kind}</option>)}</select></label><p>Active: {selected?.label ?? 'none'}. Switching clears chat and prior profile context.</p></div>}
        <details className="workflow-details" open={expanded || !!selected && !selected.consented && (owner || caregiverRole)} onToggle={e => { const open = e.currentTarget.open; setExpanded(open); if (!open) setWorkspace(null) }}><summary>Manage family profiles, consent & caregiver access</summary>
        <p>Your {session.account.role} reference: <code>{session.account.account_id}</code>. All guardian verification and notifications are simulated. No emergency dispatch.</p>
        {selected && <p>Selected profile reference for scoped invitations: <code>{selected.id}</code>.</p>}
        {owner && <p>Withdrawing this profile’s consent also withdraws clinical-memory consent and deletes its saved chat archive, including automatic-save permission. Regranting profile access does not reactivate these permissions or old medical fact epochs.</p>}
        {owner && <form onSubmit={e => { e.preventDefault(); void action('/profiles', { operation_id: crypto.randomUUID(), label, kind: 'dependent', synthetic: true }) }}><label>Fictional dependent label<input aria-label="Fictional dependent label" pattern="SYNTHETIC [A-Za-z0-9 _.\-]+" maxLength={70} value={label} onChange={e => setLabel(e.target.value)} /></label><button className="button secondary" disabled={busy}>Create isolated fictional dependent</button></form>}
        {selected && owner && <><p>Separate profile persistence/access consent: {selected.consented ? 'granted' : 'not granted'}.</p><button className="button secondary" disabled={busy} onClick={() => void action('/consent', { profile_id: selected.id, expected_revision: selected.revision, operation_id: crypto.randomUUID(), granted: !selected.consented, confirmed: true })}>{selected.consented ? 'Revoke this profile consent and grants' : 'Explicitly consent to synthetic profile storage and access'}</button></>}
        {(owner && selected?.consented || caregiverRole) && <fieldset disabled={busy || urgent} onChange={() => setConfirmed(false)}><legend>Exact caregiver scopes</legend>{scopes.map(scope => <label key={scope}><input type="checkbox" checked={requested.includes(scope)} onChange={e => setRequested(e.target.checked ? [...requested, scope] : requested.filter(s => s !== scope))} />{scope}</label>)}<p>Check-ins require followups.read. Grants expire with the exact patient and caregiver sessions.</p>
          {owner ? <label>Registered fictional caregiver ID<input aria-label="Fictional caregiver ID" value={caregiver} onChange={e => setCaregiver(e.target.value)} /></label> : <label>Fictional dependent profile ID for simulated guardian request<input aria-label="Guardian dependent profile ID" value={guardianProfile} onChange={e => setGuardianProfile(e.target.value)} /></label>}
        </fieldset>}
        {(owner || caregiverRole || session.account.role === 'admin') && <label><input aria-label="Confirm scoped family action" type="checkbox" checked={confirmed} disabled={busy} onChange={e => setConfirmed(e.target.checked)} />I confirm this exact fictional profile, recipient and selected scopes/action. No real identity documents.</label>}
        {owner && selected?.consented && <>
          <button className="button secondary" disabled={!confirmed || busy || urgent || !caregiver || !requested.length} onClick={() => void action('/grants', { operation_id: crypto.randomUUID(), profile_id: selected.id, caregiver_id: caregiver, scopes: requested, confirmed: true })}>Grant selected caregiver scopes</button>
          <form onSubmit={e => { e.preventDefault(); void action('/records', { operation_id: crypto.randomUUID(), profile_id: selected.id, wording: note, confirmed: true }) }}><label>Private fictional family note<input aria-label="Fictional family note" value={note} maxLength={250} onChange={e => { setNote(e.target.value); setConfirmed(false) }} /></label><button className="button secondary" disabled={!confirmed || busy || urgent}>Save consented fictional note</button></form>
          <h2>Optional fictional emergency contact</h2><p>Uses the caregiver ID above. Requires contacts.inbox. No telephone, email or identity documents are collected.</p>
          <label><input type="checkbox" aria-label="Opt in fictional emergency contact" checked={opted} onChange={e => { setOpted(e.target.checked); setConfirmed(false) }} />Explicitly opt in this fictional contact</label><label><input type="checkbox" aria-label="In-app contact notification preference" checked={inApp} onChange={e => { setInApp(e.target.checked); setConfirmed(false) }} />Allow simulated in-app contact notifications</label>
          <button className="button secondary" disabled={!confirmed || busy || !caregiver} onClick={() => void action('/contacts', { operation_id: crypto.randomUUID(), profile_id: selected.id, recipient_id: caregiver, label: 'SYNTHETIC Emergency Contact', opted_in: opted, in_app: inApp, confirmed: true })}>Save fictional contact preferences</button>
          {workspace?.contacts.map(c => <p key={c.id}>{c.label}: opt-in {String(c.opted_in)}, in-app {String(c.in_app)}</p>)}
        </>}
        {caregiverRole && <button className="button secondary" disabled={!confirmed || busy || !guardianProfile || !requested.length} onClick={() => void action('/guardian-requests', { operation_id: crypto.randomUUID(), profile_id: guardianProfile, scopes: requested, simulated_declaration: true, confirmed: true })}>Request simulated guardian verification</button>}
        {state.grants.filter(g => g.profile_id === selected?.id).map(g => <div key={g.id}><p>{g.active ? 'Active' : 'Revoked'} grant to {g.caregiver}: {g.scopes.join(', ')} ({g.basis})</p>{owner && g.active && <button className="button secondary" disabled={!confirmed || busy} onClick={() => void action('/revoke', { grant_id: g.id, expected_revision: g.revision, operation_id: crypto.randomUUID(), confirmed: true })}>Revoke grant {g.id.slice(0, 8)}</button>}</div>)}
        {state.guardians.map(g => <div key={g.id}><p>SIMULATED guardian request {g.id}: {g.state}; dependent {g.profile_id}; caregiver {g.caregiver}; scopes {g.scopes.join(', ')}</p>{session.account.role === 'admin' && g.state === 'pending' && <>{[true, false].map(verified => <button key={String(verified)} className="button secondary" disabled={!confirmed || busy} onClick={() => void action('/guardian-decisions', { request_id: g.id, expected_revision: g.revision, verified, simulated_only: true, confirmed: true })}>{verified ? 'Simulate guardian verification' : 'Reject simulated guardian request'}</button>)}</>}</div>)}
        {selected && (owner || activeScopes.includes('emergency.notify')) && <form onSubmit={e => { e.preventDefault(); emergencyNow(emergency) }}><label>Fictional emergency description<textarea aria-label="Fictional emergency description" maxLength={1000} value={emergency} onChange={e => { setEmergency(e.target.value); emergencyNow(e.target.value) }} /></label><button className="button secondary">Screen now; simulate opted-in contact notification</button><p>Guidance appears locally before API access. Notifications never mean emergency services were dispatched.</p></form>}
        {workspace?.notifications.map(n => <p key={n.id} role="status">{n.label} {new Date(n.recorded_at).toLocaleString()}</p>)}
        {!urgent && workspace && <div aria-label="Authorized family information"><h2>{owner ? 'This profile’s separate information' : 'Authorized caregiver information'}</h2>
          {workspace.records.map(r => <p key={r.id}>{r.wording} — {r.origin}, {r.verification}</p>)}
          <h3>Patient-safe fictional appointments</h3>{workspace.appointments.length ? workspace.appointments.map(a => <p key={a.id}>{a.label} {a.provider_name} — {a.slot} — {a.state}</p>) : <p>No authorized appointments available.</p>}
          <h3>Patient-safe follow-ups and reminders</h3>{!workspace.plans.length && <p>No authorized follow-ups available. Clinical source sessions must remain current.</p>}
          {workspace.plans.map(p => <div key={p.id}><p>Fictional plan {p.id}: {p.state}; reminders {p.in_app_reminders ? 'in app' : 'disabled'}</p>{p.jobs.map(j => <div key={j.id}><p>{new Date(j.due_at * 1000).toLocaleString('en-IN', { timeZone: p.schedule.timezone })} — {j.state}</p>{caregiverRole && activeScopes.includes('checkins.write') && ['delivered','suppressed'].includes(j.state) && <CaregiverCheckin session={session} profileId={selected!.id} plan={p} jobId={j.id} emergency={emergencyNow} refreshed={refreshNow} />}</div>)}</div>)}
        </div>}
        </details>
      </>}
    </section>
    {!busy && !urgent && state && (!owner && !caregiverRole || selected?.consented) && <div key={`${session.family_context}:${session.family_revision}`}>{children}</div>}
  </>
}

function CaregiverCheckin({ session, profileId, plan, jobId, emergency, refreshed }: { session: Session; profileId: string; plan: Plan; jobId: string; emergency: (s: string) => boolean; refreshed: () => Promise<void> }) {
  const [answers, setAnswers] = useState<Record<string, string>>({}), [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false), [message, setMessage] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  async function send(status: string) {
    if (!confirmed || busy || emergency(Object.values(answers).join(' '))) return
    const c = new AbortController(); active.current = c; setBusy(true)
    try { await familyRequest(session, '/checkins', c.signal, { operation_id: crypto.randomUUID(), profile_id: profileId, plan_id: plan.id, job_id: jobId, expected_revision: plan.revision, status, answers: status === 'declined' ? {} : answers, confirmed: true, synthetic: true }); if (!c.signal.aborted) await refreshed() }
    catch { if (!c.signal.aborted) setMessage('Check-in denied or not confirmed. Refresh exact sources, scopes and revision.') }
    finally { if (!c.signal.aborted) setBusy(false) }
  }
  return <form aria-label="Caregiver-reported fictional check-in" onSubmit={e => { e.preventDefault(); void send('completed') }}><fieldset disabled={busy}>{plan.schedule.questions.map(q => <label key={q}>Caregiver-reported {q.replaceAll('_',' ')}<textarea aria-label={`Caregiver check-in ${q}`} maxLength={300} required value={answers[q] ?? ''} onChange={e => { const next = { ...answers, [q]: e.target.value }; setAnswers(next); setConfirmed(false); emergency(Object.values(next).join(' ')) }} /></label>)}<label><input type="checkbox" aria-label="Confirm caregiver-reported check-in" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />These are fictional caregiver-reported observations, unverified and on behalf of this exact dependent.</label><button className="button secondary" disabled={!confirmed}>Submit caregiver-reported check-in</button><button type="button" className="button secondary" disabled={!confirmed} onClick={() => void send('declined')}>Decline caregiver check-in</button></fieldset><p role="status">{message}</p></form>
}
