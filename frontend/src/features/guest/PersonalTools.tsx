import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { entry, exportEntries, localDay, measurements } from './ledger'
import type { Entry, EntryKind, Measurement } from './ledger'

export type PersonalProps = { entries: Entry[]; save: (entry: Entry) => Promise<boolean>; remove: (id: string) => Promise<boolean> }

export function Panel({ title, actions, children }: { title: string; actions?: ReactNode; children: ReactNode }) {
  return <section className="guest-card"><header><h2>{title}</h2>{actions}</header>{children}</section>
}

export function records(entries: Entry[], kind: EntryKind) {
  return entries.filter(row => row.kind === kind).sort((a, b) => b.at.localeCompare(a.at))
}

export function EntryList({ rows, empty, edit, remove }: { rows: Entry[]; empty: string; edit?: (row: Entry) => void; remove?: (id: string) => Promise<boolean> }) {
  if (!rows.length) return <p className="guest-muted">{empty}</p>
  return <ul className="guest-list">{rows.map(row => <li key={row.id}>
    <div><strong>{row.title}</strong><p>{row.value}</p>{row.note && <p className="guest-muted">{row.note}</p>}<time>{row.at.replace('T', ' · ').slice(0, 18)}</time></div>
    <div className="guest-row-actions">{edit && <button type="button" className="guest-tool-button" onClick={() => edit(row)}>Edit</button>}
      {remove && <button type="button" className="guest-tool-button" aria-label={`Delete ${row.title}`} onClick={() => void remove(row.id)}>Delete</button>}</div>
  </li>)}</ul>
}

export function Measurements({ entries, save, remove }: PersonalProps) {
  const [type, setType] = useState<Measurement>('Blood pressure')
  const [editing, setEditing] = useState<Entry | null>(null)
  const [since, setSince] = useState('')
  const [until, setUntil] = useState('')
  const rows = records(entries, 'measurement').filter(row => row.title === type && (!since || row.at >= since) && (!until || row.at.slice(0, 10) <= until))
  const old = editing?.value.split(' ')[0]?.split('/')
  async function add(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const data = new FormData(form)
    const first = String(data.get('first') ?? '')
    const second = type === 'Blood pressure' ? '/' + String(data.get('second') ?? '') : ''
    if (await save(entry('measurement', type, `${first}${second} ${measurements[type]}`, String(data.get('date')), String(data.get('note')), editing?.id))) {
      setEditing(null); form.reset()
    }
  }
  return <div className="guest-columns guest-form-columns"><div className="guest-stack">
    <Panel title="Measurement categories"><div className="guest-categories">{Object.entries(measurements).map(([key, unit]) => {
      const latest = records(entries, 'measurement').find(row => row.title === key)
      return <button key={key} type="button" aria-pressed={type === key} onClick={() => { setEditing(null); setType(key as Measurement) }}><span>{key}</span><small>{latest?.value ?? `No reading · ${unit}`}</small></button>
    })}</div></Panel>
    <Panel title={editing ? 'Edit measurement' : 'Record new measurement'}><form className="guest-form" onSubmit={add} key={editing?.id ?? type}>
      <label>{type === 'Blood pressure' ? 'Systolic' : type} ({measurements[type]})<input name="first" type="number" min="0" step="0.01" max="10000" defaultValue={old?.[0]} required /></label>
      {type === 'Blood pressure' && <label>Diastolic (mmHg)<input name="second" type="number" min="1" step="1" max="1000" defaultValue={old?.[1]} required /></label>}
      <label>Measurement date<input name="date" type="date" max={localDay()} defaultValue={editing?.at ?? localDay()} required /></label>
      <label>Notes (optional)<input name="note" maxLength={500} defaultValue={editing?.note} /></label>
      <button className="button primary">Save measurement</button>{editing && <button type="button" className="guest-tool-button" onClick={() => setEditing(null)}>Cancel edit</button>}
    </form></Panel></div>
    <div className="guest-stack"><Panel title={`Historical trend · ${type}`}><div className="guest-filters"><label>From<input type="date" value={since} onChange={event => setSince(event.target.value)} /></label><label>To<input type="date" value={until} onChange={event => setUntil(event.target.value)} /></label></div>
      <Trend rows={rows} /></Panel><Panel title="Measurement history" actions={<button type="button" className="guest-tool-button" disabled={!rows.length} onClick={() => exportEntries(rows)}>Export readings</button>}>
      <EntryList rows={rows} edit={setEditing} remove={remove} empty="No measurements in this date range." /></Panel></div></div>
}

