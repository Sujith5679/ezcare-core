import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, getChat, intakeFields, maxChatMessage, resetChat, screenEmergency, sendChat, sessionDenied } from './api/client'
import type { ChatHistory, ChatMessage, GroundedAnswer, IntakeField, IntakeState, MedicationResult, Medicine, MemoryView, ReportReference, ReportResult, Session, SessionDenied } from './api/client'
import { ClinicalMemory } from './ClinicalMemory'
import { DocumentAttachment } from './DocumentAttachment'
import { Arrow, Icon, Messages } from './ui'
import type { Navigate } from './ui'
import { WorkspaceLayout } from './Workspace'
import { localEmergency } from './safety'
import type { EmergencyScreen } from './safety'
import { ReportReviewControls } from './ReportReviewControls'
import { TriageAnswer } from './TriageAnswer'
import { ClinicalDraftView } from './ClinicalDraftView'
import { CarePanel } from './CarePanel'
import type { DraftReference } from './api/client'
import type { DiscoveryCommand } from './api/client'
import { DiscoveryAnswer, DiscoveryControls } from './DiscoveryView'
import { Appointments } from './Appointments'
import { interruptAppointments } from './api/appointments'
import { MonitoringPanel } from './Monitoring'
import { monitoringRequest } from './api/client'

const starters = [
  'How do I update my profile?',
  'How do I manage consent?',
  'What can you do?',
]

type Activity = 'loading' | 'sending' | 'resetting' | 'idle'

