import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { ApiError, getChat, maxChatMessage, resetChat, sendChat, sessionDenied } from './api/client'
import type { ChatHistory, ChatMessage, Session, SessionDenied } from './api/client'
import { Arrow, Icon, Messages } from './ui'
import type { Navigate } from './ui'
import { WorkspaceLayout } from './Workspace'

const starters = [
  'How do I update my profile?',
  'How do I manage consent?',
  'What can you do?',
]

type Activity = 'loading' | 'sending' | 'resetting' | 'idle'

export function PatientChat({ session, go, end }: { session: Session; go: Navigate; end: SessionDenied }) {
  const [history, setHistory] = useState<ChatHistory | null>(null)
  const [draft, setDraft] = useState('')
  const [pending, setPending] = useState<ChatMessage | null>(null)
  const [activity, setActivity] = useState<Activity>('loading')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [attempt, setAttempt] = useState(0)
  const active = useRef<AbortController | null>(null)
  const textbox = useRef<HTMLTextAreaElement>(null)
  const transcript = useRef<HTMLOListElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    active.current = controller
    void getChat(session, controller.signal).then((loaded) => {
      if (!controller.signal.aborted) setHistory(loaded)
    }, (failure) => {
      if (!controller.signal.aborted && !sessionDenied(failure, end)) setError('We couldn’t load your chat. Try again.')
    }).finally(() => {
      if (!controller.signal.aborted) {
        active.current = null
        setActivity('idle')
      }
    })
    return () => controller.abort()
  }, [session, attempt, end])

  useEffect(() => () => active.current?.abort(), [])

  useEffect(() => {
    const log = transcript.current
    if (log) log.scrollTop = log.scrollHeight
  }, [history, pending])

  function reload() {
    setHistory(null)
    setActivity('loading')
    setAttempt(value => value + 1)
  }

  async function send(message: ChatMessage) {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    setPending(message)
    setActivity('sending')
    setError('')
    setNotice('')
    try {
      const updated = await sendChat(session, message, controller.signal)
      if (!controller.signal.aborted) {
        setHistory(updated)
        setPending(null)
      }
    } catch (failure) {
      if (controller.signal.aborted || sessionDenied(failure, end)) return
      if (failure instanceof ApiError && failure.status === 409) {
        setDraft(message.message)
        setPending(null)
        setNotice('This conversation changed. Review it before sending your message again.')
        reload()
      } else if (failure instanceof ApiError && [413, 422].includes(failure.status)) {
        setDraft(message.message)
        setPending(null)
        setError('Enter a visible message of 1,000 characters or fewer.')
      } else {
        setError('We couldn’t get a reply. You can retry this message.')
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        setActivity(current => current === 'sending' ? 'idle' : current)
      }
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const message = draft.trim()
    if (!history || !message || pending || active.current) return
    setDraft('')
    void send({ conversation_id: history.conversation_id, revision: history.revision, turn_id: crypto.randomUUID(), message })
  }

  function stopReply() {
    active.current?.abort()
    active.current = null
    setActivity('idle')
    setNotice('You stopped waiting for this reply. You can retry the message or start a new conversation.')
  }

  async function startNew() {
    if (!history || activity === 'loading' || activity === 'resetting') return
    active.current?.abort()
    const controller = new AbortController()
    active.current = controller
    setActivity('resetting')
    setError('')
    setNotice('')
    try {
      const fresh = await resetChat(session, history.conversation_id, controller.signal)
      if (!controller.signal.aborted) {
        setHistory(fresh)
        setDraft('')
        setPending(null)
        setNotice('New conversation started.')
      }
    } catch (failure) {
      if (controller.signal.aborted || sessionDenied(failure, end)) return
      if (failure instanceof ApiError && failure.status === 409) {
        setPending(null)
        setNotice('This conversation changed. The current chat has been loaded.')
        reload()
      } else {
        setError('We couldn’t confirm the new conversation. Try again.')
      }
    } finally {
      if (active.current === controller) {
        active.current = null
        setActivity(current => current === 'resetting' ? 'idle' : current)
      }
    }
  }

  return <WorkspaceLayout role="patient" path="/chat" go={go} profileReady>
    <section className="panel chat-panel" aria-labelledby="chat-title">
      <header className="chat-header">
        <div><h1 id="chat-title">EzCare chat</h1><p>Get help using your demo workspace.</p></div>
        <button type="button" className="button secondary" disabled={!history || ['loading', 'resetting'].includes(activity)} onClick={() => void startNew()}>
          {activity === 'resetting' ? 'Starting…' : 'New conversation'}
        </button>
      </header>

      <div className="chat-safety">
        <strong>Use made-up information only.</strong> This chat cannot rule out an emergency. In an emergency, call 112 in India or your local emergency number.
      </div>
      <Messages error={error} notice={notice} />
      {!history ? <div className="chat-loading">
        {activity === 'loading' ? <p role="status">Opening chat…</p>
          : <button className="button secondary" onClick={() => { setError(''); reload() }}>Try loading again</button>}
      </div> : <>
        {!history.turns.length && !pending && <div className="chat-empty">
          <span className="icon-tile"><Icon shape="chat" /></span>
          <h2>How can I help?</h2>
          <div className="chat-starters" aria-label="Suggested messages">
            {starters.map(starter => <button key={starter} type="button" className="button secondary"
              disabled={activity !== 'idle'} onClick={() => { setDraft(starter); textbox.current?.focus() }}>{starter}</button>)}
          </div>
        </div>}

        <ol ref={transcript} className="chat-transcript" role="log" aria-label="Conversation" aria-relevant="additions" tabIndex={history.turns.length || pending ? 0 : undefined}>
          {history.turns.map(turn => <li key={turn.turn_id} className="chat-turn">
            <div className="chat-user"><strong>You</strong><p>{turn.message}</p></div>
            <div className={turn.reply.kind === 'emergency' ? 'chat-assistant chat-urgent' : 'chat-assistant'}>
              <strong>{turn.reply.kind === 'emergency' ? 'Urgent help' : 'EzCare assistant'}</strong><p>{turn.reply.message}</p>
            </div>
          </li>)}
          {pending && <li className="chat-turn"><div className="chat-user"><strong>You</strong><p>{pending.message}</p></div></li>}
        </ol>
        {activity === 'sending' && <div className="chat-actions">
          <p role="status">Waiting for a reply…</p><button className="button secondary" onClick={stopReply}>Stop waiting</button>
        </div>}
        {pending && activity === 'idle' && <div className="chat-actions">
          <button className="button secondary" onClick={() => void send(pending)}>Retry message</button>
        </div>}

        <form className="chat-form" onSubmit={submit}>
          <label htmlFor="chat-message">Your message</label>
          <textarea id="chat-message" ref={textbox} maxLength={maxChatMessage} rows={2} value={draft}
            readOnly={activity !== 'idle' || pending !== null} onChange={event => setDraft(event.currentTarget.value)}
            aria-describedby="chat-hint" />
          <div className="chat-form-bottom">
            <p id="chat-hint">Up to 1,000 characters. Messages stay in this session.</p>
            <button className="button primary" disabled={!draft.trim() || activity !== 'idle' || pending !== null}>Send message <Arrow /></button>
          </div>
        </form>
      </>}
    </section>
  </WorkspaceLayout>
}
