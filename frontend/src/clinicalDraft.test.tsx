import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { ClinicalDraftView } from './ClinicalDraftView'
import * as client from './api/client'
import type { ClinicalDraft, DraftReference, Session } from './api/client'

const session: Session = { access_token: 'synthetic', expires_at: Date.now() / 1000 + 600, account: { account_id: 'synthetic', role: 'doctor', status: 'active', assurance_level: 'aal2' } }
const reference: DraftReference = { id: 'fictional-draft', version: 1, content_sha256: '0'.repeat(64), expires_at: Math.floor(Date.now() / 1000) + 300 }
// View-only fixture. Actual contract/grounding validation is exercised by the browser journey.
const fixture = {
  label: 'SYNTHETIC CLINICAL DRAFT — NOT A DIAGNOSIS OR PRESCRIPTION', version: 1, status: 'generated',
  triage: { urgency: 'clinical_review', message: 'Synthetic review only' },
  clinical_case_summary: [{ label: 'symptoms', value: 'SYNTHETIC blue marker pain', origin: 'user_reported', verification: 'unverified', uncertainty: [], source_ref: 'intake:symptoms:turn:1' }],
  intake_observations: [], differential_considerations: [], mock_investigations: [],
  mock_treatment_proposals: [{ id: 'mock_care', text: 'Imaginary software-only care placeholder', citation_id: 'source-1', supporting_refs: ['intake:symptoms:turn:1'], conflicting_refs: [] }],
  allergies_and_medications: [], safety_flags: ['No clinical release'], missing_information: [], uncertainty: ['Not validated'], conflicting_evidence: [], supporting_evidence: [], grounded_evidence: { citations: [] }, sources: {}, review_target: { content_sha256: reference.content_sha256 },
} as unknown as ClinicalDraft

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

it('displays a restricted synthetic draft and sends the exact version to awaiting review', async () => {
  const load = vi.spyOn(client, 'loadClinicalDraft').mockResolvedValueOnce(fixture).mockResolvedValueOnce({ ...fixture, status: 'awaiting_review' })
  render(<ClinicalDraftView reference={reference} session={session} end={vi.fn()} close={vi.fn()} />)
  expect(await screen.findByText('Imaginary software-only care placeholder')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Mark exact version awaiting review' }))
  expect(await screen.findByText(/Awaiting case-scoped clinician review/)).toBeTruthy()
  expect(load.mock.calls[1]?.[1]).toBe(reference)
  expect(load.mock.calls[1]?.[3]).toBe(true)
  expect(screen.queryByRole('button', { name: /^Approve|^Release/ })).toBeNull()
})

it('withholds existing clinical content while rechecking and clears it on revocation', async () => {
  const load = vi.spyOn(client, 'loadClinicalDraft').mockResolvedValueOnce(fixture).mockRejectedValueOnce(new client.ApiError(409))
  render(<ClinicalDraftView reference={reference} session={session} end={vi.fn()} close={vi.fn()} />)
  await screen.findByText('Imaginary software-only care placeholder')
  fireEvent.focus(window)
  await waitFor(() => expect(load).toHaveBeenCalledTimes(2))
  expect(await screen.findByText(/Draft unavailable or invalidated/)).toBeTruthy()
  expect(screen.queryByText('Imaginary software-only care placeholder')).toBeNull()
})

it('rejects administrator draft access before sending any request', async () => {
  const fetcher = vi.fn()
  vi.stubGlobal('fetch', fetcher)
  await expect(client.loadClinicalDraft({ ...session, account: { ...session.account, role: 'admin' } }, reference, new AbortController().signal)).rejects.toMatchObject({ status: 403 })
  expect(fetcher).not.toHaveBeenCalled()
})
