import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { familyRequest, sessionDenied } from '../../api/client'
import type { Session, SessionDenied } from '../../api/client'
import { Messages, useRequestSignal } from '../../ui'

type State = {
  selection_revision?: number
  active: { profile_id: string; revision: number; context: string } | null
  profiles: { id: string; label: string; kind: string; owned: boolean; consented: boolean; revision: number }[]
}

export function FamilyProfiles({ session, changed, end }: { session: Session; changed: (next: Session) => void; end: SessionDenied }) {
  const [state, setState] = useState<State | null>(null)
  const [label, setLabel] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const begin = useRequestSignal()

  useEffect(() => {
    const controller = new AbortController()
    if (session.family_enabled) void familyRequest<State>(session, '/state', controller.signal).then(value => {
      if (!controller.signal.aborted) setState(value)
    }).catch(failure => {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) setError('Family profiles could not be loaded.')
    })
    return () => controller.abort()
  }, [session, end, attempt])

  async function save(path: '/profiles' | '/select' | '/consent', body: object) {
    if (busy) return
    const signal = begin()
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const updated = await familyRequest<State>(session, path, signal, body)
      if (signal.aborted) return
      setState(updated)
      if (path !== '/profiles') {
        const active = updated.profiles.find(profile => profile.id === updated.active?.profile_id)
        changed({ ...session, family_context: updated.active?.context, family_revision: updated.active?.revision, family_storage_allowed: active?.consented ?? false })
      } else {
        setLabel('')
        setNotice('Family profile added.')
      }
    } catch (failure) {
      if (!signal.aborted && !sessionDenied(failure, end)) setError('The change could not be confirmed. Refresh profiles before trying again.')
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!/^[A-Za-z0-9 _.-]{1,60}$/.test(label.trim())) {
      setError('Use a nickname with letters, numbers, spaces, periods, underscores or hyphens.')
      return
    }
    void save('/profiles', { operation_id: crypto.randomUUID(), label: `SYNTHETIC ${label.trim()}`, kind: 'dependent', synthetic: true })
  }

  const current = state?.profiles.find(profile => profile.owned && profile.id === state.active?.profile_id)
  return <section className="panel workspace-panel">
    <h1>Family profiles</h1>
    <p>Open a profile to keep its conversations and preferences separate. Use nicknames and leave out real patient information.</p>
    <Messages error={error} notice={notice} />
    {!session.family_enabled ? <p>Family profiles are currently unavailable.</p> : !state && !error ? <p role="status">Loading profiles…</p> : null}
    {error && <button className="button secondary" disabled={busy} onClick={() => { setError(''); setAttempt(attempt + 1) }}>Refresh profiles</button>}
    {state && <>
      <ul className="history-list">
        {state.profiles.filter(profile => profile.owned).map(profile => <li key={profile.id}>
          <strong>{profile.kind === 'self' ? 'My profile' : profile.label.replace(/^SYNTHETIC /, '')}</strong>
          {state.active?.profile_id === profile.id ? <span>Active</span> : <button className="button secondary" disabled={busy} onClick={() =>
            void save('/select', { profile_id: profile.id, expected_revision: state.selection_revision ?? state.active?.revision ?? 0, confirmed: true })
          }>Open profile</button>}
        </li>)}
      </ul>
      {current && <div className="form-stack">
        <p>Conversation storage for the active profile is {current.consented ? 'permitted' : 'off'}. You can choose which conversations to save in Chat.</p>
        {current.consented && <p className="field-help">Withdrawing this permission deletes saved conversations for the active profile.</p>}
        <button className="button secondary" disabled={busy} onClick={() => void save('/consent', {
          profile_id: current.id, expected_revision: current.revision, operation_id: crypto.randomUUID(),
          granted: !current.consented, confirmed: true,
        })}>{current.consented ? 'Withdraw storage permission' : 'Permit conversation storage'}</button>
      </div>}
      <form className="form-stack" onSubmit={add}>
        <label htmlFor="family-label">Profile nickname</label>
        <input id="family-label" required maxLength={60} value={label} onChange={event => setLabel(event.target.value)} />
        <button className="button primary" disabled={busy}>Add family profile</button>
      </form>
    </>}
  </section>
}
