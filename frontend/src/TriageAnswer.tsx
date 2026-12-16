import { useEffect, useState } from 'react'
import type { TriageResult } from './api/client'

export function TriageAnswer({ value }: { value: TriageResult }) {
  const expiry = value.report_references.length ? Math.min(...value.report_references.map(r => r.expires_at)) * 1000 : Infinity
  const [expired, setExpired] = useState(() => expiry <= Date.now())
  useEffect(() => {
    if (!Number.isFinite(expiry)) return
    const timer = setTimeout(() => setExpired(true), Math.max(0, expiry - Date.now()))
    return () => clearTimeout(timer)
  }, [expiry])
  if (expired) return <p>Report context expired. Run a new assessment with currently authorized information.</p>
  return <section className="triage-answer" aria-label="Synthetic urgency assessment">
    <h2>Synthetic urgency · {value.urgency.replaceAll('_', ' ')}</h2>
    <p>Unreviewed prototype rules · No independent clinical validation · No diagnosis or treatment</p>
    <p>{value.message}</p>
    <h3>Reasons and evidence</h3><ul>{value.reasons.map((r, i) => <li key={i}>{r.reason} <small>Source: {r.source_ref}</small> {r.evidence_url && <a href={r.evidence_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">Published warning-sign guidance</a>}</li>)}</ul>
    <h3>Missing information</h3><p>{value.missing_information.join(', ') || 'No tracked field is missing; this does not establish clinical completeness.'}</p>
    <h3>Uncertainty</h3><ul>{value.uncertainty.map((text, i) => <li key={i}>{text}</li>)}</ul>
    <details><summary>Authorized context references</summary><ul>{value.context_used.map((ref, i) => <li key={i}>{ref}</li>)}</ul></details>
  </section>
}
