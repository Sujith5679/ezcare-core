import { useEffect, useState } from 'react'
import type { DiscoveryCommand, DiscoveryPreferences, DiscoveryResult } from './api/client'

const places = [['connaught_place', 'Connaught Place, New Delhi'], ['delhi', 'New Delhi'], ['mumbai', 'Mumbai'], ['bengaluru', 'Bengaluru'], ['chennai', 'Chennai'], ['vellore', 'Vellore'], ['kolkata', 'Kolkata'], ['hyderabad', 'Hyderabad'], ['pune', 'Pune']]
const specialties = ['general_medicine', 'cardiology', 'dermatology', 'paediatrics', 'orthopaedics', 'ophthalmology', 'dentistry']
const languages = ['en', 'hi', 'ta', 'te', 'bn', 'mr', 'kn', 'ml', 'gu', 'pa']

export function DiscoveryControls({ previous, disabled, send, sampleSearch = true, preferPublic = false }: { previous?: DiscoveryResult | null; disabled: boolean; send: (command: DiscoveryCommand) => void; sampleSearch?: boolean; preferPublic?: boolean }) {
  const initial = previous?.preferences
  const [place, setPlace] = useState(initial?.place ?? (initial?.latitude != null ? 'coordinates' : ''))
  const [latitude, setLatitude] = useState(String(initial?.latitude ?? '')), [longitude, setLongitude] = useState(String(initial?.longitude ?? ''))
  const [kinds, setKinds] = useState<DiscoveryPreferences['kinds']>(initial?.kinds ?? ['hospital'])
  const [radius, setRadius] = useState(initial?.radius_km ?? 3), [specialty, setSpecialty] = useState(initial?.specialty ?? ''), [language, setLanguage] = useState(initial?.language ?? '')
  const [budget, setBudget] = useState(initial?.budget_inr == null ? '' : String(initial.budget_inr)), [access, setAccess] = useState(initial?.wheelchair === true)
  const [live, setLive] = useState(initial?.live ?? (preferPublic || !sampleSearch)), [preferred, setPreferred] = useState(initial?.preferred_id ?? '')
  const [lookup, setLookup] = useState(initial?.directory_query ?? '')
  return <section className="discovery-controls" aria-label="Public healthcare discovery preferences"><h2>Find hospitals, clinics or doctor/practice listings</h2>
    <p>Read-only discovery. Choose a public search area; no automatic location access. Keep medical information and personal addresses out of search. Optional preferences are matched locally. Fees, credentials and availability may be unknown.</p>
    <form onSubmit={e => { e.preventDefault(); send({ action: 'search', preferences: { place: place === 'coordinates' ? null : place, latitude: place === 'coordinates' ? Number(latitude) : null, longitude: place === 'coordinates' ? Number(longitude) : null, kinds, radius_km: radius, specialty: specialty || null, language: language || null, budget_inr: budget === '' ? null : Number(budget), wheelchair: access ? true : null, preferred_id: preferred || null, ...(preferPublic && live && lookup.trim() ? { directory_query: lookup.trim() } : {}), live } }) }}>
      <fieldset disabled={disabled}><legend>Explicit search preferences</legend>
        <label>Public search location<select aria-label="Public search location" value={place} onChange={e => setPlace(e.target.value)} required><option value="">Choose a public area</option>{places.map(([id, text]) => <option key={id} value={id}>{text}</option>)}<option value="coordinates">Selected public-area coordinates</option></select></label>
        {preferPublic && live && <label>Hospital name, locality or PIN code<input type="search" value={lookup} onChange={event => setLookup(event.currentTarget.value)} maxLength={80} pattern={'[A-Za-z0-9 .,&\\-]+'} placeholder="For example, 110001" /></label>}
        {place === 'coordinates' && <><label>Latitude<input aria-label="Search latitude" type="number" step="any" min="6" max="38" value={latitude} onChange={e => setLatitude(e.target.value)} required /></label><label>Longitude<input aria-label="Search longitude" type="number" step="any" min="68" max="98" value={longitude} onChange={e => setLongitude(e.target.value)} required /></label></>}
        <label>Maximum straight-line distance (km)<input aria-label="Maximum discovery distance km" type="number" step="0.5" min="0.5" max="20" value={radius} onChange={e => setRadius(Number(e.target.value))} required /></label>
        <div>{(['hospital', 'clinic', 'doctor'] as const).map(k => <label key={k}><input type="checkbox" checked={kinds.includes(k)} onChange={e => setKinds(e.target.checked ? [...kinds, k] : kinds.filter(v => v !== k))} />{k === 'doctor' ? 'Doctor/practice' : k}</label>)}</div>
        <label>Declared specialty<select aria-label="Discovery specialty" value={specialty} onChange={e => setSpecialty(e.target.value)}><option value="">No preference</option>{specialties.map(v => <option key={v}>{v}</option>)}</select></label>
        <label>Language<select aria-label="Discovery language" value={language} onChange={e => setLanguage(e.target.value)}><option value="">No preference</option>{languages.map(v => <option key={v}>{v}</option>)}</select></label>
        <label>Maximum consultation fee (INR)<input aria-label="Discovery budget INR" type="number" min="0" max="100000" value={budget} onChange={e => setBudget(e.target.value)} /></label>
        <label><input type="checkbox" checked={access} onChange={e => setAccess(e.target.checked)} />Prefer reported wheelchair access</label>
        {!!previous?.cards.some(c => c.listing.kind === 'doctor') && <label>Preferred doctor/practice<select aria-label="Preferred discovery doctor" value={preferred} onChange={e => setPreferred(e.target.value)}><option value="">No preference</option>{previous.cards.filter(c => c.listing.kind === 'doctor').map(c => <option key={c.listing.id} value={c.listing.id}>{c.listing.name}</option>)}</select></label>}
        {sampleSearch && <label><input type="checkbox" checked={!live} onChange={e => setLive(!e.target.checked)} />Use simulated listings</label>}
        <button type="submit" className="button secondary" disabled={!kinds.length}>Search with these preferences</button>
      </fieldset>
    </form>
  </section>
}

