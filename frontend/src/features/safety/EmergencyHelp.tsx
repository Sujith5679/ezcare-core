import { useRef, useState } from 'react'
import { emergencyGuidance, localEmergency } from '../../safety'

export function EmergencyHelp({ development = false }: { development?: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [text, setText] = useState('')
  const urgent = localEmergency(text)
  return <>
    <button className="emergency-entry" onClick={() => dialog.current?.showModal()}>Emergency help</button>
    <dialog ref={dialog} className="archive-dialog emergency-dialog" aria-labelledby="emergency-title" onClose={() => setText('')}>
      <div className="section-heading"><h2 id="emergency-title">Get urgent help</h2><button className="button secondary compact" onClick={() => dialog.current?.close()}>Close</button></div>
      <p className="message error">{emergencyGuidance}</p>
      <p>Do not wait for the chatbot, a doctor review or a notification. EzCare cannot dispatch emergency services.</p>
      <label htmlFor="offline-emergency">{development ? 'Optional fictional symptom check' : 'Optional emergency keyword check'}</label>
      <textarea id="offline-emergency" maxLength={1000} rows={3} value={text} onChange={e => setText(e.target.value)} />
      {urgent.urgent && <p role="alert" className="message error">Emergency signs detected. {emergencyGuidance}</p>}
      <p className="field-help">This check runs entirely in your browser and works when the API or model is unavailable. No detected red flag does not establish safety. Text clears when this dialog closes.</p>
    </dialog>
  </>
}
