import { useEffect, useState } from 'react'
import type { Session } from '../../api/client'
import { ApiError, request, sessionDenied } from '../../api/transport'
import type { SessionDenied } from '../../api/transport'
import { EntryList } from './PersonalTools'
import type { Entry } from './ledger'

export function ImportedRecords({ session, end }: { session: Session; end: SessionDenied }) {
  const [rows, setRows] = useState<Entry[] | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const active = new AbortController()
    void request<{ entries: Entry[] }>('/guest-transfer', { session, signal: active.signal }).then(value => {
      if (!active.signal.aborted) setRows(value.entries)
    }).catch(failure => { if (!active.signal.aborted && !(failure instanceof ApiError && failure.status === 401 && sessionDenied(failure, end))) setError('Imported records could not be loaded.') })
    return () => active.abort()
  }, [session, end])
  async function remove(id: string) {
    if (!window.confirm('Delete this imported record from your account?')) return false
    try {
      const result = await request<{ removed: boolean }>(`/guest-transfer/${id}`, { method: 'DELETE', session })
      setRows(previous => previous?.filter(row => row.id !== id) ?? null)
      return result.removed
    } catch (failure) { if (!(failure instanceof ApiError && failure.status === 401 && sessionDenied(failure, end))) setError('Deletion could not be confirmed.'); return false }
  }
  return <section className="portal-card portal-document"><h2>Imported personal records</h2><p>Records you chose to copy from a guest device. Your care team does not receive these entries automatically.</p>
    {error && <p role="alert">{error}</p>}{rows ? <EntryList rows={rows} remove={remove} empty="No guest records imported." /> : !error && <p role="status">Loading imported records…</p>}</section>
}
