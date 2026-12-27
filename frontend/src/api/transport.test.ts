import { afterEach, expect, it, vi } from 'vitest'
import { caseReviewRequest } from './client'
import { request } from './transport'
import type { Session } from './session'

const session: Session = {
  access_token: 'SYNTHETIC-QUEUE-SESSION', expires_at: 9999999999,
  retained_sources_enabled: true,
  account: { account_id: 'SYNTHETIC-PATIENT', role: 'patient', status: 'active', assurance_level: 'aal1' },
}
const response = () => new Response('{"synthetic":true}', { status: 200 })
afterEach(() => vi.unstubAllGlobals())

it('accepts server case notes only in the isolated test workflow', async () => {
  const note = { role: 'doctor', kind: 'consultation', code: 'case_note', text: 'I received your sample note.' }
  const state = { contract: 'ezcare.case-review.0.4.2.1', case_id: 'case', fictional: true, release_enabled: false,
    prescription_enabled: false, sequence: 1, review_state: 'pending', consultation: 'active', messages: [note] }
  vi.stubGlobal('fetch', vi.fn().mockImplementation(() => Promise.resolve(Response.json(state))))
  const signal = new AbortController().signal
  await expect(caseReviewRequest({ ...session, test_workflows: true }, 'case', signal)).resolves.toMatchObject({ messages: [note] })
  await expect(caseReviewRequest(session, 'case', signal)).rejects.toMatchObject({ status: 502 })
  note.text = 'Contact person@example.test'
  await expect(caseReviewRequest({ ...session, test_workflows: true }, 'case', signal)).rejects.toMatchObject({ status: 502 })
})

it('serializes genuine patient requests without caching their responses', async () => {
  let finish!: (r: Response) => void
  const fetcher = vi.fn().mockImplementationOnce(() => new Promise<Response>(resolve => { finish = resolve }))
    .mockImplementation(() => Promise.resolve(response()))
  vi.stubGlobal('fetch', fetcher)
  const first = request('/family/state', { session })
  await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1))
  const second = request('/care/state', { session })
  await Promise.resolve()
  expect(fetcher).toHaveBeenCalledTimes(1)
  finish(response())
  await Promise.all([first, second])
  expect(fetcher).toHaveBeenCalledTimes(2)
  await request('/care/state', { session })
  expect(fetcher).toHaveBeenCalledTimes(3)
})

it('cancels waiting work and lets emergency latches bypass the queue', async () => {
  let finish!: (r: Response) => void
  const fetcher = vi.fn().mockImplementationOnce(() => new Promise<Response>(resolve => { finish = resolve }))
    .mockImplementation(() => Promise.resolve(response()))
  vi.stubGlobal('fetch', fetcher)
  const first = request('/care/state', { session })
  await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1))
  const cancelled = new AbortController()
  const waiting = request('/chat', { session, signal: cancelled.signal })
  cancelled.abort()
  await expect(waiting).rejects.toMatchObject({ status: 0 })
  await request('/family/emergency', { session, method: 'POST', body: { message: 'SYNTHETIC' } })
  expect(fetcher).toHaveBeenCalledTimes(2)
  finish(response())
  await first
  await request('/chat', { session })
  expect(fetcher).toHaveBeenCalledTimes(3)
})

it('bounds pending requests and keeps distinct sessions independent', async () => {
  let finish!: (r: Response) => void
  const fetcher = vi.fn().mockImplementationOnce(() => new Promise<Response>(resolve => { finish = resolve }))
    .mockImplementation(() => Promise.resolve(response()))
  vi.stubGlobal('fetch', fetcher)
  const first = request('/care/state', { session })
  await vi.waitFor(() => expect(fetcher).toHaveBeenCalledTimes(1))
  const waiting = Array.from({ length: 8 }, () => request('/chat', { session }))
  await expect(request('/chat', { session })).rejects.toMatchObject({ status: 0 })
  await request('/chat', { session: { ...session, access_token: 'SYNTHETIC-OTHER-SESSION' } })
  expect(fetcher).toHaveBeenCalledTimes(2)
  finish(response())
  await Promise.all([first, ...waiting])
  expect(fetcher).toHaveBeenCalledTimes(10)
})
