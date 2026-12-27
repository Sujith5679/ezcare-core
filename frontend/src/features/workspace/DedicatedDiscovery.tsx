import { useEffect, useRef, useState } from 'react'
import { getChat, sendChat, sessionDenied } from '../../api/client'
import type { ChatHistory, DiscoveryCommand, Session, SessionDenied } from '../../api/client'
import { DiscoveryAnswer, DiscoveryControls } from '../../DiscoveryView'
import { Appointments } from '../../Appointments'
import { Link } from '../../ui'
import type { Navigate } from '../../ui'

export function DedicatedDiscovery({ session, end, go }: { session: Session; end: SessionDenied; go: Navigate }) {
  const [history, setHistory] = useState<ChatHistory | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const active = useRef<AbortController | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    void getChat(session, controller.signal).then(value => { if (!controller.signal.aborted) setHistory(value) }, failure => {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) setError('Search is temporarily unavailable.')
    })
    return () => { controller.abort(); active.current?.abort() }
  }, [session, end, attempt])
  async function submit(command: DiscoveryCommand) {
    if (!history || active.current) return
    const controller = new AbortController(); active.current = controller
    setBusy(true); setError('')
    try {
      const result = await sendChat(session, { conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(), message: command.action === 'select' ? 'Select this public discovery option' : 'Search healthcare listings', discovery_command: command }, controller.signal)
      if (!controller.signal.aborted) setHistory(result)
    } catch (failure) {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) {
        setHistory(null)
        setError('Search could not be confirmed. Reload the latest search before trying again.')
      }
    } finally { if (active.current === controller) { active.current = null; setBusy(false) } }
  }
  return <div className="portal-discovery">
    <section className="portal-card"><h2>Search preferences</h2>
      {error && <p role="alert">{error} <button type="button" className="text-button" onClick={() => { setError(''); setAttempt(value => value + 1) }}>Reload search</button></p>}
      {!history && !error && <p role="status">Loading search…</p>}
      {history?.discovery_enabled === false && <p>Hospital discovery is unavailable in this installation.</p>}
      {history?.discovery_enabled && <DiscoveryControls key={history.discovery?.search_id ?? 'initial'} previous={history.discovery} sampleSearch={session.test_workflows} preferPublic disabled={busy} send={command => void submit(command)} />}
    </section>
    <section className="portal-card portal-results"><h2>Search results</h2>
      {busy && <p role="status">Searching…</p>}
      {!busy && !history?.discovery && <p>Choose a location and search to see sourced listings.</p>}
      {!busy && history?.discovery && <><p role="status">{history.discovery.message}</p><DiscoveryAnswer value={history.discovery} select={command => void submit(command)} disabled={busy} />
        {history.discovery.handoff && session.appointments_enabled && <Link to="/appointments" go={go} className="portal-action">Open appointments</Link>}</>}
    </section>
  </div>
}

export function DedicatedAppointments({ session, end, go }: { session: Session; end: SessionDenied; go: Navigate }) {
  const [selection, setSelection] = useState<ChatHistory['discovery']>(null)
  useEffect(() => {
    const controller = new AbortController()
    void getChat(session, controller.signal).then(value => { if (!controller.signal.aborted) setSelection(value.discovery) }, () => {})
    return () => controller.abort()
  }, [session])
  return <><Link className="portal-action" to="/discovery" go={go}>Find doctors &amp; hospitals</Link><Appointments session={session} end={end} disabled={false} selection={selection} /></>
}
