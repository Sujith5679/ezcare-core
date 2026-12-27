import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import type { Session } from '../../api/session'
import { ApiError, request } from '../../api/transport'
import { Messages } from '../../ui'

type Details = {
  full_name: string; number: string; council: string; nmr_id: string | null; year: number
  qualifications: string; specialization: string; experience_years: number; affiliation: string | null
}
type Credential = { applicant: string; revision: number; status: string; details: Details; reverify_at?: string; duplicate?: boolean }
type Application = { application: Credential | null; current: boolean; councils: string[] }
const applicationPath = '/auth/local/doctor-application'
const status = (value: string) => value === 'pending' ? 'Pending verification' : value.replaceAll('_', ' ')
const values = [
  ['full_name', 'Full name'], ['number', 'Medical registration number'], ['nmr_id', 'NMR ID'],
  ['qualifications', 'Qualifications'], ['specialization', 'Specialization'],
  ['affiliation', 'Hospital or clinic affiliation'],
] as const

export function DoctorApplication({ proof, subject }: { proof: string; subject: string }) {
  const [data, setData] = useState<Application | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    void request<Application>(applicationPath, { signal: controller.signal }).then(setData).catch(() => {
      if (!controller.signal.aborted) setError('Cannot open your application. Sign in and complete MFA again.')
    })
    return () => controller.abort()
  }, [])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!data || busy) return
    const form = new FormData(event.currentTarget)
    const body = {
      ...Object.fromEntries(form),
      revision: data.application?.revision ?? 0,
      nmr_id: form.get('nmr_id') || null,
      affiliation: form.get('affiliation') || null,
      year: Number(form.get('year')),
      experience_years: Number(form.get('experience_years')),
    }
    setBusy(true); setError(''); setNotice('')
    try {
      setData(await request<Application>(applicationPath, { method: 'PUT', body }))
      setNotice('Application submitted for review.')
    } catch (failure) {
      setError(failure instanceof ApiError && failure.status === 409 ? 'The application changed. Sign in to review its current status.' : 'The application could not be saved. Check the information and your session.')
    } finally { setBusy(false) }
  }
  const saved = data?.application
  const details = saved?.details
  const editable = data && !data.current && !['under_review', 'suspended'].includes(saved?.status ?? '')
  return <div className="form-stack">
    <Messages error={error} notice={notice} />
    {saved && <p role="status">Status <strong className="capitalize">{status(saved.status)}</strong></p>}
    {editable && <form className="form-stack" onSubmit={event => void submit(event)}>
      <p>Use the name and registration details listed by your council. The administrator will verify your identity separately.</p>
      {values.map(([name, label]) => <label key={name}>{label}<input name={name} required={name !== 'nmr_id' && name !== 'affiliation'} maxLength={180} defaultValue={details?.[name] ?? ''} /></label>)}
      <label>State Medical Council<select name="council" required defaultValue={details?.council ?? ''}><option value="">Choose council</option>{data.councils.map(c => <option key={c}>{c}</option>)}</select></label>
      <label>Registration year<input name="year" type="number" required min="1900" max={new Date().getFullYear()} defaultValue={details?.year} /></label>
      <label>Professional experience in years<input name="experience_years" type="number" required min="0" max="80" defaultValue={details?.experience_years} /></label>
      <button className="button primary" disabled={busy}>Submit credentials</button>
    </form>}
    {data && (data.current || import.meta.env.VITE_ENABLE_LOCAL_ADMIN_BOOTSTRAP === '1') && <details open={data.current}><summary>{data.current ? 'Account approval proof' : 'Owner-only administrator setup'}</summary>
      <p>{data.current ? 'Credential review passed. Share the short-lived proof privately with your administrator.' : 'The installation owner may use this proof to set up the first administrator. Doctor access requires approved credentials.'}</p>
      <p>Account reference <code>{subject}</code></p>
      <button className="button secondary" disabled={!proof} onClick={() => void navigator.clipboard.writeText(proof).then(() => setNotice('Approval proof copied.')).catch(() => setError('Clipboard unavailable.'))}>Copy approval proof</button></details>}
  </div>
}

type Queue = { applications: (Credential & { current: boolean })[]; sources: Record<string, string>; councils: string[] }
type Event = { revision: number; status: string; actor: string; recorded_at: string; evidence: Record<string, unknown> }
const textFields = [
  ['reference', 'Registry record reference'], ['registry_name', 'Name shown in register'],
  ['registry_number', 'Number shown in register'], ['registry_qualifications', 'Qualifications shown in register'],
  ['identity_reference', 'Independent identity-check reference'], ['reason', 'Decision reason'],
] as const

