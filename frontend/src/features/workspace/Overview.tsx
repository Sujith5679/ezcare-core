import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { ApiError, caseReviewRequest, getCareState, memoryRequest, monitoringRequest, sessionDenied } from '../../api/client'
import type { CareCase, CareState, ClinicalRecord, MemoryView, Profile, ReviewState, Session, SessionDenied } from '../../api/client'
import { appointmentRequest } from '../../api/appointments'
import type { AppointmentWorkspace } from '../../api/appointments'
import { monitoringList, validRecoveryReview } from '../../api/monitoring'
import type { MonitoringList, RecoveryReview } from '../../api/monitoring'
import { Link } from '../../ui'
import type { Navigate } from '../../ui'
import { WorkspaceIcon } from './WorkspaceIcon'
import type { IconName } from './WorkspaceIcon'
import { BookingPreview, scheduledBookings, useSchedule } from './Schedule'

type Data<T> = { status: 'ready'; value: T } | { status: 'loading' | 'unavailable' | 'error' }
type ReviewedCase = { entry: CareCase; review: ReviewState | null }
type OverviewData = { appointments: Data<AppointmentWorkspace>; care: Data<CareState>; reviews: Data<ReviewedCase[]>; memory: Data<MemoryView>; monitoring: Data<MonitoringList>; alerts: Data<RecoveryReview[]> }
const loading = { status: 'loading' } as const
const unavailable = { status: 'unavailable' } as const
const initial: OverviewData = { appointments: loading, care: loading, reviews: loading, memory: loading, monitoring: loading, alerts: loading }

function useOverview(session: Session, end: SessionDenied) {
  const [snapshot, setSnapshot] = useState<{ session: Session; data: OverviewData } | null>(null)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    const patient = session.account.role === 'patient'
    async function read<T>(enabled: boolean, fetchValue: () => Promise<T>): Promise<Data<T>> {
      if (!enabled) return unavailable
      try { return { status: 'ready', value: await fetchValue() } }
      catch (failure) { if (!signal.aborted && failure instanceof ApiError && failure.status === 401) sessionDenied(failure, end); return { status: 'error' } }
    }
    function set<K extends keyof OverviewData>(key: K, value: OverviewData[K]) {
      if (!signal.aborted) setSnapshot(previous => ({ session, data: { ...(previous?.session === session ? previous.data : initial), [key]: value } }))
    }
    void read(Boolean(patient && session.appointments_enabled), () => appointmentRequest(session, signal)).then(value => set('appointments', value))
    void read(Boolean(patient && session.retained_sources_enabled && session.family_storage_allowed), () => memoryRequest(session, '', undefined, signal)).then(value => set('memory', value))
    void read(Boolean(session.care_enabled), () => getCareState(session, signal)).then(async care => {
      set('care', care)
      if (care.status !== 'ready') { set('reviews', care); return }
      const assigned = care.value.cases.filter(entry => entry.state === 'assigned' && entry.consent && (patient ? entry.patient_id === care.value.actor_id : entry.doctor_id === care.value.actor_id)).slice(0, 6)
      const reviews: ReviewedCase[] = []
      for (const entry of assigned) {
        if (signal.aborted) return
        try { reviews.push({ entry, review: await caseReviewRequest(session, entry.id, signal) }) }
        catch { reviews.push({ entry, review: null }) }
      }
      set('reviews', { status: 'ready', value: reviews })
    })
    void read(Boolean(session.monitoring_enabled), () => monitoringList(session, signal)).then(async monitoring => {
      set('monitoring', monitoring)
      if (monitoring.status !== 'ready') { set('alerts', monitoring); return }
      if (patient) { set('alerts', unavailable); return }
      const selected = monitoring.value.plans.slice(0, 8)
      set('alerts', await read(true, async () => {
        const results = []
        for (const view of selected) {
          const result = await monitoringRequest<RecoveryReview>(session, `/${view.plan.id}/review`, signal)
          if (!validRecoveryReview(result)) throw new Error('Invalid alert review')
          results.push(result)
        }
        return results
      }))
    })
    return () => controller.abort()
  }, [session, end, attempt])
  return { data: snapshot?.session === session ? snapshot.data : initial, retry: () => { setSnapshot(null); setAttempt(value => value + 1) } }
}

function Card({ title, icon, action, children }: { title: string; icon: IconName; action?: ReactNode; children: ReactNode }) {
  return <section className="portal-card"><header className="portal-card-title"><WorkspaceIcon name={icon} /><h2>{title}</h2>{action}</header><div className="portal-card-content">{children}</div></section>
}

