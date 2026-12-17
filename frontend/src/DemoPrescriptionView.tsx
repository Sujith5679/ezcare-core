import type { DemoDelivery } from './api/client'
import { simulationLabel } from './api/client'

export function DemoPrescriptionView({ value, doctor, eligible, busy, confirmed, setConfirmed, act }: { value: DemoDelivery; doctor: boolean; eligible: boolean; busy: boolean; confirmed: boolean; setConfirmed: (v: boolean) => void; act: (action: 'prepare' | 'release' | 'acknowledge') => void }) {
  const p = value.prescription
  return <section className="demo-prescription" aria-label="Simulated prescription delivery">
    <h4>{simulationLabel}</h4>
    <p>Demo delivery status: {value.status.replaceAll('_', ' ')} · Delivery revision {value.revision}</p>
    {p && <article>
      <strong>{p.label}</strong>
      <dl><dt>Fictional prescription ID</dt><dd>{p.prescription_id}</dd><dt>Fictional patient reference</dt><dd>{p.patient_ref}</dd><dt>Fictional doctor reference</dt><dd>{p.doctor_ref}</dd><dt>Approved review revision</dt><dd>{p.approved_revision}</dd><dt>Artifact issue timestamp</dt><dd>{new Date(p.issued_at * 1000).toLocaleString()}</dd></dl>
      <p>{p.medication_placeholder}</p><p>{p.care_placeholder}</p><p>{p.caution}</p>
      <p>On-screen software fixture only. Not a diagnosis, medical instruction or actual prescription.</p>
      {value.released_at && <p>Demo released: {new Date(value.released_at).toLocaleString()}</p>}
      {value.acknowledged_at && <p>Patient acknowledgement recorded: {new Date(value.acknowledged_at).toLocaleString()}</p>}
      {doctor && <p>Exact artifact SHA-256: {value.artifact_sha256}</p>}
    </article>}
    {doctor && eligible && ['not_released', 'invalidated'].includes(value.status) && <button type="button" className="button secondary" disabled={busy} onClick={() => act('prepare')}>Prepare exact fictional prescription preview</button>}
    {doctor && value.status === 'prepared' && <>
      <label><input type="checkbox" aria-label="Confirm exact simulated artifact" disabled={busy || !eligible} checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />I confirm this exact fictional preview and hash for this patient under the current approval. {simulationLabel}</label>
      <button type="button" className="button secondary" disabled={busy || !eligible || !confirmed} onClick={() => act('release')}>Release exact simulated artifact to patient</button>
    </>}
    {!doctor && value.status === 'released' && <button type="button" className="button secondary" disabled={busy} onClick={() => act('acknowledge')}>Acknowledge viewing simulated output</button>}
    {value.status === 'not_released' && !doctor && <p>No approved demo artifact has been released to you. Private clinical drafts remain hidden.</p>}
    {value.status === 'invalidated' && <p>Previous demo output is unavailable because its approval or context changed. A fresh doctor decision and release are required.</p>}
  </section>
}