export function DiscoveryAnswer({ value, disabled, select }: { value: DiscoveryResult; disabled: boolean; select?: (command: DiscoveryCommand) => void }) {
  const [expired, setExpired] = useState(() => value.expires_at * 1000 <= Date.now())
  useEffect(() => { const t = setTimeout(() => setExpired(true), Math.max(0, value.expires_at * 1000 - Date.now())); return () => clearTimeout(t) }, [value.expires_at])
  return <section className="discovery-answer" aria-label="Sourced healthcare discovery results">
    <h3>{value.mode === 'offline_synthetic' ? 'Simulated listings' : 'Public directory search'}</h3>
    {value.notices.map((n, i) => <p key={i}>{n}</p>)}
    {value.missing.length > 0 && <p>Missing: {value.missing.join(', ')}</p>}
    {expired && <p role="status">Search expired. Search again before selecting an option.</p>}
    {value.cards.map((c, i) => <article key={c.listing.id}>
      <h4>{i + 1}. {c.listing.name}{c.preferred ? ' · Your preferred doctor/practice' : ''}</h4>
      {value.mode === 'offline_synthetic' && <strong>SYNTHETIC FIXTURE — not a real hospital, clinic or doctor</strong>}
      <p>{c.listing.kind === 'doctor' ? 'Doctor/practice listing; individual identity and registration unverified' : c.listing.kind} · {c.distance_km == null ? 'Distance unknown; not confirmed within your radius' : `${c.distance_km.toFixed(2)} km straight-line`}</p>
      <p>Address: {c.listing.address ?? 'Unknown'}</p><p>Reported contact: {c.listing.phone ?? 'Unknown'}</p>
      <p>Consultation fee: {c.listing.consultation_fee_inr == null ? 'Unknown' : `Reported INR ${c.listing.consultation_fee_inr}; confirm current fee`}. Availability: unknown. Credentials and ratings: unknown.</p>
      <p>Specialties: {c.listing.specialties.join(', ') || 'Unknown'} · Languages: {c.listing.languages.join(', ') || 'Unknown'} · Wheelchair access: {c.listing.wheelchair ?? 'Unknown'}</p>
      <ul>{c.reasons.map((r, j) => <li key={j}>{r}</li>)}</ul>
      <p>Unknown or conflicting: {c.unknown.join(', ')}</p>{c.listing.uncertainty.map((u, j) => <p key={j}>{u}</p>)}
      {c.listing.website && <a href={c.listing.website} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">Source-reported website</a>}{c.directions_url && <> · <a href={c.directions_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">Open directions; enter your origin yourself</a></>}
      {c.listing.sources.map(s => <p key={s.id}><a href={s.url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{s.attribution}</a> · {s.origin === 'official' ? 'Official source-reported listing; not clinical verification' : s.origin === 'synthetic' ? 'Synthetic fixture' : 'Unconfirmed community mapping'} · Retrieved {new Date(s.retrieved_at * 1000).toLocaleString()} · <a href={s.license_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{s.license}</a></p>)}
      <details><summary>Field provenance</summary><pre>{JSON.stringify(c.listing.field_sources, null, 2)}</pre></details>
      {select && <button type="button" className="button secondary" disabled={disabled || expired} onClick={() => select({ action: 'select', search_id: value.search_id, listing_id: c.listing.id, result_sha256: value.result_sha256, confirmed: true })}>Select preferred option {i + 1}</button>}
    </article>)}
    {value.handoff && <p role="status">Preferred option selected. Appointment handoff is prepared until {new Date(value.handoff.expires_at * 1000).toLocaleTimeString()}. No appointment is booked or confirmed.</p>}
    <details><summary>Official manual directories</summary>{value.manual_sources.map(u => <p key={u}><a href={u} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{u}</a></p>)}</details>
    <p>Ranking explains declared preferences and available facts, not clinical suitability or emergency care. No calls, messages, bookings or payments are automated.</p>
  </section>
}
