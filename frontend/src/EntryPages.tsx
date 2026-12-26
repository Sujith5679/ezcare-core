import { useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, attachCareSession, attachStaffSession, attachAppointmentSession, attachFamilySession, sendCode, verifyCode } from './api/client'
import type { Session } from './api/client'
import { Arrow, Icon, Link, Messages, useRequestSignal } from './ui'
import type { Navigate } from './ui'

const steps = [
  { shape: 'mail', title: 'Set up access', text: 'Create your account with an email address and password.' },
  { shape: 'person', title: 'Set up your profile', text: 'Choose a display name and your preferred language.' },
  { shape: 'lock', title: 'Manage your privacy', text: 'Review and change your consent in account settings.' },
] as const

export function Landing({ go, development }: { go: Navigate; development?: boolean }) {
  return <>
    <section className="hero page-width" aria-labelledby="landing-title">
      <div className="hero-copy">
        <p className="eyebrow"><span /> Thoughtful technology. Human-led care.</p>
        <h1 id="landing-title">Healthcare feels better <em>with a little clarity.</em></h1>
        <p>Organize your health information, manage your privacy settings and find the tools available to your account.</p>
        <div className="hero-entry-actions"><Link to={development ? '/sign-in' : '/register'} go={go} className="button primary">Get started <Arrow /></Link><Link to={development ? '/sign-in' : '/register/doctor'} go={go} className="button secondary">{development ? 'Doctor workspace' : 'Register as a doctor'}</Link></div>
        <p className="hero-footnote"><Icon shape="lock" />You choose what to save.</p>
      </div>
      <div className="hero-visual">
        <div className="landing-preview" aria-label="Illustration of EzCare capabilities, not a patient record">
          <div className="preview-top"><span className="brand"><Icon shape="mark" />EzCare</span><span>YOUR CARE, CONNECTED</span></div>
          <div className="preview-greeting"><span className="icon-tile"><Icon shape="chat" /></span><h2>Let’s make things<br />a little clearer.</h2><p>Questions, records and your next step.<br />All in one thoughtful space.</p></div>
          <div className="preview-row"><Icon shape="chat" /><div><strong>Get account help in Chat</strong><p>Find answers about profiles and privacy.</p></div></div>
          <div className="preview-row"><Icon shape="person" /><div><strong>Keep profiles separate</strong><p>Choose the family profile you want to open.</p></div></div>
        </div>
      </div>
    </section>
    <section id="about" tabIndex={-1} className="how-it-works" aria-labelledby="steps-title">
      <div className="page-width">
        <p className="eyebrow">A calmer way to navigate care</p><h2 id="steps-title">Useful tools. One connected journey.</h2>
        <div className="step-grid">
          {steps.map((step) => <article className="step-card" key={step.shape}>
            <span className="icon-tile"><Icon shape={step.shape} /></span>
            <h3>{step.title}</h3><p>{step.text}</p>
          </article>)}
        </div>
        <div className="landing-disclosure"><Icon shape="lock" /><p><strong>Clinical services are unavailable.</strong> EzCare is not clinically validated. Do not enter real patient information or rely on EzCare for medical decisions. In an emergency in India, call 112.</p></div>
      </div>
    </section>
  </>
}

export function Privacy({ go }: { go: Navigate }) {
  return <section className="page-width panel workspace-panel">
    <h1>Privacy and consent</h1>
    <h2>Your account</h2>
    <p>Your email address identifies your account. The local application does not verify ownership of that address. Doctor and administrator access also requires an authenticator and role approval.</p>
    <h2>Profiles and conversations</h2>
    <p>Profile settings are stored with your account. Conversation storage is optional and requires consent. You can review and withdraw consent and manage saved conversations in your workspace. Keep real patient information out of profiles and messages.</p>
    <h2>Access boundaries</h2>
    <p>Doctor and administrator roles require approval. A doctor role does not give access to unrelated patient accounts. EzCare does not provide clinical decisions, appointments or prescriptions in this application.</p>
    <Link to="/" go={go} className="button secondary">Back to home</Link>
  </section>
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
