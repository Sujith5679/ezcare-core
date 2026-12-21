import { useEffect, useRef, useState } from 'react'
import { ApiError, deleteDocument, getDocument, sessionDenied, uploadDocument } from './api/client'
import type { DocumentStatus, ReportReference, Session, SessionDenied } from './api/client'
import { TranscriptionView } from './features/documents/Transcription'

export function DocumentAttachment({ session, end, ready, removed, disabled, transcriptionOnly = false, onReviewed }: { session: Session; end: SessionDenied; ready: (id: string | null) => void; removed: () => void; disabled: boolean; transcriptionOnly?: boolean; onReviewed?: (ref: ReportReference, confirmed: boolean) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [status, setStatus] = useState<DocumentStatus | null>(null)
  const [busy, setBusy] = useState(false)
  const [attested, setAttested] = useState(false)
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  const current = useRef<DocumentStatus | null>(null)
  const uploadId = useRef<string | null>(null)
  const [preview, setPreview] = useState('')
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  useEffect(() => () => active.current?.abort(), [])
  useEffect(() => {
    if (!status) return
    const timer = setTimeout(() => {
      active.current?.abort(); active.current = null; current.current = null; uploadId.current = null
      ready(null); setStatus(null); setPreview(''); setBusy(false); removed()
    }, Math.max(0, status.expires_at * 1000 - Date.now()))
    return () => clearTimeout(timer)
  }, [status, ready, removed])

  async function upload() {
    if (!file || !attested || active.current) return
    if (file.size > 4 * 1024 ** 2 || !['application/pdf', 'image/png', 'image/jpeg', 'text/plain', ''].includes(file.type)) {
      setError('Use a PDF, PNG, JPEG or UTF-8 text file up to 4 MiB.'); return
    }
    const controller = new AbortController(); active.current = controller
    ready(null); setBusy(true); setError('')
    try {
      let value = current.current
      if (value?.state === 'failed') { await deleteDocument(session, value.id); value = null; current.current = null; uploadId.current = null }
      if (!value) {
        uploadId.current ??= crypto.randomUUID()
        value = await uploadDocument(session, file, controller.signal, uploadId.current)
        if (controller.signal.aborted) { await deleteDocument(session, value.id); return }
      }
      current.current = value; setStatus(value)
      const processingDeadline = value.processing_deadline ? value.processing_deadline * 1000 + 1000 : Date.now() + 36000
      while (value.state === 'processing') {
        if (Date.now() >= processingDeadline) throw new Error('Processing deadline reached')
        await new Promise<void>((resolve, reject) => {
          const cancel = () => { clearTimeout(timer); reject(new Error('cancelled')) }
          const timer = setTimeout(() => { controller.signal.removeEventListener('abort', cancel); resolve() }, 400)
          controller.signal.addEventListener('abort', cancel, { once: true })
        })
        value = await getDocument(session, value.id, controller.signal)
        current.current = value; setStatus(value)
      }
      if (value.state === 'ready' && !controller.signal.aborted) {
        ready(value.id)
        if (transcriptionOnly) setPreview(URL.createObjectURL(file))
      }
      else setError(value.message)
    } catch (failure) {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) setError(failure instanceof ApiError && failure.status === 422 ? 'Only permitted generated synthetic fixtures are accepted by this demo. Check the file and content type.' : 'Document extraction was not completed. Cancel/delete or retry.')
    } finally {
      if (active.current === controller) { active.current = null; setBusy(false) }
    }
  }

  async function remove() {
    active.current?.abort(); active.current = null; ready(null); setBusy(false)
    try {
      const id = current.current?.id ?? uploadId.current
      if (id) await deleteDocument(session, id)
      current.current = null; uploadId.current = null; setStatus(null); setPreview(''); setFile(null); setError(''); removed()
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 404) { current.current = null; uploadId.current = null; setStatus(null); setPreview(''); removed() }
      else if (!sessionDenied(failure, end)) setError('Deletion could not be confirmed. Retry delete; temporary expiry still applies.')
    }
  }

  return <section className="document-attachment" aria-label="Temporary synthetic document">
    <h2>Attach a synthetic document</h2>
    <p>Private temporary upload only. Up to 4 MiB / 3 pages; PDF, PNG, JPEG or UTF-8 text. No permanent clinical storage. This demo permits generated fixtures only, using a synthetic hash allowlist, not an antivirus verdict.</p>
    <label><input type="checkbox" checked={attested} onChange={e => setAttested(e.currentTarget.checked)} disabled={busy || disabled} />This is synthetic data; temporarily process it in my private session.</label>
    <label htmlFor="report-file">Document attachment</label>
    <input id="report-file" type="file" accept=".pdf,.png,.jpg,.jpeg,.txt" disabled={busy || disabled || status !== null} onChange={e => setFile(e.currentTarget.files?.[0] ?? null)} />
    {error && <p role="alert">{error}</p>}
    {status && <p role="status">{status.message} Expires {new Date(status.expires_at * 1000).toLocaleTimeString()}.</p>}
    {busy && <><progress aria-label={status ? 'Local extraction progress' : 'Upload progress'} /><p>{status ? 'Extracting locally…' : 'Uploading synthetic document…'}</p></>}
    <div className="chat-actions">
      {!busy && status?.state !== 'ready' && <button className="button secondary" disabled={!file || !attested || disabled} onClick={() => void upload()}>{error ? 'Retry extraction' : 'Upload and extract'}</button>}
      {(busy || status) && <button className="button secondary" onClick={() => void remove()}>{busy ? 'Cancel extraction' : 'Delete temporary document'}</button>}
    </div>
    {status?.state === 'ready' && (transcriptionOnly ? <>
      {preview && <details className="workflow-details"><summary>Preview original document</summary>{file?.type.startsWith('image/') ? <img className="document-preview" src={preview} alt="Your uploaded fictional source document" /> : file?.type === 'application/pdf' ? <iframe className="document-preview" sandbox="" title="Original fictional PDF" src={preview} /> : <p>Original text is shown with the extracted page provenance below.</p>}</details>}
      <TranscriptionView identity={status.id} session={session} end={end} onReviewed={onReviewed} />
    </> : <p>Attachment ready. Send a message to review the extracted report in this chatbot.</p>)}
  </section>
}
