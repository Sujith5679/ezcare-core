import { useEffect, useRef, useState } from 'react'
import { reviewDocument, sessionDenied } from './api/client'
import type { ReportReference, ReportResult, ReportReview, Session, SessionDenied } from './api/client'

export function ReportReviewControls({ value, session, end, onReviewed, transcriptionOnly = false }: { value: Pick<ReportResult, 'document_id' | 'expires_at' | 'review' | 'extraction' | 'findings'>; session: Session; end: SessionDenied; onReviewed: (ref: ReportReference, confirmed: boolean) => void; transcriptionOnly?: boolean }) {
  const [review, setReview] = useState<ReportReview>(() => value.review ?? { document_id: value.document_id, source_sha256: value.extraction!.sha256, revision: 0, corrections: [], confirmed_findings: [] })
  const [index, setIndex] = useState(0)
  const [field, setField] = useState('value')
  const [replacement, setReplacement] = useState('')
  const [checked, setChecked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => {
    const ref = { document_id: value.document_id, review_revision: review.revision, expires_at: value.expires_at }
    onReviewed(ref, review.confirmed_findings.length > 0 && value.expires_at * 1000 > Date.now())
    const timer = setTimeout(() => onReviewed(ref, false), Math.max(0, value.expires_at * 1000 - Date.now()))
    return () => clearTimeout(timer)
  }, [value.document_id, value.expires_at, review.revision, review.confirmed_findings.length, onReviewed])
  useEffect(() => () => active.current?.abort(), [])
  async function update(action: 'correct' | 'confirm') {
    const controller = new AbortController(); active.current = controller
    setBusy(true); setError('')
    try {
      const result = await reviewDocument(session, value.document_id, value.extraction!.sha256, { expected_revision: review.revision, action,
        ...(action === 'correct' ? { finding_index: index, field, replacement: replacement.trim() || null } : { confirm_indices: value.findings.map((_, i) => i) }) }, controller.signal)
      if (!controller.signal.aborted) { setReview(result); setChecked(false); setReplacement('') }
    } catch (failure) {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) { setError('Source review changed, expired or could not be authorized. Reopen the report before retrying.'); onReviewed({ document_id: value.document_id, review_revision: review.revision, expires_at: value.expires_at }, false) }
    } finally { if (active.current === controller) { active.current = null; setBusy(false) } }
  }
  return <section className="report-review" aria-label="Report transcription review">
    <h3>Review transcription · Not clinical verification</h3>
    <p>Original OCR stays unchanged. Corrections retain original wording and source locations. Engine confidence does not verify a finding.</p>
    {error && <p role="alert">{error}</p>}
    <label>Finding to correct<select aria-label="Finding to correct" value={index} disabled={busy} onChange={e => setIndex(Number(e.target.value))}>{value.findings.map((f, i) => <option key={i} value={i}>{i + 1}. {f.test_name.text}</option>)}</select></label>
    <label>Field to correct<select aria-label="Field to correct" value={field} disabled={busy} onChange={e => setField(e.target.value)}>{['test_name', 'value', 'unit', 'reference_range', 'report_flag'].map(key => <option key={key} value={key}>{key.replaceAll('_', ' ')}</option>)}</select></label>
    <label>Corrected source wording (blank means unreadable)<input aria-label="Corrected source wording" maxLength={200} disabled={busy} value={replacement} onChange={e => setReplacement(e.target.value)} /></label>
    <label><input type="checkbox" checked={checked} disabled={busy} onChange={e => setChecked(e.target.checked)} /> I checked the synthetic source and reviewed the displayed transcription. This is not clinical verification.</label>
    <button type="button" className="button secondary" disabled={busy || !checked} onClick={() => void update('correct')}>Record transcription correction</button>
    <button type="button" className="button secondary" disabled={busy || !checked} onClick={() => void update('confirm')}>{transcriptionOnly ? 'Confirm displayed transcriptions' : 'Confirm displayed transcriptions for synthetic triage'}</button>
    {!!review.corrections.length && <details><summary>Transcription correction history</summary><ul>{review.corrections.map(c => <li key={c.revision}>Revision {c.revision}, finding {c.finding_index + 1}, {c.field.replaceAll('_', ' ')}: original “{c.original ?? 'missing'}” → reported correction “{c.replacement ?? 'unreadable'}”. Unverified.</li>)}</ul></details>}
    {!!review.confirmed_findings.length && <section aria-label="Confirmed report transcriptions"><h4>User-confirmed wording · Review revision {review.revision}</h4>
      {review.confirmed_findings.map(f => <p key={f.finding_index}>{f.test_name ?? 'Unknown test'}: {f.value ?? 'Unknown value'} {f.unit ?? 'Unknown unit'}; report interval {f.reference_range ?? 'Unknown'}; {f.comparison.replaceAll('_', ' ')}. {f.uncertainty.join(' ')} No clinical verification.</p>)}
    </section>}
  </section>
}
