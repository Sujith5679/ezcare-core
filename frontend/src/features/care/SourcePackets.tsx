import { useEffect, useRef, useState } from 'react'
import { sessionDenied } from '../../api/client'
import type { CareDoctor, CareState, ChatHistory, DraftReference, MemoryView, ReportReference, Session, SessionDenied } from '../../api/client'
import { request } from '../../api/transport'
import { ClinicalDraftView } from '../../ClinicalDraftView'

type Packet = { id: string; patient_profile: string; doctor_id: string; revision: number; case_id: string | null; has_draft: boolean; source_current: boolean; expires_at: number; snapshot_sha256: string }
type Listing = { synthetic_only: true; retention_hours: 24; packets: Packet[] }

export function SourcePackets({ session, end, history, memory, reports = [], disabled = false }: {
  session: Session; end: SessionDenied; history?: ChatHistory; memory?: MemoryView | null; reports?: ReportReference[]; disabled?: boolean
}) {
  const [data, setData] = useState<Listing | null>(null), [doctors, setDoctors] = useState<CareDoctor[]>([])
  const [doctor, setDoctor] = useState(''), [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState(''), [notice, setNotice] = useState(''), [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0), [draft, setDraft] = useState<DraftReference | null>(null)
  const active = useRef<AbortController | null>(null)
  const patient = session.account.role === 'patient'
  const hasIntake = !!history?.intake
  const sourceStamp = JSON.stringify([history?.conversation_id, history?.revision, memory?.active?.id, memory?.active?.revision, doctor, reports])
  const consent = confirmation === sourceStamp
  useEffect(() => {
    const c = new AbortController()
    void request<Listing>('/care/sources', { session, signal: c.signal }).then(v => {
      if (v.synthetic_only !== true || v.retention_hours !== 24 || !Array.isArray(v.packets) || v.packets.length > 16) throw new Error('Invalid source metadata')
      if (!c.signal.aborted) { setData(v); setError('') }
    }).catch(e => { if (!c.signal.aborted && !sessionDenied(e, end)) { setData(null); setError('Retained source access could not be verified.') } })
    if (patient && hasIntake && memory?.active?.consent) {
      void request<CareState>('/care/state', { session, signal: c.signal }).then(v => { if (!c.signal.aborted) setDoctors(v.doctors.filter(d => d.status === 'simulated_verified' && d.profile.available_from && d.profile.available_until && Date.parse(d.profile.available_from) <= Date.now() && Date.parse(d.profile.available_until) > Date.now())) })
        .catch(e => { if (!c.signal.aborted && !sessionDenied(e, end)) setError('The fictional doctor directory is unavailable.') })
    }
    return () => { c.abort(); active.current?.abort() }
  }, [session, end, attempt, patient, history?.conversation_id, hasIntake, memory?.active?.consent])
  async function action(path: string, method: 'POST' | 'DELETE', body?: object) {
    if (active.current || disabled) return
    const c = new AbortController(); active.current = c; setBusy(true); setError(''); setNotice('')
    try {
      const result = await request<Listing & { status?: string; draft?: { id: string; version: number; expires_at: number; review_target: { content_sha256: string } }; outcome?: { missing_information?: string[] } }>(path, { method, body, session, signal: c.signal, timeoutMs: 90_000 })
      if (!c.signal.aborted) {
        if (result.status === 'awaiting_review' && result.draft) setDraft({ id: result.draft.id, version: result.draft.version, expires_at: result.draft.expires_at, content_sha256: result.draft.review_target.content_sha256 })
        setNotice(result.status === 'abstained' ? `Draft abstained: ${result.outcome?.missing_information?.join('; ') ?? 'required evidence is missing'}.` : 'Saved. Current sources and authorization are rechecked before access.')
        setConfirmation(''); setAttempt(v => v + 1)
      }
    } catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) { setDraft(null); setError('The source changed or the outcome could not be confirmed. Refresh the list before trying again.'); setAttempt(v => v + 1) } }
    finally { if (active.current === c) { active.current = null; setBusy(false) } }
  }
  const chosen = doctors.find(d => d.id === doctor)
  function share() {
    if (!history || !memory?.active || !chosen || !consent) return
    void action('/care/sources', 'POST', { operation_id: crypto.randomUUID(), conversation_id: history.conversation_id,
      revision: history.revision, memory_profile: memory.active.id, memory_revision: memory.active.revision,
      doctor_id: chosen.id, doctor_revision: chosen.revision, verification_revision: chosen.verification_revision,
      report_context: reports.map(r => ({ document_id: r.document_id, review_revision: r.review_revision })),
      confirmed: true, retain_confirmed_transcriptions: true })
  }
  return <section className="panel workspace-panel" aria-label="Consented synthetic case sources">
    <h2>{patient ? 'Share an intake with your fictional doctor' : 'Consented intake packets'}</h2>
    <p>Retained for up to 24 hours. Source facts and transcriptions remain unverified. Raw uploads are not retained. No real clinical use.</p>
    <button className="button secondary" disabled={busy || disabled} onClick={() => setAttempt(v => v + 1)}>Refresh shared packets</button>
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    {patient && history?.intake && memory?.active?.consent && <>
      <label>Chosen fictional doctor<select value={doctor} disabled={busy || disabled} onChange={e => { setDoctor(e.target.value); setConfirmation('') }}><option value="">Choose a doctor</option>{doctors.map(d => <option key={d.id} value={d.id}>{d.profile.display_name} · {d.profile.specialties.join(', ')} · {d.profile.languages.join(', ')} · INR {d.profile.fee_inr}</option>)}</select></label>
      <p>{reports.length} confirmed report transcription(s) selected. The current intake and consented medical context will be retained as an exact snapshot.</p>
      <label><input type="checkbox" checked={consent} disabled={busy || disabled} onChange={e => setConfirmation(e.target.checked ? sourceStamp : '')} />I consent to retaining and sharing this exact synthetic intake, medical context and confirmed transcriptions with the chosen doctor for 24 hours. I can delete the packet.</label>
      <button className="button primary" disabled={busy || disabled || !consent || !chosen || history.intake.status === 'interrupted'} onClick={share}>Share current synthetic intake</button>
    </>}
    {patient && (!history?.intake || !memory?.active?.consent) && <p>In Chat, complete a synthetic intake and select a consented medical record set before sharing.</p>}
    {data?.packets.map(p => <article key={p.id} className="appointment-proposal"><h3>Synthetic packet {p.id.slice(0, 8)}</h3><p>{p.source_current ? 'Current authorized sources' : 'Stale, expired or withdrawn — clinical access blocked'} · Expires {new Date(p.expires_at * 1000).toLocaleString()}</p><p>{!p.source_current ? 'A new, explicitly consented source packet is required.' : p.case_id ? `Case ${p.case_id}. Reconfirm the exact assignment after a fresh login; previous approvals are not restored.` : 'Awaiting fictional doctor assessment.'}</p>
      {patient ? <button className="button danger" disabled={busy || disabled} onClick={() => void action(`/care/sources/${p.id}`, 'DELETE')}>Delete retained packet</button>
        : <button className="button secondary" disabled={busy || disabled || !p.source_current} onClick={() => void action(`/care/sources/${p.id}/generate`, 'POST', {})}>{p.has_draft ? 'Open retained draft and case' : 'Generate from shared intake'}</button>}
    </article>)}
    {!data?.packets.length && <p>No retained source packets.</p>}
    {draft && !patient && <ClinicalDraftView reference={draft} session={session} end={end} close={() => setDraft(null)} />}
  </section>
}