function DataView<T>({ state, children, retry }: { state: Data<T>; children: (value: T) => ReactNode; retry: () => void }) {
  if (state.status === 'ready') return children(state.value)
  if (state.status === 'loading') return <p className="portal-empty" role="status">Loading…</p>
  if (state.status === 'error') return <p className="portal-empty" role="alert">Could not load these records. <button className="text-button" type="button" onClick={retry}>Retry</button></p>
  return <p className="portal-empty">This workflow is unavailable for this account.</p>
}

function formatDate(date: string | number) {
  const value = new Date(date)
  return Number.isFinite(value.getTime()) ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(value) : 'Time unavailable'
}

const human = (value: string) => value.replaceAll('_', ' ')
const reviewTone = (status?: ReviewState['review_state']) => status === 'emergency_interrupted' ? 'urgent' : status === 'needs_information' || !status ? 'attention' : status === 'simulated_approved' ? 'complete' : 'pending'
const recordsOf = (value: MemoryView, ...categories: ClinicalRecord['category'][]) => value.records
  .filter(record => categories.includes(record.category) && record.origin !== 'ai_inference' && (!record.source_expires_at || Date.parse(record.source_expires_at) > Date.now()))
  .sort((a, b) => Date.parse(b.observed_at) - Date.parse(a.observed_at))

function AssistantCard({ go, doctor, start }: { go: Navigate; doctor?: boolean; start: (question: string) => void }) {
  const [question, setQuestion] = useState('')
  function send(event: FormEvent) { event.preventDefault(); if (question.trim()) start(question.trim()) }
  return <Card title={doctor ? 'AI Clinical Assistant' : 'EzCare AI Health Assistant'} icon="sparkles">
    <form className="portal-ask" onSubmit={send}><input aria-label="Ask EzCare" value={question} onChange={event => setQuestion(event.currentTarget.value)} placeholder="Ask an educational question…" maxLength={1000} /><button type="submit" aria-label="Open question in chat" disabled={!question.trim()}><WorkspaceIcon name="send" /></button></form>
    <div className="portal-chips"><button type="button" onClick={() => start('What is drug absorption?')}>Medication education</button><Link to="/chat" go={go}>{doctor ? 'Open assistant' : 'Discuss symptoms'}</Link><Link to={doctor ? '/patient-records' : '/reports'} go={go}>Review documents</Link></div>
  </Card>
}

function LatestMessage({ reviews, role, go }: { reviews: ReviewedCase[]; role: 'patient' | 'doctor'; go: Navigate }) {
  const recent = reviews.flatMap(({ entry, review }) => (review?.messages ?? []).filter(message => message.role !== role).map(message => ({ entry, message })))
    .sort((a, b) => Date.parse(b.message.recorded_at) - Date.parse(a.message.recorded_at))[0]
  if (!recent) return <p className="portal-empty">{reviews.some(item => !item.review) ? 'Some conversation access needs rechecking.' : 'No recent messages.'}</p>
  const unread = reviews.reduce((count, entry) => count + (entry.review?.unread_messages ?? 0), 0)
  return <><p className="portal-message-preview">{recent.message.text}</p><small className="portal-muted">{formatDate(recent.message.recorded_at)}{unread > 0 && ` · ${unread} unread`}</small><div><Link className="portal-action" to={`/consultations?case=${encodeURIComponent(recent.entry.id)}`} go={go}>Open conversation</Link></div></>
}

export function ConversationNotifications({ session, end, go }: { session: Session; end: SessionDenied; go: Navigate }) {
  const { data, retry } = useOverview(session, end)
  return <Card title="Conversation notifications" icon="message"><DataView state={data.reviews} retry={retry}>{reviews => {
    const unread = reviews.filter(item => item.review?.unread_messages)
    return unread.length ? <ul className="portal-list">{unread.map(({ entry, review }) => <li key={entry.id}><span>{review?.unread_messages} unread in case {entry.id.slice(0, 8)}</span><Link className="portal-action" to={`/consultations?case=${encodeURIComponent(entry.id)}`} go={go}>Open conversation</Link></li>)}</ul> : <p className="portal-empty">{reviews.some(item => !item.review) ? 'Some conversation access needs rechecking.' : 'No unread case messages.'}</p>
  }}</DataView></Card>
}

const vitalLabels = [ ['blood_pressure', 'Blood pressure'], ['heart_rate', 'Heart rate'], ['weight', 'Weight'], ['blood_oxygen', 'Blood oxygen'] ] as const

