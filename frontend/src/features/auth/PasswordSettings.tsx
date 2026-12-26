import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request, sessionDenied } from '../../api/transport'
import type { SessionDenied } from '../../api/transport'
import { Messages, useRequestSignal } from '../../ui'

export function PasswordSettings({ end }: { end: SessionDenied }) {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const begin = useRequestSignal()

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    setNotice('')
    if (next !== confirm || next === current) {
      setError(next !== confirm ? 'The new passwords do not match.' : 'Choose a different password.')
      return
    }
    const signal = begin()
    setBusy(true)
    setError('')
    try {
      await request('/auth/local/password', { method: 'PUT', body: { current_password: current, new_password: next }, signal })
      if (!signal.aborted) {
        setCurrent(''); setNext(''); setConfirm('')
        setNotice('Your password was changed.')
      }
    } catch (failure) {
      if (!signal.aborted && !sessionDenied(failure, end)) {
        const status = failure instanceof ApiError ? failure.status : 0
        setError(status === 422 ? 'Check your current password and choose a new password of at least 12 characters.' :
          status === 429 ? 'Too many attempts. Try again later.' : 'The password change could not be confirmed.')
      }
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  return <section className="panel workspace-panel form-panel">
    <h1>Change password</h1>
    <Messages error={error} notice={notice} />
    <form className="form-stack" onSubmit={event => void save(event)}>
      <label htmlFor="current-password">Current password</label>
      <input id="current-password" type="password" autoComplete="current-password" required maxLength={72} value={current} onChange={e => setCurrent(e.target.value)} />
      <label htmlFor="new-password">New password</label>
      <input id="new-password" type="password" autoComplete="new-password" required minLength={12} maxLength={72} value={next} onChange={e => setNext(e.target.value)} />
      <label htmlFor="confirm-password">Confirm new password</label>
      <input id="confirm-password" type="password" autoComplete="new-password" required minLength={12} maxLength={72} value={confirm} onChange={e => setConfirm(e.target.value)} />
      <button className="button primary" disabled={busy}>{busy ? 'Saving…' : 'Change password'}</button>
    </form>
  </section>
}
