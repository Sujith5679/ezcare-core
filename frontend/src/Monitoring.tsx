import { useEffect, useRef, useState } from 'react'
import { SavedCheckins } from './features/care/SavedCheckins'
import { careRequest, monitoringRequest, sessionDenied } from './api/client'
import type { CareCase, Session, SessionDenied } from './api/client'
import { monitoringLabel, monitoringList, monitoringQuestions, validMonitoring } from './api/monitoring'
import type { AppointmentReference, MonitoringList, MonitoringView, Question, Schedule } from './api/monitoring'
import { emergencyGuidance, localEmergency } from './safety'
import { ProgressSummary, RecoveryView } from './RecoveryView'
import type { ProgressReport } from './api/monitoring'

function atTime(epoch: number, zone: string) { return new Date(epoch * 1000).toLocaleString('en-IN', { timeZone: zone }) + ' ' + zone }

export function DoctorMonitoring({ session, value }: { session: Session; value: CareCase }) {
  const [frequency, setFrequency] = useState(1), [duration, setDuration] = useState(1), [zone, setZone] = useState<Schedule['timezone']>('Asia/Kolkata')
  const [start, setStart] = useState(() => new Date(Date.now() + 330 * 60000 + 60000).toISOString().slice(0, 16))
  const [questions, setQuestions] = useState<Question[]>([...monitoringQuestions]), [medication, setMedication] = useState(false), [appointment, setAppointment] = useState(false), [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState(false), [message, setMessage] = useState('')
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])
  async function submit() {
    if (busy || !confirmed) return
    const c = new AbortController(); controller.current = c; setBusy(true); setMessage('')
    try {
      const target = await careRequest<object>(session, `/cases/${value.id}/demo-prescription/monitoring-target`, c.signal)
      const result = await monitoringRequest<MonitoringView>(session, '', c.signal, { operation_id: crypto.randomUUID(), case_id: value.id, target, confirmed: true, schedule: { starts_at: `${start}:00${zone === 'UTC' ? 'Z' : '+05:30'}`, timezone: zone, frequency_minutes: frequency, duration_minutes: duration, response_window_minutes: 60, questions, reminder_kinds: ['followup', ...(medication ? ['medication'] : []), ...(appointment ? ['appointment'] : [])] } })
      if (!validMonitoring(result)) throw new Error('Invalid monitoring contract')
      if (!c.signal.aborted) { setMessage('Fictional plan proposed. Patient consent is required before any reminder.'); setConfirmed(false); window.dispatchEvent(new Event('ezcare:monitoring-changed')) }
    } catch { if (!c.signal.aborted) setMessage('Plan was not confirmed. Refresh plans and source authorization before trying a new action.') }
    finally { if (controller.current === c) { controller.current = null; setBusy(false) } }
  }
  return <section data-monitoring-case={value.id} aria-label="Doctor-defined synthetic follow-up"><h3>Define a fictional follow-up plan</h3><strong>{monitoringLabel}</strong><p>Only for this exact released fictional case. This does not define real treatment or medication timing.</p>
    <form onSubmit={e => { e.preventDefault(); void submit() }}><fieldset disabled={busy} onChange={() => setConfirmed(false)}>
      <label>Schedule timezone<select aria-label="Follow-up timezone" value={zone} onChange={e => setZone(e.target.value as Schedule['timezone'])}><option>Asia/Kolkata</option><option>UTC</option></select></label>
      <label>Start in selected timezone<input aria-label="Follow-up start" type="datetime-local" value={start} onChange={e => setStart(e.target.value)} required /></label>
      <label>Frequency (minutes)<input aria-label="Follow-up frequency minutes" type="number" min="1" max="10080" value={frequency} onChange={e => setFrequency(Number(e.target.value))} required /></label>
      <label>Duration (minutes)<input aria-label="Follow-up duration minutes" type="number" min="1" max="43200" value={duration} onChange={e => setDuration(Number(e.target.value))} required /></label>
      <p>Maximum 16 occurrences. Expired authorization pauses all execution.</p>
      {monitoringQuestions.map(q => <label key={q}><input type="checkbox" checked={questions.includes(q)} onChange={e => setQuestions(e.target.checked ? [...questions, q] : questions.filter(v => v !== q))} />{q.replaceAll('_', ' ')}</label>)}
      <label><input type="checkbox" checked={medication} onChange={e => setMedication(e.target.checked)} />Fictional medication-placeholder reminders only — no medicine or regimen</label>
      <label><input type="checkbox" checked={appointment} onChange={e => setAppointment(e.target.checked)} />Ask patient to attach an exact synthetic appointment for reminders</label>
    </fieldset><label><input aria-label="Confirm fictional follow-up schedule" type="checkbox" checked={confirmed} disabled={busy} onChange={e => setConfirmed(e.target.checked)} />I explicitly define and confirm this fictional schedule and questions for the exact released case.</label>
      <button className="button secondary" disabled={busy || !confirmed || !questions.length || Math.ceil(duration / frequency) > 16}>Propose synthetic follow-up</button></form><p role="status">{message}</p>
  </section>
}

