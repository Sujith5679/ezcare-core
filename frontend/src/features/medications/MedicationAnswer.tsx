import type { Medicine, MedicationResult } from '../../api/client'
import { MedicalAnswer } from '../knowledge/MedicalAnswer'

function Identity({ medicine }: { medicine: Medicine }) {
  return <div className="medication-identity">
    <p><strong>{medicine.fictional ? 'Fictional medicine fixture — not a real medicine' : 'Permitted reference identity — educational only'}</strong></p>
    <dl>
      <dt>Brand</dt><dd>{medicine.brand}</dd><dt>Generic</dt><dd>{medicine.generic}</dd>
      <dt>Composition</dt><dd>{medicine.composition.join(' + ')}</dd>
      <dt>Reference strength</dt><dd>{medicine.strength}</dd><dt>Dosage form</dt><dd>{medicine.form}</dd>
    </dl>
    <details><summary>Identity source and qualifications</summary><p>{medicine.context.text}</p>
      <a href={medicine.citation.url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{medicine.citation.publisher}</a>
      <p>{medicine.citation.attribution} · {medicine.citation.jurisdiction} · Version {medicine.citation.span.version}</p>
      <a href={medicine.citation.license_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">License: {medicine.citation.license}</a>
    </details>
  </div>
}

export function MedicationAnswer({ value, turnId, choose, disabled }: { value: MedicationResult; turnId: string; choose: (medicine: Medicine) => void; disabled: boolean }) {
  const selected = value.resolution?.selected
  return <section className="medication-answer" aria-label="Medication research response">
    <h2>Medication and prescription understanding</h2>
    <p><strong>Private educational sandbox · {value.status} · No clinical use</strong></p>
    {selected && <Identity medicine={selected} />}
    {!!value.reference_names?.length && <><h3>Source-reported medication names</h3><p>Reference candidates only. Clinical identity, Indian availability, formulation and suitability are unverified.</p><ul>{value.reference_names.map(n => <li key={n.rxcui}>{n.name} ({n.term_type}) · <a href={n.source_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">NLM RxNorm {n.rxcui}</a> · Version {n.source_version} · Retrieved {new Date(n.retrieved_at * 1000).toLocaleString()}</li>)}</ul></>}
    {value.resolution && !selected && <>
      <h3>Confirm medicine identity</h3><p>Match status: {value.resolution.status.replaceAll('_', ' ')}. Suggestions are not confirmed identities.</p>
      {value.resolution.candidates.map(medicine => <div key={medicine.id}>
        <Identity medicine={medicine} />
        <button className="button secondary" disabled={disabled} onClick={() => choose(medicine)}>Use label {medicine.brand} {medicine.strength} {medicine.form}</button>
      </div>)}
    </>}
    {!!value.clarifications.length && <ul>{value.clarifications.map((text, i) => <li key={i}>{text}</li>)}</ul>}
    {value.education && <><h3>Source-attributed general education</h3><MedicalAnswer value={value.education} turnId={turnId} /></>}
    {value.prescription && <>
      <h3>Synthetic prescription: extracted text only</h3>
      <p>Not a valid prescription. These are the written instructions, not AI recommendations or instructions to follow.</p>
      {value.prescription.lines.map((line, i) => <section className="prescription-line" key={i} aria-label={`Extracted prescription line ${i + 1}`}>
        <h4>Original source line {i + 1}</h4><pre>{line.raw}</pre>
        <dl>{line.extracts.map((extract, n) => <div key={n}><dt>Written {extract.field.replaceAll('_', ' ')}</dt><dd>{extract.text}</dd></div>)}</dl>
        <p>Reference identity: {line.resolution.status.replaceAll('_', ' ')}</p>
        {line.resolution.selected && <Identity medicine={line.resolution.selected} />}
        {!!line.uncertainties.length && <><h4>Unclear or unverified instructions</h4><ul>{line.uncertainties.map((text, n) => <li key={n}>{text}</li>)}</ul></>}
        {line.unparsed && <p>Remaining source wording: {line.unparsed}</p>}
      </section>)}
    </>}
    <h3>Medication limitations</h3><ul>{value.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul>
  </section>
}

