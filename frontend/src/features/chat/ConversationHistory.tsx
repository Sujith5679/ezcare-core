import { useEffect, useRef, useState } from 'react'
import { request, sessionDenied } from '../../api/transport'
import type { Session, SessionDenied } from '../../api/client'

type Summary = { id: string; title: string; created_at: string; updated_at: string; revision: number }
type Archive = { id: string; title: string; turns: { id: string; user: string; assistant: string; kind: string; origin: string }[]; updated_at: string }
type Listing = { enabled: boolean; automatic?: boolean; revision: number; retention_days: number; conversations: Summary[] }

export function ConversationHistory({ session, revision, conversationId, end }: { session: Session; revision: number; conversationId?: string; end: SessionDenied }) {
  const [listing, setListing] = useState<Listing | null>(null)
  const [query, setQuery] = useState(''), [title, setTitle] = useState('')
  const [archive, setArchive] = useState<Archive | null>(null)
  const [error, setError] = useState(''), [notice, setNotice] = useState('')
  const [busy, setBusy] = useState(false), [attempt, setAttempt] = useState(0)
  const [autosaving, setAutosaving] = useState(false), [search, setSearch] = useState('')
  const [expanded, setExpanded] = useState(() => window.innerWidth >= 900)
  const dialog = useRef<HTMLDialogElement>(null)
  const controller = useRef<AbortController | null>(null)
  const automaticController = useRef<AbortController | null>(null), saved = useRef('')
  useEffect(() => { const t = setTimeout(() => setSearch(query), 300); return () => clearTimeout(t) }, [query])
  useEffect(() => {
    const c = new AbortController()
    void request<Listing>(`/conversations?query=${encodeURIComponent(search)}`, { session, signal: c.signal }).then(v => {
      if (!c.signal.aborted) { setListing(v); setError('') }
    }, e => { if (!c.signal.aborted && !sessionDenied(e, end)) setError('History is unavailable. Temporary chat still works.') })
    return () => c.abort()
  }, [session, search, attempt, end])
  useEffect(() => {
    if (busy || !listing?.enabled || !listing.automatic || !conversationId || revision < 1) return
    const stamp = `${conversationId}:${revision}:${listing.revision}`
    if (saved.current === stamp) return
    saved.current = stamp
    const c = new AbortController(); automaticController.current = c; setAutosaving(true)
    void request<Listing>('/conversations/save', { session, method: 'POST', signal: c.signal,
      body: { epoch: listing.revision, conversation_id: conversationId, revision, automatic: true } }).then(v => {
      if (!c.signal.aborted) { setListing(v); setNotice('Conversation automatically saved to PostgreSQL.'); setError('') }
    }).catch(e => { if (!c.signal.aborted && !sessionDenied(e, end)) setError('Autosave was not confirmed. Check history before saving again; start a new conversation if its retention limit was reached.') })
      .finally(() => { if (automaticController.current === c) { automaticController.current = null; setAutosaving(false) } })
    return () => { c.abort(); if (automaticController.current === c) { automaticController.current = null; setAutosaving(false) } }
  }, [session, conversationId, revision, listing?.enabled, listing?.automatic, listing?.revision, busy, end])
  useEffect(() => () => controller.current?.abort(), [])
  useEffect(() => { if (archive) dialog.current?.showModal() }, [archive])
  useEffect(() => {
    const hide = () => { dialog.current?.close(); setArchive(null) }
    const visibility = () => { if (document.visibilityState === 'hidden') hide() }
    document.addEventListener('visibilitychange', visibility); window.addEventListener('pagehide', hide)
    return () => { document.removeEventListener('visibilitychange', visibility); window.removeEventListener('pagehide', hide) }
  }, [])

  async function action(path: string, method: 'POST' | 'PUT' | 'DELETE', body?: object) {
    if (busy) return
    automaticController.current?.abort(); automaticController.current = null; setAutosaving(false)
    const c = new AbortController(); controller.current = c
    setBusy(true); setError(''); setNotice('')
    try {
      const value = await request<Listing>(path, { method, session, body, signal: c.signal })
      if (!c.signal.aborted) {
        setListing(value); setArchive(null)
        setNotice(path.endsWith('/save') ? 'Conversation saved to PostgreSQL.' : 'History preference updated.')
      }
    } catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) { setError('History changed or could not be saved. Refresh and try again.'); setAttempt(v => v + 1) } }
    finally { if (!c.signal.aborted) setBusy(false); controller.current = null }
  }
  async function open(item: Summary) {
    if (busy) return
    const c = new AbortController(); controller.current = c; setBusy(true); setError('')
    try {
      const value = await request<Archive>(`/conversations/${item.id}`, { session, signal: c.signal })
      if (!c.signal.aborted) { setArchive(value); setTitle(value.title) }
    } catch (e) { if (!c.signal.aborted && !sessionDenied(e, end)) setError('This conversation is no longer available.') }
    finally { if (!c.signal.aborted) setBusy(false); controller.current = null }
  }
  return <aside className="conversation-library" aria-label="Saved conversations">
    <div className="section-heading"><h2>Conversations</h2><button type="button" className="text-button" aria-expanded={expanded} aria-controls="conversation-library-content" onClick={() => setExpanded(v => !v)}>{expanded ? 'Hide' : 'Show'}</button></div>
    <div id="conversation-library-content" hidden={!expanded}>
    <p className="field-help">Private to you and the selected profile. Clinical source content stays in its authorized workflow.</p>
    {listing && <>
      <label className="check-line"><input type="checkbox" checked={listing.enabled} disabled={busy} onChange={e => void action('/conversations/consent', 'POST', { enabled: e.target.checked, revision: listing.revision })} />Save selected chats for up to {listing.retention_days} days</label>
      <p className="field-help">Turning this off deletes this profile’s saved conversations. Choose Save conversation to retain new exchanges, up to 32 per conversation.</p>
      {listing.enabled && <>
        <label className="check-line"><input type="checkbox" aria-label="Automatically save new exchanges" checked={listing.automatic === true} disabled={busy} onChange={e => void action('/conversations/automatic', 'POST', { enabled: e.target.checked, revision: listing.revision, confirmed: true })} />Automatically save new exchanges for this profile</label>
        <p className="field-help">Optional. Enabling this also saves the current conversation. Leave it off for manual saves; disable history above for temporary-only conversations. Deleted conversations are not automatically recreated. Source-bound clinical content is excluded in every mode.</p>
        {autosaving && <p role="status">Saving the current committed conversation…</p>}
        <button className="button secondary compact" disabled={busy || autosaving || revision < 1} onClick={() => void action('/conversations/save', 'POST', { epoch: listing.revision, ...(conversationId ? { conversation_id: conversationId, revision } : {}) })}>Save conversation</button>
        <label className="sr-only" htmlFor="history-search">Search conversations</label>
        <input id="history-search" className="history-search" type="search" value={query} maxLength={80} placeholder="Search your conversations" onChange={e => setQuery(e.target.value)} />
        <ul className="conversation-items">{listing.conversations.map(item => <li key={item.id}><button onClick={() => void open(item)} disabled={busy}><strong>{item.title}</strong><time dateTime={item.updated_at}>{new Date(item.updated_at).toLocaleDateString()}</time></button></li>)}</ul>
        {!listing.conversations.length && <p className="empty-caption">{query ? 'No matching conversations.' : 'Your saved conversations will appear here.'}</p>}
      </>}
    </>}
    {error && <p role="alert" className="inline-error">{error}</p>}{notice && <p role="status" className="field-help">{notice}</p>}
    </div>
    <dialog ref={dialog} className="archive-dialog" aria-labelledby="archive-title" onClose={() => setArchive(null)}>
      {archive && <>
        <div className="section-heading"><h2 id="archive-title">Saved conversation</h2><button className="button secondary compact" onClick={() => dialog.current?.close()}>Close</button></div>
        <p className="field-help">Read-only history. Clinical sources and action permissions are rechecked in their original workflows and are not restored by reopening a chat.</p>
        <form className="archive-rename" onSubmit={e => { e.preventDefault(); void action(`/conversations/${archive.id}`, 'PUT', { title: title.trim() }) }}>
          <label htmlFor="archive-name">Conversation title</label><input id="archive-name" value={title} maxLength={100} onChange={e => setTitle(e.target.value)} required />
          <button className="button secondary compact" disabled={busy || !title.trim()}>Rename</button>
        </form>
        <ol className="archive-turns">{archive.turns.map(turn => <li key={turn.id}><div className="chat-user"><strong>You</strong><p>{turn.user}</p></div><div className="chat-assistant"><strong>EzCare</strong><p>{turn.assistant}</p></div></li>)}</ol>
        <button className="button danger compact" disabled={busy} onClick={() => void action(`/conversations/${archive.id}`, 'DELETE')}>Delete conversation</button>
      </>}
    </dialog>
  </aside>
}
