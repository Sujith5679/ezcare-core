import { MedicationAnswer } from '../medications/MedicationAnswer'
import { useEffect, useState } from 'react'
import type { ReportResult, ReportReference, Session, SessionDenied } from '../../api/client'
import { ReportReviewControls } from '../../ReportReviewControls'
import { MedicalAnswer } from '../knowledge/MedicalAnswer'

export function ReportAnswer({ value, turnId, session, end, onReviewed }: { value: ReportResult; turnId: string; session: Session; end: SessionDenied; onReviewed: (ref: ReportReference, confirmed: boolean) => void }) {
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
    {!!value.findings.length && <details><summary>Plain-language source summary</summary><p>This describes the written fields, not their clinical meaning. Missing information stays unknown and OCR requires source confirmation.</p>{value.findings.slice(0, 10).map((f, i) => <p key={i}>The source lists {f.test_name.text} with written value {f.value?.text ?? 'unknown'} and unit {f.unit?.text ?? 'unknown'}. Its written reference interval is {f.reference_range?.text ?? 'unknown'}. No diagnosis or treatment follows from this transcription.</p>)}</details>}
    {!!value.findings.length && <div className="report-table"><table>
      <caption>Extracted report fields — ranges and flags are copied from this report</caption>
      <thead><tr><th>Test</th><th>Written value</th><th>Unit</th><th>Report range</th><th>Report flag</th><th>Deterministic comparison</th><th>Uncertainty / location</th></tr></thead>
      <tbody>{value.findings.map((f, i) => <tr key={i}>
        <th scope="row">{f.test_name.text}</th><td>{f.value?.text ?? 'Missing'}{f.value?.confidence != null && <small> · OCR engine score {Math.round(f.value.confidence * 100)}%; not verified accuracy</small>}</td><td>{f.unit?.text ?? 'Missing'}</td>
        <td>{f.reference_range?.text ?? 'Missing'}</td><td>{f.report_flag?.text ?? 'Not provided'}</td>
        <td>{f.comparison.replaceAll('_', ' ')}</td><td>Page {f.test_name.page}, line {f.test_name.line + 1}. {f.uncertainty.join(' ')}</td>
      </tr>)}</tbody></table></div>}
    {value.extraction?.pages.map(page => <details key={page.number}><summary>Original extracted text — page {page.number} ({page.method.replaceAll('_', ' ')})</summary>
      <p>Page confidence: {page.confidence === null ? 'Unavailable; not assumed correct' : page.confidence}. Language {page.language ?? 'unspecified'}; orientation correction {page.rotation ?? 0}°; deskew {page.deskew ?? 0}°. Source locations: page/line characters; coordinates {page.coordinate_space?.replaceAll('_', ' ') ?? 'unavailable'}.</p>
      <pre>{page.lines.map(line => line.text).join('\n')}</pre>
      {['windows_ocr', 'tesseract_ocr', 'paddle_ocr'].includes(page.method) && <details><summary>OCR text locations and engine scores</summary><pre>{page.lines.flatMap(l => l.words).map(w => `${w.text}: ${w.bbox?.join(', ') ?? 'not available'}; engine score ${w.confidence == null ? 'unavailable' : w.confidence} (not clinical correctness)`).join('\n')}</pre></details>}
    </details>)}
    {value.extraction && !!value.findings.length && <ReportReviewControls value={value} session={session} end={end} onReviewed={onReviewed} />}
    {value.medication && <MedicationAnswer value={value.medication} turnId={turnId} choose={() => {}} disabled />}
    {value.education && <><h3>General terminology education — not a diagnosis of this report</h3><MedicalAnswer value={value.education} turnId={turnId} /></>}
    <h3>Report limitations</h3><ul>{value.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul>
  </section>
}

