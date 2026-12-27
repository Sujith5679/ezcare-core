import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { createMemoryProfile, memoryCategories, memoryHistory, memoryRequest, sessionDenied } from './api/client'
import type { ChatHistory, ClinicalRecord, MemoryCategory, MemoryView, Session, SessionDenied } from './api/client'

type Props = { session: Session; end: SessionDenied; disabled: boolean; changed?: () => void; onView?: (view: MemoryView | null) => void; history?: ChatHistory; initialCategory?: MemoryCategory }

export function ClinicalMemory({ session, end, disabled, changed, onView, history, initialCategory = 'medical_history' }: Props) {
  const [view, setView] = useState<MemoryView | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [label, setLabel] = useState('')
  const [consent, setConsent] = useState(false)
  const [category, setCategory] = useState<MemoryCategory>(initialCategory)
  const [key, setKey] = useState(initialCategory === 'observation' ? 'blood_pressure' : initialCategory)
  const [value, setValue] = useState('')
  const [source, setSource] = useState('Synthetic person report')
  const [reference, setReference] = useState('synthetic:manual-entry')
  const [origin, setOrigin] = useState<'patient_reported' | 'extracted' | 'ai_inference'>('patient_reported')
  const [review, setReview] = useState('')
  const [tags, setTags] = useState('')
  const [editing, setEditing] = useState<ClinicalRecord | null>(null)
  const [revisions, setRevisions] = useState<ClinicalRecord[]>([])
  const [fields, setFields] = useState<string[]>([])
  const active = useRef<AbortController | null>(null)
  const previous = useRef<string | null>(null)
  const symptoms = history?.intake?.facts.symptoms.value ?? ''

  useEffect(() => {
    const controller = new AbortController()
    async function refresh() {
      try {
        const next = await memoryRequest(session, `?symptoms=${encodeURIComponent(symptoms)}`, undefined, controller.signal)
        if (controller.signal.aborted) return
        const stamp = next.active ? `${next.active.id}:${next.active.revision}` : 'none'
        if (changed && previous.current !== null && previous.current !== stamp) { onView?.(null); changed(); return }
        previous.current = stamp
        setView(next); onView?.(next)
      } catch (failure) {
        if (controller.signal.aborted || sessionDenied(failure, end)) return
        setView(null); onView?.(null); setError('Memory could not be loaded. Stored context is withheld until access can be checked.')
      }
    }
    void refresh()
    const timer = setInterval(() => void refresh(), 10_000)
    const visible = () => { if (document.visibilityState === 'visible') void refresh() }
    document.addEventListener('visibilitychange', visible)
    return () => { controller.abort(); clearInterval(timer); document.removeEventListener('visibilitychange', visible) }
  }, [session, end, onView, changed, symptoms])

  useEffect(() => () => active.current?.abort(), [])

  async function perform(work: (signal: AbortSignal) => Promise<unknown>) {
    if (active.current || disabled) return
    const controller = new AbortController()
    active.current = controller; setBusy(true); setError('')
    try {
      await work(controller.signal)
      if (!controller.signal.aborted) {
        if (changed) { onView?.(null); changed() }
        else setView(await memoryRequest(session, '', undefined, controller.signal))
      }
    } catch (failure) {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) {
        setView(null); onView?.(null)
        setError('Memory operation was not confirmed. Refresh and review the profile before trying again; no clinical verification is implied.')
      }
    } finally {
      if (active.current === controller) { active.current = null; setBusy(false) }
    }
  }

  function mutation() { return { profile_id: view!.active!.id, operation_id: crypto.randomUUID(), expected_revision: view!.active!.revision } }
  function choose(record: ClinicalRecord) {
    setEditing(record); setCategory(record.category); setKey(record.key); setValue(record.value)
    setOrigin(record.origin === 'clinician_verified' ? 'patient_reported' : record.origin)
    setSource(record.source); setReference(record.source_ref); setReview(''); setTags(record.tags.join(', '))
  }
  function save(event: FormEvent) {
    event.preventDefault()
    void perform(signal => memoryRequest(session, '/facts', { ...mutation(), fact_id: editing?.fact_id ?? null,
      category, key, value, origin, source, source_ref: reference,
      uncertainty: origin === 'patient_reported' ? 'unverified' : 'needs_confirmation',
      observed_at: editing?.observed_at ?? null,
      source_expires_at: editing?.source_expires_at ?? null,
      review_after: review ? new Date(review).toISOString() : editing?.review_after ?? null,
      tags: tags.split(',').map(t => t.trim()).filter(Boolean) }, signal))
  }
  const blocked = busy || disabled
  return <section className="memory-panel" aria-label="Synthetic clinical memory">
    <h2>{session.account.role === 'patient' ? 'My medical history · Fictional records' : 'Clinical memory · Synthetic profiles only'}</h2>
    <p>Records belong to the explicitly selected fictional profile. Chat messages are temporary; only the records you choose to save persist.</p>
    {error && <p role="alert">{error}</p>}
    {!view ? <button type="button" className="button secondary" disabled={blocked} onClick={changed}>Refresh memory</button> : <>
      <label>{session.account.role === 'patient' ? 'Medical record set' : 'Active synthetic profile'}<select aria-label={session.account.role === 'patient' ? 'Medical record set' : 'Active synthetic profile'} disabled={blocked} value={view.active?.id ?? ''} onChange={e => {
        const profile_id = e.target.value || null
        void perform(signal => memoryRequest(session, '/select', { profile_id }, signal))
      }}><option value="">No selected profile</option>{view.profiles.map(p => <option key={p.id} value={p.id}>{p.label}</option>)}</select></label>
      <form onSubmit={event => { event.preventDefault(); void perform(async signal => {
        const created = await createMemoryProfile(session, `SYNTHETIC ${label.trim()}`, crypto.randomUUID(), signal)
        await memoryRequest(session, '/select', { profile_id: created.profile_id }, signal)
      }) }}>
        <label>{session.account.role === 'patient' ? 'Record set name' : 'Synthetic profile name'}<input aria-label={session.account.role === 'patient' ? 'Record set name' : 'Synthetic profile name'} maxLength={65} value={label} disabled={blocked} onChange={e => setLabel(e.target.value)} /></label>
        <button className="button secondary" disabled={blocked || !label.trim() || view.profiles.length >= 8}>{session.account.role === 'patient' ? 'Create medical record set' : 'Create synthetic profile'}</button>
      </form>
      {view.active && <>
        <p><strong>{view.active.label} · Memory consent {view.active.consent ? 'granted' : 'not granted'} · Revision {view.active.revision}</strong></p>
        {!view.active.consent ? <>
          <label><input type="checkbox" checked={consent} disabled={blocked} onChange={e => setConsent(e.target.checked)} /> I consent to storing and retrieving this synthetic profile’s clinical records.</label>
          <button type="button" className="button secondary" disabled={blocked || !consent} onClick={() => void perform(signal => memoryRequest(session, '/consent', { ...mutation(), action: 'grant', notice_version: 'synthetic-clinical-memory-v1' }, signal))}>Grant memory consent</button>
          <p>Consent is limited to synthetic storage and retrieval. A new grant does not reopen records from a revoked grant.</p>
        </> : <>
          <button type="button" className="button secondary" disabled={blocked} onClick={() => void perform(signal => memoryRequest(session, '/consent', { ...mutation(), action: 'revoke', notice_version: 'synthetic-clinical-memory-v1' }, signal))}>Revoke memory consent</button>
          <details open={!!editing}><summary>{editing ? 'Correct recorded fact' : 'Add a clinical fact'}</summary>
            <form aria-label="Clinical fact editor" onSubmit={save}>
              <label>Fact category<select aria-label="Fact category" disabled={blocked || !!editing} value={category} onChange={e => { setCategory(e.target.value as MemoryCategory); setKey(e.target.value) }}>{memoryCategories.map(c => <option key={c} value={c}>{c.replaceAll('_', ' ')}</option>)}</select></label>
              <label>Fact key<input aria-label="Fact key" pattern="[a-z][a-z0-9_]*" maxLength={60} required disabled={blocked || !!editing} value={key} onChange={e => setKey(e.target.value)} /></label>
              <label>Reported fact<textarea aria-label="Reported fact" maxLength={1000} required disabled={blocked} value={value} onChange={e => setValue(e.target.value)} /></label>
              <label>Information origin<select aria-label="Information origin" disabled={blocked} value={origin} onChange={e => setOrigin(e.target.value as typeof origin)}><option value="patient_reported">Patient reported</option><option value="extracted">Extracted finding — unverified</option><option value="ai_inference">AI inference — unverified</option></select></label>
              <label>Original source wording<textarea aria-label="Original source wording" maxLength={1000} required disabled={blocked} value={source} onChange={e => setSource(e.target.value)} /></label>
              <label>Source reference<input aria-label="Source reference" maxLength={250} required disabled={blocked} value={reference} onChange={e => setReference(e.target.value)} /></label>
              <label>Review after (optional)<input aria-label="Review after" type="datetime-local" disabled={blocked} value={review} onChange={e => setReview(e.target.value)} /></label>
              <label>Relevant symptom tags (optional, comma separated)<input aria-label="Relevant symptom tags" disabled={blocked} maxLength={240} value={tags} onChange={e => setTags(e.target.value)} /></label>
              <button className="button secondary" disabled={blocked || !value.trim()}>{editing ? 'Save correction' : 'Save clinical fact'}</button>
              {editing && <button type="button" className="button secondary" disabled={blocked} onClick={() => { setEditing(null); setValue('') }}>Cancel correction</button>}
            </form>
          </details>
          <details open={!!editing}><summary>Recorded facts ({view.records.length})</summary>
            {view.records.map(record => <article className="memory-fact" key={record.fact_id}>
              <h3>{record.key.replaceAll('_', ' ')} · Revision {record.revision}</h3><p>{record.value}</p>
              <p>{record.origin.replaceAll('_', ' ')} · {record.verification.replaceAll('_', ' ')} · {record.uncertainty.replaceAll('_', ' ')}</p>
              <p>Recorded {record.recorded_at}; observed {record.observed_at}. Consent grant {record.consent_epoch}.</p>
              <details><summary>Original memory source</summary><p>{record.source}</p><p>{record.source_ref}</p></details>
              <button type="button" className="button secondary" disabled={blocked} onClick={() => choose(record)}>Correct record {record.key.replaceAll('_', ' ')}</button>
              <button type="button" className="button secondary" disabled={blocked} onClick={async () => {
                const controller = new AbortController()
                active.current = controller; setBusy(true)
                try { const result = await memoryHistory(session, record.fact_id, view.active!, controller.signal); if (!controller.signal.aborted) setRevisions(result.facts) }
                catch (failure) { if (!sessionDenied(failure, end)) { setRevisions([]); setError('Revision history is unavailable.') } }
                finally { if (active.current === controller) { active.current = null; setBusy(false) } }
              }}>Revision history {record.key.replaceAll('_', ' ')}</button>
              <button type="button" className="button secondary" disabled={blocked} onClick={() => void perform(signal => memoryRequest(session, '/delete-fact', { ...mutation(), fact_id: record.fact_id }, signal))}>Delete record {record.key.replaceAll('_', ' ')}</button>
            </article>)}
          </details>
          {!!revisions.length && <section aria-label="Fact revision history"><h3>Correction history · Latest 20 revisions</h3>{revisions.map(r => <p key={r.revision}>Revision {r.revision}: {r.value} ({r.recorded_at}; {r.origin.replaceAll('_', ' ')})</p>)}</section>}
          {view.context && <section aria-label="Relevant historical context">
            <h3>Prior context for intake</h3>
            <p>Review these prior facts before confirming them for a new intake. Stale, conflicting, unavailable-source and AI-inferred information requires clarification and is not reused as an answer.</p>
            {view.context.items.map(i => <p key={i.fact.fact_id}>{i.fact.key.replaceAll('_', ' ')}: {i.fact.value} · {i.fact.origin.replaceAll('_', ' ')} · {i.stale ? 'OUTDATED · ' : ''}{i.conflicting ? 'CONFLICT · ' : ''}{i.source_unavailable ? 'SOURCE UNAVAILABLE · ' : ''}Confirmation required</p>)}
            <p>Missing context: {view.context.missing.join(', ') || 'No required category missing'}. {view.context.truncated && 'Context limit reached; omitted information is not assumed absent.'}</p>
          </section>}
          {history?.intake?.status === 'summary' && <section aria-label="Save selected intake facts">
            <h3>Choose intake facts to persist</h3>
            {['medical_history', 'allergies', 'medications', 'risk_factors', 'symptoms'].map(f => <label key={f}><input type="checkbox" disabled={blocked} checked={fields.includes(f)} onChange={e => setFields(old => e.target.checked ? [...old, f] : old.filter(v => v !== f))} /> Save {f.replaceAll('_', ' ')}</label>)}
            <button type="button" className="button secondary" disabled={blocked || !fields.length} onClick={() => void perform(signal => memoryRequest(session, '/save-intake', { ...mutation(), conversation_id: history.conversation_id, revision: history.revision, fields }, signal))}>Persist selected intake facts</button>
          </section>}
        </>}
        <button type="button" className="button secondary" disabled={blocked} onClick={() => void perform(signal => memoryRequest(session, '/erase', mutation(), signal))}>Erase profile and all recorded revisions</button>
      </>}
    </>}
    {busy && <p role="status">Checking and updating synthetic memory…</p>}
  </section>
}
