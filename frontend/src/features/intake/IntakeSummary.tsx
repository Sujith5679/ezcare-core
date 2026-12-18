import { intakeFields } from '../../api/client'
import type { IntakeState, IntakeField } from '../../api/client'

export function IntakeSummary({ value, disabled, correct, live = false }: { value: IntakeState; disabled: boolean; live?: boolean; correct: (key: IntakeField) => void }) {
  const stopped = value.status === 'interrupted' || value.status === 'limit_reached'
  return <section aria-label="Structured intake summary">
    <p><strong>{value.status.replaceAll('_', ' ')} · {value.turns}/24 intake turns</strong></p>
    <p>{value.notice}</p>
    {value.status === 'interrupted' ? <p role="alert">Intake interrupted. Follow the emergency guidance above. Do not wait for more intake questions.</p> : value.question && <p role="status">{value.question}</p>}
    {value.status === 'limit_reached' && <p>Turn limit reached. This summary may be incomplete.</p>}
    <p>Reported facts are not clinician verified. Extracted details need confirmation. AI inferences: none generated.</p>
    {value.extraction_mode && <p>Extraction: {value.extraction_mode.replaceAll('_', ' ')} · Gateway attempts {value.model_calls ?? 0}/12 · {live ? 'Live Groq configured; extraction can fall back' : 'Live providers disabled'}</p>}
    {!!value.observations?.length && <details><summary>Symptom assertions, timing and corrections</summary><ul>{value.observations.map((o, i) => <li key={i}>{o.value} · {o.assertion} · {o.superseded ? 'Superseded by correction' : 'Unverified source extract'} · turn {o.source_turn}, characters {o.start}–{o.end}</li>)}</ul></details>}
    <details open={value.status !== 'collecting'}><summary>Review intake facts and corrections</summary>
    <div className="report-table"><table>
      <caption>Session-only intake facts and unknown information</caption>
      <thead><tr><th>Field</th><th>Reported wording</th><th>Origin / uncertainty</th><th>Review</th></tr></thead>
      <tbody>{intakeFields.map(key => {
        const fact = value.facts[key]
        return <tr key={key}><th scope="row">{key.replaceAll('_', ' ')}</th><td>{fact.value ?? (fact.addressed ? 'Unknown / not supplied' : 'Unknown / not yet asked')}</td>
          <td>{fact.origin.replaceAll('_', ' ')} · {fact.uncertainty.replaceAll('_', ' ')}
            {fact.source && <details><summary>Source wording · intake turn {fact.source_turn}</summary><p>{fact.source}</p></details>}</td>
          <td><button type="button" className="button secondary" disabled={disabled || stopped} onClick={() => correct(key)}>Correct {key.replaceAll('_', ' ')}</button></td></tr>
      })}</tbody>
    </table></div></details>
  </section>
}

