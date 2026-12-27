import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, request, sessionDenied } from '../../api/transport'
import type { Session } from '../../api/session'
import type { SessionDenied } from '../../api/transport'

type Slot = { id: string; starts_at: string; ends_at: string; doctor: string; doctor_name: string; specialty?: string; reserved: boolean }
type Booking = { id: string; slot: string; revision: number; state: 'booked' | 'cancelled'; doctor: string; doctor_name: string | null; starts_at: string; ends_at: string }
type Schedule = { simulated: true; slots: Slot[]; bookings: Booking[]; published: boolean }

function displayInterval(item: { starts_at: string; ends_at: string }) {
  return `${new Date(item.starts_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })} – ${new Date(item.ends_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`
}

export function useSchedule(session: Session, end: SessionDenied, enabled = !session.test_workflows) {
  const [read, setRead] = useState<{ session: Session; data: Schedule | null; error: string } | null>(null)
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    if (!enabled) return
    const controller = new AbortController()
    void request<Schedule>('/schedule', { session, signal: controller.signal }).then(value => {
      if (!value.simulated || !Array.isArray(value.slots) || !Array.isArray(value.bookings)) throw new ApiError(502)
      if (!controller.signal.aborted) setRead({ session, data: value, error: '' })
    }).catch(failure => {
      if (!controller.signal.aborted && !(failure instanceof ApiError && failure.status === 401 && sessionDenied(failure, end))) {
        setRead({ session, data: null, error: 'The schedule could not be loaded. Use your own patient profile or an approved doctor account.' })
      }
    })
    return () => controller.abort()
  }, [enabled, end, revision, session])
  return { data: read?.session === session ? read.data : null, error: read?.session === session ? read.error : '', refresh: () => setRevision(value => value + 1) }
}

export function scheduledBookings(data: Schedule | null, today = false) {
  if (!data) return []
  const now = new Date()
  return data.bookings.filter(item => item.state === 'booked' && (today
    ? new Date(item.starts_at).toDateString() === now.toDateString()
    : Date.parse(item.starts_at) > now.valueOf())).sort((a, b) => Date.parse(a.starts_at) - Date.parse(b.starts_at))
}

export function BookingPreview({ bookings, empty }: { bookings: Booking[]; empty: string }) {
  return bookings.length ? <ul className="portal-list">{bookings.map(item => <li key={item.id}><div>
    <strong>{item.doctor_name ?? `Booking ${item.id.slice(0, 8)}`}</strong><p>{displayInterval(item)}</p><small>Practice booking · {item.state}</small>
  </div></li>)}</ul> : <p className="portal-empty">{empty}</p>
}

type Change = { action: string; prompt: string; details: Record<string, string | number | boolean> }

