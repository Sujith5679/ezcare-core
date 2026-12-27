import { IntakeSummary } from './features/intake/IntakeSummary'
import { ReportAnswer } from './features/documents/ReportAnswer'
import { MedicationAnswer } from './features/medications/MedicationAnswer'
import { MedicalAnswer } from './features/knowledge/MedicalAnswer'
import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, getChat, intakeFields, maxChatMessage, memoryRequest, resetChat, screenEmergency, sendChat, sessionDenied } from './api/client'
import type { ChatHistory, ChatMessage, MemoryView, ReportReference, Session, SessionDenied } from './api/client'
import { ClinicalMemory } from './ClinicalMemory'
import { DocumentAttachment } from './DocumentAttachment'
import { Arrow, Icon, Link, Messages, WorkflowSection } from './ui'
import type { Navigate } from './ui'
import { WorkspaceLayout } from './Workspace'
import { localEmergency } from './safety'
import type { EmergencyScreen } from './safety'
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
import { WorkspaceIcon } from './features/workspace/WorkspaceIcon'
import { ConversationHistory } from './features/chat/ConversationHistory'
import { SourcePackets } from './features/care/SourcePackets'

const starters = [
  'How do I update my profile?',
  'How do I manage consent?',
  'What can you do?',
]

type Activity = 'loading' | 'sending' | 'resetting' | 'idle'

