import { useEffect, useState, useCallback } from 'react'
import type { ReportReference, ReportResult, Session, SessionDenied } from '../../api/client'
import { request, sessionDenied } from '../../api/transport'
import { ReportReviewControls } from '../../ReportReviewControls'

type Transcription = Pick<ReportResult, 'document_id' | 'expires_at' | 'extraction' | 'findings' | 'review'> & { contract: 'ezcare.document.transcription.e1'; retention: 'temporary'; clinical_use_enabled: false }

function valid(value: Transcription, identity: string) {
  try {
    if (value.contract !== 'ezcare.document.transcription.e1' || value.document_id !== identity || value.clinical_use_enabled !== false || value.retention !== 'temporary' || !value.extraction || !/^[0-9a-f]{64}$/.test(value.extraction.sha256) || value.review?.source_sha256 !== value.extraction.sha256 || value.expires_at * 1000 <= Date.now() || !Array.isArray(value.findings) || value.findings.length > 100 || value.extraction.pages.length > 3) return false
    return value.findings.every(f => f.comparison === 'not_compared' && [f.test_name, f.value, f.unit, f.reference_range, f.report_flag].filter(v => v !== null).every(v => {
      const text = value.extraction!.pages.find(p => p.number === v.page)?.lines[v.line]?.text
      return typeof text === 'string' && Number.isInteger(v.start) && Number.isInteger(v.end) && v.start >= 0 && v.end > v.start && Array.from(text).slice(v.start, v.end).join('') === v.text
    }))
  } catch { return false }
}

export function TranscriptionView({ identity, session, end, onReviewed }: { identity: string; session: Session; end: SessionDenied; onReviewed?: (ref: ReportReference, confirmed: boolean) => void }) {
  const [value, setValue] = useState<Transcription | null>(null), [error, setError] = useState('')
  const reviewed = useCallback((ref: ReportReference, confirmed: boolean) => { onReviewed?.(ref, confirmed) }, [onReviewed])
  useEffect(() => {
    const c = new AbortController()
    void request<Transcription>(`/documents/${identity}/transcription`, { session, signal: c.signal, timeoutMs: 70_000 }).then(next => {
      if (!valid(next, identity)) throw new Error('Invalid source fields')
      if (!c.signal.aborted) setValue(next)
    }).catch(e => { if (!c.signal.aborted && !sessionDenied(e, end)) setError('Source fields are unavailable, expired or could not be validated.') })
    return () => c.abort()
  }, [identity, session, end])
  useEffect(() => {
    if (!value) return
    const timer = setTimeout(() => { setValue(null); setError('This temporary source has expired. Upload it again to review it.') }, Math.max(0, value.expires_at * 1000 - Date.now()))
    return () => clearTimeout(timer)
  }, [value])
  return <section className="transcription-view" aria-label="Your document transcription">
    <h3>Review what the document says</h3><p>Literal source wording only. This is not a medical explanation or clinical verification. Raw files expire with this session.</p>
    {error && <p role="alert">{error}</p>}
    {!value && !error && <p role="status">Loading source fields…</p>}
    {value && <>
      <div className="report-table"><table><thead><tr><th>Source label</th><th>Value</th><th>Unit</th><th>Printed range</th><th>Source & confidence</th></tr></thead><tbody>{value.findings.map((f, i) => <tr key={i}><td>{f.test_name.text}</td><td>{f.value?.text ?? 'Unreadable / missing'}</td><td>{f.unit?.text ?? 'Unknown'}</td><td>{f.reference_range?.text ?? 'Unknown'}</td><td>Page {f.test_name.page}, line {f.test_name.line + 1}. {f.confidence == null ? 'Confidence unknown' : `${Math.round(f.confidence * 100)}% engine score; unverified`}</td></tr>)}</tbody></table></div>
      {!value.findings.length && <p>No supported structured fields found. Unreadable values remain unknown.</p>}
      <details><summary>Original extracted text & page provenance</summary>{value.extraction!.pages.map(p => <section key={p.number}><h4>Page {p.number} · {p.method.replaceAll('_', ' ')}</h4><pre>{p.lines.map(l => l.text).join('\n')}</pre></section>)}</details>
      {!!value.findings.length && <ReportReviewControls value={value} session={session} end={end} onReviewed={reviewed} transcriptionOnly />}
    </>}
  </section>
}
