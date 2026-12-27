import { useEffect, useRef, useState } from 'react'
import { ApiError, careRequest, getCareState, sessionDenied } from './api/client'
import type { CareCase, CareDoctor, CareMatches, CareState, Session, SessionDenied } from './api/client'
import { emergencyGuidance } from './safety'
import { CaseReviewView } from './CaseReviewView'
import { DoctorMonitoring } from './Monitoring'

export function CarePanel({ session, end, messages = false }: { session: Session; end: SessionDenied; messages?: boolean }) {
  const requested = useRef(new URLSearchParams(window.location.search).get('case'))
  const [data, setData] = useState<CareState | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const [selected, setSelected] = useState(''), [open, setOpen] = useState<CareCase | null>(null)
  const [adminReason, setAdminReason] = useState('SYNTHETIC credential review only; no registry lookup')
  const [urgent, setUrgent] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => {
    function handoff(event: Event) {
      const detail = (event as CustomEvent<{caseId:string;kind:string}>).detail
      const item = data?.cases.find(c => c.id === detail.caseId && c.state === 'assigned' && c.doctor_id === data.actor_id)
      if (session.account.role !== 'doctor' || !item || urgent) return
      if (detail.kind === 'consultation') setOpen(item)
      else document.querySelector(`[data-monitoring-case="${item.id}"]`)?.scrollIntoView({ behavior: 'smooth' })
    }
    window.addEventListener('ezcare:monitoring-case-handoff',handoff)
    return () => window.removeEventListener('ezcare:monitoring-case-handoff',handoff)
  },[data,session.account.role,urgent])
  useEffect(() => {
    const controller = new AbortController()
    let sourcesReady = !messages || session.account.role !== 'doctor' || !session.retained_sources_enabled
    async function refresh() {
      if (document.visibilityState === 'hidden') return
      try {
        if (!sourcesReady) {
          await careRequest(session, '/sources', controller.signal)
          sourcesReady = true
        }
        const value = await getCareState(session, controller.signal)
        if (controller.signal.aborted) return
        const linked = requested.current
        requested.current = null
        if (linked && session.account.role === 'patient' && value.cases.some(item => item.id === linked && item.patient_id === value.actor_id)) setSelected(linked)
        setOpen(current => {
          const id = current?.id ?? linked
          if (!id) return null
          const c = value.cases.find(item => item.id === id), d = value.doctors.find(d => d.id === c?.doctor_id)
          return c?.state === 'assigned' && (!current || c.revision === current.revision) && c.consent && c.doctor_id === value.actor_id && d?.status === 'simulated_verified' && d.revision === c.doctor_revision && d.verification_revision === c.verification_revision ? c : null
        })
        setData(value)
        setError('')
      } catch (failure) { if (!controller.signal.aborted && !sessionDenied(failure, end)) { setOpen(null); setData(null); setError('Case access could not be checked. Refresh before continuing.') } }
    }
    void refresh(); const timer = setInterval(() => void refresh(), 10_000)
    window.addEventListener('focus', refresh)
    return () => { controller.abort(); active.current?.abort(); clearInterval(timer); window.removeEventListener('focus', refresh) }
  }, [session, end, messages])
  useEffect(() => {
    function interrupted(event: Event) {
      const text = (event as CustomEvent<string>).detail
      for (const c of data?.cases ?? []) if (c.state === 'assigned' && (session.account.role === 'patient' || c.doctor_id === data?.actor_id)) {
        void careRequest(session, `/cases/${c.id}/consultation/messages`, AbortSignal.timeout(2000), { assignment_revision: c.revision, expected_sequence: 0, operation_id: crypto.randomUUID(), synthetic: true, text }).catch(() => {})
      }
      setOpen(null); setUrgent(true)
    }
    window.addEventListener('ezcare:case-emergency', interrupted)
    return () => window.removeEventListener('ezcare:case-emergency', interrupted)
  }, [data, session])
  async function perform(path: string, body: object) {
    if (active.current) return
    const controller = new AbortController(); active.current = controller; setBusy(true); setError(''); setOpen(null)
    try {
      await careRequest(session, path, controller.signal, body)
      const next = await getCareState(session, controller.signal)
      if (!controller.signal.aborted) setData(next)
    } catch (failure) {
      if (!controller.signal.aborted && !(failure instanceof ApiError && failure.status === 401 && sessionDenied(failure, end))) {
        setError(path.endsWith('/reconfirm') ? 'Sharing could not be confirmed. The assigned doctor must have an active session, and the case and its sources must still be available.' : 'The outcome was not confirmed. Refresh current state before another action.')
      }
    }
    finally { if (active.current === controller) { active.current = null; setBusy(false) } }
  }
  if (urgent) return <section className="chat-urgent" aria-label="Case emergency interruption"><h2>Urgent help</h2><p>{emergencyGuidance}</p><p>Review and consultation are interrupted. No approval or release is available in this view.</p></section>
  if (!data) return <section aria-label="Synthetic care coordination"><p>{emergencyGuidance}</p><p>{error || 'Loading synthetic onboarding and cases…'}</p></section>
  const own = data.doctors.find(d => d.id === data.actor_id)
  const conversationCases = messages ? data.cases.filter(c => c.state === 'assigned' && c.consent) : data.cases
  const chosen = conversationCases.find(c => c.id === selected) ?? (messages && conversationCases.length === 1 ? conversationCases[0] : undefined)
  return <section className={`panel workspace-panel care-panel${messages ? ' care-messaging' : ''}`} aria-label={messages ? 'Sample case conversations' : 'Synthetic care coordination'}>
    <h2>{messages ? 'Case conversations' : session.account.role === 'admin' ? 'Sample doctor verification' : session.account.role === 'doctor' ? 'Doctor profile and assigned cases' : 'Choose a doctor'}</h2>
    <p>{messages ? 'Sample messages are available to the assigned patient and doctor. Use this conversation for non-urgent practice.' : 'Private synthetic cases only. Verification is fictional, not actual medical registration. Review decisions and demo delivery are fictional. Actual prescriptions, clinical execution, payments and bookings remain disabled.'}</p>
    <p>{emergencyGuidance}</p>
    {error && <p role="alert">{error}</p>}
    {session.account.role === 'doctor' && !messages && <details className="workflow-details" open={!own || own.status !== 'simulated_verified'}><summary>My doctor profile · {own?.status.replaceAll('_', ' ') ?? 'Not submitted'}</summary><DoctorForm key={own?.revision ?? 0} doctor={own} busy={busy} save={body => void perform('/doctors/profile', body)} /></details>}
    {session.account.role === 'admin' && <label>Simulated verification decision reason<input aria-label="Simulated verification decision reason" maxLength={200} value={adminReason} onChange={e => setAdminReason(e.target.value)} /></label>}
    {session.account.role === 'admin' && data.doctors.map(d => <article key={d.id}>
      <h3>{d.profile.display_name}</h3><p>{d.profile.qualifications} · {d.profile.registration} · {d.profile.specialties.join(', ')} · {d.profile.languages.join(', ')} · {d.status.replaceAll('_', ' ')}</p>
      <p>{d.verification_label}</p>
      {(['simulated_verified', 'rejected', 'suspended'] as const).map(decision => <button key={decision} type="button" disabled={busy || !adminReason.trim()} onClick={() => void perform('/doctors/verify', { doctor_id: d.id, expected_revision: d.verification_revision, decision, reason: adminReason.trim() })}>{decision === 'simulated_verified' ? 'Mark fictionally verified' : decision === 'rejected' ? 'Reject fictional onboarding' : 'Suspend fictional doctor'}: {d.profile.display_name}</button>)}
    </article>)}
    {session.account.role === 'patient' && <>
      {!data.doctors.some(d => d.status === 'simulated_verified') && <p>No doctors available yet.</p>}
      {session.retained_sources_enabled ? <p>{messages ? 'Reconfirm sharing after sign-in while your assigned doctor is signed in.' : 'Share a consented intake packet in Chat. Choose and explicitly confirm your fictional doctor for the exact offered case. A fresh login requires reconfirmation before review or delivery.'}</p> : <><p>Your synthetic receiving ID: <code>{data.actor_id}</code></p><p>Application profile: {data.profile_id}. Share the receiving ID only with the fictional submitting doctor.</p></>}
      <label>{messages ? 'Conversation' : 'Offered case'}<select aria-label="Offered synthetic case" value={chosen?.id ?? selected} onChange={e => { setSelected(e.target.value); setOpen(null) }}><option value="">Choose a case</option>{conversationCases.map(c => <option key={c.id} value={c.id}>{c.id.slice(0, 8)} · {messages ? data.doctors.find(doctor => doctor.id === c.doctor_id)?.profile.display_name ?? 'Assigned doctor' : c.state}</option>)}</select></label>
      {messages && chosen && <button className="button secondary" type="button" disabled={busy} onClick={() => void perform(`/cases/${chosen.id}/reconfirm`, {
        operation_id: crypto.randomUUID(), expected_revision: chosen.revision, confirmed: true,
      })}>Reconfirm sharing for this conversation</button>}
      {chosen && !messages && <PatientChoice key={`${chosen.id}:${chosen.revision}:${data.doctors.map(d => d.verification_revision).join(',')}`} value={chosen} state={data} session={session} busy={busy} perform={perform} />}
      {chosen?.state === 'assigned' && <CaseReviewView key={`${chosen.id}:${chosen.revision}`} value={chosen} session={session} messages={messages} emergency={() => { setOpen(null); setUrgent(true) }} />}
      {!data.cases.length && <p>No case offered yet. The submitting doctor must offer an exact awaiting-review synthetic draft to your receiving ID.</p>}
    </>}
    {session.account.role === 'doctor' && <section className={messages ? 'case-conversation-list' : undefined} aria-label="Assigned synthetic cases"><h3>{messages ? 'Assigned conversations' : 'Case queue'}</h3>
      {!data.cases.length && <p>No assigned cases or source offers.</p>}
      {data.cases.map(c => <article key={c.id}>{!messages && <p>Case {c.id} · {c.state} · assignment revision {c.revision} · draft version {c.target.version}</p>}
        {c.doctor_id === data.actor_id && c.state === 'assigned' ? <button type="button" aria-pressed={messages ? open?.id === c.id : undefined} className="button secondary" onClick={() => setOpen(c)}>{messages ? 'Case' : 'Open assigned synthetic case'} {c.id.slice(0, 8)}</button> : <p>Source-offer metadata only. Clinical case access requires explicit assignment to you.</p>}
        {!messages && session.monitoring_enabled && c.doctor_id === data.actor_id && c.state === 'assigned' && <DoctorMonitoring session={session} value={c} />}
      </article>)}
    </section>}
    {open && <button type="button" className="button secondary" onClick={() => setOpen(null)}>Close assigned case review</button>}
    {open && <CaseReviewView key={`review-${open.id}:${open.revision}`} value={open} session={session} messages={messages} emergency={() => { setOpen(null); setUrgent(true) }} />}
  </section>
}

