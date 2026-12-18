import { useEffect, useRef, useState } from 'react'
import { ApiError, careRequest, loadAssignedDraft, loadClinicalDraft, sessionDenied } from './api/client'
import type { ClinicalDraft, DraftReference, Session, SessionDenied } from './api/client'
import { MedicalAnswer } from './features/knowledge/MedicalAnswer'

export function ClinicalDraftView({ reference, session, end, close, caseId, careEnabled = false }: { reference: DraftReference; session: Session; end: SessionDenied; close: () => void; caseId?: string; careEnabled?: boolean }) {
  const [value, setValue] = useState<ClinicalDraft | null>(null)
  const [message, setMessage] = useState('Checking current authorization and sources…')
  const active = useRef<AbortController | null>(null)
  const [patient, setPatient] = useState(''), [offered, setOffered] = useState('')
  useEffect(() => {
    let retired = false
    let visible = true
    async function check() {
      if (active.current || retired || !visible) return
      const controller = new AbortController(); active.current = controller
      setValue(null); setMessage('Checking current authorization and sources…')
      try {
        const draft = caseId ? await loadAssignedDraft(session, caseId, reference, controller.signal) : await loadClinicalDraft(session, reference, controller.signal)
        if (!controller.signal.aborted && !retired && visible) { setValue(draft); setMessage('') }
      } catch (error) {
        if (!controller.signal.aborted && !retired && !(caseId && error instanceof ApiError && error.status === 403 ? false : sessionDenied(error, end))) { retired = true; setValue(null); setMessage('Draft unavailable or invalidated. Generate a new draft using current consent and sources.') }
      } finally { if (active.current === controller) active.current = null }
    }
    function blur() { visible = false; active.current?.abort(); active.current = null; setValue(null); setMessage('Clinical content hidden. Return to recheck access and sources.') }
    function focus() { visible = true; void check() }
    function visibility() { if (document.visibilityState === 'hidden') blur(); else focus() }
    void check()
    const refresh = setInterval(() => { void check() }, 10_000)
    const expiry = setTimeout(() => { retired = true; active.current?.abort(); setValue(null); setMessage('Draft expired. Generate a new draft using current consent and sources.') }, Math.max(0, reference.expires_at * 1000 - Date.now()))
    window.addEventListener('focus', focus); window.addEventListener('blur', blur)
    window.addEventListener('pagehide', blur); window.addEventListener('pageshow', focus); document.addEventListener('visibilitychange', visibility)
    return () => { retired = true; active.current?.abort(); active.current = null; clearInterval(refresh); clearTimeout(expiry); window.removeEventListener('focus', focus); window.removeEventListener('blur', blur); window.removeEventListener('pagehide', blur); window.removeEventListener('pageshow', focus); document.removeEventListener('visibilitychange', visibility) }
  }, [reference, session, end, caseId])
  async function offer() {
    if (!value || active.current) return
    const controller = new AbortController(); active.current = controller; setOffered('')
    try {
      await careRequest(session, '/offers', controller.signal, { operation_id: crypto.randomUUID(), patient_id: patient.trim(), target: value.review_target })
      if (!controller.signal.aborted) setOffered('Synthetic case offered. The patient must explicitly choose a doctor and confirm case-sharing consent.')
    } catch { if (!controller.signal.aborted) setOffered('Offer not confirmed. Check patient receiving ID, source version and fictional doctor verification.') }
    finally { if (active.current === controller) active.current = null }
  }
  async function queue() {
    if (active.current) return
    const controller = new AbortController(); active.current = controller
    setValue(null); setMessage('Checking exact version and source validity…')
    try {
      const draft = await loadClinicalDraft(session, reference, controller.signal, true)
      if (!controller.signal.aborted) { setValue(draft); setMessage('') }
    } catch (error) {
      if (!controller.signal.aborted && !sessionDenied(error, end)) setMessage('Draft changed or is no longer authorized. Generate a new draft.')
    } finally { if (active.current === controller) active.current = null }
  }
  return <section className="clinical-draft" aria-label="Clinician-only synthetic draft">
    <button type="button" className="button secondary" onClick={close}>Close clinical draft</button>
    {message && <p role="status">{message}</p>}
    {value && <>
      <h2>{value.label}</h2>{caseId && <h3>Original source snapshot — unchanged by case-review revisions</h3>}<p>Version {value.version} · {value.status.replaceAll('_', ' ')} · Clinician review required. No clinical release or execution.</p>
      <p>Synthetic triage: {value.triage.urgency.replaceAll('_', ' ')}. {value.triage.message}</p>
      <h3>Clinical case summary</h3><dl>{value.clinical_case_summary.map((f, i) => <div key={i}><dt>{f.label.replaceAll('_', ' ')}</dt><dd>{f.value ?? 'Unknown'} · {f.origin.replaceAll('_', ' ')} · {f.verification.replaceAll('_', ' ')}. {f.uncertainty.join(' ')} <small>Source: {f.source_ref}</small></dd></div>)}</dl>
      {value.educational_reference && <section><h3>Separate educational background</h3><p>Real reference material for reading only. It does not support the fictional differential or authorize care. Exact index generation: {value.educational_reference_generation}</p><MedicalAnswer value={value.educational_reference} turnId={value.id} /></section>}
      <details><summary>Intake assertion and correction provenance</summary><ul>{value.intake_observations.map((o, i) => <li key={i}>{o.value} · {o.assertion} · {o.superseded ? 'Superseded' : 'Unverified extract'} · turn {o.source_turn}, characters {o.start}–{o.end}. Source wording: {o.source}</li>)}</ul></details>
      {[['Synthetic differential considerations', value.differential_considerations], ['Mock investigation proposals', value.mock_investigations], ['Mock treatment proposals — non-actionable', value.mock_treatment_proposals]].map(([title, list]) => <section key={String(title)}><h3>{String(title)}</h3>{(list as ClinicalDraft['differential_considerations']).map(p => <p key={p.id}>{p.text} <small>Citation: {p.citation_id}; supporting sources: {p.supporting_refs.join(', ')}; conflicting sources: {p.conflicting_refs.join(', ') || 'none recorded'}. Not executable.</small></p>)}</section>)}
      <h3>Allergies and medication considerations</h3>{value.allergies_and_medications.map((f, i) => <p key={i}>{f.label}: {f.value ?? 'Unknown'} · {f.origin} · {f.verification}. {f.uncertainty.join(' ')}</p>)}
      <h3>Safety flags</h3><ul>{value.safety_flags.map((text, i) => <li key={i}>{text}</li>)}</ul>
      <h3>Missing information and uncertainty</h3><p>{value.missing_information.join(', ') || 'No required fixture field is missing; this does not establish clinical completeness.'}</p><ul>{value.uncertainty.map((text, i) => <li key={i}>{text}</li>)}</ul>
      <h3>Conflicting evidence</h3>{value.conflicting_evidence.length ? value.conflicting_evidence.map((e, i) => <p key={i}>{e.text} · {e.origin} · {e.uncertainty.join(' ')} <small>{e.source_ref}</small></p>) : <p>No source conflict was identified by the implemented checks; absence of a match does not establish consistency.</p>}
      <details><summary>Supporting evidence, citations and exact source bindings</summary>
        {value.supporting_evidence.map((e, i) => <p key={i}>{e.text} · {e.origin} <small>{e.source_ref}</small></p>)}
        {value.grounded_evidence.citations.map(c => <p key={c.id}>{c.id}: {c.citation.publisher} · {c.citation.span.document}, {c.citation.span.version}, section {c.citation.span.section} · {c.citation.license}. {c.citation.attribution}</p>)}
        <pre>{JSON.stringify({ sources: value.sources, review_target: value.review_target }, null, 2)}</pre>
      </details>
      {value.status === 'generated' && !caseId && <button type="button" className="button secondary" onClick={() => void queue()}>Mark exact version awaiting review</button>}
      {value.status === 'awaiting_review' && careEnabled && !caseId && <section aria-label="Offer exact synthetic case"><label>Patient synthetic receiving ID<input aria-label="Patient synthetic receiving ID" value={patient} onChange={e => setPatient(e.target.value)} /></label><button type="button" className="button secondary" disabled={!patient.trim()} onClick={() => void offer()}>Offer exact case to synthetic patient</button>{offered && <p role="status">{offered}</p>}</section>}
      {value.status === 'awaiting_review' && <p>{caseId ? 'Use the separate fictional case-review controls for decisions and modified review revisions. The original source snapshot remains unchanged; clinical release stays disabled.' : 'Awaiting case-scoped clinician review. Source drafts do not approve or release clinical content.'}</p>}
    </>}
  </section>
}
