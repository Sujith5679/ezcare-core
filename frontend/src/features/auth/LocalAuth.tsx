import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { Session } from '../../api/client'
import { ApiError, request } from '../../api/transport'
import { Arrow, Link, Messages } from '../../ui'
import type { Navigate } from '../../ui'
import { DoctorApplication } from './DoctorCredentials'

type Verified = { session?: Session; mfa_required?: boolean; mfa_verified?: boolean; provisioning_required?: boolean; credential_application?: object; operator_proof?: string; subject?: string; factors?: { id: string; status: string }[] }

export function LocalAuth({ complete, notice, doctorRegistration = false, register = false, recovery = false, otp = false, go }: { complete: (s: Session) => void; notice: string; doctorRegistration?: boolean; register?: boolean; recovery?: boolean; otp?: boolean; go: Navigate }) {
  const [purpose, setPurpose] = useState(doctorRegistration ? 'doctor' : 'patient')
  const [emailAvailable, setEmailAvailable] = useState<boolean>()
  const [email, setEmail] = useState(''), [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const registering = register || doctorRegistration
  const [stage, setStage] = useState<'email' | 'code' | 'mfa' | 'provision'>('email')
  const [factor, setFactor] = useState(''), [secret, setSecret] = useState('')
  const [proof, setProof] = useState(''), [subject, setSubject] = useState('')
  const [credentialApplication, setCredentialApplication] = useState(false)
  const [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const [delivery, setDelivery] = useState('')
  const [resendAt, setResendAt] = useState(0)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  useEffect(() => {
    if (!otp) return
    const pending = new AbortController()
    void request<{ email_available: boolean }>('/auth/local/options', { signal: pending.signal }).then(({ email_available }) => {
      if (!pending.signal.aborted) setEmailAvailable(email_available)
    }).catch(() => {})
    return () => pending.abort()
  }, [otp])
  useEffect(() => {
    if (!resendAt) return
    const timer = window.setTimeout(() => setResendAt(0), Math.max(0, resendAt - Date.now()))
    return () => window.clearTimeout(timer)
  }, [resendAt])

  async function submit(event?: FormEvent, resend = false) {
    event?.preventDefault()
    if (busy) return
    const c = new AbortController(); active.current = c; setBusy(true); setError('')
    try {
      if (otp && (stage === 'email' || resend)) {
        const intent = registering ? 'register' : recovery ? 'recover' : 'sign_in'
        await request('/auth/local/code', { method: 'POST', body: { email, intent, purpose }, signal: c.signal })
        if (!c.signal.aborted) {
          setStage('code')
          setCode('')
          setDelivery('If the address is eligible, EzCare will send a code. Check your inbox and spam folder.')
          setResendAt(Date.now() + 60_000)
        }
      } else {
        const endpoint = stage === 'email' ? registering ? 'register' : 'login' : stage === 'code' ? 'verify' : 'mfa'
        const body = stage === 'email' ? { email, password, purpose } : stage === 'code' ? { email, code, purpose } : { factor_id: factor, code }
        const value = await request<Verified>(`/auth/local/${endpoint}`, { method: 'POST', signal: c.signal, body })
        if (!c.signal.aborted) {
          setSecret(''); setCode(''); setPassword('')
          if (value.session) complete(value.session)
          else if (value.provisioning_required) { setProof(value.operator_proof ?? ''); setSubject(value.subject ?? ''); setCredentialApplication(Boolean(value.credential_application)); setStage('provision') }
          else if (value.mfa_required) { setFactor(value.factors?.find(f => f.status === 'verified')?.id ?? ''); setStage('mfa') }
          else setError('Authentication did not complete. No account access was granted.')
        }
      }
    } catch (failure) {
      if (!c.signal.aborted) {
        const status = failure instanceof ApiError ? failure.status : 0
        const passwordStep = !otp && stage === 'email'
        setError(status === 401 ? passwordStep ? 'Sign-in failed. Check your email and password.' : 'The code is invalid or expired. Try the latest code.'
          : status === 403 ? 'This account cannot open the selected workspace. Check the account type or contact your administrator.'
            : status === 422 ? passwordStep ? 'Check the email and password requirements. If you already have an account, use sign-in.' : 'Check your email address or code.'
              : status === 429 ? 'Too many attempts. Wait before trying again.'
                : 'Sign-in is temporarily unavailable. Please try again later.')
      }
    }
    finally { if (!c.signal.aborted) setBusy(false); active.current = null }
  }
  async function enroll() {
    if (busy) return
    const c = new AbortController(); active.current = c; setBusy(true); setError('')
    try {
      const value = await request<{ factor_id: string; secret: string }>('/auth/local/enroll', { method: 'POST', body: {}, signal: c.signal })
      if (!c.signal.aborted) { setFactor(value.factor_id); setSecret(value.secret) }
    } catch { if (!c.signal.aborted) setError('Authenticator setup is unavailable. Contact your account administrator if you lost access to your authenticator.') }
    finally { if (!c.signal.aborted) setBusy(false); active.current = null }
  }
  return <div className="entry-layout page-width">
    <section className="panel entry-panel">
      <h1>{stage === 'email' ? doctorRegistration ? 'Register as a doctor' : register ? 'Create your account' : recovery ? 'Recover your account' : 'Sign in to EzCare' : stage === 'code' ? 'Verify your email' : stage === 'mfa' ? 'Verify your authenticator' : credentialApplication ? 'Professional credentials' : 'Account approval required'}</h1>
      <p className="intro">{stage === 'email' ? otp ? 'Use a one-time code to verify your email address.' : registering ? 'Choose an email address as your sign-in ID and set a password.' : 'Enter your email address and password.' : stage === 'code' ? `Enter the six-digit code for ${email}.` : stage === 'mfa' ? 'Doctor and administrator accounts require an authenticator code.' : 'Your authenticator is configured. An account administrator must approve your role before you can open the professional workspace.'}</p>
      <Messages error={error} notice={stage === 'code' ? delivery : notice} />
      {otp && emailAvailable === false && stage === 'email' && <p role="status">Email verification is currently unavailable.</p>}
      {stage === 'provision' && (credentialApplication ? <DoctorApplication proof={proof} subject={subject} /> : <div className="message"><p>Account reference <code>{subject}</code></p><p>Share the short-lived proof directly with your account administrator through a trusted channel.</p><button className="button secondary" disabled={!proof} onClick={() => void navigator.clipboard.writeText(proof).catch(() => setError('Clipboard unavailable. Contact your account administrator.'))}>Copy approval proof</button></div>)}
      <form className="form-stack" onSubmit={event => void submit(event)}>
        {stage === 'email' && <>
          {!register && !doctorRegistration && <><label htmlFor="account-purpose">Account type</label>
          <select id="account-purpose" value={purpose} onChange={e => setPurpose(e.target.value)}><option value="patient">Patient</option><option value="doctor">Doctor</option><option value="admin">Administrator</option></select></>}
          <label htmlFor="email">Email address</label><input id="email" type="email" required autoComplete="email" value={email} onChange={e => setEmail(e.target.value)} maxLength={254} />
          {!otp && <>
            <label htmlFor="password">Password</label>
            <input id="password" type="password" required autoComplete={registering ? 'new-password' : 'current-password'} minLength={registering ? 12 : undefined} maxLength={72} value={password} onChange={e => setPassword(e.target.value)} />
            {registering && <p className="field-help">Use at least 12 characters. This application does not verify your email address.</p>}
          </>}
        </>}
        {(stage === 'code' || stage === 'mfa') && <><label htmlFor="passcode">{stage === 'mfa' ? 'Authenticator code' : 'Email verification code'}</label><input id="passcode" className="code-input" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0,6))} /></>}
        {stage !== 'provision' && <button className="button primary" disabled={busy || stage === 'mfa' && !factor || otp && stage === 'email' && emailAvailable === false}>{busy ? 'Working…' : stage === 'email' ? otp ? 'Send verification code' : registering ? 'Create account' : 'Sign in' : 'Verify and continue'}<Arrow /></button>}
      </form>
      {stage === 'mfa' && !factor && <button className="button secondary" disabled={busy} onClick={() => void enroll()}>Set up an authenticator</button>}
      {secret && <div className="message"><p>Add this secret to your local authenticator, then enter its current six-digit code. It is shown only in this step; do not share or screenshot it.</p><code className="break-all">{secret}</code></div>}
      {stage === 'code' && <button className="text-button" disabled={busy || Boolean(resendAt)} onClick={() => void submit(undefined, true)}>{resendAt ? 'Resend available in one minute' : 'Resend code'}</button>}
      {stage !== 'email' && <button className="text-button" disabled={busy} onClick={() => { setStage('email'); setCode(''); setPassword(''); setSecret(''); setProof(''); setSubject(''); setError('') }}>Use another account</button>}
    </section>
    <aside className="entry-aside"><h2>Your account and privacy</h2>{otp ? <p>Keep verification codes private.</p> : <p>If you forgot your password or previously signed in by email code, contact the application administrator. Email recovery is unavailable.</p>}<p><Link to="/privacy" go={go}>Privacy and consent</Link></p>{recovery || registering ? <Link to="/sign-in" go={go}>Back to sign in</Link> : <>{otp && <p><Link to="/recover" go={go}>Recover access</Link></p>}<p><Link to="/register" go={go}>Create a patient account</Link></p><Link to="/register/doctor" go={go}>Register as a doctor</Link></>}</aside>
  </div>
}