function Trend({ rows }: { rows: Entry[] }) {
  const points = [...rows.slice(0, 20)].reverse().map(row => ({ date: row.at, value: Number.parseFloat(row.value) }))
  if (points.length < 2) return <p className="guest-muted guest-trend-empty">Add at least two readings to see a trend.</p>
  const max = Math.max(...points.map(point => point.value))
  const min = Math.min(...points.map(point => point.value))
  return <div className="guest-trend" role="img" aria-label={`Trend of ${points.length} readings, first ${points[0]?.value}, latest ${points.at(-1)?.value}. Individual readings are in history.`}>
    {points.map((point, index) => <div key={index} title={`${point.date}: ${point.value}`} style={{ '--height': `${20 + 70 * (point.value - min) / (max - min || 1)}%` } as React.CSSProperties}><span /></div>)}
  </div>
}

export function Journal({ entries, save, remove }: PersonalProps) {
  const [editing, setEditing] = useState<Entry | null>(null)
  const [filter, setFilter] = useState('')
  const rows = records(entries, 'journal').filter(row => `${row.title} ${row.note}`.toLowerCase().includes(filter.toLowerCase()))
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    const description = ['severity', 'duration', 'mood', 'sleep', 'activity'].map(field => String(values.get(field) || '').trim()).join(' | ')
    if (await save(entry('journal', String(values.get('symptom')), description, String(values.get('date')), String(values.get('note')), editing?.id))) {
      setEditing(null); form.reset()
    }
  }
  const values = editing?.value.split(' | ')
  return <div className="guest-columns guest-form-columns"><Panel title={editing ? 'Edit journal entry' : 'New journal entry'}><form className="guest-form" key={editing?.id ?? 'new'} onSubmit={submit}>
    <label>Symptom or wellbeing topic<input name="symptom" defaultValue={editing?.title} maxLength={120} required /></label>
    <label>Date<input type="date" name="date" defaultValue={editing?.at ?? localDay()} max={localDay()} required /></label>
    <label>Self-reported severity<select name="severity" defaultValue={values?.[0]}><option>Not specified</option><option>Mild</option><option>Moderate</option><option>Severe</option></select></label>
    <label>Duration<input name="duration" defaultValue={values?.[1]} maxLength={70} /></label>
    <div className="guest-filters"><label>Mood<input name="mood" defaultValue={values?.[2]} maxLength={70} /></label><label>Sleep<input name="sleep" defaultValue={values?.[3]} maxLength={70} /></label></div>
    <label>Physical activity<input name="activity" defaultValue={values?.[4]} maxLength={70} /></label>
    <label>Notes<textarea name="note" defaultValue={editing?.note} maxLength={500} /></label>
    <button className="button primary">Save journal entry</button>{editing && <button type="button" className="guest-tool-button" onClick={() => setEditing(null)}>Cancel edit</button>}
  </form></Panel><Panel title="Journal timeline" actions={<button className="guest-tool-button" type="button" disabled={!rows.length} onClick={() => exportEntries(rows)}>Export journal</button>}><label className="guest-form">Search entries<input type="search" value={filter} onChange={event => setFilter(event.target.value)} /></label><EntryList rows={rows} edit={setEditing} remove={remove} empty="No matching journal entries." /></Panel></div>
}

export function Reminders({ entries, save, remove }: PersonalProps) {
  const [editing, setEditing] = useState<Entry | null>(null)
  const reminders = records(entries, 'reminder')
  const today = localDay()
  const logs = records(entries, 'adherence')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const values = new FormData(form)
    if (await save(entry('reminder', String(values.get('medication')), String(values.get('time')), editing?.at ?? today, String(values.get('instructions')), editing?.id))) {
      setEditing(null); form.reset()
    }
  }
  return <div className="guest-columns"><div className="guest-stack"><Panel title="Today’s schedule"><p className="guest-muted">Schedule and taken or missed logs are visible in EzCare. Device, email and SMS alerts are unavailable.</p>
    {!reminders.length && <p>No reminders scheduled.</p>}
    <ul className="guest-list">{[...reminders].sort((a,b) => a.value.localeCompare(b.value)).map(row => {
      const id = `${row.id}-${today}`
      const log = logs.find(item => item.id === id)
      return <li key={row.id}><div><strong>{row.title}</strong><p>Daily at {row.value} · {log?.value ?? 'Unlogged'}</p>{row.note && <p>{row.note}</p>}</div>
        <div className="guest-row-actions">{['Taken', 'Missed'].map(value => <button key={value} className="guest-tool-button" aria-pressed={log?.value === value} type="button" onClick={() => void save(entry('adherence', row.title, value, today, '', id))}>{value}</button>)}
          <button type="button" className="guest-tool-button" onClick={() => setEditing(row)}>Edit</button><button type="button" className="guest-tool-button" onClick={() => void remove(row.id)}>Delete</button></div></li>
    })}</ul>
    </Panel><Panel title="Adherence history" actions={<button type="button" className="guest-tool-button" disabled={!logs.length} onClick={() => exportEntries(logs)}>Export logs</button>}><EntryList rows={logs} remove={remove} empty="No taken or missed entries recorded." /></Panel></div>
    <Panel title={editing ? 'Edit reminder' : 'Add reminder'}><form className="guest-form" key={editing?.id ?? 'new'} onSubmit={submit}>
      <label>Medication label<input name="medication" maxLength={120} defaultValue={editing?.title} required /></label>
      <label>Daily reminder time<input name="time" type="time" defaultValue={editing?.value} required /></label>
      <label>Instructions from your own records (optional)<textarea name="instructions" maxLength={500} defaultValue={editing?.note} /></label>
      <button className="button primary">Save reminder</button>{editing && <button type="button" className="guest-tool-button" onClick={() => setEditing(null)}>Cancel edit</button>}
    </form></Panel></div>
}