export function MonitoringPanel({ session, end }: { session: Session; end: SessionDenied }) {
  const [data, setData] = useState<MonitoringList | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false), [urgent, setUrgent] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => {
    const c = new AbortController()
    async function refresh() {
      if (active.current || document.visibilityState === 'hidden') return
      active.current = c
      setBusy(true)
      try { const v = await monitoringList(session, c.signal); if (!c.signal.aborted) { setData(v); setError('') } }
      catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) { setData(null); setError('Monitoring access or sources could not be rechecked. No reminder is delivered.') } }
      finally { if (active.current === c) { active.current = null; setBusy(false) } }
    }
    const interrupted = () => { setUrgent(true); setData(null); active.current?.abort() }
    void refresh(); const t = setInterval(() => void refresh(), 10000)
    window.addEventListener('focus', refresh); window.addEventListener('ezcare:monitoring-changed', refresh); window.addEventListener('ezcare:case-emergency', interrupted)
    return () => { c.abort(); active.current?.abort(); clearInterval(t); window.removeEventListener('focus', refresh); window.removeEventListener('ezcare:monitoring-changed', refresh); window.removeEventListener('ezcare:case-emergency', interrupted) }
  }, [session, end])
  async function perform(path: string, body: object) {
    if (active.current || urgent) return
    const c = new AbortController(); active.current = c; setBusy(true); setError('')
    try {
      const v = await monitoringRequest<MonitoringView & { interrupted?: boolean }>(session, path, c.signal, body)
      if (v.interrupted) { setUrgent(true); setData(null); return }
      if (!validMonitoring(v)) throw new Error('Invalid monitoring response')
      const next = await monitoringList(session, c.signal)
      if (!c.signal.aborted) setData(next)
    } catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) { setData(null); setError('Outcome unconfirmed. Refresh current plans; no automatic write retry.') } }
    finally { if (active.current === c) { active.current = null; setBusy(false) } }
  }
  if (urgent) return <section className="chat-urgent"><h2>Urgent help</h2><p>{emergencyGuidance}</p></section>
  return <section className="monitoring" aria-label="Synthetic follow-ups"><h2>Synthetic follow-ups and reminders</h2><strong>{monitoringLabel}</strong><p>In-app simulations only; no SMS, email or push. Missed check-ins never imply recovery. No automatic treatment changes or validated clinical assessment.</p>
    {session.retained_sources_enabled && session.account.role === 'patient' && <SavedCheckins session={session} end={end} />}
    {error && <p role="alert">{error}</p>}{!data ? <p>Checking monitoring authorization…</p> : <>{data.authorization_unavailable && <p>Some plans are paused or unavailable because current authorization could not be established.</p>}{!data.plans.length && <p>No authorized follow-up plans. The assigned doctor must define a plan for an exact released fictional case.</p>}{data.plans.map(v => <FollowupPlan key={v.plan.id} session={session} end={end} value={v} busy={busy} perform={perform} emergency={text => { setUrgent(true); setData(null); void monitoringRequest(session, '/emergency', AbortSignal.timeout(2000), { message: text }).catch(() => {}); window.dispatchEvent(new CustomEvent('ezcare:case-emergency', { detail: text })) }} />)}</>}
  </section>
}