export function PatientChat({ session, go, end }: { session: Session; go: Navigate; end: SessionDenied }) {
  const staff = session.account.role === 'doctor' || session.account.role === 'admin'
  const [documentId, setDocumentId] = useState<string | null>(null)
  const [intakeConsent, setIntakeConsent] = useState(false)
  const [memoryView, setMemoryView] = useState<MemoryView | null>(null)
  const [urgent, setUrgent] = useState<EmergencyScreen | null>(null)
  const [reportRefs, setReportRefs] = useState<ReportReference[]>([])
  const [includeMemory, setIncludeMemory] = useState(false)
  const [includeReports, setIncludeReports] = useState(false)
  const [draftConsent, setDraftConsent] = useState(false)
  const [openDraft, setOpenDraft] = useState<DraftReference | null>(null)
  const [history, setHistory] = useState<ChatHistory | null>(null)
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<ChatMessage | null>(null)
  const [activity, setActivity] = useState<Activity>('loading')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [attempt, setAttempt] = useState(0)
  const active = useRef<AbortController | null>(null)
  const textbox = useRef<HTMLTextAreaElement>(null)
  const transcript = useRef<HTMLOListElement>(null)
  const memoryChanged = useCallback(() => {
    active.current?.abort(); active.current = null
    setMemoryView(null); setDocumentId(null); setPending(null); setDraft(''); setIntakeConsent(false)
    setReportRefs([]); setIncludeReports(false); setIncludeMemory(false)
    setOpenDraft(null); setDraftConsent(false)
    setHistory(null); setActivity('loading'); setAttempt(value => value + 1)
  }, [])
  const reportReviewed = useCallback((ref: ReportReference, confirmed: boolean) => {
    setOpenDraft(null)
    setReportRefs(old => [...old.filter(r => r.document_id !== ref.document_id), ...(confirmed ? [ref] : [])].slice(-2))
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    active.current = controller
    void getChat(session, controller.signal).then((loaded) => {
      if (!controller.signal.aborted) setHistory(loaded)
    }, (failure) => {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) setError('We couldn’t load your chat. Try again.')
    }).finally(() => {
      if (!controller.signal.aborted) {
        active.current = null
        setActivity('idle')
      }
    })
    return () => controller.abort()
  }, [session, attempt, end])

  useEffect(() => () => active.current?.abort(), [])

  useEffect(() => {
    const log = transcript.current
    if (log) log.scrollTop = log.scrollHeight
  }, [history, pending])

  function reload() {
    setHistory(null)
    setActivity('loading')
    setAttempt(value => value + 1)
  }

  async function send(message: ChatMessage) {
    if (active.current) return
    setOpenDraft(null)
    const controller = new AbortController()
    active.current = controller
    setPending(message)
    setActivity('sending')
    setError('')
    setNotice('')
    try {
      // A local positive cannot be suppressed by a server/model result. Public
      // screening adds backend rules without requiring Auth or clinical storage.
      const intake = history?.intake
      const symptoms = intake?.observations?.length ? intake.observations.filter(o => o.field === 'symptoms' && !o.superseded && ['present', 'uncertain'].includes(o.assertion)).map(o => o.value).join(' ') : intake?.facts.symptoms.value ?? ''
      const location = intake?.pending === 'location' ? message.message : intake?.facts.location.value ?? ''
      let screened = localEmergency(message.message, symptoms, location)
      if (!screened.urgent) {
        try { screened = await screenEmergency(message.message, controller.signal, symptoms, location) }
        catch { /* The offline escalation floor and fixed guidance remain available. */ }
      }
      if (screened.urgent && !controller.signal.aborted) {
        if (history?.monitoring_enabled) void monitoringRequest(session, '/emergency', AbortSignal.timeout(2000), { message: message.message }).catch(() => {})
        if (history?.appointments_enabled) void interruptAppointments(session, message.message)
        if (history?.care_enabled) window.dispatchEvent(new CustomEvent('ezcare:case-emergency', { detail: message.message }))
        setUrgent(screened); setPending(null); setMemoryView(null); setReportRefs([])
        setHistory(old => old ? { ...old, turns: [], intake: null } : old)
        return
      }
      const updated = await sendChat(session, message, controller.signal)
      if (!controller.signal.aborted) {
        setHistory(updated)
        if (updated.turns.at(-1)?.reply.kind === 'emergency') setMemoryView(null)
        setPending(null)
      }
    } catch (failure) {
      if (controller.signal.aborted || sessionDenied(failure, end)) return
      if (failure instanceof ApiError && failure.status === 409) {
        setDraft(message.message)
        setPending(null)
        setNotice('This conversation changed. Review it before sending your message again.')
        reload()
      } else if (failure instanceof ApiError && [413, 422].includes(failure.status)) {
        setDraft(message.message)
        setPending(null)
        setError('Enter a visible message of 1,000 characters or fewer.')
      } else {
        setError('We couldn’t get a reply. You can retry this message.')
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        setActivity(current => current === 'sending' ? 'idle' : current)
      }
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const message = draft.trim()
    if (!history || !message || pending || active.current) return
    setDraft('')
    const intakeAnswer = history.intake && /^(correct|clarify|actually)\s+[a-z_ ]+:/i.test(message)
    void send({ conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(), message,
      ...(documentId ? { document_id: documentId } : intakeAnswer ? { intake_action: 'answer' as const } : {}) })
  }

  function intakeAction(action: 'start' | 'summary' | 'continue', useMemory = false) {
    if (!history || active.current || pending) return
    setDocumentId(null)
    void send({ conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(),
      message: action === 'start' ? 'Start synthetic intake' : action === 'continue' ? 'Continue intake' : 'Show intake summary', intake_action: action,
      ...(action === 'start' ? { synthetic_consent: intakeConsent } : {}),
      ...(useMemory && memoryView?.active ? { use_memory: true, memory_profile: memoryView.active.id, memory_revision: memoryView.active.revision } : {}) })
  }
  function discoveryAction(command: DiscoveryCommand) {
    if (!history || active.current || pending || urgent) return
    setDocumentId(null); setOpenDraft(null)
    void send({ conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(), message: command.action === 'select' ? 'Select this public discovery option' : 'Search public healthcare listings with explicit preferences', discovery_command: command })
  }
  function assessUrgency() {
    if (!history || active.current || pending || urgent) return
    void send({ conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(), message: 'Assess synthetic urgency', intake_action: 'triage',
      ...(includeMemory && memoryView?.active ? { use_memory: true, memory_profile: memoryView.active.id, memory_revision: memoryView.active.revision } : {}),
      report_context: includeReports ? reportRefs : [] })
  }

  function generateDraft() {
    if (!history || active.current || pending || urgent || !draftConsent || !includeMemory || !memoryView?.active?.consent) return
    setDocumentId(null)
    void send({ conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(), message: 'Generate fictional-marker-v1 synthetic clinical draft', intake_action: 'draft', synthetic_consent: true,
      use_memory: true, memory_profile: memoryView.active.id, memory_revision: memoryView.active.revision, report_context: includeReports ? reportRefs : [] })
  }

  function stopReply() {
    setOpenDraft(null)
    active.current?.abort()
    active.current = null
    setActivity('idle')
    setNotice('You stopped waiting for this reply. You can retry the message or start a new conversation.')
  }

  async function startNew() {
    if (!history || activity === 'loading' || activity === 'resetting') return
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setActivity('resetting')
    setError('')
    setNotice('')
    try {
      const fresh = await resetChat(session, history.conversation_id, controller.signal)
      if (!controller.signal.aborted) {
        setHistory(fresh)
        setDraft('')
        setPending(null)
        setIntakeConsent(false)
        setUrgent(null); setReportRefs([]); setIncludeReports(false); setIncludeMemory(false)
        setOpenDraft(null); setDraftConsent(false)
        setNotice('New conversation started.')
      }
    } catch (failure) {
      if (controller.signal.aborted || sessionDenied(failure, end)) return
      if (failure instanceof ApiError && failure.status === 409) {
        setPending(null)
        setNotice('This conversation changed. The current chat has been loaded.')
        reload()
      } else {
        setError('We couldn’t confirm the new conversation. Try again.')
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        setActivity(current => current === 'resetting' ? 'idle' : current)
      }
    }
  }

  return <WorkspaceLayout role={session.account.role} path="/chat" go={go} profileReady={!staff}>
    <section className="panel chat-panel" aria-labelledby="chat-title">
      <header className="chat-header">
        <div><h1 id="chat-title">EzCare chat</h1><p>{staff ? 'Private staff sandbox · Experimental medical knowledge' : 'Get help using your demo workspace.'}</p></div>
        <button type="button" className="button secondary" disabled={!history || ['loading', 'resetting'].includes(activity)} onClick={() => void startNew()}>
          {activity === 'resetting' ? 'Starting…' : 'New conversation'}
        </button>
      </header>

      <div className="chat-safety">
        <strong>Use made-up information only.</strong> This chat cannot rule out an emergency. In an emergency, call 112 in India or your local emergency number.
        {staff && <p>Research only. Candidate sources are unreviewed. No patient delivery, clinical decisions, personalized treatment or prescription generation. Prescription text is an unverified synthetic extract only. Offline demo sessions simulate staff MFA and use fictional evidence and a mocked model.</p>}
      </div>
      <Messages error={error} notice={notice} />
      {urgent && <section className="chat-urgent" role="alert" aria-label="Emergency interruption"><h2>Urgent help</h2><p>{urgent.message}</p>
        <ul>{urgent.signals.map((s, i) => <li key={i}>{s.reason} Reported wording: {s.matched_text}</li>)}</ul>
        <p>Intake is paused. Start a new conversation after addressing the emergency.</p></section>}
      {!history ? <div className="chat-loading">
        {activity === 'loading' ? <p role="status">Opening chat…</p>
          : <button className="button secondary" onClick={() => { setError(''); reload() }}>Try loading again</button>}
      </div> : <>
        {!history.turns.length && !pending && <div className="chat-empty">
          <span className="icon-tile"><Icon shape="chat" /></span>
          <h2>How can I help?</h2>
          <div className="chat-starters" aria-label="Suggested messages">
            {(staff ? ['What is asthma?', 'Explain DEMO-Luma', 'SYNTHETIC RX:\nTab DEMO-Luma 10 mg 1 tablet BD for 3 days Qty: 6 tablets'] : starters).map(starter => <button key={starter} type="button" className="button secondary"
              disabled={activity !== 'idle'} onClick={() => { setDraft(starter); textbox.current?.focus() }}>{starter}</button>)}
          </div>
        </div>}

        <ol ref={transcript} className="chat-transcript" role="log" aria-label="Conversation" aria-relevant="additions" tabIndex={history.turns.length || pending ? 0 : undefined}>
          {history.turns.map(turn => <li key={turn.turn_id} className="chat-turn">
            <div className="chat-user"><strong>You</strong><p>{turn.message}</p></div>
            <div className={turn.reply.kind === 'emergency' ? 'chat-assistant chat-urgent' : 'chat-assistant'}>
              <strong>{turn.reply.kind === 'emergency' ? 'Urgent help' : 'EzCare assistant'}</strong><p>{turn.reply.message}</p>
              {staff && turn.reply.kind === 'medical_knowledge' && turn.reply.knowledge && <MedicalAnswer value={turn.reply.knowledge} turnId={turn.turn_id} />}
              {!urgent && turn.reply.kind === 'discovery' && turn.reply.discovery && history.discovery && turn.turn_id === history.turns.filter(t => t.reply.kind === 'discovery').at(-1)?.turn_id && <DiscoveryAnswer value={turn.reply.discovery} disabled={activity !== 'idle' || pending !== null} select={discoveryAction} />}
              {staff && turn.reply.kind === 'report' && turn.reply.report && <ReportAnswer value={turn.reply.report} turnId={turn.turn_id} session={session} end={end} onReviewed={reportReviewed} />}
              {staff && turn.reply.kind === 'triage' && turn.reply.triage && <TriageAnswer value={turn.reply.triage} />}
              {session.account.role === 'doctor' && turn.reply.kind === 'clinical_draft' && turn.reply.draft && <>
                {turn.reply.draft.reference ? <button type="button" className="button secondary" disabled={activity !== 'idle' || !!urgent} onClick={() => setOpenDraft(turn.reply.draft!.reference)}>Open clinician-only draft version {turn.reply.draft.reference.version}</button> : <p>Missing: {turn.reply.draft.missing_information.join(', ')}. {turn.reply.draft.uncertainty.join(' ')}</p>}
              </>}
              {staff && turn.reply.kind === 'medication' && turn.reply.medication && <MedicationAnswer value={turn.reply.medication} turnId={turn.turn_id} choose={medicine => {
                setDraft(`${medicine.brand} ${medicine.strength} ${medicine.form}`); textbox.current?.focus()
              }} disabled={activity !== 'idle' || pending !== null} />}
              {staff && turn.reply.knowledge && ['unavailable', 'timeout', 'cancelled'].includes(turn.reply.knowledge.status) &&
                <button className="button secondary" disabled={activity !== 'idle' || pending !== null} onClick={() => { setDraft(turn.message); textbox.current?.focus() }}>Retry question</button>}
            </div>
          </li>)}
          {pending && <li className="chat-turn"><div className="chat-user"><strong>You</strong><p>{pending.message}</p></div></li>}
        </ol>
        {activity === 'sending' && <div className="chat-actions">
          <p role="status">Waiting for a reply…</p><button className="button secondary" onClick={stopReply}>Stop waiting</button>
        </div>}
        {pending && activity === 'idle' && <div className="chat-actions">
          <button className="button secondary" onClick={() => void send(pending)}>Retry message</button>
        </div>}

        {history.discovery_enabled && !urgent && <DiscoveryControls key={history.discovery?.search_id ?? 'initial'} previous={history.discovery} disabled={activity !== 'idle' || pending !== null} send={discoveryAction} />}
        {staff && !urgent && <section className="intake-panel" aria-label="Synthetic symptom intake">
          <h2>Adaptive symptom intake · Private sandbox</h2>
          {!history.intake ? <>
            <label><input type="checkbox" checked={intakeConsent} onChange={event => setIntakeConsent(event.target.checked)} /> I confirm this is a synthetic case and agree to temporary session-only intake processing.</label>
            <button type="button" className="button secondary" disabled={!intakeConsent || activity !== 'idle' || pending !== null} onClick={() => intakeAction('start')}>Start synthetic intake</button>
            {memoryView?.active?.consent && !!memoryView.context?.items.length && <button type="button" className="button secondary" disabled={!intakeConsent || activity !== 'idle' || pending !== null} onClick={() => intakeAction('start', true)}>Start intake and confirm displayed history</button>}
          </> : <>
            <IntakeSummary value={history.intake} disabled={activity !== 'idle' || pending !== null} correct={key => {
              setDocumentId(null); setDraft(`Correct ${key}: `); textbox.current?.focus()
            }} />
            {history.intake.status === 'collecting' && <button type="button" className="button secondary" disabled={activity !== 'idle' || pending !== null} onClick={() => intakeAction('summary')}>Show intake summary</button>}
            {history.intake.status === 'summary' && intakeFields.some(key => !history.intake!.facts[key].addressed) && <button type="button" className="button secondary" disabled={activity !== 'idle' || pending !== null} onClick={() => intakeAction('continue')}>Continue intake</button>}
            <p>Choose New conversation to clear this intake and withdraw temporary processing consent. Urgency context requires the explicit selections below; no records are persisted automatically.</p>
            <div aria-label="Synthetic urgency controls">
              {memoryView?.active?.consent && <label><input type="checkbox" checked={includeMemory} onChange={e => setIncludeMemory(e.target.checked)} /> Use this authorized profile’s memory for urgency context</label>}
              {!!reportRefs.length && <label><input type="checkbox" checked={includeReports} onChange={e => setIncludeReports(e.target.checked)} /> Use explicitly confirmed report transcriptions</label>}
              <button type="button" className="button secondary" disabled={activity !== 'idle' || pending !== null || history.intake.status === 'interrupted'} onClick={assessUrgency}>Assess synthetic urgency</button>
            </div>
            {session.account.role === 'doctor' && history.drafts_enabled && <section aria-label="Synthetic clinical draft controls">
              <label><input type="checkbox" checked={draftConsent} onChange={e => setDraftConsent(e.target.checked)} /> I confirm the fictional-marker-v1 case and consent to a temporary clinician-only synthetic draft using the selected profile and report sources. No diagnosis, prescription or release.</label>
              <button type="button" className="button secondary" disabled={!draftConsent || !includeMemory || !memoryView?.active?.consent || activity !== 'idle' || pending !== null || history.intake.status === 'interrupted'} onClick={generateDraft}>Generate synthetic clinical draft</button>
              <p>Required fixture: reported “SYNTHETIC blue marker”, complete intake and a user-confirmed DemoMarkerA report. At most three generation attempts per conversation. Missing sources produce abstention.</p>
            </section>}
          </>}
        </section>}

        {staff && !urgent && history.memory_enabled && history.turns.at(-1)?.reply.kind !== 'emergency' && <ClinicalMemory session={session} end={end} disabled={activity !== 'idle' || pending !== null} changed={memoryChanged} onView={setMemoryView} history={history} />}

        {staff && <DocumentAttachment key={history.conversation_id} session={session} end={end} ready={setDocumentId} removed={() => {
          active.current?.abort(); active.current = null
          setDocumentId(null); setPending(null); setReportRefs([]); reload()
        }} disabled={activity !== 'idle' || pending !== null} />}
        {session.account.role === 'doctor' && !urgent && openDraft && <ClinicalDraftView reference={openDraft} session={session} end={end} close={() => setOpenDraft(null)} careEnabled={history.care_enabled} />}
        {session.account.role === 'patient' && history.care_enabled && !urgent && <CarePanel session={session} end={end} />}
        {session.account.role === 'patient' && history.appointments_enabled && !urgent && <Appointments session={session} selection={history.discovery} end={end} disabled={activity !== 'idle' || pending !== null} />}
        {session.account.role !== 'admin' && history.monitoring_enabled && !urgent && <MonitoringPanel session={session} end={end} />}
        <form className="chat-form" onSubmit={submit}>
          <label htmlFor="chat-message">Your message</label>
          <textarea id="chat-message" ref={textbox} maxLength={maxChatMessage} rows={2} value={draft}
            readOnly={!!urgent || activity !== 'idle' || pending !== null} onChange={event => setDraft(event.currentTarget.value)}
            aria-describedby="chat-hint" />
          <div className="chat-form-bottom">
            <p id="chat-hint">{staff ? 'Knowledge questions: 400 characters. Medication/synthetic prescription text: 1,000 characters. ' : 'Up to 1,000 characters. '}Messages stay in this session.</p>
            <button className="button primary" disabled={!!urgent || !draft.trim() || activity !== 'idle' || pending !== null}>Send message <Arrow /></button>
          </div>
        </form>
      </>}
    </section>
  </WorkspaceLayout>
}