function DoctorForm({ doctor, busy, save }: { doctor?: CareDoctor; busy: boolean; save: (body: object) => void }) {
  const p = doctor?.profile
  const [name, setName] = useState(p?.display_name ?? 'SYNTHETIC Doctor'), [qualification, setQualification] = useState(p?.qualifications ?? 'SYNTHETIC degree'), [registration, setRegistration] = useState(p?.registration ?? 'SYNTHETIC-DEMO')
  const [specialty, setSpecialty] = useState(p?.specialties[0] ?? 'general_medicine'), [languages, setLanguages] = useState(p?.languages.join(',') ?? 'en,hi'), [fee, setFee] = useState(p?.fee_inr ?? 0), [location, setLocation] = useState(p?.location ?? 'SYNTHETIC DemoCity')
  const [available, setAvailable] = useState(false)
  const [until, setUntil] = useState(() => new Date(Date.now() + 3600_000 - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 16))
  return <form className="form-stack" onSubmit={e => { e.preventDefault(); save({ expected_revision: doctor?.revision ?? 0, synthetic: true, display_name: name, qualifications: qualification, registration, specialties: [specialty], languages: languages.split(',').map(v => v.trim()), fee_inr: fee, location, available_from: available ? new Date().toISOString() : null, available_until: available ? new Date(until).toISOString() : null }) }}>
    <h3>My fictional doctor profile</h3><p>Status: {doctor?.status.replaceAll('_', ' ') ?? 'Not submitted'}. Every profile edit requires fresh simulated admin verification.</p>
    <label>Fictional doctor name<input aria-label="Fictional doctor name" value={name} onChange={e => setName(e.target.value)} required maxLength={80} /></label>
    <label>Fictional qualifications<input aria-label="Fictional qualifications" value={qualification} onChange={e => setQualification(e.target.value)} required /></label>
    <label>Fictional registration<input aria-label="Fictional registration" value={registration} onChange={e => setRegistration(e.target.value)} required /></label>
    <label>Declared specialty<select aria-label="Declared specialty" value={specialty} onChange={e => setSpecialty(e.target.value)}>{['general_medicine', 'dermatology', 'paediatrics', 'orthopaedics'].map(s => <option key={s}>{s}</option>)}</select></label>
    <label>Declared languages (en,hi,ta,te,bn,mr)<input aria-label="Declared languages" value={languages} onChange={e => setLanguages(e.target.value)} required /></label>
    <label>Fictional location<input aria-label="Fictional location" value={location} onChange={e => setLocation(e.target.value)} required /></label>
    <label>Declared fee INR (no payment)<input aria-label="Declared fee INR" type="number" min={0} max={100000} value={fee} onChange={e => setFee(Number(e.target.value))} required /></label>
    <label><input aria-label="Declare availability now" type="checkbox" checked={available} onChange={e => setAvailable(e.target.checked)} /> I explicitly declare availability from now until the time below. Unchecked means unknown.</label>
    <label>Availability until<input aria-label="Availability until" type="datetime-local" value={until} onChange={e => setUntil(e.target.value)} disabled={!available} required={available} /></label>
    <button type="submit" className="button secondary" disabled={busy}>Save fictional doctor profile</button>
  </form>
}

