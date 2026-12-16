import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CaseReviewView } from './CaseReviewView'
import * as api from './api/client'
import type { CareCase, ReviewState, Session } from './api/client'

const session: Session = { access_token: 'synthetic', expires_at: Date.now() / 1000 + 600, account: { account_id: 'doctor', role: 'doctor', status: 'active', assurance_level: 'aal2' } }
const value = { id: 'case', revision: 1, access_expires: new Date(Date.now() + 600000).toISOString() } as CareCase
const source = { differential_considerations: [{ id: 'pattern_alpha', text: 'FICTIONAL Alpha', citation_id: 'source-1' }], mock_investigations: [], mock_treatment_proposals: [] }
const current = { contract: 'ezcare.case-review.0.4.2.1', case_id: 'case', assignment_revision: 1, sequence: 3, context_revision: 2, review_state: 'pending', consultation: 'none', emergency: false, emergency_message: null, fictional: true, release_enabled: false, prescription_enabled: false, messages: [], approval: null,
  current_revision: { id: 'revision', revision: 2, content_sha256: '0'.repeat(64), content: { source_draft: source, selection: { differentials: ['pattern_alpha'], include_investigation: true, include_mock_treatment: false, note: 'fixture_reviewed' }, modification_label: 'FICTIONAL review choices' } }, revision_history: [], audit: [] } as unknown as ReviewState
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

it('requires acknowledgement and binds simulated approval to the exact current revision/context', async () => {
  const request = vi.spyOn(api, 'caseReviewRequest').mockResolvedValue(current)
  render(<CaseReviewView value={value} session={session} emergency={vi.fn()} />)
  const approve = await screen.findByRole('button', { name: 'Simulate approval of exact revision' }) as HTMLButtonElement
  expect(approve.disabled).toBe(true)
  fireEvent.click(screen.getByRole('checkbox', { name: 'Review exact revision and context' }))
  fireEvent.click(approve)
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2))
  expect(request.mock.calls[1]?.[4]).toMatchObject({ action: 'approve', assignment_revision: 1, expected_sequence: 3, revision_id: 'revision', content_sha256: '0'.repeat(64), context_reviewed: true })
})

it('responds as the patient without exposing or submitting a draft revision', async () => {
  const publicState = Object.fromEntries(Object.entries(current).filter(([key]) => !['current_revision', 'approval', 'revision_history', 'audit'].includes(key))) as ReviewState
  const request = vi.spyOn(api, 'caseReviewRequest').mockResolvedValue({ ...publicState, messages: [{ id: 'question', sequence: 3, role: 'doctor', kind: 'info_request', code: 'duration', text: 'SYNTHETIC marker duration question', reply_to: null, recorded_at: new Date().toISOString() }] })
  render(<CaseReviewView value={value} session={{ ...session, account: { ...session.account, role: 'patient', assurance_level: 'aal1' } }} emergency={vi.fn()} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Respond: three days' }))
  await waitFor(() => expect(request).toHaveBeenCalledTimes(2))
  expect(request.mock.calls[1]?.[4]).toMatchObject({ action: 'answer_information', request_id: 'question', answer: 'three_days' })
  expect(request.mock.calls[1]?.[4]).not.toHaveProperty('revision_id')
  expect(screen.queryByText('FICTIONAL Alpha')).toBeNull()
})

it('interrupts locally before a consultation emergency request can finish', async () => {
  vi.spyOn(api, 'caseReviewRequest').mockResolvedValue(current)
  const send = vi.spyOn(api, 'careRequest').mockImplementation(() => new Promise(() => {}))
  const emergency = vi.fn()
  render(<CaseReviewView value={value} session={session} emergency={emergency} />)
  fireEvent.change(await screen.findByRole('textbox', { name: 'Synthetic emergency report' }), { target: { value: 'I cannot breathe' } })
  fireEvent.click(screen.getByRole('button', { name: 'Report synthetic emergency now' }))
  expect(emergency).toHaveBeenCalledOnce()
  expect(send).toHaveBeenCalledOnce()
  expect(screen.queryByText('FICTIONAL Alpha')).toBeNull()
})

it('rechecks and clears the old acknowledgement after a pending decision loses focus', async () => {
  const request = vi.spyOn(api, 'caseReviewRequest').mockResolvedValue(current)
  render(<CaseReviewView value={value} session={session} emergency={vi.fn()} />)
  const acknowledgement = await screen.findByRole('checkbox', { name: 'Review exact revision and context' })
  fireEvent.click(acknowledgement)
  request.mockImplementationOnce(() => new Promise(() => {}))
  fireEvent.click(screen.getByRole('button', { name: 'Simulate approval of exact revision' }))
  fireEvent.blur(window)
  expect(screen.queryByText('FICTIONAL Alpha')).toBeNull()
  fireEvent.focus(window)
  await waitFor(() => expect(request).toHaveBeenCalledTimes(3))
  const fresh = await screen.findByRole('checkbox', { name: 'Review exact revision and context' }) as HTMLInputElement
  expect(fresh.disabled).toBe(false)
  expect(fresh.checked).toBe(false)
})