export function PatientOverview({ session, end, profile, profileError, go, start }: { session: Session; end: SessionDenied; profile?: Profile | null; profileError: string; go: Navigate; start: (question: string) => void }) {
  const { data, retry } = useOverview(session, end)
  const schedule = useSchedule(session, end)
  const link = (path: string, label: string) => <Link className="portal-card-link" to={path} go={go}>{label}<WorkspaceIcon name="chevron" /></Link>
  return <div className="portal-overview">
    <section className="portal-card portal-welcome"><h1>{profile ? `Welcome, ${profile.display_name}` : 'Your health workspace'}</h1>
      <p>{profileError || (profile === undefined ? 'Loading your profile…' : !profile ? 'Set up your profile to personalize your workspace.' : 'Here’s an overview of your care and upcoming activities.')}</p>
      {profile === null && !profileError && <Link className="portal-action" to="/profile" go={go}>Set up profile</Link>}
      <div className="portal-plan-strip"><strong>Care plan</strong><DataView state={data.monitoring} retry={retry}>{value => {
        const active = value.plans.find(item => item.plan.state === 'active' && item.plan.consented)
        if (!active) return <span>{value.authorization_unavailable ? 'Plan authorization unavailable.' : 'No active care plan.'}</span>
        const complete = active.jobs.filter(job => job.state === 'completed').length
        const upcoming = active.jobs.filter(job => ['pending', 'delivered'].includes(job.state)).sort((a,b) => a.due_at - b.due_at)[0]
        return <div className="portal-plan-progress"><span>{complete} of {active.jobs.length} scheduled check-ins completed</span>{active.jobs.length > 0 && <progress aria-label="Completed care plan check-ins" max={active.jobs.length} value={complete} />}<small>{upcoming ? `Next follow-up · ${formatDate(upcoming.due_at * 1000)}` : 'No remaining check-ins scheduled.'}</small></div>
      }}</DataView></div>
    </section>
    <div className="portal-grid">
      <div className="portal-column">
        <Card title="Upcoming appointment" icon="calendar" action={link('/appointments', 'View appointments')}>{!session.test_workflows
          ? schedule.error ? <p role="alert">{schedule.error}</p> : schedule.data ? <BookingPreview bookings={scheduledBookings(schedule.data).slice(0, 1)} empty="No upcoming practice bookings." /> : <p role="status">Loading schedule…</p>
          : <DataView state={data.appointments} retry={retry}>{value => {
          const next = [...value.upcoming].sort((a, b) => Date.parse(a.slot) - Date.parse(b.slot))[0]
          if (!next) return <p className="portal-empty">{value.consented ? 'No upcoming appointments.' : 'Choose whether to keep appointment records in My Appointments.'}</p>
          return <div className="portal-feature-row"><span className="portal-tile"><WorkspaceIcon name="calendar" /></span><div><strong>{next.provider_name}</strong><p>{formatDate(next.slot)}</p><span className="portal-status">{human(next.state)} · simulated</span></div></div>
        }}</DataView>}</Card>
        <Card title="Today’s medications" icon="pill" action={link('/medications', 'Medication history')}><DataView state={data.memory} retry={retry}>{value => {
          const meds = recordsOf(value, 'current_medications').slice(0, 5)
          return meds.length ? <ul className="portal-list">{meds.map(record => <li key={record.fact_id}><div><strong>{human(record.key)}</strong><p>{record.value}</p></div><small>Recorded {formatDate(record.observed_at)}</small></li>)}</ul> : <p className="portal-empty">{value.active?.consent ? 'No medications recorded.' : 'Choose a consented record set to view medications.'}</p>
        }}</DataView></Card>
        <div className="portal-pair">
          <Card title="Recent follow-up" icon="clock" action={link('/care-plans', 'View plan')}><DataView state={data.monitoring} retry={retry}>{value => {
            const reported = value.plans.flatMap(view => view.observations).filter(item => item.status === 'completed').sort((a,b) => Date.parse(b.recorded_at) - Date.parse(a.recorded_at))[0]
            return reported ? <><p>{reported.answers.progress ?? reported.answers.symptoms ?? 'Check-in received.'}</p><small className="portal-muted">Patient report · {formatDate(reported.recorded_at)}</small></> : <p className="portal-empty">No completed follow-ups.</p>
          }}</DataView></Card>
          <Card title="Latest doctor message" icon="message"><DataView state={data.reviews} retry={retry}>{value => <LatestMessage reviews={value} go={go} role="patient" />}</DataView></Card>
        </div>
        <AssistantCard go={go} start={start} />
      </div>
      <div className="portal-column">
        <Card title="Health overview" icon="activity" action={link('/health-tracker', 'Health tracker')}><DataView state={data.memory} retry={retry}>{value => {
          const entries = recordsOf(value, 'observation')
          const symptoms = recordsOf(value, 'symptom_assessment')[0]
          return <><dl className="portal-vitals">{vitalLabels.map(([key, label]) => { const entry = entries.find(row => row.key === key); return <div key={key}><dt>{label}</dt><dd>{entry ? entry.value : '—'}</dd><small>{entry ? formatDate(entry.observed_at) : 'No reading'}</small></div> })}</dl><div className="portal-symptoms"><strong>Symptom progress</strong><p>{symptoms ? symptoms.value : 'No symptom progress recorded.'}</p></div></>
        }}</DataView></Card>
        <Card title="Recent medical records" icon="folder" action={link('/reports', 'View records')}><DataView state={data.memory} retry={retry}>{value => {
          const records = recordsOf(value, 'document_reference', 'report_finding').slice(0, 4)
          return records.length ? <ul className="portal-list">{records.map(record => <li key={record.fact_id}><WorkspaceIcon name="file" /><div><strong>{human(record.key)}</strong><p>{record.source} · {formatDate(record.observed_at)}</p></div></li>)}</ul> : <p className="portal-empty">No saved medical records.</p>
        }}</DataView></Card>
        <Card title="Tasks and reminders" icon="bell" action={link('/notifications', 'Notifications')}><DataView state={data.monitoring} retry={retry}>{value => {
          const upcoming = value.plans.filter(view => view.plan.consented && ['active','scheduled'].includes(view.plan.state)).flatMap(view => view.jobs.filter(job => ['pending','delivered'].includes(job.state))).sort((a,b) => a.due_at-b.due_at).slice(0,5)
          return upcoming.length ? <ul className="portal-list">{upcoming.map(job => <li key={job.id}><WorkspaceIcon name="clock" /><div><strong>Follow-up check-in</strong><p>{formatDate(job.due_at * 1000)}</p></div><small>{human(job.state)}</small></li>)}</ul> : <p className="portal-empty">{value.authorization_unavailable ? 'Reminders cannot be verified.' : 'No scheduled reminders.'}</p>
        }}</DataView></Card>
      </div>
    </div>
  </div>
}

