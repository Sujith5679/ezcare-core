import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, endpoint, request } from '../../api/transport'
import type { ChatReply, DiscoveryCommand, DiscoveryResult, ReportResult } from '../../api/client'
import { DiscoveryAnswer, DiscoveryControls } from '../../DiscoveryView'
import { MedicalAnswer } from '../knowledge/MedicalAnswer'
import { WorkspaceIcon } from '../workspace/WorkspaceIcon'
import { localEmergency, emergencyGuidance } from '../../safety'
import type { Navigate } from '../../ui'
import { Link } from '../../ui'
import { entry } from './ledger'
import type { Entry } from './ledger'
import { EntryList, Panel, records } from './PersonalTools'

function failureText(error: unknown, fallback: string) {
  return error instanceof ApiError && error.status === 429 ? 'This service is busy. Wait a minute before trying again.' : fallback
}

type Turn = { id: string; text: string; reply?: ChatReply }
export function GuestChat({ go, initial, entries, consent, save }: { go: Navigate; initial: string; entries: Entry[]; consent: boolean; save: (value: Entry) => Promise<boolean> }) {
  const [text, setText] = useState(initial)
  const [turns, setTurns] = useState<Turn[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [remember, setRemember] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(true)
  const active = useRef<AbortController | null>(null)
  const transcript = useRef<HTMLDivElement>(null)
  useEffect(() => () => active.current?.abort(), [])
  useEffect(() => { transcript.current?.scrollTo({ top: transcript.current.scrollHeight }) }, [turns, busy])

  async function ask(event: FormEvent) {
    event.preventDefault()
    const question = text.trim()
    if (!question || active.current) return
    const id = crypto.randomUUID()
    const controller = new AbortController()
    active.current = controller
    setError(''); setText(''); setBusy(true)
    setTurns(previous => [...previous.slice(-19), { id, text: question }])
    try {
      const previous = turns.at(-1)
      const reply = localEmergency(question).urgent ? { kind: 'emergency', message: emergencyGuidance } as ChatReply
        : await request<ChatReply>('/guest/chat', { method: 'POST', body: { message: question,
          topic: previous?.reply?.knowledge?.answer ? previous.reply.knowledge_topic : undefined,
          previous_question: previous?.reply?.knowledge?.answer && previous.text.length <= 300 ? previous.text : undefined,
        }, timeoutMs: 70_000, signal: controller.signal })
      if (controller.signal.aborted) return
      setTurns(rows => rows.map(row => row.id === id ? { ...row, reply } : row))
      if (consent && remember) await save(entry('conversation', question, reply.knowledge?.answer?.statements.map(statement => statement.text).join('\n') || reply.message, new Date().toISOString(), reply.knowledge?.citations.map(item => item.citation.url).join('\n') || '', id))
    } catch (error) {
      if (!controller.signal.aborted) setError(failureText(error, 'The assistant could not answer. Your message is ready to retry.'))
      if (!controller.signal.aborted) setText(question)
    } finally {
      if (!controller.signal.aborted) setBusy(false)
      if (active.current === controller) active.current = null
    }
  }
  return <div className={`guest-chat ${historyOpen ? '' : 'guest-chat-closed'}`}>
    {historyOpen && <aside className="guest-card guest-chat-history"><header><h2>Conversations</h2><button type="button" className="guest-tool-button" aria-label="Hide history" onClick={() => setHistoryOpen(false)}>Hide</button></header>
      <button className="button primary" type="button" onClick={() => { active.current?.abort(); active.current = null; setBusy(false); setError(''); setTurns([]); setText('') }}>New conversation</button>
      <label className="guest-check"><input type="checkbox" disabled={!consent} checked={remember && consent} onChange={event => setRemember(event.target.checked)} /> Save replies on this device</label>
      {!consent && <Link go={go} to="/guest/privacy">Enable device storage</Link>}
      <EntryList rows={records(entries, 'conversation').slice(0, 12)} empty="No saved conversations." />
    </aside>}
    <section className="guest-card guest-conversation" aria-label="Guest AI Health Assistant">
      {!historyOpen && <button className="guest-tool-button" type="button" onClick={() => setHistoryOpen(true)}>Show history</button>}
      <div className="guest-transcript" ref={transcript} role="log" aria-label="Conversation">
        {!turns.length && <div className="guest-ask-empty"><WorkspaceIcon name="sparkles" /><h2>Ask a general health question</h2><p>Use general terms, such as “What is high blood pressure?” Leave out names, patient records and other personal details.</p></div>}
        {turns.map(turn => <div key={turn.id} className="guest-turn"><p className="guest-user-message">{turn.text}</p>{turn.reply && <div className={turn.reply.kind === 'emergency' ? 'guest-emergency' : 'guest-answer'}><p>{turn.reply.message}</p>{turn.reply.knowledge && <MedicalAnswer value={turn.reply.knowledge} turnId={turn.id} />}</div>}</div>)}
        {busy && <p role="status">Looking for an answer…</p>}
      </div>
      {error && <p role="alert" className="guest-error">{error}</p>}
      <form className="guest-composer" onSubmit={ask}>
        <div className="guest-chat-actions"><Link to="/guest/reports" go={go}>Attach a sample report</Link><button type="button" className="guest-tool-button" onClick={() => setText('What is drug metabolism?')}>Ask about medicine</button></div>
        <div className="guest-chat-send"><label className="sr-only" htmlFor="guest-message">Ask EzCare</label><textarea id="guest-message" rows={2} value={text} maxLength={400} onChange={event => setText(event.target.value)} placeholder="Ask about a health topic, medication or lab term…" />
          {busy ? <button className="button secondary" type="button" onClick={() => { active.current?.abort(); active.current = null; setBusy(false); setText(turns.at(-1)?.text ?? '') }}>Stop</button> : <button className="button primary" disabled={!text.trim()}>Send</button>}</div>
        <small>Education only. Questions are processed by the local server. Personal records and free-form messages are excluded from provider sharing.</small>
      </form>
    </section>
  </div>
}

export function PublicDiscovery() {
  const [result, setResult] = useState<DiscoveryResult | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  async function search(command: DiscoveryCommand) {
    if (active.current || !command.preferences) return
    const controller = new AbortController(); active.current = controller
    setBusy(true); setError('')
    try {
      const next = await request<DiscoveryResult>('/guest/discovery', { body: command.preferences, method: 'POST', signal: controller.signal, timeoutMs: 35_000 })
      if (!controller.signal.aborted) setResult(next)
    } catch (error) { if (!controller.signal.aborted) { setResult(null); setError(failureText(error, 'Directory search is unavailable.')) } }
    finally { if (!controller.signal.aborted) setBusy(false); active.current = null }
  }
  return <div className="guest-stack"><Panel title="Location and preferences"><DiscoveryControls previous={result} disabled={busy} preferPublic sampleSearch={false} send={command => void search(command)} /></Panel>
    <div className="guest-columns"><Panel title="Sourced search results">{busy ? <p role="status">Searching…</p> : error ? <p role="alert">{error}</p> : result ? <><p>{result.message}</p><DiscoveryAnswer value={result} disabled={false} /></> : <p>Choose a city to search public listings.</p>}</Panel><Panel title="Contact and directions"><p>Use the website, phone number or directions link on each listing to contact the facility. Confirm services and availability with the facility.</p><p>The directory covers listed locations only. Addresses can be available even when coordinates and distance are unknown.</p></Panel></div></div>
}

type Transcription = Pick<ReportResult, 'extraction' | 'findings'>
export function GuestReport({ go }: { go: Navigate }) {
  const [file, setFile] = useState<File | null>(null), [preview, setPreview] = useState(''), [consented, setConsented] = useState(false)
  const [result, setResult] = useState<Transcription | null>(null), [edits, setEdits] = useState<Record<string, string>>({})
  const [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false), [error, setError] = useState('')
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => { controller.current?.abort() }, [])
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview) }, [preview])
  function choose(next: File | null) {
    controller.current?.abort(); controller.current = null; setBusy(false); setFile(next); setResult(null); setEdits({}); setError(''); setConfirmed(false)
    setPreview(next ? URL.createObjectURL(next) : '')
  }
  async function analyze(event: FormEvent) {
    event.preventDefault()
    if (!file || !consented || controller.current) return
    if (file.size > 4 * 1024 ** 2) { setError('Choose a file smaller than 4 MiB.'); return }
    const active = new AbortController(); controller.current = active; setBusy(true); setError('')
    try {
      const response = await fetch(endpoint('/guest/report'), { method: 'POST', body: file, headers: { 'Content-Type': file.type, 'X-EzCare-Synthetic': 'true' }, signal: AbortSignal.any([active.signal, AbortSignal.timeout(70_000)]), redirect: 'error', cache: 'no-store', credentials: 'omit' })
      if (!response.ok) throw new ApiError(response.status)
      const next = await response.json() as Transcription
      if (!active.signal.aborted) setResult(next)
    } catch (error) { if (!active.signal.aborted) setError(error instanceof ApiError && error.status === 403 ? 'This file is outside the approved sample set. Choose an EzCare sample report.' : failureText(error, 'The local report processor did not return a transcription.')) }
    finally { if (controller.current === active) { controller.current = null; setBusy(false) } }
  }
  return <div className="guest-columns guest-report-columns"><Panel title="Source document and preview"><form className="guest-form" onSubmit={analyze}>
    <label>Attach a sample report<input key={file ? 'selected' : 'empty'} type="file" accept="application/pdf,image/png,image/jpeg,text/plain" onChange={event => choose(event.target.files?.[0] ?? null)} /></label>
    {file && <p>{file.name} · {Math.ceil(file.size / 1024)} KiB</p>}
    <label className="guest-check"><input type="checkbox" checked={consented} onChange={event => setConsented(event.target.checked)} /> Process this sample temporarily on this computer’s server</label>
    <button className="button primary" disabled={!file || !consented || busy}>{busy ? 'Extracting…' : 'Upload and extract'}</button>
    {file && <button className="guest-tool-button" type="button" onClick={() => choose(null)}>Delete report and extracted fields</button>}
  </form>{error && <p role="alert" className="guest-error">{error}</p>}{preview && file && (file.type.startsWith('image/') ? <img className="guest-report-preview" src={preview} alt="Attached report preview" /> : <a href={preview} target="_blank" rel="noreferrer">Open original file preview</a>)}</Panel>
  <Panel title="Extracted fields and review"><p>Verify values against the source. The fields remain unverified medical information.</p>
    {result ? <><div className="guest-table"><table><thead><tr><th>Test</th><th>Value</th><th>Unit</th><th>Printed range</th></tr></thead><tbody>{result.findings.map((row, index) => <tr key={index}>
      {(['test_name', 'value', 'unit', 'reference_range'] as const).map(field => {
        const source = row[field]
        const fieldId = `report-review-${index}-${field}`
        const unsure = !source || /^\s*[?—–-]+\s*$/.test(source.text) || (source.confidence !== null && source.confidence !== undefined && source.confidence < 0.8)
        return <td key={field}><input aria-describedby={fieldId} aria-label={`${row.test_name.text} ${field.replaceAll('_',' ')}`} value={edits[`${index}-${field}`] ?? source?.text ?? ''} placeholder="Unknown" maxLength={130} onChange={event => { setConfirmed(false); setEdits(previous => ({ ...previous, [`${index}-${field}`]: event.target.value })) }} />
          <small id={fieldId}>{source ? `Page ${source.page}, line ${source.line + 1}${source.confidence == null ? '' : ` · ${Math.round(source.confidence * 100)}% OCR score`}` : 'Value absent from the source'}{unsure && ' · Review this field'}</small></td>
      })}</tr>)}</tbody></table></div>
    {!result.findings.length && <p>No supported numeric fields were found.</p>}
    {result.findings.length > 0 && <><button className="button secondary" type="button" onClick={() => setConfirmed(true)}>Confirm displayed transcription</button>{confirmed && <p role="status">Confirmed for this browser view. Clinical verification remains pending.</p>}</>}
    <details><summary>Original extracted text</summary>{result.extraction?.pages.map(page => <section key={page.number}><h3>Page {page.number}</h3><pre>{page.lines.map(line => line.text).join('\n')}</pre></section>)}</details>
    </> : <p>Upload an approved sample report to view text and supported fields.</p>}<Link to="/guest/library" go={go}>Look up a general lab term</Link></Panel></div>
}