function IntakeSummary({ value, disabled, correct }: { value: IntakeState; disabled: boolean; correct: (key: IntakeField) => void }) {
  const stopped = value.status === 'interrupted' || value.status === 'limit_reached'
  return <section aria-label="Structured intake summary">
    <p><strong>{value.status.replaceAll('_', ' ')} · {value.turns}/24 intake turns</strong></p>
    <p>{value.notice}</p>
    {value.status === 'interrupted' ? <p role="alert">Intake interrupted. Follow the emergency guidance above. Do not wait for more intake questions.</p> : value.question && <p role="status">{value.question}</p>}
    {value.status === 'limit_reached' && <p>Turn limit reached. This summary may be incomplete.</p>}
    <p>Reported facts are not clinician verified. Extracted details need confirmation. AI inferences: none generated.</p>
    {value.extraction_mode && <p>Extraction: {value.extraction_mode.replaceAll('_', ' ')} · Gateway calls {value.model_calls ?? 0}/12 · Live providers disabled</p>}
    {!!value.observations?.length && <details><summary>Symptom assertions, timing and corrections</summary><ul>{value.observations.map((o, i) => <li key={i}>{o.value} · {o.assertion} · {o.superseded ? 'Superseded by correction' : 'Unverified source extract'} · turn {o.source_turn}, characters {o.start}–{o.end}</li>)}</ul></details>}
    <details open={value.status !== 'collecting'}><summary>Review intake facts and corrections</summary>
    <div className="report-table"><table>
      <caption>Session-only intake facts and unknown information</caption>
      <thead><tr><th>Field</th><th>Reported wording</th><th>Origin / uncertainty</th><th>Review</th></tr></thead>
      <tbody>{intakeFields.map(key => {
        const fact = value.facts[key]
        return <tr key={key}><th scope="row">{key.replaceAll('_', ' ')}</th><td>{fact.value ?? (fact.addressed ? 'Unknown / not supplied' : 'Unknown / not yet asked')}</td>
          <td>{fact.origin.replaceAll('_', ' ')} · {fact.uncertainty.replaceAll('_', ' ')}
            {fact.source && <details><summary>Source wording · intake turn {fact.source_turn}</summary><p>{fact.source}</p></details>}</td>
          <td><button type="button" className="button secondary" disabled={disabled || stopped} onClick={() => correct(key)}>Correct {key.replaceAll('_', ' ')}</button></td></tr>
      })}</tbody>
    </table></div></details>
  </section>
}

