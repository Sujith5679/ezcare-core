import type { GroundedAnswer } from '../../api/client'

export function MedicalAnswer({ value, turnId }: { value: GroundedAnswer; turnId: string }) {
  const sourceId = (id: string) => `source-${turnId}-${encodeURIComponent(id)}`
  return <section className="medical-answer" aria-label="Grounded medical response">
    <p className="evidence-status"><strong>{value.status === 'completed' ? 'Candidate evidence · Not clinically validated' : `Request ${value.status.replaceAll('_', ' ')} · Evidence ${value.evidence_availability.replaceAll('_', ' ')}`}</strong></p>
    {value.answer && <>
      <h2>{value.answer.title}</h2><p>{value.answer.introduction}</p>
      {value.answer.statements.map((statement, index) => <div className="medical-statement" key={`${statement.citation_id}-${index}`}>
        {value.answer?.format === 'evidence_grounded_explanation' ? <><p>{statement.text}</p><p><strong>AI-generated educational claim; not clinical advice</strong></p><details><summary>Exact supporting source wording</summary><blockquote>{statement.source_text}</blockquote></details></> : <blockquote>{statement.text}</blockquote>}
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
