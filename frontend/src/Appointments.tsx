import { useEffect, useRef, useState } from 'react'
import type { DiscoveryResult, Session, SessionDenied } from './api/client'
import { sessionDenied } from './api/client'
import { appointmentLabel, appointmentRequest } from './api/appointments'
import type { Appointment, AppointmentProposal, AppointmentWorkspace } from './api/appointments'
import { request } from './api/transport'

type ResumePreview = { profile_id: string; count: number; snapshot_sha256: string; blocked: boolean }

export function slotLabel(slot: string) { return new Date(slot).toLocaleString('en-IN', { timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'short' }) + ' IST' }

export function AppointmentConfirmation({ proposal, disabled, confirm }: { proposal: AppointmentProposal; disabled: boolean; confirm: () => void }) {
  const [checked, setChecked] = useState(false), [now, setNow] = useState(() => Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  const expired = proposal.expires_at * 1000 <= now
  return <article className="appointment-proposal"><h3>Review {proposal.action} proposal</h3><strong>{appointmentLabel}</strong>
    <p>{proposal.details.provider_name} · {proposal.details.provider_kind}</p><p>{proposal.details.slot ? `${slotLabel(proposal.details.slot)} · ${proposal.details.duration_minutes} minutes (fictional)` : 'Cancel the selected synthetic appointment; no external contact.'}</p>
    {proposal.details.previous_slot && <p>Current slot: {slotLabel(proposal.details.previous_slot)}</p>}
    <p>Appointment {proposal.details.appointment_id} · Current revision {proposal.details.expected_revision}</p><p>Exact details hash: <code>{proposal.details_sha256}</code></p>
    <p>Proposal expires {new Date(proposal.expires_at * 1000).toLocaleTimeString()}. {expired && 'Expired — create a fresh proposal.'}</p>
    <label><input type="checkbox" disabled={disabled || expired} checked={checked} onChange={e => setChecked(e.target.checked)} />I confirm these exact fictional {proposal.action} details.</label>
    <button className="button primary" type="button" disabled={disabled || expired || !checked} onClick={confirm}>Confirm simulated {proposal.action}</button>
  </article>
}

export function Appointments({ session, selection, end, disabled }: { session: Session; selection?: DiscoveryResult | null; end: SessionDenied; disabled: boolean }) {
  const [data, setData] = useState<AppointmentWorkspace | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false), [slot, setSlot] = useState('')
  const [now, setNow] = useState(() => Date.now())
  const [resume, setResume] = useState<ResumePreview | null>(null), [resumeConfirmed, setResumeConfirmed] = useState(false)
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  const active = useRef<AbortController | null>(null), generation = useRef(0), version = useRef(0)
  useEffect(() => {
    const controller = new AbortController()
    const g = ++generation.current
    async function refresh() {
      if (active.current || document.visibilityState === 'hidden') return
      const seq = ++version.current
      try { const v = await appointmentRequest(session, controller.signal); if (!controller.signal.aborted && generation.current === g && version.current === seq) { setData(v); setError('') } }
      catch (e) { if (!controller.signal.aborted && version.current === seq && !sessionDenied(e, end)) { setData(null); setError('Appointment authorization or storage could not be checked. Refresh before continuing.') } }
    }
    void refresh(); const t = setInterval(() => void refresh(), 10_000)
    window.addEventListener('focus', refresh)
    return () => { controller.abort(); active.current?.abort(); clearInterval(t); window.removeEventListener('focus', refresh) }
  }, [session, selection, end])
  async function perform(path: string, body?: object) {
    if (active.current || disabled) return
    ++version.current
    const c = new AbortController(); active.current = c; setBusy(true); setError('')
    try { const v = await appointmentRequest(session, c.signal, path, body); if (!c.signal.aborted) { setData(v); setResume(null); setResumeConfirmed(false) } }
    catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) { setData(null); setError('Outcome not confirmed. No automatic retry. Refresh appointment status before taking further action; reconcile any unknown proposal.') } }
    finally { if (active.current === c) { active.current = null; setBusy(false) } }
  }
  const locked = disabled || busy || data?.interrupted === true
  async function previewSaved() {
    if (active.current || locked) return
    const c = new AbortController(); active.current = c; setBusy(true); setError('')
    try {
      const v = await request<ResumePreview>('/appointments/resume', { session, signal: c.signal })
      if (!c.signal.aborted) {
        if (v.profile_id !== data?.profile_id || !Number.isInteger(v.count) || v.count < 0 || v.count > 32 || !/^[a-f0-9]{64}$/.test(v.snapshot_sha256) || typeof v.blocked !== 'boolean') throw new Error('Invalid resumption preview')
        setResume(v); setResumeConfirmed(false)
      }
    } catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) setError('Saved appointments could not be reauthorized. No records were restored.') }
    finally { if (active.current === c) { active.current = null; setBusy(false) } }
  }
  const common = data ? { profile_id: data.profile_id, consent_revision: data.consent_revision } : null
  const chosenSlot = data?.slots.includes(slot) ? slot : data?.slots[0] ?? ''
  function propose(action: 'book' | 'reschedule' | 'cancel', ap?: Appointment) {
    void perform('/proposals', { ...common, operation_id: crypto.randomUUID(), action, ...(action === 'book' ? { target: selection?.handoff } : { appointment_id: ap!.id, expected_revision: ap!.revision }), ...(action !== 'cancel' ? { slot: chosenSlot } : {}) })
  }
  return <section className="appointments" aria-label="Synthetic appointments"><h2>Synthetic appointments</h2><strong>{appointmentLabel}</strong>
    <p>Fictional slots and confirmation only. No hospital or doctor is contacted; no payment, real appointment or reminder is created. Records belong to this synthetic patient profile and signed-in session.</p>
    {error && <p role="alert">{error}</p>}
    <button className="button secondary" disabled={disabled || busy} onClick={() => void perform('')}>Check appointment status</button>
    {session.family_enabled && <button className="button secondary" disabled={locked || !data} onClick={() => void previewSaved()}>Find saved appointments from earlier sessions</button>}
    {resume && <article aria-label="Restore saved appointments">
      <h3>Restore saved synthetic appointments</h3><p>{resume.count} retained appointment records belong to this profile from earlier sessions.</p>
      {resume.blocked ? <p role="alert">An unresolved outcome requires reconciliation. Restoration is blocked; no booking is retried.</p> : resume.count > 0 ? <>
        <label><input type="checkbox" checked={resumeConfirmed} disabled={locked} onChange={e => setResumeConfirmed(e.target.checked)} />I consent to retrieve these exact saved records in this session. Previous action confirmations and monitoring targets will become stale.</label>
        <button className="button primary" disabled={locked || !resumeConfirmed} onClick={() => void perform('/resume', { profile_id: resume.profile_id, snapshot_sha256: resume.snapshot_sha256, operation_id: crypto.randomUUID(), confirmed: true })}>Restore these appointments</button>
      </> : <p>No eligible records to restore. Revoked records are not restored.</p>}
    </article>}
    {!data ? <p>Loading or rechecking appointment state…</p> : <>
      {data.interrupted && <p role="alert">Emergency interruption: appointment actions are blocked for this session.</p>}
      <p>Active synthetic profile: {data.profile_id} · Appointment consent revision {data.consent_revision}</p>
      <button className="button secondary" disabled={busy || (disabled && !data.consented)} onClick={() => void perform('/consent', { profile_id: data.profile_id, expected_revision: data.consent_revision, operation_id: crypto.randomUUID(), granted: !data.consented, confirmed: true, synthetic: true })}>{data.consented ? 'Revoke appointment consent and delete records' : 'Allow storage and retrieval of synthetic appointments for this session'}</button>
      {data.manual_handoff && <article aria-label="Manual appointment handoff"><h3>Real listing — manual handoff only</h3><p>{data.manual_handoff.name}</p><p>{data.manual_handoff.notice}</p><p>Reported contact: {data.manual_handoff.phone ?? 'Unknown'}</p>{data.manual_handoff.website && <a href={data.manual_handoff.website} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">Source-reported website</a>}{data.manual_handoff.sources.map(s => <p key={s.id}><a href={s.url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{s.attribution}</a> · Retrieved {new Date(s.retrieved_at * 1000).toLocaleString()}</p>)}<p>Available slots and booking confirmation: unknown.</p></article>}
      {data.consented && <>
        <label>Fictional availability<select aria-label="Fictional appointment slot" disabled={locked} value={chosenSlot} onChange={e => setSlot(e.target.value)}>{data.slots.map(s => <option key={s} value={s}>{slotLabel(s)} · 30 minutes</option>)}</select></label>
        {selection?.handoff?.synthetic && <><p>Selected fictional provider: {selection.cards.find(c => c.listing.id === selection.handoff!.listing_id)?.listing.name}</p><button className="button secondary" disabled={locked || !chosenSlot || selection.handoff.expires_at * 1000 <= now} onClick={() => propose('book')}>Propose simulated booking</button></>}
        {!selection?.handoff && <p>Search and select a fictional hospital, clinic or doctor above to propose a booking.</p>}
        <h3>Upcoming synthetic appointments</h3>{!data.upcoming.length && <p>No upcoming synthetic appointments.</p>}
        {data.upcoming.map(a => <article key={a.id}><h4>{a.provider_name}</h4><strong>{a.label}</strong><p>{slotLabel(a.slot)} · {a.state} · Revision {a.revision}</p><details><summary>Booking details</summary><p>ID {a.id} · {a.provider_kind} · Updated {a.updated_at}</p></details><button className="button secondary" disabled={locked || !chosenSlot} onClick={() => propose('reschedule', a)}>Propose reschedule</button><button className="button secondary" disabled={locked} onClick={() => propose('cancel', a)}>Propose cancellation</button></article>)}
        <h3>Past and cancelled synthetic appointments</h3>{!data.past.length && <p>No past or cancelled appointments.</p>}{data.past.map(a => <p key={a.id}>{a.label} {a.provider_name} · {slotLabel(a.slot)} · {a.state} · Revision {a.revision}</p>)}
        {data.proposals.filter(p => p.state === 'proposed').map(p => <AppointmentConfirmation key={p.id + p.details_sha256} proposal={p} disabled={locked} confirm={() => void perform('/confirm', { ...common, proposal_id: p.id, details_sha256: p.details_sha256, operation_id: crypto.randomUUID(), confirmed: true })} />)}
        {data.proposals.filter(p => p.state !== 'proposed').map(p => <p role="status" key={p.id}>Simulated {p.action}: {p.state}. {p.reason}{p.state === 'unknown' && <button className="button secondary" disabled={locked} onClick={() => void perform('/reconcile', { ...common, proposal_id: p.id, confirmed: true })}>Check existing receipt — no retry</button>}</p>)}
      </>}
    </>}
  </section>
}