function FollowupPlan({ value: v, session, end, busy, perform, emergency }: { value: MonitoringView; session: Session; end: SessionDenied; busy: boolean; perform: (path: string, body: object) => Promise<void>; emergency: (text: string) => void }) {
  const [consent, setConsent] = useState(false), [notify, setNotify] = useState(false), [targets, setTargets] = useState<AppointmentReference[]>([]), [selected, setSelected] = useState('')
  const patient = session.account.role === 'patient', p = v.plan
  useEffect(() => {
    if (!patient || !p.schedule.reminder_kinds.includes('appointment') || p.consented) return
    const c = new AbortController()
    void monitoringRequest<{targets: AppointmentReference[]}>(session, '/appointment-targets', c.signal).then(v => { if (!c.signal.aborted) setTargets(v.targets) }).catch(() => {})
    return () => c.abort()
  }, [patient, p.consented, p.schedule.reminder_kinds, session])
  const base = { expected_revision: p.revision, plan_sha256: p.plan_sha256, confirmed: true }
  function decide(action: string, extra: object = {}) { void perform(`/${p.id}/decision`, { ...base, operation_id: crypto.randomUUID(), action, ...extra }) }
  const terminal = ['completed','cancelled','expired'].includes(p.state)
  const progress = (v as MonitoringView & { progress?: ProgressReport }).progress
  return <article><h3>Plan {p.id.slice(0,8)} · {p.state} · revision {p.revision}</h3><p>Case {p.case_id.slice(0,8)} · Profile {p.profile_id} · Consent revision {p.consent_revision}</p><p>Doctor-defined every {p.schedule.frequency_minutes} minutes for {p.schedule.duration_minutes} minutes, starting {p.schedule.starts_at} ({p.schedule.timezone}).</p><p>Questions: {p.schedule.questions.map(q => p.question_labels[q]).join(' ')}</p><p>Exact plan hash: <code>{p.plan_sha256}</code></p>{p.reason && <p>Status reason: {p.reason.replaceAll('_',' ')}</p>}
    {patient && !p.consented && !terminal && <><label><input type="checkbox" checked={notify} onChange={e => { setNotify(e.target.checked); setConsent(false) }} />Allow simulated in-app reminders (no external notifications)</label>{p.schedule.reminder_kinds.includes('appointment') && <label>Attach an authorized fictional appointment<select aria-label="Follow-up appointment reference" value={selected} onChange={e => { setSelected(e.target.value); setConsent(false) }}><option value="">Choose an exact appointment</option>{targets.map(t => <option key={t.appointment.id} value={t.appointment.id}>{t.appointment.provider_name} · {t.appointment.slot} · revision {t.appointment.revision}</option>)}</select></label>}
      <label><input aria-label="Consent to exact follow-up plan" type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} />I consent to this exact fictional schedule, questions, selected appointment, synthetic check-in storage/retrieval, reported-progress summaries and simulated review alerts for my assigned doctor, for this case and session.</label>
      <button className="button primary" disabled={busy || !consent || p.schedule.reminder_kinds.includes('appointment') && !selected} onClick={() => decide('consent', { in_app_reminders: notify, appointment_target: targets.find(t => t.appointment.id === selected) ?? null })}>Consent to synthetic follow-up</button></>}
    {p.consented && !terminal && <><button className="button secondary" disabled={busy} onClick={() => decide(p.state === 'paused' ? 'resume' : 'pause')}>{p.state === 'paused' ? 'Resume synthetic plan' : 'Pause synthetic plan'}</button><button className="button secondary" disabled={busy} onClick={() => decide('cancel')}>Cancel synthetic plan</button>{patient ? <button className="button secondary" disabled={busy} onClick={() => decide('preferences', { in_app_reminders: !p.in_app_reminders })}>{p.in_app_reminders ? 'Disable in-app reminders' : 'Enable in-app reminders'}</button> : <button className="button secondary" disabled={busy} onClick={() => decide('complete')}>Complete synthetic plan</button>}</>}
    {patient && p.consented && <button className="button secondary" disabled={busy} onClick={() => decide('revoke')}>Revoke follow-up consent and erase check-ins</button>}
    <ul>{v.jobs.map(j => <li key={j.id}>{atTime(j.due_at,p.schedule.timezone)} · {j.state}{v.reminders.includes(j.id) && <p role="status">SIMULATED REMINDER: {p.schedule.reminder_kinds.map(k => k === 'medication' ? 'fictional medication placeholder (no medicine or regimen)' : k === 'appointment' ? 'authorized fictional appointment' : 'synthetic follow-up').join('; ')}. Please complete this fictional check-in.</p>}{patient && ['delivered','suppressed'].includes(j.state) && !terminal && p.state !== 'paused' && <CheckInForm questions={p.question_labels} selected={p.schedule.questions} disabled={busy} send={(status, answers) => { const text = Object.values(answers).join(' '); if (localEmergency(text).urgent) { emergency(text); return } void perform(`/${p.id}/checkins`, { operation_id: crypto.randomUUID(), expected_revision: p.revision, job_id: j.id, status, answers, synthetic: true }) }} />}</li>)}</ul>
    {progress && <ProgressSummary value={progress} />}
    {session.account.role === 'doctor' && p.consented && <RecoveryView session={session} planId={p.id} caseId={p.case_id} end={end} />}
    {v.observations.map(o => <p key={o.id}>Synthetic check-in {o.status} · {o.recorded_at} · patient reported, unverified · plan revision {o.source_revision}: {JSON.stringify(o.answers)}</p>)}<p>{v.notice}</p>
  </article>
}

export function CheckInForm({ questions, selected, disabled, send }: { questions: Record<Question,string>; selected: Question[]; disabled: boolean; send: (status: 'completed'|'declined', answers: Partial<Record<Question,string>>) => void }) {
  const [answers, setAnswers] = useState<Partial<Record<Question,string>>>({}), [synthetic, setSynthetic] = useState(false)
  return <form aria-label="Synthetic patient check-in" onSubmit={e => { e.preventDefault(); send('completed', answers) }}><fieldset disabled={disabled}>{selected.map(q => <label key={q}>{questions[q]}<textarea aria-label={`Check-in ${q}`} maxLength={300} rows={2} value={answers[q] ?? ''} onChange={e => setAnswers({ ...answers, [q]: e.target.value })} required /></label>)}<label><input aria-label="Confirm synthetic check-in" type="checkbox" checked={synthetic} onChange={e => setSynthetic(e.target.checked)} />These are fictional patient-reported observations, not real clinical data.</label><button className="button primary" disabled={!synthetic || selected.some(q => !answers[q]?.trim())}>Submit synthetic check-in</button><button className="button secondary" type="button" disabled={!synthetic} onClick={() => send('declined', {})}>Decline synthetic check-in</button></fieldset></form>
}
