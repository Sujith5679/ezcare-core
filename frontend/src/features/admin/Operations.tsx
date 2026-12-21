import { useEffect, useState } from 'react'
import type { Session, SessionDenied } from '../../api/client'
import { request, sessionDenied } from '../../api/transport'

type Audit = { event_type: string; outcome: string; occurred_at: string }
type Status = { postgresql: string; inference: string; audit: { events?: Audit[]; items?: Audit[] } }

export function AdminOperations({ session, end }: { session: Session; end: SessionDenied }) {
  const [data, setData] = useState<Status | null>(null), [error, setError] = useState('')
  const [target, setTarget] = useState(''), [confirmed, setConfirmed] = useState(false)
  const [result, setResult] = useState<Record<string, unknown> | null>(null), [busy, setBusy] = useState(false)
  useEffect(() => {
    const c = new AbortController()
    void request<Status>('/admin/operations', { session, signal: c.signal, timeoutMs: 70_000 }).then(v => { if (!c.signal.aborted) setData(v) }, e => { if (!c.signal.aborted && !sessionDenied(e, end)) setError('Operational status could not be retrieved.') })
    return () => c.abort()
  }, [session, end])
  async function action(kind: 'read' | 'suspend' | 'reinstate') {
    if (busy || !/^[0-9a-f-]{36}$/.test(target) || kind !== 'read' && !confirmed) return
    setBusy(true); setError(''); setResult(null)
    try {
      const value = await request<Record<string, unknown>>(`/admin/accounts/${target}${kind === 'read' ? '' : '/status'}`, { session, timeoutMs: 70_000, ...(kind === 'read' ? {} : { method: 'POST' as const, body: { action: kind, confirmed: true } }) })
      setResult(value); setConfirmed(false)
    } catch (e) { if (!sessionDenied(e, end)) setError('This account operation was denied or could not be confirmed. Privileged recovery is owner-operated.') }
    finally { setBusy(false) }
  }
  const events = data?.audit.events ?? data?.audit.items ?? []
  return <section className="panel workspace-panel" aria-label="Authorized system operations">
    <h2>System & account operations</h2><p>Operational metadata only. Administrator access does not include patient records, conversations or clinical drafts.</p>
    {error && <p role="alert">{error}</p>}
    {data && <dl className="operation-status"><dt>Authentication</dt><dd>Local Supabase</dd><dt>Database</dt><dd>{data.postgresql.replaceAll('_', ' ')}</dd><dt>Inference</dt><dd>{data.inference === 'offline' ? 'Offline · No live provider calls' : 'Bounded live configuration'}</dd><dt>Clinical execution</dt><dd>Disabled</dd></dl>}
    <form className="form-stack" onSubmit={e => { e.preventDefault(); void action('read') }}><label htmlFor="operational-account">Known fictional account reference</label><input id="operational-account" value={target} maxLength={36} required pattern="[a-f0-9-]{36}" onChange={e => { setTarget(e.target.value); setConfirmed(false); setResult(null) }} /><button className="button secondary" disabled={busy}>Inspect operational status</button></form>
    {result && <dl className="operation-status">{Object.entries(result).filter(([k]) => ['account_id', 'role', 'status', 'updated_at', 'correlation_id'].includes(k)).map(([k, v]) => <div key={k}><dt>{k.replaceAll('_', ' ')}</dt><dd>{String(v)}</dd></div>)}</dl>}
    <label className="check-line"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />I confirm this exact fictional account action. Suspension invalidates existing access; reinstatement requires fresh sign-in.</label><div className="chat-actions"><button className="button danger compact" disabled={busy || !confirmed} onClick={() => void action('suspend')}>Suspend account</button><button className="button secondary compact" disabled={busy || !confirmed} onClick={() => void action('reinstate')}>Reinstate account</button></div>
    <details><summary>Recent operational audit events</summary><ul>{events.map((event, i) => <li key={i}>{event.event_type.replaceAll('_', ' ')} · {event.outcome} · {new Date(event.occurred_at).toLocaleString()}</li>)}</ul>{!events.length && <p>No permitted event rows returned.</p>}</details>
  </section>
}