function PatientChoice({ value, state, session, busy, perform }: { value: CareCase; state: CareState; session: Session; busy: boolean; perform: (path: string, body: object) => Promise<void> }) {
  const [specialty, setSpecialty] = useState('general_medicine'), [language, setLanguage] = useState('en'), [fee, setFee] = useState(500), [preferred, setPreferred] = useState(''), [location, setLocation] = useState('')
  const [matches, setMatches] = useState<CareMatches | null>(null), [doctor, setDoctor] = useState(''), [consent, setConsent] = useState(false), [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  const preferences = { specialty, language, max_fee_inr: fee, preferred_doctor: preferred || null, location: location || null }
  function changed() { setMatches(null); setConsent(false); setDoctor('') }
  async function find() {
    const controller = new AbortController(); active.current = controller; changed(); setError('')
    try {
      const result = await careRequest<CareMatches>(session, `/cases/${value.id}/matches`, controller.signal, { profile_id: state.profile_id, expected_revision: value.revision, preferences })
      if (!Array.isArray(result.eligible) || !Array.isArray(result.excluded) || result.confirmation_required !== true) throw new ApiError(502)
      if (!controller.signal.aborted) setMatches(result)
    } catch { if (!controller.signal.aborted) setError('Sources or eligibility changed. Refresh and reselect; no assignment was made.') }
    finally { if (active.current === controller) active.current = null }
  }
  const choice = matches?.eligible.find(d => d.id === doctor)
  return <section aria-label="Patient doctor selection"><p>Case {value.id} · {value.state}. Your application profile {value.patient_profile}; separate fictional source scenario {value.source_profile}. Exact draft version {value.target.version}. No clinical draft is delivered to you.</p>
    {['offered', 'assigned'].includes(value.state) && <>
      <label>Your requested specialty<select aria-label="Requested specialty" value={specialty} onChange={e => { setSpecialty(e.target.value); changed() }}>{['general_medicine', 'dermatology', 'paediatrics', 'orthopaedics'].map(v => <option key={v}>{v}</option>)}</select></label>
      <label>Your requested language<select aria-label="Requested language" value={language} onChange={e => { setLanguage(e.target.value); changed() }}>{['en', 'hi', 'ta', 'te', 'bn', 'mr'].map(v => <option key={v}>{v}</option>)}</select></label>
      <label>Maximum fee INR<input aria-label="Maximum fee INR" type="number" min={0} value={fee} onChange={e => { setFee(Number(e.target.value)); changed() }} /></label>
      <label>Preferred fictional doctor<select aria-label="Preferred fictional doctor" value={preferred} onChange={e => { setPreferred(e.target.value); changed() }}><option value="">No preference</option>{state.doctors.map(d => <option key={d.id} value={d.id}>{d.profile.display_name}</option>)}</select></label>
      <label>Preferred fictional location (optional)<input aria-label="Preferred fictional location" value={location} onChange={e => { setLocation(e.target.value); changed() }} /></label>
      <button type="button" className="button secondary" disabled={busy} onClick={() => void find()}>Find eligible fictional doctors</button>
      {error && <p role="alert">{error}</p>}
      {matches && <><p>{matches.specialty_basis}</p>{!matches.eligible.length && <p>No eligible doctor matches. Unknown availability is not invented.</p>}
        {matches.eligible.map(d => <label key={d.id}><input type="radio" name={`doctor-${value.id}`} value={d.id} checked={doctor === d.id} onChange={() => { setDoctor(d.id); setConsent(false) }} />{d.profile.display_name} · INR {d.profile.fee_inr} · {d.reasons.join('; ')}</label>)}
        <details><summary>Excluded alternatives and reasons</summary>{matches.excluded.map(d => <p key={d.doctor_id}>{d.doctor_id}: {d.reasons.join('; ')}</p>)}</details>
        <label><input aria-label="Consent to exact synthetic case assignment" type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} disabled={!choice} /> I explicitly choose this doctor and consent to sharing only this exact synthetic case, draft/source versions and profile for assignment. No blanket record access or clinical release.</label>
        <button type="button" className="button primary" disabled={busy || !consent || !choice} onClick={() => { if (choice) void perform(`/cases/${value.id}/assign`, { operation_id: crypto.randomUUID(), profile_id: state.profile_id, expected_revision: value.revision, preferences, doctor_id: choice.id, doctor_revision: choice.revision, verification_revision: choice.verification_revision, target: value.target, confirmed: true, consent_scope: 'synthetic_case_assignment' }) }}>Confirm chosen doctor assignment</button>
      </>}
      {(['withdrawn', 'cancelled'] as const).map(action => <button key={action} type="button" className="button secondary" disabled={busy} onClick={() => void perform(`/cases/${value.id}/end`, { operation_id: crypto.randomUUID(), profile_id: state.profile_id, expected_revision: value.revision, action })}>{action === 'withdrawn' ? 'Withdraw case-sharing consent' : 'Cancel synthetic case'}</button>)}
    </>}
  </section>
}