export function DoctorOverview({ session, end, go, start }: { session: Session; end: SessionDenied; go: Navigate; start: (question: string) => void }) {
  const { data, retry } = useOverview(session, end)
  const schedule = useSchedule(session, end)
  const today = scheduledBookings(schedule.data, true)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const care = data.care.status === 'ready' ? data.care.value : null
  const doctor = care?.doctors.find(person => person.id === care.actor_id)
  const completed = data.reviews.status === 'ready' ? data.reviews.value.every(item => item.review) : false
  const pending = completed && data.reviews.status === 'ready' ? data.reviews.value.filter(r => r.review?.review_state === 'pending' || r.review?.review_state === 'modified').length : null
  const alerts = data.alerts.status === 'ready' ? data.alerts.value.flatMap(r => r.alerts.filter(a => a.state !== 'resolved')) : null
  const unread = completed && data.reviews.status === 'ready' && data.reviews.value.every(item => item.review?.unread_messages !== undefined)
    ? data.reviews.value.reduce((count, item) => count + (item.review?.unread_messages ?? 0), 0) : null
  const recent = data.reviews.status === 'ready' ? data.reviews.value.flatMap(({ entry, review }) => (review?.audit ?? []).map(event => ({ entry, event }))).sort((a,b) => Date.parse(b.event.recorded_at)-Date.parse(a.event.recorded_at)).slice(0,4) : []
  return <div className="portal-overview">
    <section className="portal-card portal-welcome"><h1>Doctor dashboard</h1><p>{doctor ? `${doctor.profile.display_name} · ${doctor.profile.specialties.map(human).join(', ')} · ${human(doctor.status)}` : 'Review assigned cases, consultations, and patient monitoring.'}</p>
      <div className="portal-stats">
        <div><span><WorkspaceIcon name="calendar" />Today’s appointments</span><strong>{schedule.data ? today.length : '—'}</strong><small>{schedule.data ? 'Local practice bookings' : 'Schedule unavailable'}</small></div>
        <div><span><WorkspaceIcon name="clipboard" />Pending reviews</span><strong>{pending ?? '—'}</strong><small>{completed ? 'Recent authorized cases' : 'Review status unavailable'}</small></div>
        <div><span><WorkspaceIcon name="activity" />Monitoring alerts</span><strong>{alerts?.length ?? '—'}</strong><small>{alerts ? 'Active alerts' : 'Alert count unavailable'}</small></div>
        <div><span><WorkspaceIcon name="message" />Unread messages</span><strong>{unread ?? '—'}</strong><small>{unread === null ? 'Read receipts unavailable' : 'Authorized case messages'}</small></div>
      </div>
    </section>
    <div className="portal-grid portal-grid-doctor"><div className="portal-column">
      <Card title="Clinical review queue" icon="clipboard" action={<Link className="portal-card-link" to="/review" go={go}>Open queue<WorkspaceIcon name="chevron" /></Link>}>
        <DataView state={data.reviews} retry={retry}>{items => items.length ? <>
          <div className="portal-table-tools"><input type="search" aria-label="Filter cases" placeholder="Find a case…" value={query} onChange={e => setQuery(e.target.value)} /><select aria-label="Review status" value={filter} onChange={e => setFilter(e.target.value)}><option value="all">All statuses</option><option value="pending">Pending review</option><option value="needs_information">Needs information</option><option value="simulated_approved">Reviewed</option></select></div>
          <table className="portal-table"><thead><tr><th>Case</th><th>Presenting concern</th><th>Review status</th><th>Submitted</th><th>Actions</th></tr></thead><tbody>{items.filter(({ entry, review }) => (filter === 'all' || review?.review_state === filter) && `${entry.id} ${review?.current_revision?.content.source_draft.clinical_case_summary?.find(field => field.label === 'symptoms')?.value ?? ''}`.toLowerCase().includes(query.trim().toLowerCase())).map(({ entry, review }) => {
            const concern = review?.current_revision?.content.source_draft.clinical_case_summary?.find(field => field.label === 'symptoms')?.value
            return <tr key={entry.id}><td data-label="Case"><strong>Case {entry.id.slice(0,8)}</strong></td><td data-label="Concern">{concern ?? '—'}</td><td data-label="Status"><span className="portal-status" data-tone={reviewTone(review?.review_state)}>{review ? human(review.review_state) : 'Access needs rechecking'}</span></td><td data-label="Submitted">{review?.current_revision ? formatDate(review.current_revision.created_at) : '—'}</td><td data-label="Actions"><Link className="portal-action" to={`/review?case=${encodeURIComponent(entry.id)}`} go={go}>Open case</Link></td></tr>
          })}</tbody></table>
        </> : <p className="portal-empty">No assigned cases.</p>}</DataView>
      </Card>
      <Card title="Patient monitoring and alerts" icon="activity" action={<Link className="portal-card-link" to="/alerts" go={go}>Review alerts<WorkspaceIcon name="chevron" /></Link>}><DataView state={data.alerts} retry={retry}>{value => {
        const active = value.flatMap(item => item.alerts.filter(alert => alert.state !== 'resolved')).slice(0,5)
        return active.length ? <ul className="portal-list">{active.map(alert => <li key={alert.id}><div><strong>{human(alert.kind)}</strong><p>{alert.finding.reason}</p><small>{formatDate(alert.updated_at)}</small></div><span className="portal-status">{human(alert.state)}</span></li>)}</ul> : <p className="portal-empty">No active monitoring alerts.</p>
      }}</DataView></Card>
    </div><div className="portal-column">
      <Card title="Today’s schedule" icon="calendar" action={<Link className="portal-card-link" to="/appointments" go={go}>Schedule<WorkspaceIcon name="chevron" /></Link>}>{schedule.data ? <BookingPreview bookings={today} empty="No practice bookings today." /> : <p className="portal-empty">{schedule.error || (session.test_workflows ? 'Doctor scheduling is unavailable for these sample accounts.' : 'Loading schedule…')}</p>}</Card>
      <AssistantCard go={go} doctor start={start} />
      <Card title="Recent messages" icon="message"><DataView state={data.reviews} retry={retry}>{value => <LatestMessage reviews={value} go={go} role="doctor" />}</DataView></Card>
      <Card title="Recent activity" icon="clock"><DataView state={data.reviews} retry={retry}>{() => recent.length ? <ul className="portal-list">{recent.map(({ entry, event }) => <li key={`${entry.id}-${event.sequence}`}><div><strong>{human(event.action)}</strong><p>Case {entry.id.slice(0,8)} · {formatDate(event.recorded_at)}</p></div></li>)}</ul> : <p className="portal-empty">{completed ? 'No recent case activity.' : 'Case activity could not be checked.'}</p>}</DataView></Card>
    </div></div>
  </div>
}
