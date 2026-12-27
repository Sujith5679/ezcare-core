import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ConversationHistory } from './ConversationHistory'
import type { Session } from '../../api/client'

const session: Session = { access_token: 'SYNTHETIC', expires_at: 9999999999, account: { account_id: 'SYNTHETIC', role: 'patient', status: 'active', assurance_level: 'aal1' } }
const listing = { enabled: true, automatic: false, revision: 1, retention_days: 30, conversations: [] }
const response = (value: object) => new Response(JSON.stringify(value), { status: 200 })
const dialogDescriptors = { showModal: Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal'), close: Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close') }
afterEach(() => {
  cleanup(); vi.unstubAllGlobals(); vi.restoreAllMocks()
  for (const name of ['showModal', 'close'] as const) {
    const descriptor = dialogDescriptors[name]
    if (descriptor) Object.defineProperty(HTMLDialogElement.prototype, name, descriptor)
    else Reflect.deleteProperty(HTMLDialogElement.prototype, name)
  }
})

it('keeps manual mode default and autosaves exact committed revisions only after explicit opt-in', async () => {
  let current = { ...listing }
  const fetcher = vi.fn().mockImplementation((url: URL, init: RequestInit) => {
    if (url.pathname.endsWith('/automatic')) { current = { ...current, automatic: JSON.parse(init.body as string).enabled, revision: current.revision + 1 } }
    return Promise.resolve(response(current))
  })
  vi.stubGlobal('fetch', fetcher)
  const end = vi.fn()
  const view = render(<ConversationHistory session={session} revision={1} conversationId="synthetic-conversation" end={end} />)
  await screen.findByLabelText('Automatically save new exchanges')
  expect(fetcher).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByLabelText('Automatically save new exchanges'))
  await screen.findByText('Conversation automatically saved to PostgreSQL.')
  const saves = fetcher.mock.calls.filter(([url]) => url.pathname.endsWith('/save'))
  expect(saves).toHaveLength(1)
  expect(JSON.parse(saves[0]![1].body as string)).toEqual({ epoch: 2, conversation_id: 'synthetic-conversation', revision: 1, automatic: true })
  expect(fetcher).toHaveBeenCalledTimes(3)
  fireEvent.click(screen.getByLabelText('Automatically save new exchanges'))
  await screen.findByText('History preference updated.')
  view.rerender(<ConversationHistory session={session} revision={2} conversationId="synthetic-conversation" end={end} />)
  expect(fetcher.mock.calls.filter(([url]) => url.pathname.endsWith('/save'))).toHaveLength(1)
})

it('reports failed autosave without blindly retrying or faking a successful save', async () => {
  const fetcher = vi.fn().mockImplementation((url: URL) => url.pathname.endsWith('/save') ? Promise.reject(new Error('offline')) : Promise.resolve(response({ ...listing, automatic: true })))
  vi.stubGlobal('fetch', fetcher)
  const end = vi.fn()
  const view = render(<ConversationHistory session={session} revision={1} conversationId="synthetic-conversation" end={end} />)
  await screen.findByRole('alert')
  expect(screen.queryByText('Conversation automatically saved to PostgreSQL.')).toBeNull()
  view.rerender(<ConversationHistory session={session} revision={1} conversationId="synthetic-conversation" end={end} />)
  await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2))
})

it('debounces a search burst into one authorized history request', async () => {
  const fetcher = vi.fn().mockImplementation(() => Promise.resolve(response(listing)))
  vi.stubGlobal('fetch', fetcher)
  render(<ConversationHistory session={session} revision={0} conversationId="synthetic-conversation" end={vi.fn()} />)
  const input = await screen.findByLabelText('Search conversations')
  for (const value of ['s', 'sy', 'synthetic']) fireEvent.change(input, { target: { value } })
  await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2))
  expect(String(fetcher.mock.calls[1]![0])).toContain('query=synthetic')
})

it('keeps an authorized visible archive open on focus changes and erases it when hidden', async () => {
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', { configurable: true, value: function (this: HTMLDialogElement) { this.open = true } })
  Object.defineProperty(HTMLDialogElement.prototype, 'close', { configurable: true, value: function (this: HTMLDialogElement) { this.open = false; this.dispatchEvent(new Event('close')) } })
  const item = { id: 'synthetic-id', title: 'SYNTHETIC saved conversation', created_at: '2026-12-21T10:00:00Z', updated_at: '2026-12-21T10:00:00Z', revision: 1 }
  vi.stubGlobal('fetch', vi.fn().mockImplementation((url: URL) => Promise.resolve(response(url.pathname.endsWith('/synthetic-id')
    ? { ...item, turns: [{ id: 'synthetic-turn', user: 'SYNTHETIC private history', assistant: 'App help', kind: 'application_help', origin: 'offline' }] }
    : { ...listing, conversations: [item] }))))
  render(<ConversationHistory session={session} revision={1} conversationId="synthetic-conversation" end={vi.fn()} />)
  fireEvent.click(await screen.findByText(item.title))
  await screen.findByText('SYNTHETIC private history')
  const dialog = document.querySelector<HTMLDialogElement>('.archive-dialog')!
  await waitFor(() => expect(dialog.open).toBe(true))
  fireEvent.blur(window)
  expect(dialog.open).toBe(true)
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  fireEvent(document, new Event('visibilitychange'))
  await waitFor(() => expect(screen.queryByText('SYNTHETIC private history')).toBeNull())
  expect(dialog.open).toBe(false)
})
