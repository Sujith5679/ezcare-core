import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, attachCareSession, attachStaffSession, attachAppointmentSession, attachFamilySession, sendCode, verifyCode } from './api/client'
import type { Session } from './api/client'
import hero from './sandbox-hero.jpg'
import { Arrow, Icon, Link, Messages, useRequestSignal } from './ui'
import type { Navigate } from './ui'

const steps = [
  { shape: 'mail', title: 'Sign in with a code', text: 'Use a one-time email code. There’s no password to remember.' },
  { shape: 'person', title: 'Set up your profile', text: 'Create a profile with a made-up name and date of birth.' },
  { shape: 'lock', title: 'Choose what to allow', text: 'Manage and review your consent for demo records.' },
] as const

export function Landing({ go }: { go: Navigate }) {
  return <>
    <section className="hero page-width" aria-labelledby="landing-title">
      <div className="hero-copy">
        <p className="eyebrow"><span /> An India-first healthcare research project</p>
        <h1 id="landing-title">A simpler way to <em>explore healthcare.</em></h1>
        <p>Try EzCare in a safe demo space. Set up a profile, explore your workspace and choose how your sample information is used.</p>
        <Link to="/sign-in" go={go} className="button primary">Get started <Arrow /></Link>
      </div>
      <div className="hero-visual">
        <img src={hero} alt="" width="1122" height="1402" fetchPriority="high" />
        <div className="hero-note"><span className="icon-tile"><Icon shape="lock" /></span>
          <p><strong>Practice with sample data</strong><br />Use made-up details in this sandbox.</p></div>
      </div>
    </section>
    <section id="about" tabIndex={-1} className="how-it-works" aria-labelledby="steps-title">
      <div className="page-width">
        <h2 id="steps-title">How it works</h2>
        <div className="step-grid">
          {steps.map((step) => <article className="step-card" key={step.shape}>
            <span className="icon-tile"><Icon shape={step.shape} /></span>
            <h3>{step.title}</h3><p>{step.text}</p>
          </article>)}
        </div>
      </div>
    </section>
  </>
}

function signInError(error: unknown) {
  const status = error instanceof ApiError ? error.status : 0
  if (status === 401) return 'That code is invalid or has expired. Check the code or ask for a new one.'
  if (status === 403) return 'This session cannot open the workspace. Use a sandbox patient account.'
  if (status === 422) return 'Check the test email address and the six-digit code.'
  if (status === 429) return 'Too many attempts. Wait a moment and try again.'
  return 'Sign-in is unavailable. Check that the local sandbox is running and try again.'
}

export function SignIn({ onSent, notice, onStaff }: { onSent: (email: string) => void; notice: string; onStaff?: (session: Session) => void }) {
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const begin = useRequestSignal()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const address = email.trim().toLowerCase()
    if (!/^[^\s@]+@[^\s@]+\.test$/.test(address)) {
      setError('Enter a test email ending in .test, such as patient@example.test.')
      return
    }
    const signal = begin()
    setBusy(true)
    setError('')
    try {
      await sendCode(address, signal)
      if (!signal.aborted) onSent(address)
    } catch (failure) {
      if (!signal.aborted) setError(signInError(failure))
    } finally {
      if (!signal.aborted) setBusy(false)
    }
  }

  return <div className="entry-layout page-width">
    <section className="panel entry-panel">
      <span className="icon-tile"><Icon shape="mail" /></span>
      <h1>Sign in</h1>
      <p className="intro">Enter your test email. We’ll request a six-digit sign-in code for it.</p>
      <Messages error={error} notice={notice} />
      <form onSubmit={submit} className="form-stack">
        <label htmlFor="email">Test email address</label>
        <input id="email" type="email" autoComplete="email" spellCheck={false} maxLength={254} required
          value={email} onChange={(event) => setEmail(event.currentTarget.value)} aria-describedby="email-help" />
        <p id="email-help" className="field-help">Use an address ending in .test, such as patient@example.test.</p>
        <button className="button primary" disabled={busy}>{busy ? 'Requesting code…' : 'Send sign-in code'} <Arrow /></button>
      </form>
      {onStaff && <StaffSession onStaff={onStaff} />}
    </section>
    <aside className="entry-aside"><h2>Using the sandbox</h2><p>Use a test email and made-up profile details. You can safely explore sign-in, profile setup and consent here.</p></aside>
  </div>
}

