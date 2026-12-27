import { useEffect, useRef, useState } from 'react'
import { careRequest, caseReviewRequest, demoDeliveryRequest } from './api/client'
import type { CareCase, ReviewSelection, ReviewState, Session } from './api/client'
import type { ReportReview } from './api/client'
import { emergencyGuidance, localEmergency } from './safety'
import { DemoPrescriptionView } from './DemoPrescriptionView'

export function CaseReviewView({ value: caseValue, session, emergency, messages = false }: { value: CareCase; session: Session; emergency: () => void; messages?: boolean }) {
  const [state, setState] = useState<ReviewState | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const [ack, setAck] = useState(false), [question, setQuestion] = useState('duration'), [chat, setChat] = useState(session.account.role === 'doctor' ? 'doctor_hello' : 'patient_hello'), [warning, setWarning] = useState('')
  const [releaseAck, setReleaseAck] = useState(false)
  const [note, setNote] = useState(''), [search, setSearch] = useState('')
  const [report, setReport] = useState<{ message: string; value: ReportReview['confirmed_findings'] } | null>(null)
  const [selection, setSelection] = useState<ReviewSelection>({ differentials: ['pattern_alpha', 'pattern_beta'], include_investigation: true, include_mock_treatment: true, note: 'fixture_reviewed' })
  const active = useRef<AbortController | null>(null), latest = useRef('')
  const doctor = session.account.role === 'doctor'
  function accept(next: ReviewState) {
    setState(next); setError('')
    if (next.emergency) setReport(null)
    const stamp = `${next.sequence}:${next.current_revision?.content_sha256}:${next.demo_delivery?.artifact_sha256}:${next.demo_delivery?.revision}`
    if (latest.current !== stamp) { setAck(false); setReleaseAck(false); if (next.current_revision) setSelection(next.current_revision.content.selection) }
    latest.current = stamp
    if (next.emergency) emergency()
  }
  useEffect(() => {
    let closed = false, visible = true
    async function refresh() {
      if (active.current || closed || !visible) return
      const controller = new AbortController(); active.current = controller
      try {
        const next = await caseReviewRequest(session, caseValue.id, controller.signal)
        if (!closed && !controller.signal.aborted) accept(next)
      } catch { if (!closed && !controller.signal.aborted) { setState(null); setError('Review access or sources changed. Refresh the case before continuing.') } }
      finally { if (active.current === controller) active.current = null }
    }
    function hide() { visible = false; active.current?.abort(); active.current = null; setState(null); setReport(null); setBusy(false); setAck(false); setReleaseAck(false) }
    function focus() { visible = true; void refresh() }
    function visibility() { if (document.visibilityState === 'hidden') hide(); else focus() }
    function blur() { if (!messages) hide() }
    visibility(); const timer = setInterval(() => void refresh(), messages ? 3500 : 10000)
    const expiry = setTimeout(hide, Math.max(0, new Date(caseValue.access_expires).getTime() - Date.now()))
    window.addEventListener('focus', focus); window.addEventListener('blur', blur); window.addEventListener('pagehide', hide); document.addEventListener('visibilitychange', visibility)
    return () => { closed = true; active.current?.abort(); active.current = null; clearInterval(timer); clearTimeout(expiry); window.removeEventListener('focus', focus); window.removeEventListener('blur', blur); window.removeEventListener('pagehide', hide); document.removeEventListener('visibilitychange', visibility) }
    // The case/identity define this scoped view; poll responses update the local revision.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [caseValue.id, caseValue.revision, session, messages])
  async function act(action: string, extra: object = {}) {
    if (!state || active.current || state.emergency) return
    const controller = new AbortController(); active.current = controller; setBusy(true); setError('')
    const body = { assignment_revision: caseValue.revision, expected_sequence: state.sequence, operation_id: crypto.randomUUID(), action, ...(doctor ? { revision_id: state.current_revision!.id, content_sha256: state.current_revision!.content_sha256, context_reviewed: ack } : {}), ...extra }
    try {
      const next = await caseReviewRequest(session, caseValue.id, controller.signal, doctor ? '/doctor' : '/patient', body)
      if (!controller.signal.aborted) accept(next)
    } catch { if (!controller.signal.aborted) { setState(null); setError('Decision not confirmed: the exact version, context or allowed state changed. Reopen the case. No clinical release occurred.') } }
    finally { if (active.current === controller) { active.current = null; setBusy(false) } }
  }
  async function send() {
    if (!state || busy || state.emergency || state.consultation !== 'active') return
    active.current?.abort()
    const body = { assignment_revision: caseValue.revision, expected_sequence: state.sequence, operation_id: crypto.randomUUID(), synthetic: true, ...(session.test_workflows ? { note: note.trim() } : { code: chat }) }
    const controller = new AbortController(); active.current = controller; setBusy(true)
    try {
      await careRequest(session, `/cases/${caseValue.id}/consultation/messages`, controller.signal, body)
      const next = await caseReviewRequest(session, caseValue.id, controller.signal)
      if (!controller.signal.aborted) { accept(next); setNote('') }
    } catch { if (!controller.signal.aborted) { setError('Message was not confirmed. Wait for the current conversation to refresh before retrying.') } }
    finally { if (active.current === controller) { active.current = null; setBusy(false) } }
  }
  async function conversation(action: 'read' | 'share' | 'report', target: string | number) {
    if (!state || busy || state.emergency || !session.test_workflows) return
    active.current?.abort()
    const controller = new AbortController(); active.current = controller; setBusy(true); setError('')
    const path = `/cases/${caseValue.id}/consultation`
    const scope = { assignment_revision: caseValue.revision }
    try {
      if (action === 'report') {
        const value = await careRequest<{ synthetic: boolean; confirmed_findings: ReportReview['confirmed_findings'] }>(session, `${path}/reports/${encodeURIComponent(String(target))}`, controller.signal)
        if (value.synthetic !== true || !Array.isArray(value.confirmed_findings)) throw new Error('Invalid report response')
        if (!controller.signal.aborted) setReport({ message: String(target), value: value.confirmed_findings })
      } else {
        const body = action === 'read' ? { ...scope, sequence: target } : {
          ...scope, report_index: target, confirmed: true, expected_sequence: state.sequence, operation_id: crypto.randomUUID(),
        }
        await careRequest(session, `${path}/${action === 'read' ? 'read' : 'reports'}`, controller.signal, body)
        const next = await caseReviewRequest(session, caseValue.id, controller.signal)
        if (!controller.signal.aborted) accept(next)
      }
    } catch { if (!controller.signal.aborted) { setReport(null); setError('Conversation access or report sharing could not be confirmed.') } }
    finally { if (active.current === controller) { active.current = null; setBusy(false) } }
  }
  async function deliver(action: 'prepare' | 'release' | 'acknowledge') {
    if (!state || active.current || state.emergency) return
    const d = state.demo_delivery
    if (!d) return
    const controller = new AbortController(); active.current = controller; setBusy(true); setError('')
    const body = action === 'prepare' ? { assignment_revision: caseValue.revision, expected_review_sequence: state.sequence, review_revision_id: state.current_revision!.id, review_content_sha256: state.current_revision!.content_sha256, operation_id: crypto.randomUUID() } : { assignment_revision: caseValue.revision, prescription_id: d.prescription!.prescription_id, artifact_sha256: d.artifact_sha256, expected_revision: d.revision, operation_id: crypto.randomUUID(), confirmed: action === 'release' ? releaseAck : true, ...(action === 'release' ? { approval_sha256: d.approval_sha256 } : {}) }
    try {
      const next = await demoDeliveryRequest(session, caseValue.id, controller.signal, action, body)
      if (!controller.signal.aborted) accept({ ...state, demo_delivery: next })
    } catch { if (!controller.signal.aborted) { setState(null); setError('Demo delivery was not confirmed. Reopen the case to check its current approval and release status before retrying.') } }
    finally { if (active.current === controller) { active.current = null; setBusy(false) } }
  }
  function reportEmergency() {
    if (!localEmergency(warning).urgent || !state) { setError('This control accepts a synthetic emergency warning. Use the fixture messages for consultation.'); return }
    void careRequest(session, `/cases/${caseValue.id}/consultation/messages`, AbortSignal.timeout(2000), { assignment_revision: caseValue.revision, expected_sequence: state.sequence, operation_id: crypto.randomUUID(), synthetic: true, text: warning }).catch(() => {})
    active.current?.abort(); setState(null); emergency()
  }
  const revision = state?.current_revision
  const source = revision?.content.source_draft
  const safe = !!state && !busy && !state.emergency && state.review_state !== 'rejected'
  return <section className={doctor ? 'case-review clinical-draft' : 'case-review'} aria-label="Fictional case review and consultation">
    <h3>{messages ? 'Private case conversation' : doctor ? 'Fictional doctor review' : 'Fictional case status and consultation'}</h3>
    <p>All decisions and messages are synthetic. Actual prescriptions and clinical execution remain disabled.</p>
    {error && <p role="alert">{error}</p>}
    {!state && !error && <p>Checking current assignment, source and consent…</p>}
    {state && <>
      <p>Fictional review status: {state.review_state.replaceAll('_', ' ')} · Consultation: {state.consultation} · Context revision {state.context_revision} · Event {state.sequence}</p>
      {!messages && state.demo_delivery && <DemoPrescriptionView value={state.demo_delivery} doctor={doctor} eligible={state.review_state === 'simulated_approved' && !!state.current_revision?.content.selection.include_mock_treatment} busy={busy} confirmed={releaseAck} setConfirmed={setReleaseAck} act={action => void deliver(action)} />}
      {!messages && doctor && revision && source && <>
        <h4>Immutable review content revision {revision.revision}</h4><p>Content SHA-256: {revision.content_sha256}</p>
        <details><summary>Authorized source case context and provenance</summary><dl>{source.clinical_case_summary?.map((f, i) => <div key={i}><dt>{f.label.replaceAll('_', ' ')}</dt><dd>{f.value ?? 'Unknown'} · {f.origin} · {f.verification}. {f.uncertainty.join(' ')} <small>{f.source_ref}</small></dd></div>)}</dl>
          <h4>Allergies and medication considerations</h4>{source.allergies_and_medications?.map((f, i) => <p key={i}>{f.label}: {f.value ?? 'Unknown'} · {f.origin} · {f.verification}. {f.uncertainty.join(' ')}</p>)}
          <h4>Source intake assertions and corrections</h4>{source.intake_observations?.map((o, i) => <p key={i}>{o.value} · {o.assertion} · {o.superseded ? 'Superseded' : 'Unverified extract'} · turn {o.source_turn}, characters {o.start}–{o.end}</p>)}
        </details>
        <h4>Safety flags and uncertainty</h4>{source.triage && <p>Synthetic urgency: {source.triage.urgency.replaceAll('_', ' ')}. {source.triage.message}</p>}
        <ul>{source.safety_flags?.map((text, i) => <li key={i}>{text}</li>)}{source.uncertainty?.map((text, i) => <li key={i}>{text}</li>)}</ul><p>Missing: {source.missing_information?.join(', ') || 'No tracked fixture field missing; clinical completeness is unassessed.'}</p>
        <details><summary>Supporting/conflicting evidence, citations and source bindings</summary>{source.supporting_evidence?.map((e, i) => <p key={`support-${i}`}>{e.text} · {e.origin} · {e.source_ref}</p>)}{source.conflicting_evidence?.map((e, i) => <p key={`conflict-${i}`}>{e.text} · {e.origin} · {e.uncertainty.join(' ')} · {e.source_ref}</p>)}
          {source.grounded_evidence?.citations.map(c => <p key={c.id}>{c.id}: {c.citation.publisher} · {c.citation.span.document}, {c.citation.span.version}, section {c.citation.span.section} · {c.citation.license}. {c.citation.attribution}</p>)}<pre>{JSON.stringify(source.sources, null, 2)}</pre>
        </details>
        <p>{revision.content.modification_label}</p>
        {source.differential_considerations.filter(p => revision.content.selection.differentials.includes(p.id as 'pattern_alpha' | 'pattern_beta')).map(p => <p key={p.id}>{p.text} · Citation {p.citation_id}</p>)}
        {revision.content.selection.include_investigation && source.mock_investigations.map(p => <p key={p.id}>{p.text}</p>)}
        {revision.content.selection.include_mock_treatment && source.mock_treatment_proposals.map(p => <p key={p.id}>{p.text}</p>)}
        <p>Additional patient messages below are unverified reports and never silently change the source facts displayed above.</p>
        <fieldset disabled={!safe}><legend>Fictional modification choices</legend>
          <label>Differential fixture set<select aria-label="Differential fixture set" value={selection.differentials.join(',')} onChange={e => { setSelection({ ...selection, differentials: e.target.value.split(',') as ReviewSelection['differentials'] }); setAck(false) }}><option value="pattern_alpha,pattern_beta">Alpha and Beta</option><option value="pattern_alpha">Alpha only</option><option value="pattern_beta">Beta only</option></select></label>
          <label><input type="checkbox" checked={selection.include_investigation} onChange={e => { setSelection({ ...selection, include_investigation: e.target.checked }); setAck(false) }} />Retain fictional investigation placeholder</label>
          <label><input type="checkbox" checked={selection.include_mock_treatment} onChange={e => { setSelection({ ...selection, include_mock_treatment: e.target.checked }); setAck(false) }} />Retain non-actionable mock care placeholder</label>
          <label>Fictional modification note<select aria-label="Fictional modification note" value={selection.note} onChange={e => { setSelection({ ...selection, note: e.target.value as ReviewSelection['note'] }); setAck(false) }}><option value="fixture_reviewed">Fixture choices reviewed</option><option value="needs_reconciliation">Source/report differences require reconciliation</option></select></label>
        </fieldset>
        <label><input aria-label="Review exact revision and context" type="checkbox" checked={ack} onChange={e => setAck(e.target.checked)} disabled={!safe} />I reviewed this exact revision, current case context, unverified reports, evidence and uncertainty. This is a fictional decision; demo delivery requires a separate exact-artifact confirmation.</label>
        <button type="button" className="button secondary" disabled={!safe || !ack} onClick={() => void act('approve')}>Simulate approval of exact revision</button>
        <button type="button" className="button secondary" disabled={!safe || !ack} onClick={() => void act('modify', { selection })}>Save new immutable fictional revision</button>
        <button type="button" className="button secondary" disabled={!safe || !ack} onClick={() => void act('reject')}>Simulate rejection</button>
        <label>Clarification topic<select aria-label="Clarification topic" value={question} onChange={e => setQuestion(e.target.value)}><option value="duration">Marker duration</option><option value="onset">Marker onset</option><option value="allergies">Made-up allergy confirmation</option></select></label>
        <button type="button" className="button secondary" disabled={!safe || !ack} onClick={() => void act('request_information', { question })}>Request fictional additional information</button>
        {state.consultation === 'none' && <button type="button" className="button secondary" disabled={!safe || !ack} onClick={() => void act('request_consultation')}>Request fictional consultation</button>}
        {state.consultation === 'accepted' && <button type="button" className="button secondary" disabled={!safe || !ack} onClick={() => void act('start_consultation')}>Start accepted fictional consultation</button>}
        {state.consultation === 'active' && <button type="button" className="button secondary" disabled={!safe || !ack} onClick={() => void act('complete_consultation')}>Complete fictional consultation</button>}
        <p>{state.approval ? 'Current exact-version fictional approval recorded. Clinical release remains disabled.' : 'No current approval. Modification or new information requires a fresh decision.'}</p>
        <details><summary>Private revision and decision audit</summary><pre>{JSON.stringify({ revisions: state.revision_history, audit: state.audit, approval_interface: state.approval }, null, 2)}</pre></details>
      </>}
      <section aria-label="Private synthetic case messages"><h4>Case messages</h4>
        {messages && !!state.unread_messages && <button type="button" className="portal-action" disabled={busy} onClick={() => void conversation('read', Math.max(...state.messages.map(message => message.sequence)))}>Mark {state.unread_messages} unread {state.unread_messages === 1 ? 'message' : 'messages'} as read</button>}
        {messages && <label>Search messages<input type="search" value={search} onChange={event => setSearch(event.target.value)} /></label>}
        {!state.messages.length && <p>No case messages yet.</p>}
        <div className={messages ? 'case-transcript' : undefined} tabIndex={messages && state.messages.length ? 0 : undefined} role={messages ? 'log' : undefined} aria-label={messages ? 'Conversation transcript' : undefined}>{state.messages.filter(message => message.text.toLowerCase().includes(search.toLowerCase())).map(m => <article key={m.id} className={messages ? 'guest-answer' : undefined}><p>{m.text}</p><small>{m.role} · {new Date(m.recorded_at).toLocaleString()} · {m.kind.replaceAll('_', ' ')} · Sample case</small>
          {state.attachments?.[m.id] && <button className="portal-action" type="button" disabled={!safe} onClick={() => void conversation('report', m.id)}>Open shared transcription</button>}
          {!doctor && m.kind === 'info_request' && !state.messages.some(reply => reply.reply_to === m.id) && <div>{(m.code === 'duration' ? ['two_days', 'three_days', 'unknown'] : m.code === 'onset' ? ['yesterday', 'unknown'] : ['unchanged', 'unknown']).map(answer => <button key={answer} type="button" disabled={!safe} onClick={() => void act('answer_information', { request_id: m.id, answer })}>Respond: {answer.replaceAll('_', ' ')}</button>)}</div>}
        </article>)}</div>
      </section>
      {messages && report && state.attachments?.[report.message] && <section className="portal-card" aria-label="Shared sample report transcription"><h4>Shared sample report transcription</h4><p>Source-confirmed transcription for this practice case. Clinical verification remains pending.</p>
        <ul>{report.value.map(row => <li key={row.finding_index}>{row.test_name ?? 'Unknown test'} · {row.value ?? 'Unknown value'} {row.unit ?? ''}{row.reference_range ? ` · printed range ${row.reference_range}` : ''}</li>)}</ul>
        <button className="portal-action" type="button" onClick={() => setReport(null)}>Close transcription</button></section>}
      {messages && state.consultation === 'active' && state.shareable_reports?.map(item => <button className="portal-action" type="button" key={item.index} disabled={!safe}
        onClick={() => { if (window.confirm('Share this confirmed sample transcription with the assigned participant?')) void conversation('share', item.index) }}>Share report transcription {item.index + 1}</button>)}
      {!doctor && state.consultation === 'requested' && <button type="button" className="button secondary" disabled={!safe} onClick={() => void act('accept_consultation')}>Accept fictional consultation</button>}
      {state.consultation === 'active' && (session.test_workflows ? <form className="form-stack" onSubmit={event => { event.preventDefault(); void send() }}><label>Message<textarea value={note} onChange={event => setNote(event.target.value)} maxLength={500} rows={3} required placeholder="Write a non-urgent message for this sample case…" /></label><button className="button primary" disabled={!safe || !note.trim()}>Send message</button></form> : <><label>Fictional consultation message<select aria-label="Fictional consultation message" value={chat} onChange={e => setChat(e.target.value)}>{(doctor ? ['doctor_hello', 'doctor_marker_question', 'doctor_ack'] : ['patient_hello', 'patient_no_change', 'patient_changed']).map(code => <option key={code} value={code}>{code.replaceAll('_', ' ')}</option>)}</select></label><button type="button" className="button secondary" disabled={!safe} onClick={() => void send()}>Send fictional consultation message</button></>)}
      <label>Synthetic emergency report<textarea aria-label="Synthetic emergency report" maxLength={1000} value={warning} onChange={e => setWarning(e.target.value)} /></label><button type="button" className="button secondary" onClick={reportEmergency}>Report synthetic emergency now</button>
      <p>{emergencyGuidance}</p>
    </>}
  </section>
}