export function CredentialQueue({ session }: { session: Session }) {
  const [queue, setQueue] = useState<Queue>()
  const [selected, setSelected] = useState<Credential | null>(null)
  const [events, setEvents] = useState<Event[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [after, setAfter] = useState('')
  const [reload, setReload] = useState(0)
  const [busy, setBusy] = useState(false)
  const path = '/admin/doctor-credentials'
  useEffect(() => {
    const controller = new AbortController()
    void request<Queue>(path + (after ? '?after=' + encodeURIComponent(after) : ''), { session, signal: controller.signal }).then(setQueue).catch(() => {
      if (!controller.signal.aborted) setError('Credential queue could not be loaded.')
    })
    return () => controller.abort()
  }, [session, after, reload])
  useEffect(() => {
    if (!selected) return
    const controller = new AbortController()
    void request<{ events: Event[] }>(path + '/' + selected.applicant, { session, signal: controller.signal }).then(v => setEvents(v.events)).catch(() => {
      if (!controller.signal.aborted) setError('Audit history could not be loaded.')
    })
    return () => controller.abort()
  }, [session, selected, reload])
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selected || busy) return
    const body: Record<string, string | number> = { revision: selected.revision }
    for (const [key, value] of new FormData(event.currentTarget)) if (value && typeof value === 'string') body[key] = value
    setBusy(true); setError(''); setNotice('')
    try {
      const result = await request<{ application: Credential }>(path + '/' + selected.applicant, { session, method: 'POST', body })
      setSelected(result.application)
      setNotice('Review decision recorded.')
      setReload(n => n + 1)
    } catch {
      setError('Decision could not be recorded. Check the evidence, duplicate flag, and current review revision.')
    } finally { setBusy(false) }
  }
  return <section className="panel workspace-panel">
    <h2>Doctor credential review</h2>
    <p>Check the official registry, then independently verify applicant identity. Use reference numbers and keep identity documents outside EzCare.</p>
    <Messages error={error} notice={notice} />
    {queue && <>
      <p>{Object.entries(queue.sources).map(([key, url]) => <a key={key} className="text-link" href={url} target="_blank" rel="noreferrer">{key.toUpperCase()} registry ↗ </a>)}</p>
      {queue.applications.length ? <ul className="history-list">{queue.applications.slice(0, 25).map(item => <li key={item.applicant}>
        <span>{item.details.full_name} · <span className="capitalize">{status(item.status)}</span>{item.status === 'verified' && !item.current ? ' · Recheck due' : ''}{item.duplicate ? ' · Duplicate claim' : ''}</span>
        <button className="button secondary" type="button" onClick={() => { setEvents([]); setSelected(item) }}>Open application</button>
      </li>)}</ul> : <p>No credential applications on this page.</p>}
      {after && <button type="button" className="button secondary" onClick={() => setAfter('')}>First page</button>}
      {queue.applications.length > 25 && <button type="button" className="button secondary" onClick={() => setAfter(queue.applications[24]?.applicant ?? '')}>Next page</button>}
    </>}
    {selected && queue && <section>
      <h3>{selected.details.full_name}</h3>
      <dl>{Object.entries(selected.details).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{value ?? 'Not supplied'}</dd></div>)}</dl>
      {selected.reverify_at && <p>Recheck by {new Date(selected.reverify_at).toLocaleDateString()}</p>}
      <form key={selected.revision} className="form-stack" onSubmit={event => void submit(event)}>
        <label>Decision<select name="decision" required>{selected.status !== 'under_review' && <option value="under_review">Start review or recheck</option>}
          {selected.status === 'under_review' && <><option value="verified">Verify</option><option value="rejected">Reject</option><option value="unable_to_verify">Unable to verify</option></>}
          {['verified', 'under_review'].includes(selected.status) && <option value="suspended">Suspend</option>}
        </select></label>
        <label>Official source<select name="source"><option value="">Choose source</option><option value="nmr">NMR</option><option value="imr">IMR</option></select></label>
        <label>Registry state<select name="registry_state"><option value="unknown">Unknown</option><option value="active">Explicitly active</option><option value="suspended">Suspended</option></select></label>
        <label>Council shown in register<select name="registry_council"><option value="">Choose council</option>{queue.councils.map(c => <option key={c}>{c}</option>)}</select></label>
        {textFields.slice(0, 4).map(([key, label]) => <label key={key}>{label}<input name={key} maxLength={180} /></label>)}
        <label>Identity check<select name="identity_method"><option value="">Unverified</option><option value="in_person">In-person identity check</option><option value="institution_confirmation">Independently confirmed by institution</option></select></label>
        {textFields.slice(4).map(([key, label]) => <label key={key}>{label}<input name={key} required={key === 'reason'} maxLength={180} /></label>)}
        <button className="button primary" disabled={busy}>Record decision</button>
      </form>
      <h3>Audit history</h3>
      {events.map(event => <details key={event.revision}>
        <summary>Revision {event.revision} · {status(event.status)} · {new Date(event.recorded_at).toLocaleString()}</summary>
        <p>Actor {event.actor}</p><dl>{Object.entries(event.evidence).filter(([, value]) => value != null).map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{String(value)}</dd></div>)}</dl>
      </details>)}
    </section>}
  </section>
}

export function DoctorCredential({ session }: { session: Session }) {
  const [data, setData] = useState<{ application: Credential | null; current: boolean }>()
  const [error, setError] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    void request<{ application: Credential | null; current: boolean }>('/doctor/credential', { session, signal: controller.signal }).then(setData).catch(() => {
      if (!controller.signal.aborted) setError(true)
    })
    return () => controller.abort()
  }, [session])
  return <section className="panel workspace-panel"><h2>Credential status</h2>
    {error ? <p>Credential status is unavailable.</p> : !data ? <p>Loading credential status…</p> :
      <p>{data.current ? 'Administrator-verified registry credentials and identity.' : 'Current credential verification is required.'} {data.application?.reverify_at && <>Recheck by {new Date(data.application.reverify_at).toLocaleDateString()}.</>}</p>}
  </section>
}