const calculators = ['Adult BMI', 'Resting energy', 'Heart rate ranges', 'Temperature conversion', 'Weight conversion', 'Volume conversion'] as const
type Calculator = typeof calculators[number]
export function HealthTools() {
  const [selected, setSelected] = useState<Calculator>('Adult BMI')
  const [answer, setAnswer] = useState('')
  const units = { 'Adult BMI': 'Weight (kg)', 'Resting energy': 'Weight (kg)', 'Heart rate ranges': 'Age (years)', 'Temperature conversion': 'Temperature (°C)', 'Weight conversion': 'Weight (kg)', 'Volume conversion': 'Volume (mL)' }
  const requiresHeight = selected === 'Adult BMI' || selected === 'Resting energy'
  function calculate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const value = Number(data.get('value'))
    const height = Number(data.get('height')) / 100
    if (!Number.isFinite(value) || (requiresHeight && (!Number.isFinite(height) || height <= 0 || value <= 0))) return
    if (selected === 'Heart rate ranges') {
      if (!Number.isInteger(value) || value < 20 || value > 70) return
      const estimate = 220 - value
      setAnswer(`Estimated maximum ${estimate} bpm. General reference ranges: ${Math.round(estimate * 0.5)}–${Math.round(estimate * 0.7)} bpm (moderate), ${Math.round(estimate * 0.7)}–${Math.round(estimate * 0.85)} bpm (vigorous).`)
      return
    }
    if (selected === 'Resting energy') {
      const age = Number(data.get('age'))
      const coefficient = Number(data.get('coefficient'))
      if (!Number.isInteger(age) || age < 19 || age > 78 || ![5, -161].includes(coefficient)) return
      setAnswer(`${Math.round(10 * value + 625 * height - 5 * age + coefficient)} kcal/day at rest (estimate)`)
      return
    }
    const result = selected === 'Adult BMI' ? value / height ** 2 : selected === 'Temperature conversion' ? value * 1.8 + 32 : selected === 'Weight conversion' ? value / 0.45359237 : value / 1000
    setAnswer(`${result.toFixed(selected === 'Volume conversion' ? 3 : 1)} ${ { 'Adult BMI': 'kg/m²', 'Temperature conversion': '°F', 'Weight conversion': 'lb', 'Volume conversion': 'L' }[selected]}`)
  }
  return <div className="guest-columns guest-form-columns"><Panel title="Tool directory"><div className="guest-categories">{calculators.map(tool => <button aria-pressed={selected === tool} type="button" key={tool} onClick={() => { setSelected(tool); setAnswer('') }}>{tool}</button>)}</div></Panel><Panel title={`${selected} calculator`}>
    <form className="guest-form" onSubmit={calculate} key={selected}><label>{units[selected]}<input type="number" name="value" step={selected === 'Heart rate ranges' ? '1' : 'any'} min={selected === 'Temperature conversion' ? undefined : selected === 'Heart rate ranges' ? '20' : requiresHeight ? '1' : '0'} max={selected === 'Heart rate ranges' ? '70' : undefined} required /></label>{requiresHeight && <label>Height (cm)<input name="height" type="number" min="1" step="any" required /></label>}
      {selected === 'Resting energy' && <><label>Age (years)<input name="age" type="number" min="19" max="78" required /></label><label>Equation coefficient<select name="coefficient" defaultValue="" required><option value="" disabled>Choose the equation variant</option><option value="-161">Female coefficient used in the study</option><option value="5">Male coefficient used in the study</option></select></label></>}
      <button className="button primary">Calculate</button></form>
    <p aria-live="polite" className="guest-calculation">{answer}</p>{selected === 'Adult BMI' && <p className="guest-muted">For adults. BMI is weight in kilograms divided by squared height in metres. It is one screening measurement. <a href="https://www.cdc.gov/bmi/about/index.html">CDC formula and limitations</a></p>}
    {selected === 'Resting energy' && <p className="guest-muted">The Mifflin–St Jeor equation estimates resting energy. It does not set a daily intake goal. <a href="https://pubmed.ncbi.nlm.nih.gov/2305711/">Original equation study</a></p>}
    {selected === 'Heart rate ranges' && <p className="guest-muted">Average age-based estimates. Heart conditions and medicines can change individual ranges. <a href="https://www.heart.org/en/healthy-living/exercise-and-physical-activity/fitness-basics/target-heart-rates/">American Heart Association reference</a></p>}</Panel></div>
}
