import { useEffect, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import type { Session } from '../../api/client'
import { request } from '../../api/transport'
import { Icon, Link } from '../../ui'
import type { Navigate } from '../../ui'
import { EmergencyHelp } from '../safety/EmergencyHelp'
import { WorkspaceIcon } from '../workspace/WorkspaceIcon'
import type { IconName } from '../workspace/WorkspaceIcon'
import { GuestChat, GuestReport, Library, PublicDiscovery } from './PublicTools'
import { emptyLedger, entryKinds, exportEntries, loadLedger, measurements, updateLedger } from './ledger'
import type { Entry, EntryKind, Ledger } from './ledger'
import { EntryList, HealthTools, Journal, Measurements, Panel, records, Reminders } from './PersonalTools'
import './guest.css'

const routes: { path: string; label: string; title: string; icon: IconName }[] = [
  { path: '/guest', label: 'Dashboard', title: 'Personal health dashboard', icon: 'home' },
  { path: '/guest/chat', label: 'Ask EzCare', title: 'AI Health Assistant', icon: 'sparkles' },
  { path: '/guest/measurements', label: 'Measurements', title: 'Health measurement tracker', icon: 'activity' },
  { path: '/guest/journal', label: 'Journal', title: 'Symptom and wellbeing journal', icon: 'folder' },
  { path: '/guest/reminders', label: 'Reminders', title: 'Medication reminders', icon: 'clock' },
  { path: '/guest/reports', label: 'Report analyzer', title: 'Medical report analyzer', icon: 'clipboard' },
  { path: '/guest/medications', label: 'Medications', title: 'Medication explorer', icon: 'pill' },
  { path: '/guest/tools', label: 'Health tools', title: 'Health tools and calculators', icon: 'activity' },
  { path: '/guest/library', label: 'Health library', title: 'Health knowledge library', icon: 'folder' },
  { path: '/guest/discovery', label: 'Find healthcare', title: 'Find doctors and hospitals', icon: 'pin' },
  { path: '/guest/privacy', label: 'Privacy and data', title: 'Guest privacy and data management', icon: 'settings' },
]

export function guestPath(path: string) {
  return routes.some(route => route.path === path) || ['/guest/article', '/guest/transfer'].includes(path)
}

export function GuestWorkspace({ path, go, session }: { path: string; go: Navigate; session?: Session | null }) {
  const [ledger, setLedger] = useState<Ledger | null>(null), [notice, setNotice] = useState(''), [error, setError] = useState('')
  const [initial, setInitial] = useState('')
  useEffect(() => {
    let mounted = true
    function load() { void loadLedger().then(value => { if (mounted) setLedger(value) }, () => { if (mounted) setError('Device storage is unavailable in this browser.') }) }
    load()
    window.addEventListener('focus', load)
    return () => { mounted = false; window.removeEventListener('focus', load) }
  }, [])

  async function change(update: (current: Ledger) => Ledger, message: string) {
    try { const next = await updateLedger(update); setLedger(next); setNotice(message); setError(''); return true }
    catch { setError('The change could not be saved. Check device storage and permissions.'); return false }
  }
  async function save(row: Entry) {
    if (!ledger?.consent) { setError('Allow device storage before saving.'); return false }
    if (!row.title || !row.value || !row.at) { setError('Complete the required fields.'); return false }
    return change(current => {
      if (!current.consent) throw new Error('Storage permission changed')
      return { ...current, entries: [...current.entries.filter(item => item.id !== row.id), row] }
    }, 'Saved on this device.')
  }
  async function remove(id: string) {
    if (!window.confirm('Delete this record from this device?')) return false
    return change(current => ({ ...current, entries: current.entries.filter(item => item.id !== id) }), 'Record deleted.')
  }
  function navigate(to: string, replace?: boolean) { setNotice(''); setError(''); go(to, replace) }
  const selected = routes.find(route => route.path === path)
  const entries = ledger?.entries ?? []
  const personal = { entries, save, remove }
  const accountPath = session?.account.role === 'patient' ? '/workspace' : '/account-type'
  const showConsent = ['/guest', '/guest/measurements', '/guest/journal', '/guest/reminders'].includes(path)
  let page: ReactNode
  switch (path) {
    case '/': page = <GuestHome go={navigate} onAsk={value => { setInitial(value); navigate('/guest/chat') }} entries={entries} />; break
    case '/guest': page = <GuestDashboard entries={entries} go={navigate} />; break
    case '/guest/chat': page = <GuestChat go={navigate} initial={initial} entries={entries} consent={Boolean(ledger?.consent)} save={save} />; break
    case '/guest/measurements': page = <Measurements {...personal} />; break
    case '/guest/journal': page = <Journal {...personal} />; break
    case '/guest/reminders': page = <Reminders {...personal} />; break
    case '/guest/reports': page = <GuestReport go={navigate} />; break
    case '/guest/medications': page = <MedicationExplorer go={navigate} />; break
    case '/guest/tools': page = <HealthTools />; break
    case '/guest/discovery': page = <PublicDiscovery />; break
    case '/guest/library': page = <Library go={navigate} />; break
    case '/guest/article': {
      const topic = new URLSearchParams(window.location.search).get('topic') ?? ''
      page = <Library key={topic} go={navigate} topic={topic} />; break
    }
    case '/guest/transfer': page = <Transfer session={session} entries={entries} go={navigate} />; break
    case '/guest/privacy': page = <GuestPrivacy entries={entries} consent={Boolean(ledger?.consent)} go={navigate} allow={() => change(current => ({ ...current, consent: true }), 'Device storage enabled.')} remove={remove} clear={() => {
      if (window.confirm('Clear all EzCare guest records from this device? This cannot be undone.')) void change(() => emptyLedger, 'Guest records removed. Device storage is off.')
    }} />; break
  }
  return <div className="guest-app"><a href="#guest-main" className="skip-link">Skip to main content</a>
    <header className="guest-header"><Link className="guest-brand" to="/" go={navigate}><Icon shape="mark" /><span><strong>EzCare</strong><small>Healthcare companion</small></span></Link>
      <nav aria-label="Guest navigation">{[routes[0], routes[1], routes[7], routes[8], routes[9]].map(route => route && <Link key={route.path} to={route.path} go={navigate} current={path === route.path}><WorkspaceIcon name={route.icon} />{route.label}</Link>)}</nav>
      <div className="guest-account-actions"><span className="guest-badge">{ledger?.consent ? 'Saved on this device' : 'Guest access'}</span><EmergencyHelp /><Link to={session ? '/workspace' : '/sign-in'} go={navigate}>{session ? 'My workspace' : 'Sign in'}</Link>{!session && <Link to={accountPath} go={navigate} className="button primary">Create account</Link>}</div>
    </header>
    <main id="guest-main" className="guest-main" tabIndex={-1}>
      {path !== '/' && <><div className="guest-page-title"><h1>{selected?.title ?? (path === '/guest/transfer' ? 'Move selected records to a patient account' : 'Health article and condition explorer')}</h1><Link to="/guest/privacy" go={navigate} className="guest-tool-button">Privacy and data</Link></div>
        {path !== '/guest/chat' && <nav className="guest-secondary" aria-label="All guest tools">{routes.slice(2).map(route => <Link key={route.path} to={route.path} go={navigate} current={route.path === path}>{route.label}</Link>)}</nav>}</>}
      {showConsent && ledger && !ledger.consent && <div className="guest-callout"><p>Enable device storage to keep entries in this browser. You can export or delete them at any time.</p><button className="guest-tool-button" type="button" onClick={() => void change(current => ({ ...current, consent: true }), 'Device storage enabled.')}>Allow device storage</button></div>}
      {notice && <p className="guest-callout" role="status">{notice}</p>}{error && <p role="alert" className="guest-error">{error}</p>}
      {page}
    </main>
    {path !== '/guest/chat' && <footer className="guest-footer"><p>EzCare provides education and personal organization tools. For urgent care, use emergency services.</p><Link to="/guest/privacy" go={navigate}>Privacy and data</Link></footer>}
  </div>
}

function GuestHome({ go, onAsk, entries }: { go: Navigate; onAsk: (value: string) => void; entries: Entry[] }) {
  const [question, setQuestion] = useState('')
  const tiles = [
    ['/guest/reports', 'Understand a medical report', 'Review text and measurements from an approved sample.', 'clipboard'],
    ['/guest/medications', 'Explore medications', 'Look up medication names and general drug terms.', 'pill'],
    ['/guest/measurements', 'Track your health', 'Keep dated readings on this device.', 'activity'],
    ['/guest/journal', 'Log symptoms and wellbeing', 'Keep a private timeline of your observations.', 'message'],
    ['/guest/library', 'Browse health topics', 'Read source-attributed educational summaries.', 'folder'],
    ['/guest/discovery', 'Find healthcare', 'Search sourced hospital listings and find contact details.', 'pin'],
  ] as const
  return <><section className="guest-home-hero"><p className="guest-badge">Open to guests</p><h1>How can we help you with your health today?</h1><p>Ask a general health question, explore medication information, or review a sample report.</p>
    <form className="guest-home-search" onSubmit={event => { event.preventDefault(); if (question.trim()) onAsk(question.trim()) }}><label className="sr-only" htmlFor="home-question">Health question</label><input id="home-question" value={question} onChange={event => setQuestion(event.target.value)} maxLength={400} placeholder="Ask a general health question…" /><Link to="/guest/reports" go={go} className="guest-tool-button">Attach sample</Link><button className="button primary">Ask EzCare <WorkspaceIcon name="send" /></button></form>
    <div className="guest-home-actions"><Link className="button primary" to="/guest" go={go}>Continue as Guest</Link><Link to="/sign-in" go={go}>Sign In</Link><Link to="/register" go={go}>Create Patient Account</Link><Link to="/register/doctor" go={go}>Register as Doctor</Link></div>
  </section><h2 className="guest-section-title">Health tools and exploration</h2><div className="guest-tile-grid">{tiles.map(([path, label, help, icon]) => <article className="guest-card guest-tile" key={path}><WorkspaceIcon name={icon} /><div><h3>{label}</h3><p>{help}</p><Link to={path} go={go}>Open {label.toLowerCase()}</Link></div></article>)}</div>
    <div className="guest-columns"><Panel title="Activity on this device"><p>{entries.length ? `${entries.length} saved entries` : 'No guest records saved yet.'}</p><Link to="/guest" go={go}>View personal dashboard</Link></Panel><Panel title="Your guest data"><p>Choose whether to keep personal logs in this browser. Questions and sample reports use local server processing.</p><Link to="/guest/privacy" go={go}>Manage device data</Link></Panel></div></>
}

function GuestDashboard({ entries, go }: { entries: Entry[]; go: Navigate }) {
  const recent = records(entries,'measurement')
  return <div className="guest-dash"><div className="guest-stack"><Panel title="Latest measurements" actions={<Link go={go} to="/guest/measurements">Add measurement</Link>}><dl className="guest-measures">{Object.entries(measurements).map(([label, unit]) => <div key={label}><dt>{label}</dt><dd>{recent.find(item => item.title === label)?.value ?? `No reading · ${unit}`}</dd></div>)}</dl></Panel><Panel title="Recent readings"><EntryList rows={recent.slice(0, 3)} empty="No readings recorded." /></Panel></div>
    <div className="guest-stack"><Panel title="Symptoms, sleep and activity" actions={<Link to="/guest/journal" go={go}>Log an observation</Link>}><EntryList rows={records(entries, 'journal').slice(0,3)} empty="No symptom or wellbeing entries." /></Panel><Panel title="Personal reminders" actions={<Link to="/guest/reminders" go={go}>Manage reminders</Link>}><EntryList rows={records(entries, 'reminder').slice(0,3)} empty="No reminders scheduled." /></Panel></div>
    <div className="guest-stack"><Panel title="Recent conversations" actions={<Link to="/guest/chat" go={go}>Ask EzCare</Link>}><EntryList rows={records(entries,'conversation').slice(0,3)} empty="No saved conversations." /></Panel><Panel title="Data and transfer"><Link to="/guest/privacy" go={go}>View and export device data</Link><p><Link to="/guest/transfer" go={go}>Move selected records to an account</Link></p></Panel></div></div>
}

function GuestPrivacy({ entries, consent, allow, clear, remove, go }: { entries: Entry[]; consent: boolean; allow: () => Promise<boolean>; clear: () => void; remove: (id: string) => Promise<boolean>; go: Navigate }) {
  const [filter, setFilter] = useState<EntryKind | 'all'>('all')
  const rows = entries.filter(row => filter === 'all' || row.kind === filter)
  return <div className="guest-columns"><Panel title="Saved health information" actions={<button type="button" className="guest-tool-button" disabled={!rows.length} onClick={() => exportEntries(rows)}>Export displayed records</button>}>
    <label className="guest-form">Record type<select value={filter} onChange={event => setFilter(event.target.value as EntryKind | 'all')}><option value="all">All records</option>{entryKinds.map(kind => <option key={kind}>{kind}</option>)}</select></label>
    <EntryList rows={rows} remove={remove} empty="No records saved for this selection." /></Panel>
    <div className="guest-stack"><Panel title="Where information is processed"><p>Measurements, notes, reminders and saved guest replies are stored in this browser after you allow storage. Chat and sample report analysis require local server processing.</p><p>Device storage is {consent ? 'enabled' : 'off'}.</p>{!consent && <button className="button primary" type="button" onClick={() => void allow()}>Allow device storage</button>}</Panel><Panel title="Transfer or clear data"><Link to="/guest/transfer" go={go}>Review transfer options</Link><p><button type="button" className="guest-tool-button" disabled={!consent} onClick={clear}>Clear all guest data</button></p></Panel></div></div>
}

function Transfer({ session, entries, go }: { session?: Session | null; entries: Entry[]; go: Navigate }) {
  const [selected, setSelected] = useState<string[]>([]), [confirmed, setConfirmed] = useState(false), [busy, setBusy] = useState(false), [message, setMessage] = useState(''), [error, setError] = useState('')
  async function transfer(event: FormEvent) {
    event.preventDefault()
    if (!session || !confirmed || !selected.length || busy) return
    setBusy(true); setError(''); setMessage('')
    try {
      const result = await request<{ imported: number; existing: number }>('/guest-transfer', { method: 'POST', session, body: { confirmed: true, entries: entries.filter(row => selected.includes(row.id)) } })
      setMessage(`${result.imported} imported. ${result.existing} were already in this account.`)
    } catch { setError('Transfer could not be confirmed. Your device records are still available.') }
    finally { setBusy(false) }
  }
  return <div className="guest-columns"><Panel title="Choose what to transfer"><p>Selected records will be copied only into the signed-in patient’s own personal archive. Your device keeps its copy.</p><form className="guest-form" onSubmit={transfer}>
    {entries.filter(row => row.kind !== 'adherence').map(row => <label key={row.id} className="guest-check"><input type="checkbox" checked={selected.includes(row.id)} disabled={busy} onChange={event => { setConfirmed(false); setSelected(previous => event.target.checked ? [...previous, row.id].slice(0,12) : previous.filter(id => id !== row.id)) }} /> {row.title} · {row.kind} · {row.at.slice(0,10)}</label>)}
    {!entries.length && <p>No saved guest entries to transfer.</p>}
    {session?.account.role === 'patient' && <><label className="guest-check"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} /> I consent to storing the selected sample records in this account.</label><button className="button primary" disabled={!confirmed || !selected.length || busy}>Transfer selected records</button></>}
    {message && <p role="status">{message}</p>}{error && <p role="alert">{error}</p>}
  </form></Panel><Panel title="Patient account">{session?.account.role === 'patient' ? <Link to="/medical-history" go={go}>View personal health history</Link> : <><p>Create or sign in to a patient account, then return here to select your records.</p><Link to="/register?from=guest" go={go} className="button primary">Create Patient Account</Link><p><Link to="/sign-in?from=guest" go={go}>Sign in as patient</Link></p></>}<Link to="/guest" go={go}>Keep records on this device</Link></Panel></div>
}