export function PatientChat({ session, go, end, initialMessage, clearInitial }: { session: Session; go: Navigate; end: SessionDenied; initialMessage?: string; clearInitial?: () => void }) {
  const product = session.product_mode === true
  const accountHelp = product && !session.test_workflows || session.product_preview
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
  const [attachmentOpen, setAttachmentOpen] = useState(false)
  const [history, setHistory] = useState<ChatHistory | null>(null)
  const clinicalStaff = (!product || session.test_workflows) && staff && history?.medical_tools_enabled !== false
  const education = history?.knowledge_origin === 'permitted_sources'
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<ChatMessage | null>(null)
  const [activity, setActivity] = useState<Activity>('loading')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [attempt, setAttempt] = useState(0)
  const active = useRef<AbortController | null>(null)
  const textbox = useRef<HTMLTextAreaElement>(null)
  const transcript = useRef<HTMLOListElement>(null)
  const attachmentDialog = useRef<HTMLDialogElement>(null)
  const canAttach = Boolean(clinicalStaff || history?.synthetic_documents_enabled && session.account.role === 'patient')
  const memoryReady = Boolean(history?.memory_enabled && history.intake)
  useEffect(() => {
    if (!product || session.account.role !== 'patient' || !memoryReady || urgent) return
    const controller = new AbortController()
    void memoryRequest(session, '', undefined, controller.signal).then(value => { if (!controller.signal.aborted) setMemoryView(value) }, () => {})
    return () => controller.abort()
  }, [product, session, memoryReady, urgent])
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

  const submitInitial = useEffectEvent((message: string) => {
    if (!history || active.current || pending || urgent) return
    clearInitial?.()
    void send({ conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(), message })
  })

  useEffect(() => {
    if (initialMessage && history && activity === 'idle') submitInitial(initialMessage)
  }, [initialMessage, history, activity])

  useEffect(() => {
    if (attachmentOpen && canAttach && !urgent) attachmentDialog.current?.showModal()
    else attachmentDialog.current?.close()
  }, [attachmentOpen, canAttach, urgent])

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

  return <WorkspaceLayout role={session.account.role} path="/chat" go={go} profileReady={!staff} product={product} passwordAuth={session.password_auth}
    sidebar={session.account.role === 'patient' && history?.conversation_archive_enabled && (
      product && !session.family_storage_allowed
        ? <p className="field-help">To save conversations, first permit storage in <Link go={go} to="/family">Family profiles</Link>.</p>
        : <ConversationHistory key={`${session.account.account_id}:${session.family_context}`} session={session} revision={history.revision} conversationId={history.conversation_id} end={end} />
    )}>
    <section className={`panel chat-panel${product ? ' portal-chat' : ''}`} aria-labelledby="chat-title">
      {history?.inference_mode === 'live_groq' && !product && <p role="status">Live Groq inference is available. Individual answers may abstain or use a local fallback.</p>}
      <header className="chat-header">
        <div><h1 id="chat-title">EzCare chat</h1><p>{education ? 'Educational answers with source citations.' : 'Ask about your workspace.'}</p></div>
        <button type="button" className="button secondary" disabled={!history || ['loading', 'resetting'].includes(activity)} onClick={() => void startNew()}>
          {activity === 'resetting' ? 'Starting…' : 'New conversation'}
        </button>
      </header>

      <div className="chat-safety">
        <strong>{product ? 'Do not enter real patient information.' : 'Use made-up information only.'}</strong> This chat cannot rule out an emergency. In an emergency, call 112 in India or your local emergency number.
        {education && <p>Source citations accompany educational answers. Personalized diagnosis, treatment and prescriptions are unavailable.</p>}
        {accountHelp && !education && <p>Medical answers and report uploads are currently unavailable.</p>}
        {session.test_workflows && <p>Clinical records, approvals, prescriptions and bookings in this account are simulated.</p>}
      </div>
      <Messages error={error} notice={notice} />
      {urgent && <section className="chat-urgent" role="alert" aria-label="Emergency interruption"><h2>Urgent help</h2><p>{urgent.message}</p>
        <ul>{urgent.signals.map((s, i) => <li key={i}>{s.reason} Reported wording: {s.matched_text}</li>)}</ul>
        <p>{product ? 'Chat is paused.' : 'Intake is paused.'} Start a new conversation after addressing the emergency.</p></section>}
      {!history ? <div className="chat-loading">
        {activity === 'loading' ? <p role="status">Opening chat…</p>
          : <button className="button secondary" onClick={() => { setError(''); reload() }}>Try loading again</button>}
      </div> : <>
        {!history.turns.length && !pending && <div className="chat-empty">
          <span className="icon-tile"><Icon shape="chat" /></span>
          <h2>{accountHelp ? 'No messages yet' : 'A little clarity, one question at a time.'}</h2>
          <div className="chat-starters" aria-label="Suggested messages">
            {(education ? ['What is drug metabolism?', 'What is drug absorption?', 'How do I manage consent?'] : accountHelp ? ['How do I manage consent?', 'How do I update my profile?'] : product ? starters : staff ? ['What is asthma?', 'Explain DEMO-Luma'] : starters).map(starter => <button key={starter} type="button" className="button secondary"
              disabled={activity !== 'idle'} onClick={() => { setDraft(starter); textbox.current?.focus() }}>{starter}</button>)}
          </div>
          {!product && !accountHelp && <div className="quick-action-grid" aria-label="Healthcare workflows">
            {[
              ['Discuss symptoms', 'Start an adaptive synthetic assessment', 'Discuss synthetic symptoms'],
              ['Understand a medication', 'Clarify names and terminology', 'Understand a medication'],
              ['Find care', 'Hospitals, doctors and preferences', 'Find a hospital'],
              ['Appointments', 'Review simulated bookings', 'Manage my appointment'],
              ['Recovery progress', 'Check-ins and follow-up plans', 'View recovery progress'],
            ].map(([label, text, prompt]) => <button key={label} type="button" disabled={activity !== 'idle'} onClick={() => { setDraft(prompt ?? ''); textbox.current?.focus() }}><span className="quick-action-mark" aria-hidden="true">↗</span><strong>{label}</strong><span>{text}</span></button>)}
          </div>}
        </div>}

        <ol ref={transcript} className="chat-transcript" role="log" aria-label="Conversation" aria-relevant="additions" tabIndex={history.turns.length || pending ? 0 : undefined}>
          {history.turns.map(turn => <li key={turn.turn_id} className="chat-turn">
            <div className="chat-user"><strong>You</strong><p>{turn.message}</p></div>
            <div className={turn.reply.kind === 'emergency' ? 'chat-assistant chat-urgent' : 'chat-assistant'}>
              <strong>{turn.reply.kind === 'emergency' ? 'Urgent help' : 'EzCare assistant'}</strong><p>{turn.reply.message}</p>
              {turn.reply.kind === 'conversation' && <small>{turn.reply.inference_origin === 'live_groq' ? 'Live Groq inference' : 'Deterministic fallback; no live answer'}</small>}
              {(clinicalStaff || education) && turn.reply.kind === 'medical_knowledge' && turn.reply.knowledge && <MedicalAnswer value={turn.reply.knowledge} turnId={turn.turn_id} />}
              {!urgent && turn.reply.kind === 'discovery' && turn.reply.discovery && history.discovery && turn.turn_id === history.turns.filter(t => t.reply.kind === 'discovery').at(-1)?.turn_id && <DiscoveryAnswer value={turn.reply.discovery} disabled={activity !== 'idle' || pending !== null} select={discoveryAction} />}
              {clinicalStaff && turn.reply.kind === 'report' && turn.reply.report && <ReportAnswer value={turn.reply.report} turnId={turn.turn_id} session={session} end={end} onReviewed={reportReviewed} />}
              {clinicalStaff && turn.reply.kind === 'triage' && turn.reply.triage && <TriageAnswer value={turn.reply.triage} />}
              {clinicalStaff && session.account.role === 'doctor' && turn.reply.kind === 'clinical_draft' && turn.reply.draft && <>
                {turn.reply.draft.reference ? <button type="button" className="button secondary" disabled={activity !== 'idle' || !!urgent} onClick={() => setOpenDraft(turn.reply.draft!.reference)}>Open clinician-only draft version {turn.reply.draft.reference.version}</button> : <p>Missing: {turn.reply.draft.missing_information.join(', ')}. {turn.reply.draft.uncertainty.join(' ')}</p>}
              </>}
              {(clinicalStaff || session.test_workflows && session.account.role === 'patient') && turn.reply.kind === 'medication' && turn.reply.medication && <MedicationAnswer value={turn.reply.medication} turnId={turn.turn_id} choose={medicine => {
                setDraft(`${medicine.brand} ${medicine.strength} ${medicine.form}`); textbox.current?.focus()
              }} disabled={activity !== 'idle' || pending !== null} />}
              {(clinicalStaff || education) && turn.reply.knowledge && ['unavailable', 'timeout', 'cancelled'].includes(turn.reply.knowledge.status) &&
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

        {!product && history.discovery_enabled && !urgent && <details className="workflow-details"><summary>Find a doctor or hospital</summary><DiscoveryControls key={history.discovery?.search_id ?? 'initial'} previous={history.discovery} disabled={activity !== 'idle' || pending !== null} send={discoveryAction} /></details>}
        {(clinicalStaff || history.synthetic_intake_enabled && session.account.role === 'patient') && !urgent && <details className={product ? 'portal-chat-context' : 'workflow-details'} open={!product || intakeConsent || Boolean(history.intake?.status === 'collecting')}><summary>{history.intake ? 'Intake and shared context' : 'Discuss symptoms'}</summary><section className="intake-panel" aria-label="Synthetic symptom intake">
          <h2>Symptom intake</h2>
          {!history.intake ? <>
            <label><input type="checkbox" checked={intakeConsent} onChange={event => setIntakeConsent(event.target.checked)} /> I confirm this is a synthetic case and agree to temporary session-only intake processing.</label>
            <button type="button" className="button secondary" disabled={!intakeConsent || activity !== 'idle' || pending !== null} onClick={() => intakeAction('start')}>Start synthetic intake</button>
            {memoryView?.active?.consent && !!memoryView.context?.items.length && <button type="button" className="button secondary" disabled={!intakeConsent || activity !== 'idle' || pending !== null} onClick={() => intakeAction('start', true)}>Start intake and confirm displayed history</button>}
          </> : <>
            <IntakeSummary live={history.inference_mode === 'live_groq'} value={history.intake} disabled={activity !== 'idle' || pending !== null} correct={key => {
              setDocumentId(null); setDraft(`Correct ${key}: `); textbox.current?.focus()
            }} />
            {history.intake.status === 'collecting' && <button type="button" className="button secondary" disabled={activity !== 'idle' || pending !== null} onClick={() => intakeAction('summary')}>Show intake summary</button>}
            {history.intake.status === 'summary' && intakeFields.some(key => !history.intake!.facts[key].addressed) && <button type="button" className="button secondary" disabled={activity !== 'idle' || pending !== null} onClick={() => intakeAction('continue')}>Continue intake</button>}
            <p>Choose New conversation to clear this intake and withdraw temporary processing consent. Urgency context requires the explicit selections below; no records are persisted automatically.</p>
            {clinicalStaff && <div aria-label="Synthetic urgency controls">
              {memoryView?.active?.consent && <label><input type="checkbox" checked={includeMemory} onChange={e => setIncludeMemory(e.target.checked)} /> Use this authorized profile’s memory for urgency context</label>}
              {!!reportRefs.length && <label><input type="checkbox" checked={includeReports} onChange={e => setIncludeReports(e.target.checked)} /> Use explicitly confirmed report transcriptions</label>}
              <button type="button" className="button secondary" disabled={activity !== 'idle' || pending !== null || history.intake.status === 'interrupted'} onClick={assessUrgency}>Assess synthetic urgency</button>
            </div>}
            {session.account.role === 'doctor' && history.drafts_enabled && <section aria-label="Synthetic clinical draft controls">
              <label><input type="checkbox" checked={draftConsent} onChange={e => setDraftConsent(e.target.checked)} /> I confirm the fictional-marker-v1 case and consent to a temporary clinician-only synthetic draft using the selected profile and report sources. No diagnosis, prescription or release.</label>
              <button type="button" className="button secondary" disabled={!draftConsent || !includeMemory || !memoryView?.active?.consent || activity !== 'idle' || pending !== null || history.intake.status === 'interrupted'} onClick={generateDraft}>Generate synthetic clinical draft</button>
              <p>Required fixture: reported “SYNTHETIC blue marker”, complete intake and a user-confirmed DemoMarkerA report. At most three generation attempts per conversation. Missing sources produce abstention.</p>
            </section>}
          </>}
        </section>{product && session.retained_sources_enabled && session.account.role === 'patient' && history.intake && <SourcePackets session={session} end={end} history={history} memory={memoryView} reports={reportRefs} disabled={activity !== 'idle' || pending !== null} />}</details>}

        {(!product || clinicalStaff) && (clinicalStaff || session.account.role === 'patient' && history.synthetic_intake_enabled) && !urgent && history.memory_enabled && history.turns.at(-1)?.reply.kind !== 'emergency' && (product ? <details className="portal-chat-context"><summary>Authorized case record</summary><ClinicalMemory session={session} end={end} disabled={activity !== 'idle' || pending !== null} changed={memoryChanged} onView={setMemoryView} history={history} /></details> : <ClinicalMemory session={session} end={end} disabled={activity !== 'idle' || pending !== null} changed={memoryChanged} onView={setMemoryView} history={history} />)}

        {!product && canAttach && <DocumentAttachment key={history.conversation_id} session={session} end={end} ready={clinicalStaff ? setDocumentId : () => {}} transcriptionOnly={!clinicalStaff} onReviewed={reportReviewed} removed={() => {
          active.current?.abort(); active.current = null
          setDocumentId(null); setPending(null); setReportRefs([]); reload()
        }} disabled={activity !== 'idle' || pending !== null} />}
        {session.account.role === 'doctor' && !urgent && openDraft && <ClinicalDraftView reference={openDraft} session={session} end={end} close={() => setOpenDraft(null)} careEnabled={history.care_enabled} />}
        {!product && session.retained_sources_enabled && session.account.role === 'patient' && !urgent && <WorkflowSection title="Share intake with a doctor" description="Explicitly retain a source-bound synthetic case packet"><SourcePackets session={session} end={end} history={history} memory={memoryView} reports={reportRefs} disabled={activity !== 'idle' || pending !== null} /></WorkflowSection>}
        {!product && session.account.role === 'patient' && history.care_enabled && !urgent && <WorkflowSection title="My care team" description="Select a fictional doctor or open your case workspace"><CarePanel session={session} end={end} /></WorkflowSection>}
        {!product && session.account.role === 'patient' && history.appointments_enabled && !urgent && <WorkflowSection title="My appointments" description="Confirm, reschedule or cancel a simulated booking"><Appointments session={session} selection={history.discovery} end={end} disabled={activity !== 'idle' || pending !== null} /></WorkflowSection>}
        {!product && session.account.role !== 'admin' && history.monitoring_enabled && !urgent && <WorkflowSection title="Recovery & follow-ups" description="Reminders and authorized progress check-ins"><MonitoringPanel session={session} end={end} /></WorkflowSection>}
        {product && canAttach && <dialog ref={attachmentDialog} className="portal-attachment-dialog" aria-label="Attach a report" onClose={() => setAttachmentOpen(false)}><button type="button" className="portal-action" onClick={() => setAttachmentOpen(false)}>Close attachment</button><DocumentAttachment key={history.conversation_id} session={session} end={end} ready={clinicalStaff ? setDocumentId : () => {}} transcriptionOnly={!clinicalStaff} onReviewed={reportReviewed} removed={() => { setDocumentId(null); setReportRefs([]) }} disabled={activity !== 'idle' || pending !== null || Boolean(urgent)} /></dialog>}
        <form className="chat-form" onSubmit={submit}>
          <label htmlFor="chat-message">Your message</label>
          <textarea id="chat-message" ref={textbox} maxLength={maxChatMessage} rows={2} value={draft}
            readOnly={!!urgent || activity !== 'idle' || pending !== null} onChange={event => setDraft(event.currentTarget.value)}
            aria-describedby="chat-hint" />
          <div className="chat-form-bottom">
            <p id="chat-hint">{clinicalStaff ? 'Knowledge questions: 400 characters. Medication/synthetic prescription text: 1,000 characters. ' : 'Up to 1,000 characters. '}Saved conversations require consent.</p>
            {product && canAttach && <button type="button" className="button secondary" onClick={() => setAttachmentOpen(true)} disabled={!!urgent || activity !== 'idle' || pending !== null}><WorkspaceIcon name="attach" />Attach report</button>}
            <button className="button primary" disabled={!!urgent || !draft.trim() || activity !== 'idle' || pending !== null}>Send message <Arrow /></button>
          </div>
        </form>
      </>}
    </section>
  </WorkspaceLayout>
}
