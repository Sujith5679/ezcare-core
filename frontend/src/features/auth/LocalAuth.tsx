import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { Session } from '../../api/client'
import { sendCode } from '../../api/client'
import { request } from '../../api/transport'
import { Arrow, Messages } from '../../ui'

type Verified = { session?: Session; mfa_required?: boolean; mfa_verified?: boolean; provisioning_required?: boolean; operator_proof?: string; subject?: string; factors?: { id: string; status: string }[] }

export function LocalAuth({ complete, notice, doctorRegistration = false, register = false, development = false }: { complete: (s: Session) => void; notice: string; doctorRegistration?: boolean; register?: boolean; development?: boolean }) {
  const [purpose, setPurpose] = useState(doctorRegistration ? 'doctor' : 'patient')
  const [inbox, setInbox] = useState<string | null>(null)
  const [email, setEmail] = useState(''), [code, setCode] = useState('')
  const [stage, setStage] = useState<'email' | 'code' | 'mfa' | 'provision'>('email')
  const [factor, setFactor] = useState(''), [secret, setSecret] = useState('')
  const [proof, setProof] = useState(''), [subject, setSubject] = useState('')
  const [error, setError] = useState(''), [busy, setBusy] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])
  useEffect(() => {
    const pending = new AbortController()
    void request<{ inbox: string }>('/auth/local/options', { signal: pending.signal }).then(({ inbox }) => {
      if (!pending.signal.aborted && /^http:\/\/127\.0\.0\.1:55[345]24$/.test(inbox)) setInbox(inbox)
    }).catch(() => {})
    return () => pending.abort()
  }, [])
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (busy) return
    const c = new AbortController(); active.current = c; setBusy(true); setError('')
    try {
      if (stage === 'email') {
        await sendCode(email.trim().toLowerCase(), c.signal)
        if (!c.signal.aborted) setStage('code')
      } else {
        const value = await request<Verified>(stage === 'code' ? '/auth/local/verify' : '/auth/local/mfa', { method: 'POST', signal: c.signal, body: stage === 'code' ? { email: email.trim().toLowerCase(), code, purpose } : { factor_id: factor, code } })
        if (!c.signal.aborted) {
          setSecret(''); setCode('')
          if (value.session) complete(value.session)
          else if (value.provisioning_required) { setProof(value.operator_proof ?? ''); setSubject(value.subject ?? ''); setStage('provision') }
          else if (value.mfa_required) { setFactor(value.factors?.find(f => f.status === 'verified')?.id ?? ''); setStage('mfa') }
          else setError('Authentication did not complete. No account access was granted.')
        }
      }
    } catch { if (!c.signal.aborted) setError('This step could not be verified. Check your latest code and that the local Auth stack is running.') }
    finally { if (!c.signal.aborted) setBusy(false); active.current = null }
  }
  async function enroll() {
    if (busy) return
    const c = new AbortController(); active.current = c; setBusy(true); setError('')
    try {
      const value = await request<{ factor_id: string; secret: string }>('/auth/local/enroll', { method: 'POST', body: {}, signal: c.signal })
      if (!c.signal.aborted) { setFactor(value.factor_id); setSecret(value.secret) }
    } catch { if (!c.signal.aborted) setError('Factor enrollment is unavailable. Existing privileged accounts require the reviewed operator recovery process.') }
    finally { if (!c.signal.aborted) setBusy(false); active.current = null }
  }
  return <div className="entry-layout page-width">
    <section className="panel entry-panel">
      <h1>{stage === 'email' ? doctorRegistration ? 'Register as a doctor' : register ? 'Create your account' : 'Welcome to EzCare.' : stage === 'code' ? 'Check your inbox.' : stage === 'mfa' ? 'One more security step.' : 'Registration received.'}</h1>
      <p className="intro">{stage === 'email' ? 'Sign in or create an account with a one-time email code.' : stage === 'code' ? `Enter the six-digit code sent to ${email}.` : stage === 'mfa' ? 'Doctor and administrator access requires a verified authenticator code.' : 'Your real local Auth identity is verified. Staff role provisioning requires the owner-operated verification path. No doctor privileges have been granted.'}</p>
      <Messages error={error} notice={notice} />
      {stage === 'provision' && <div className="message"><p>Account reference <code>{subject}</code></p><p>Give the local account owner your current verification proof in person. This proof expires with your session.</p>{development && <p>Owner command <code>scripts/operate_phase_e.py {purpose}</code></p>}<button className="button secondary" disabled={!proof} onClick={() => void navigator.clipboard.writeText(proof).catch(() => setError('Clipboard unavailable. Contact the local account owner.'))}>Copy short-lived owner verification proof</button></div>}
      <form className="form-stack" onSubmit={event => void submit(event)}>
        {stage === 'email' && <>
          <label htmlFor="account-purpose">Continue as</label>
          <select id="account-purpose" value={purpose} onChange={e => setPurpose(e.target.value)}><option value="patient">Patient</option><option value="doctor">Doctor</option><option value="caregiver">Caregiver</option><option value="admin">Administrator</option></select>
          <label htmlFor="email">Fictional email address</label><input id="email" type="email" required autoComplete="email" pattern="[^@ ]+@[^@ ]+\.test" value={email} onChange={e => setEmail(e.target.value)} placeholder="alex@example.test" maxLength={254} />
          <p className="field-help">Use a .test address. First verification creates a genuine local Auth account. Choosing a role never grants privileged access.</p>
        </>}
        {(stage === 'code' || stage === 'mfa') && <><label htmlFor="passcode">{stage === 'mfa' ? 'Authenticator code' : 'Email verification code'}</label><input id="passcode" className="code-input" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required value={code} onChange={e => setCode(e.target.value.replace(/\D/g, '').slice(0,6))} /></>}
        {stage !== 'provision' && <button className="button primary" disabled={busy || stage === 'mfa' && !factor}>{busy ? 'Verifying…' : stage === 'email' ? 'Send verification code' : 'Verify and continue'}<Arrow /></button>}
      </form>
      {stage === 'mfa' && !factor && <button className="button secondary" disabled={busy} onClick={() => void enroll()}>Set up an authenticator</button>}
      {secret && <div className="message"><p>Add this secret to your local authenticator, then enter its current six-digit code. It is shown only in this step; do not share or screenshot it.</p><code className="break-all">{secret}</code></div>}
      {stage !== 'email' && <button className="text-button" disabled={busy} onClick={() => { setStage('email'); setCode(''); setSecret(''); setProof(''); setSubject(''); setError('') }}>Use another account</button>}
    </section>
    <aside className="entry-aside"><h2>Your account and privacy</h2><p>Use fictional information in this research preview. Verification codes arrive in the {inbox ? <a href={inbox} target="_blank" rel="noreferrer">local inbox ↗</a> : 'local inbox'}.</p><p>Use an email code to regain patient account access. Contact the account owner for staff authenticator recovery.</p></aside>
  </div>
}
