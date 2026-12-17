import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CarePanel } from './CarePanel'
import * as api from './api/client'
import type { CareState, Session } from './api/client'

const session: Session = { access_token: 'synthetic', expires_at: Date.now() / 1000 + 600, care_enabled: true, account: { account_id: 'patient', role: 'patient', status: 'active', assurance_level: 'aal1' } }
const target = { draft_id: 'draft', version: 1, content_sha256: '0'.repeat(64), sources_sha256: '1'.repeat(64), clinician_review_required: true as const, review_actions_enabled: false as const, release_enabled: false as const }
const doctor = { id: 'doctor', revision: 2, verification_revision: 3, status: 'simulated_verified' as const, verification_label: 'FICTIONAL verification only', profile: { synthetic: true as const, display_name: 'SYNTHETIC Doctor', qualifications: 'SYNTHETIC degree', registration: 'SYNTHETIC-DEMO', specialties: ['general_medicine'], languages: ['en'], location: 'SYNTHETIC DemoCity', fee_inr: 100, available_from: null, available_until: null } }
const state: CareState = { enabled: true, synthetic_only: true, actor_id: 'patient', profile_id: 'profile', doctors: [doctor], clinical_execution_enabled: false, cases: [{ id: 'case', patient_id: 'patient', patient_profile: 'profile', creator: 'doctor', source_profile: 'source', access_expires: new Date(Date.now() + 600000).toISOString(), target, state: 'offered', revision: 0, doctor_id: null, doctor_revision: null, verification_revision: null, consent: false, consent_revision: 0 }] }
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

it('requires patient choice and explicit exact-case consent before assignment', async () => {
  vi.spyOn(api, 'getCareState').mockResolvedValue(state)
  const call = vi.spyOn(api, 'careRequest').mockResolvedValue({ eligible: [{ ...doctor, preferred: true, reasons: ['Your preferred eligible doctor is first'] }], excluded: [], target, revision: 0, specialty_basis: 'Patient-selected preference only', confirmation_required: true })
  render(<CarePanel session={session} end={vi.fn()} />)
  const cases = await screen.findByRole('combobox', { name: 'Offered synthetic case' })
  fireEvent.change(cases, { target: { value: 'case' } })
  fireEvent.click(screen.getByRole('button', { name: 'Find eligible fictional doctors' }))
  fireEvent.click(await screen.findByRole('radio'))
  const confirm = screen.getByRole('button', { name: 'Confirm chosen doctor assignment' }) as HTMLButtonElement
  expect(confirm.disabled).toBe(true)
  expect(call).toHaveBeenCalledTimes(1)
  fireEvent.click(screen.getByRole('checkbox', { name: 'Consent to exact synthetic case assignment' }))
  fireEvent.click(confirm)
  await waitFor(() => expect(call).toHaveBeenCalledTimes(2))
  expect(call.mock.calls[1]?.[3]).toMatchObject({ profile_id: 'profile', doctor_id: 'doctor', doctor_revision: 2, verification_revision: 3, expected_revision: 0, target, confirmed: true, consent_scope: 'synthetic_case_assignment' })
  expect(screen.queryByText(/imaginary display-care/)).toBeNull()
})

it('keeps admin verification controls separate from clinical case access', async () => {
  vi.spyOn(api, 'getCareState').mockResolvedValue({ ...state, actor_id: 'admin', cases: [] })
  render(<CarePanel session={{ ...session, account: { ...session.account, account_id: 'admin', role: 'admin', assurance_level: 'aal2' } }} end={vi.fn()} />)
  expect(await screen.findByRole('button', { name: 'Mark fictionally verified: SYNTHETIC Doctor' })).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Open assigned synthetic case/ })).toBeNull()
  expect(screen.getByText(/Verification is fictional, not actual medical registration/)).toBeTruthy()
})

it('rejects a privileged synthetic login without MFA', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ ...session, account: { ...session.account, role: 'doctor' } })))
  await expect(api.attachCareSession('synthetic', new AbortController().signal)).rejects.toMatchObject({ status: 403 })
})

it('keeps an assigned case open across unrelated directory updates and closes it on assigned-doctor drift', async () => {
  const assigned: CareState = { ...state, actor_id: 'doctor', cases: [{ ...state.cases[0]!, state: 'assigned', revision: 1, doctor_id: 'doctor', doctor_revision: 2, verification_revision: 3, consent: true }] }
  const read = vi.spyOn(api, 'getCareState').mockResolvedValue(assigned)
  vi.spyOn(api, 'caseReviewRequest').mockRejectedValue(new Error('Synthetic view unavailable'))
  render(<CarePanel session={{ ...session, account: { ...session.account, account_id: 'doctor', role: 'doctor', assurance_level: 'aal2' } }} end={vi.fn()} />)
  fireEvent.click(await screen.findByRole('button', { name: /Open assigned synthetic case/ }))
  expect(screen.getByRole('button', { name: 'Close assigned case review' })).toBeTruthy()
  read.mockResolvedValue({ ...assigned, doctors: [...assigned.doctors, { ...doctor, id: 'unrelated' }] })
  fireEvent.focus(window)
  await waitFor(() => expect(read).toHaveBeenCalledTimes(2))
  expect(screen.getByRole('button', { name: 'Close assigned case review' })).toBeTruthy()
  read.mockResolvedValue({ ...assigned, doctors: [{ ...doctor, revision: 3 }] })
  fireEvent.focus(window)
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Close assigned case review' })).toBeNull())
})
