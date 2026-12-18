import { useEffect, useRef, useState } from 'react'
import { ApiError, monitoringRequest, sessionDenied } from './api/client'
import type { Session, SessionDenied } from './api/client'
import { validRecoveryReview } from './api/monitoring'
import type { ProgressReport, RecoveryReview } from './api/monitoring'

export function ProgressSummary({ value }: { value: ProgressReport }) {
  return <section aria-label="Reported monitoring progress"><h4>Reported progress: {value.reported_status.replaceAll('_',' ')}</h4><p>{value.uncertainty}</p><p>Completed reports: {value.counts.completed} · Declined: {value.counts.declined} · Missed: {value.counts.missed}. Clinical recovery: unknown.</p>
    <details><summary>Longitudinal check-in history</summary>{value.timeline.map(t => <article key={t.observation_id}><p>{t.recorded_at} · {t.status} · {t.reported_trend.replaceAll('_',' ')}</p><p>{t.uncertainty}</p>{t.reports.map(r => <p key={r.field}>{r.field.replaceAll('_',' ')}: {r.wording} · {r.origin.replaceAll('_',' ')}, unverified · {r.source_reference}</p>)}</article>)}</details>
  </section>
}

export function RecoveryView({ session, planId, caseId, end }: { session: Session; planId: string; caseId: string; end: SessionDenied }) {
  const [data, setData] = useState<RecoveryReview | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false), [ack, setAck] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => {
    if (session.account.role !== 'doctor') return
    const c = new AbortController()
    async function refresh() {
      if (active.current || document.visibilityState === 'hidden') return
      active.current = c; setBusy(true)
      try { const v = await monitoringRequest<RecoveryReview>(session, `/${planId}/review`, c.signal); if (!validRecoveryReview(v)) throw new Error(); if (!c.signal.aborted) { setData(v); setError(''); setAck('') } }
      catch (e) { if (!c.signal.aborted) { setData(null); if (e instanceof ApiError && e.status === 401) sessionDenied(e,end); else setError('Private monitoring review is unavailable or its source changed.') } }
      finally { if (active.current === c) { active.current = null; setBusy(false) } }
    }
    void refresh(); const timer = setInterval(() => void refresh(),15000)
    window.addEventListener('focus',refresh)
    return () => { c.abort(); active.current?.abort(); clearInterval(timer); window.removeEventListener('focus',refresh) }
  },[session,planId,end])
  async function act(id: string, revision: number, state: string) {
    if (!data || active.current || session.account.role !== 'doctor') return
    const c = new AbortController(); active.current = c; setBusy(true); setAck('')
    try { const v = await monitoringRequest<RecoveryReview>(session,`/${planId}/alerts`,c.signal,{ operation_id: crypto.randomUUID(), alert_id:id, expected_revision:revision, source_sha256:data.source_sha256, state, confirmed:true }); if (!validRecoveryReview(v)) throw new Error(); if (!c.signal.aborted) setData(v) }
    catch(e) { if (!c.signal.aborted) { setData(null); if (e instanceof ApiError && e.status === 401) sessionDenied(e,end); else setError('Alert action was not confirmed. Recheck current sources/revision; no automatic retry.') } }
    finally { if(active.current === c) {active.current=null;setBusy(false)} }
  }
  if (session.account.role !== 'doctor') return null
  return <section className="recovery-review" aria-label="Private simulated monitoring review"><h4>DOCTOR ONLY — synthetic monitoring review</h4><p>Deterministic prototype rules, not validated clinical conclusions. No diagnosis or treatment change. All alerts are simulated in-app.</p>{error && <p role="alert">{error}</p>}{!data ? <p>Rechecking private case sources…</p> : <>{!data.alerts.length && <p>No rule-generated alerts. This does not establish safety or recovery.</p>}{data.alerts.map(a => <article key={a.id}><h5>SIMULATED DOCTOR ALERT · {a.kind.replaceAll('_',' ')} · {a.state.replaceAll('_',' ')} · revision {a.revision}</h5><p>{a.finding.reason}</p><p>{a.finding.uncertainty}</p><ul>{a.finding.support.map((s,i) => <li key={i}>{s.recorded_at ?? (s.due_at ? new Date(s.due_at*1000).toISOString() : 'Timestamp unknown')} · {s.wording ?? 'Scheduled check-in missed; patient status unknown'} · {s.source_reference}</li>)}</ul>{a.state !== 'resolved' && <><label><input type="checkbox" checked={ack===a.id} disabled={busy} onChange={e=>setAck(e.target.checked?a.id:'')} />I reviewed this exact synthetic alert and supporting sources.</label><button className="button secondary" disabled={busy || ack!==a.id} onClick={()=>void act(a.id,a.revision,a.state==='pending'?'acknowledged':a.state==='acknowledged'?'under_review':'resolved')}>{a.state==='pending'?'Acknowledge simulated alert':a.state==='acknowledged'?'Mark alert under review':'Resolve reviewed simulated alert'}</button></>}</article>)}
    <button className="button secondary" disabled={busy} onClick={()=>window.dispatchEvent(new CustomEvent('ezcare:monitoring-case-handoff',{detail:{caseId,kind:'followup'}}))}>Prepare additional synthetic check-in request</button><button className="button secondary" disabled={busy} onClick={()=>window.dispatchEvent(new CustomEvent('ezcare:monitoring-case-handoff',{detail:{caseId,kind:'consultation'}}))}>Open existing consultation controls</button><p>Additional check-ins use a fresh doctor-confirmed plan and patient consent. Consultation uses the existing exact-version case workflow.</p></>}
  </section>
}
