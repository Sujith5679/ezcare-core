import { useEffect, useRef, useState } from 'react'
import type { Session, SessionDenied } from '../../api/client'
import { request, sessionDenied } from '../../api/transport'

type History = { historical_only: true; execution_restored: false; plans: { id: string; state: string; created_at: string }[]; observations: { id: string; plan_id: string; status: string; recorded_at: string; origin: string; verification: string; answers: Record<string, string> }[] }

export function SavedCheckins({ session, end }: { session: Session; end: SessionDenied }) {
  const [value, setValue] = useState<History | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  async function load() {
    if (active.current) return
    const c = new AbortController(); active.current = c; setBusy(true); setError(''); setValue(null)
    try {
      const v = await request<History>('/monitoring/history', { session, signal: c.signal })
      if (v.historical_only !== true || v.execution_restored !== false || !Array.isArray(v.plans) || v.plans.length > 16 || !Array.isArray(v.observations) || v.observations.length > 64) throw new Error('Invalid report history')
      if (!c.signal.aborted) setValue(v)
    } catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) setError('Saved check-in consent or ownership could not be verified.') }
    finally { if (active.current === c) { active.current = null; setBusy(false) } }
  }
  return <section aria-label="Saved patient check-in history"><h3>Saved check-in history</h3><p>Consented reports for this profile across sessions. This does not resume a schedule or restore clinical approvals. Missed responses never mean recovery; clinical status remains unknown.</p>
    <button className="button secondary" disabled={busy} onClick={() => void load()}>Load saved check-ins</button>{error && <p role="alert">{error}</p>}
    {value && <><p>{value.plans.length} consented plan record(s). Active reminders require current source authorization.</p>{!value.observations.length && <p>No retained check-in responses in the current consent scope.</p>}{value.observations.map(o => <article key={o.id}><p>{new Date(o.recorded_at).toLocaleString()} · {o.status} · {o.origin.replaceAll('_', ' ')} · {o.verification}</p><dl>{Object.entries(o.answers).map(([key, answer]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{answer}</dd></div>)}</dl></article>)}</>}
  </section>
}