function StaffSession({ onStaff }: { onStaff: (session: Session) => void }) {
  const [token, setToken] = useState('')
  const [care, setCare] = useState(false)
  const [appointments, setAppointments] = useState(false)
  const [family, setFamily] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const begin = useRequestSignal()
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || !token.trim()) return
    const signal = begin()
    setBusy(true); setError('')
    try {
      const session = await (family ? attachFamilySession : appointments ? attachAppointmentSession : care ? attachCareSession : attachStaffSession)(token.trim(), signal)
      setToken('')
      if (!signal.aborted) onStaff(session)
    } catch {
      if (!signal.aborted) setError(appointments ? 'A current fictional patient session from --appointments is required.' : 'A current authorized staff session with MFA is required.')
    } finally { if (!signal.aborted) setBusy(false) }
  }
  return <details className="staff-session"><summary>Private staff sandbox</summary>
    <p>Attach an existing MFA staff session. The offline demo launcher supplies an explicitly simulated session. Never paste production credentials.</p>
    <Messages error={error} />
    <form className="form-stack" onSubmit={event => void submit(event)}>
      <label htmlFor="staff-token">Sandbox staff access token</label>
      <input id="staff-token" type="password" autoComplete="off" value={token} maxLength={8192} onChange={event => setToken(event.currentTarget.value)} />
      <label><input aria-label="V0.6 family identities" type="checkbox" checked={family} onChange={e => { setFamily(e.target.checked); setCare(false); setAppointments(false) }} />Use fictional patient, caregiver, doctor or admin from --family. Guardian verification is simulated only.</label>
      <label><input aria-label="V0.4 synthetic case identities" type="checkbox" checked={care} onChange={e => { setCare(e.target.checked); setAppointments(false) }} />Use V0.4 fictional patient/doctor/admin identities from the --care launcher. Staff still require simulated MFA.</label>
      <label><input aria-label="V0.5 synthetic appointment patient" type="checkbox" checked={appointments} onChange={e => { setAppointments(e.target.checked); setCare(false) }} />Use the fictional patient token from --appointments. Appointment consent is requested separately.</label>
      <button className="button secondary" disabled={busy || !token.trim()}>{busy ? 'Checking session…' : family ? 'Open synthetic family workspace' : appointments ? 'Open synthetic appointment workspace' : care ? 'Open synthetic case workspace' : 'Open staff workspace'}</button>
    </form>
  </details>
}

export function VerifyCode({ email, onVerified, go }: { email: string; onVerified: (session: Session) => void; go: Navigate }) {
  const [code, setCode] = useState('')
  const [busy, setBusy] = useState<'verify' | 'resend' | null>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const begin = useRequestSignal()

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const signal = begin()
    setBusy('verify')
    setError('')
    setNotice('')
    try {
      const session = await verifyCode(email, code, signal)
      if (!signal.aborted) onVerified(session)
    } catch (failure) {
      if (!signal.aborted) setError(signInError(failure))
    } finally {
      if (!signal.aborted) setBusy(null)
    }
  }

  async function resend() {
    if (busy) return
    const signal = begin()
    setBusy('resend')
    setError('')
    setNotice('')
    try {
      await sendCode(email, signal)
      if (!signal.aborted) setNotice('Code requested. Check the sandbox inbox for the latest code.')
    } catch (failure) {
      if (!signal.aborted) setError(signInError(failure))
    } finally {
      if (!signal.aborted) setBusy(null)
    }
  }

  return <div className="entry-layout page-width">
    <section className="panel entry-panel">
      <span className="icon-tile"><Icon shape="lock" /></span>
      <h1>Enter your code</h1>
      <p className="intro">Check the sandbox inbox for <strong className="break-all">{email}</strong>.</p>
      <Messages error={error} notice={notice} />
      <form onSubmit={submit} className="form-stack">
        <label htmlFor="passcode">Six-digit sign-in code</label>
        <input id="passcode" type="text" inputMode="numeric" autoComplete="one-time-code" className="code-input"
          value={code} onChange={(event) => setCode(event.currentTarget.value.replace(/[^0-9]/g, '').slice(0, 6))}
          required pattern="[0-9]{6}" aria-describedby="code-help" />
        <p id="code-help" className="field-help">You can type or paste the whole code.</p>
        <button className="button primary" disabled={busy !== null}>{busy === 'verify' ? 'Checking code…' : 'Verify and sign in'} <Arrow /></button>
      </form>
      <div className="entry-links">
        <button type="button" className="text-button" onClick={() => void resend()} disabled={busy !== null}>{busy === 'resend' ? 'Requesting…' : 'Request a new code'}</button>
        <Link to="/sign-in" go={go}>Change email</Link>
      </div>
    </section>
    <aside className="entry-aside"><h2>Need a new code?</h2><p>If the code expires, request a new one and use the latest message in the sandbox inbox.</p></aside>
  </div>
}