function ReportAnswer({ value, turnId, session, end, onReviewed }: { value: ReportResult; turnId: string; session: Session; end: SessionDenied; onReviewed: (ref: ReportReference, confirmed: boolean) => void }) {
  const [expired, setExpired] = useState(() => value.expires_at * 1000 <= Date.now())
  useEffect(() => {
    const check = () => { if (value.expires_at * 1000 <= Date.now()) setExpired(true) }
    const timer = setTimeout(check, Math.max(0, value.expires_at * 1000 - Date.now()))
    document.addEventListener('visibilitychange', check)
    return () => { clearTimeout(timer); document.removeEventListener('visibilitychange', check) }
  }, [value.expires_at])
  if (expired) return <p>Temporary document expired. Its extracted content is no longer available.</p>
  return <section className="report-answer" aria-label="Medical report understanding">
    <h2>Report understanding · Private synthetic sandbox</h2>
    <p><strong>{value.status.replaceAll('_', ' ')} · {value.report_type.replaceAll('_', ' ')}</strong></p>
    <p>Original extraction, deterministic comparisons and source-attributed education are separate. No diagnosis or treatment recommendation.</p>
    {!!value.uncertainty.length && <ul>{value.uncertainty.map((text, i) => <li key={i}>{text}</li>)}</ul>}
    {value.dates.map((field, i) => <p key={i}>Report-provided date text: {field.text} (page {field.page})</p>)}
    {!!value.qualifications.length && <><h3>Report qualifications</h3><ul>{value.qualifications.map((q, i) => <li key={i}>{q.text} (page {q.page})</li>)}</ul></>}
    {!!value.findings.length && <div className="report-table"><table>
      <caption>Extracted report fields — ranges and flags are copied from this report</caption>
      <thead><tr><th>Test</th><th>Written value</th><th>Unit</th><th>Report range</th><th>Report flag</th><th>Deterministic comparison</th><th>Uncertainty / location</th></tr></thead>
      <tbody>{value.findings.map((f, i) => <tr key={i}>
        <th scope="row">{f.test_name.text}</th><td>{f.value?.text ?? 'Missing'}</td><td>{f.unit?.text ?? 'Missing'}</td>
        <td>{f.reference_range?.text ?? 'Missing'}</td><td>{f.report_flag?.text ?? 'Not provided'}</td>
        <td>{f.comparison.replaceAll('_', ' ')}</td><td>Page {f.test_name.page}, line {f.test_name.line + 1}. {f.uncertainty.join(' ')}</td>
      </tr>)}</tbody></table></div>}
    {value.extraction?.pages.map(page => <details key={page.number}><summary>Original extracted text — page {page.number} ({page.method.replaceAll('_', ' ')})</summary>
      <p>Page confidence: {page.confidence === null ? 'Unavailable; not assumed correct' : page.confidence}. Language {page.language ?? 'unspecified'}; orientation correction {page.rotation ?? 0}°; deskew {page.deskew ?? 0}°. Source locations: page/line characters; coordinates {page.coordinate_space?.replaceAll('_', ' ') ?? 'unavailable'}.</p>
      <pre>{page.lines.map(line => line.text).join('\n')}</pre>
      {['windows_ocr', 'tesseract_ocr'].includes(page.method) && <details><summary>OCR word locations and engine scores</summary><pre>{page.lines.flatMap(l => l.words).map(w => `${w.text}: ${w.bbox?.join(', ') ?? 'not available'}; engine score ${w.confidence == null ? 'unavailable' : w.confidence} (not clinical correctness)`).join('\n')}</pre></details>}
    </details>)}
    {value.extraction && !!value.findings.length && <ReportReviewControls value={value} session={session} end={end} onReviewed={onReviewed} />}
    {value.medication && <MedicationAnswer value={value.medication} turnId={turnId} choose={() => {}} disabled />}
    {value.education && <><h3>General terminology education — not a diagnosis of this report</h3><MedicalAnswer value={value.education} turnId={turnId} /></>}
    <h3>Report limitations</h3><ul>{value.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul>
  </section>
}

function Identity({ medicine }: { medicine: Medicine }) {
  return <div className="medication-identity">
    <p><strong>{medicine.fictional ? 'Fictional medicine fixture — not a real medicine' : 'Permitted reference identity — educational only'}</strong></p>
    <dl>
      <dt>Brand</dt><dd>{medicine.brand}</dd><dt>Generic</dt><dd>{medicine.generic}</dd>
      <dt>Composition</dt><dd>{medicine.composition.join(' + ')}</dd>
      <dt>Reference strength</dt><dd>{medicine.strength}</dd><dt>Dosage form</dt><dd>{medicine.form}</dd>
    </dl>
    <details><summary>Identity source and qualifications</summary><p>{medicine.context.text}</p>
      <a href={medicine.citation.url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{medicine.citation.publisher}</a>
      <p>{medicine.citation.attribution} · {medicine.citation.jurisdiction} · Version {medicine.citation.span.version}</p>
      <a href={medicine.citation.license_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">License: {medicine.citation.license}</a>
    </details>
  </div>
}

function MedicationAnswer({ value, turnId, choose, disabled }: { value: MedicationResult; turnId: string; choose: (medicine: Medicine) => void; disabled: boolean }) {
  const selected = value.resolution?.selected
  return <section className="medication-answer" aria-label="Medication research response">
    <h2>Medication and prescription understanding</h2>
    <p><strong>Private educational sandbox · {value.status} · No clinical use</strong></p>
    {selected && <Identity medicine={selected} />}
    {value.resolution && !selected && <>
      <h3>Confirm medicine identity</h3><p>Match status: {value.resolution.status.replaceAll('_', ' ')}. Suggestions are not confirmed identities.</p>
      {value.resolution.candidates.map(medicine => <div key={medicine.id}>
        <Identity medicine={medicine} />
        <button className="button secondary" disabled={disabled} onClick={() => choose(medicine)}>Use label {medicine.brand} {medicine.strength} {medicine.form}</button>
      </div>)}
    </>}
    {!!value.clarifications.length && <ul>{value.clarifications.map((text, i) => <li key={i}>{text}</li>)}</ul>}
    {value.education && <><h3>Source-attributed general education</h3><MedicalAnswer value={value.education} turnId={turnId} /></>}
    {value.prescription && <>
      <h3>Synthetic prescription: extracted text only</h3>
      <p>Not a valid prescription. These are the written instructions, not AI recommendations or instructions to follow.</p>
      {value.prescription.lines.map((line, i) => <section className="prescription-line" key={i} aria-label={`Extracted prescription line ${i + 1}`}>
        <h4>Original source line {i + 1}</h4><pre>{line.raw}</pre>
        <dl>{line.extracts.map((extract, n) => <div key={n}><dt>Written {extract.field.replaceAll('_', ' ')}</dt><dd>{extract.text}</dd></div>)}</dl>
        <p>Reference identity: {line.resolution.status.replaceAll('_', ' ')}</p>
        {line.resolution.selected && <Identity medicine={line.resolution.selected} />}
        {!!line.uncertainties.length && <><h4>Unclear or unverified instructions</h4><ul>{line.uncertainties.map((text, n) => <li key={n}>{text}</li>)}</ul></>}
        {line.unparsed && <p>Remaining source wording: {line.unparsed}</p>}
      </section>)}
    </>}
    <h3>Medication limitations</h3><ul>{value.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul>
  </section>
}

function MedicalAnswer({ value, turnId }: { value: GroundedAnswer; turnId: string }) {
  const sourceId = (id: string) => `source-${turnId}-${encodeURIComponent(id)}`
  return <section className="medical-answer" aria-label="Grounded medical response">
    <p className="evidence-status"><strong>{value.status === 'completed' ? 'Candidate evidence · Not clinically validated' : `Request ${value.status.replaceAll('_', ' ')} · Evidence ${value.evidence_availability.replaceAll('_', ' ')}`}</strong></p>
    {value.answer && <>
      <h2>{value.answer.title}</h2><p>{value.answer.introduction}</p>
      {value.answer.statements.map((statement, index) => <div className="medical-statement" key={`${statement.citation_id}-${index}`}>
        <blockquote>{statement.text}</blockquote>
        <a href={`#${sourceId(statement.citation_id)}`}>Source [{value.citations.findIndex(ref => ref.id === statement.citation_id) + 1}]</a>
        <details><summary>Required source context and qualifications</summary>
          {statement.required_context.map(context => <p key={context.id}>{context.text}</p>)}
        </details>
      </div>)}
      <h3>Sources</h3>
      <ol className="medical-sources">{value.citations.map(ref => <li id={sourceId(ref.id)} key={ref.id} tabIndex={-1}>
        <a href={ref.citation.url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{ref.citation.publisher}</a>
        <p>{ref.citation.attribution} · {ref.citation.jurisdiction}</p>
        <p>Document {ref.citation.span.document} · Version {ref.citation.span.version} · Section {ref.citation.span.section}</p>
        <a href={ref.citation.license_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">License: {ref.citation.license}</a>
      </li>)}</ol>
    </>}
    {!!value.uncertainty.length && <><h3>Uncertainty</h3><ul>{value.uncertainty.map((text, i) => <li key={i}>{text}</li>)}</ul></>}
    {!!value.limitations.length && <><h3>Limitations</h3><ul>{value.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul></>}
  </section>
}