function MedicationExplorer({ go }: { go: Navigate }) {
  const [name, setName] = useState(''), [result, setResult] = useState<{ title: string; count: number; source: string; version: string; candidates: { code: string; name: string; type?: string }[] } | null>(null), [error, setError] = useState(''), [busy, setBusy] = useState(false)
  async function search(event: FormEvent) {
    event.preventDefault()
    if (!name.trim() || busy) return
    setBusy(true); setError(''); setResult(null)
    try { setResult(await request('/guest/medications', { method: 'POST', body: { message: name.trim() } })) }
    catch { setError('The medication terminology source is unavailable.') }
    finally { setBusy(false) }
  }
  return <div className="guest-stack"><Panel title="Search medication names"><form className="guest-form" onSubmit={search}><label>Brand or generic name<input value={name} maxLength={100} onChange={event => setName(event.target.value)} required /></label><button className="button primary" disabled={busy}>{busy ? 'Searching…' : 'Search medications'}</button></form></Panel>
    <div className="guest-columns"><Panel title="Reference results">{error && <p role="alert">{error}</p>}{result ? <><h3>{result.title}</h3><p>{result.count ? `${result.count} concept IDs were retained for this exact search. Verify the ingredient, strength and form from the original package or pharmacist before relying on a match.` : 'No exact match in the retained terminology data.'}</p>{result.candidates.length > 0 && <details><summary>Show retained candidate names</summary><ul>{result.candidates.map(item => <li key={item.code}>{item.name} · RxCUI {item.code}</li>)}</ul></details>}<a href={result.source} target="_blank" rel="noreferrer">RxNorm · {result.version}</a></> : !error && <p>Enter a medication name to check the retained terminology reference.</p>}</Panel>
    <Panel title="Medication education"><p>Search results identify terminology. They do not establish a prescribing recommendation or the identity of a medication in your possession.</p><Link to="/guest/chat" go={go}>Ask a general medication question</Link></Panel></div></div>
}

export function AccountType({ go }: { go: Navigate }) {
  const [doctor, setDoctor] = useState(false)
  return <section className="guest-account-type"><p className="guest-badge">Account setup</p><h1>Choose your account type</h1><p>Choose how you’ll use EzCare.</p><fieldset><legend className="sr-only">Account type</legend><label className="guest-card"><input type="radio" name="account-type" checked={!doctor} onChange={() => setDoctor(false)} /><WorkspaceIcon name="users" /><h2>Patient &amp; family</h2><p>Manage your records, consent and care workspace.</p></label><label className="guest-card"><input type="radio" name="account-type" checked={doctor} onChange={() => setDoctor(true)} /><WorkspaceIcon name="clipboard" /><h2>Healthcare professional</h2><p>Submit credentials and manage authorized cases after approval.</p></label></fieldset><Link className="button primary" to={doctor ? '/register/doctor' : '/register'} go={go}>Continue</Link><p><Link to="/guest" go={go}>Continue as Guest</Link></p></section>
}