export function CleanSchedule({ session, end }: { session: Session; end: SessionDenied }) {
  const { data, error, refresh } = useSchedule(session, end)
  const [pending, setPending] = useState<(Change & { operation: string }) | null>(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState('')
  const [failed, setFailed] = useState(false)
  const [selected, setSelected] = useState('')
  const [filter, setFilter] = useState('')
  const doctor = session.account.role === 'doctor'

  function choose(change: Change) {
    setResult(''); setFailed(false); setPending({ ...change, operation: crypto.randomUUID() })
  }

  async function confirm() {
    if (!pending || busy) return
    setBusy(true)
    setResult('')
    setFailed(false)
    try {
      const value = await request<{ simulated: boolean; confirmed: boolean }>('/schedule', {
        method: 'POST', session,
        body: { action: pending.action, operation: pending.operation, confirmed: true, ...pending.details },
      })
      if (!value.simulated || !value.confirmed) throw new ApiError(502)
      setPending(null)
      setResult('Schedule updated.')
      refresh()
    } catch (failure) {
      if (!(failure instanceof ApiError && failure.status === 401 && sessionDenied(failure, end))) {
        setResult(failure instanceof ApiError && failure.status === 409
          ? 'That slot or booking changed. Refresh the schedule and select it again.'
          : 'The update could not be confirmed. Refresh before making another change.')
        setFailed(true)
        if (failure instanceof ApiError && failure.status === 409) { setPending(null); refresh() }
      }
    } finally { setBusy(false) }
  }

  function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const start = new Date(String(data.get('starts_at')))
    if (!Number.isFinite(start.valueOf())) return
    const end = new Date(start.valueOf() + Number(data.get('duration')) * 60_000)
    const slot = { starts_at: start.toISOString(), ends_at: end.toISOString() }
    choose({ action: 'add_slot', prompt: `Add the availability window ${displayInterval(slot)}?`, details: slot })
  }

  const slots = data?.slots ?? []
  const bookings = data?.bookings ?? []
  const active = scheduledBookings(data)
  const chosen = slots.find(slot => slot.id === selected)
  const filtered = slots.filter(slot => `${slot.doctor_name} ${slot.specialty ?? ''}`.toLowerCase().includes(filter.trim().toLowerCase()))

  return <section className="portal-card portal-document">
    <h2>{doctor ? 'Availability and bookings' : 'Book a practice visit'}</h2>
    <p>Practice schedule only. Reservations stay in EzCare and do not arrange healthcare, payment, or external contact.</p>
    <button className="portal-action" type="button" onClick={refresh}>Refresh schedule</button>
    {error && <p role="alert">{error}</p>}
    {!data && !error && <p role="status">Loading schedule…</p>}
    {result && <p role={failed ? 'alert' : 'status'}>{result}</p>}
    {data && <>
      {doctor && <><p>{data.published ? 'Your available slots are visible to signed-in patients.' : 'Your availability is private.'}</p>
        <button className="portal-action" type="button" onClick={() => choose({ action: 'publish', prompt: data.published ? 'Hide your remaining availability?' : 'Share your verified name, specialty, and open times with signed-in patients?', details: { published: !data.published } })}>{data.published ? 'Hide availability' : 'Publish availability'}</button>
        <form className="form-stack" onSubmit={add}>
          <label>Start time (local)<input type="datetime-local" name="starts_at" required /></label>
          <label>Duration<select name="duration" defaultValue={30}><option value={15}>15 minutes</option><option value={30}>30 minutes</option><option value={60}>60 minutes</option><option value={120}>2 hours</option></select></label>
          <button className="button secondary">Review new availability</button>
        </form>
        {slots.length ? <ul className="portal-list">{slots.map(slot => <li key={slot.id}><span>{displayInterval(slot)}</span>{slot.reserved ? <small>Reserved</small> : <button type="button" className="portal-action" onClick={() => choose({ action: 'withdraw_slot', prompt: `Withdraw ${displayInterval(slot)}?`, details: { slot: slot.id } })}>Withdraw</button>}</li>)}</ul> : <p className="portal-empty">No upcoming availability.</p>}
      </>}
      {!doctor && (slots.length ? <>
        <label>Search by doctor or declared specialty<input type="search" value={filter} onChange={event => { setFilter(event.target.value); setSelected('') }} /></label>
        {!filtered.length && <p>No published times match this search.</p>}
        <label>Available times<select value={selected} onChange={event => setSelected(event.target.value)}><option value="">Choose a doctor and time</option>{filtered.map(slot => <option key={slot.id} value={slot.id}>{slot.doctor_name}{slot.specialty ? ` · ${slot.specialty}` : ''} · {displayInterval(slot)}</option>)}</select></label>
        <button className="button secondary" type="button" disabled={!chosen} onClick={() => { if (chosen) choose({ action: 'book', prompt: `Reserve ${displayInterval(chosen)} with ${chosen.doctor_name} for practice?`, details: { slot: chosen.id } }) }}>Review booking</button>
        <p><a href="https://nmr.nmc.org.in/search-doctor" target="_blank" rel="noreferrer">National Medical Register</a></p>
      </> : <p className="portal-empty">No doctors have published an open time.</p>)}
      <h3>Upcoming bookings</h3>
      {!active.length && <p className="portal-empty">No upcoming bookings.</p>}
      {active.map(item => <article key={item.id} className="portal-document">
        <p><strong>{item.doctor_name ?? `Practice booking ${item.id.slice(0, 8)}`}</strong> · {displayInterval(item)}</p>
        <button className="portal-action" type="button" onClick={() => choose({ action: 'cancel', prompt: `Cancel the practice booking for ${displayInterval(item)}?`, details: { booking: item.id, revision: item.revision } })}>Review cancellation</button>
        {!doctor && chosen?.doctor === item.doctor && <button className="portal-action" type="button" onClick={() => choose({ action: 'reschedule', prompt: `Replace ${displayInterval(item)} with ${displayInterval(chosen)}?`, details: { booking: item.id, revision: item.revision, slot: chosen.id } })}>Review rescheduling</button>}
      </article>)}
      <h3>Previous and cancelled bookings</h3>
      <BookingPreview bookings={bookings.filter(item => !active.includes(item))} empty="No booking history." />
    </>}
    {pending && <section className="portal-card" aria-label="Confirm schedule change"><p>{pending.prompt}</p><button className="button primary" type="button" disabled={busy} onClick={() => void confirm()}>Confirm practice schedule change</button> <button className="portal-action" type="button" disabled={busy} onClick={() => setPending(null)}>Keep current schedule</button></section>}
  </section>
}