type Topic = { id: string; name: string }
type LibrarySource = { title: string; source_url: string; license_url: string; publication_type: string; published_on: string; publisher: string }
export function Library({ go, topic }: { go: Navigate; topic?: string }) {
  const [filter, setFilter] = useState(''), [topics, setTopics] = useState<Topic[] | null>(null), [answer, setAnswer] = useState<ChatReply | null>(null), [error, setError] = useState('')
  const [sources, setSources] = useState<LibrarySource[] | null>(null)
  const [searchStatus, setSearchStatus] = useState('')
  async function search(event: FormEvent) {
    event.preventDefault()
    if (!filter.trim()) return
    setSearchStatus('Searching acquired references…')
    try {
      const value = await request<{ sources: LibrarySource[] }>('/guest/library', { method: 'POST', body: { message: filter.trim() } })
      setSources(value.sources); setSearchStatus('')
    } catch { setSearchStatus('Acquired reference search could not be loaded.'); setSources(null) }
  }
  useEffect(() => {
    const active = new AbortController()
    void request<{ topics: Topic[] }>('/guest/library', { signal: active.signal }).then(value => { if (!active.signal.aborted) setTopics(value.topics) }, () => { if (!active.signal.aborted) setError('The eligible library catalogue is unavailable.') })
    return () => active.abort()
  }, [])
  const selected = topics?.find(row => row.id === topic)
  useEffect(() => {
    if (!selected) return
    const active = new AbortController()
    void request<ChatReply>('/guest/chat', { method: 'POST', body: { message: `What is ${selected.name}?` }, signal: active.signal, timeoutMs: 70_000 })
      .then(value => { if (!active.signal.aborted) setAnswer(value) }, () => { if (!active.signal.aborted) setError('The source summary could not be loaded.') })
    return () => active.abort()
  }, [selected])
  const rows = topics?.filter(row => row.name.toLowerCase().includes(filter.toLowerCase())) ?? []
  if (topic) return <Panel title={selected?.name ?? 'Health topic'} actions={<Link go={go} to="/guest/library">Back to library</Link>}>{error ? <p role="alert">{error}</p> : answer ? <><p>{answer.message}</p>{answer.knowledge && <MedicalAnswer value={answer.knowledge} turnId={topic} />}</> : <p>{topics && !selected ? 'This topic is unavailable.' : 'Loading source summary…'}</p>}</Panel>
  return <div className="guest-stack"><Panel title="Search the library"><form className="guest-home-search" onSubmit={search}><input aria-label="Search the library" type="search" maxLength={100} value={filter} onChange={event => setFilter(event.target.value)} /><button className="button primary" disabled={!filter.trim()}>Search references</button></form>
    {searchStatus && <p role="status">{searchStatus}</p>}{sources && (sources.length ? <ul className="guest-list">{sources.map((row,index) => <li key={`${row.source_url}-${index}`}><div><a href={row.source_url} target="_blank" rel="noreferrer">{row.title}</a><p>{row.publisher} · {row.publication_type.replaceAll('_',' ')} · {row.published_on}</p><a href={row.license_url} target="_blank" rel="noreferrer">License</a></div></li>)}</ul> : <p>No acquired sources matched this search.</p>)}</Panel><Panel title="Browse health topics">{error ? <p role="alert">{error}</p> : !topics ? <p role="status">Loading the reference library…</p> : rows.length ? <div className="guest-tile-grid">{rows.map(row => <article className="guest-card" key={row.id}><WorkspaceIcon name="folder" /><h3>{row.name}</h3><Link to={`/guest/article?topic=${encodeURIComponent(row.id)}`} go={go}>Read source summary</Link></article>)}</div> : <p>No featured topics match.</p>}</Panel></div>
}
