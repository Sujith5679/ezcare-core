import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CaseReviewView } from './CaseReviewView'
import * as api from './api/client'
import type { CareCase, DemoDelivery, ReviewState, Session } from './api/client'

const session: Session = { access_token: 'synthetic', expires_at: Date.now() / 1000 + 600, account: { account_id: 'doctor', role: 'doctor', status: 'active', assurance_level: 'aal2' } }
const value = { id: 'case', revision: 1, access_expires: new Date(Date.now() + 600000).toISOString() } as CareCase
const preview: DemoDelivery = { contract: 'ezcare.demo-delivery.0.4.3.1', label: api.simulationLabel, case_id: 'case', assignment_revision: 1, status: 'prepared', revision: 1, artifact_sha256: 'a'.repeat(64), approval_sha256: 'b'.repeat(64), clinical_execution_enabled: false, printable_export_enabled: false,
  prescription: { contract: 'ezcare.demo-prescription.0.4.3.1', label: api.simulationLabel, prescription_id: 'prescription', case_id: 'case', patient_profile: 'patient-profile', patient_ref: 'SYNTHETIC-PATIENT:patient', doctor_ref: 'SYNTHETIC-DOCTOR:doctor', approved_revision: 2, approved_proposal: 'mock_care', issued_at: Math.floor(Date.now() / 1000), expires_at: Math.floor(Date.now() / 1000) + 600, medication_placeholder: api.fictionalMedication, care_placeholder: api.fictionalCare, caution: api.fictionalCaution, fictional: true, valid_for_medical_use: false, clinical_execution_enabled: false } }
const current = { contract: 'ezcare.case-review.0.4.2.1', case_id: 'case', assignment_revision: 1, sequence: 3, context_revision: 2, review_state: 'simulated_approved', consultation: 'none', emergency: false, emergency_message: null, fictional: true, release_enabled: false, prescription_enabled: false, messages: [], approval: {}, demo_delivery: preview,
  current_revision: { id: 'revision', revision: 2, content_sha256: '0'.repeat(64), content: { source_draft: { differential_considerations: [], mock_investigations: [], mock_treatment_proposals: [] }, selection: { differentials: ['pattern_alpha'], include_investigation: false, include_mock_treatment: true, note: 'fixture_reviewed' }, modification_label: 'FICTIONAL review choices' } }, revision_history: [], audit: [] } as unknown as ReviewState
afterEach(() => { cleanup(); vi.restoreAllMocks() })

it('requires separate explicit confirmation of the exact artifact before demo release', async () => {
  vi.spyOn(api, 'caseReviewRequest').mockResolvedValue(current)
  const request = vi.spyOn(api, 'demoDeliveryRequest').mockResolvedValue({ ...preview, status: 'released', revision: 2 })
  render(<CaseReviewView value={value} session={session} emergency={vi.fn()} />)
  const release = await screen.findByRole('button', { name: 'Release exact simulated artifact to patient' }) as HTMLButtonElement
  expect(release.disabled).toBe(true)
  expect(request).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('checkbox', { name: 'Confirm exact simulated artifact' }))
  fireEvent.click(release)
  await waitFor(() => expect(request).toHaveBeenCalledOnce())
  expect(request.mock.calls[0]?.[4]).toMatchObject({ confirmed: true, prescription_id: 'prescription', artifact_sha256: 'a'.repeat(64), approval_sha256: 'b'.repeat(64), assignment_revision: 1, expected_revision: 1 })
})

it('patient sees and acknowledges only the released safe artifact', async () => {
  const safe = Object.fromEntries(Object.entries(current).filter(([k]) => !['approval', 'current_revision', 'audit', 'revision_history'].includes(k))) as ReviewState
  const delivery = Object.fromEntries(Object.entries(preview).filter(([k]) => k !== 'approval_sha256')) as DemoDelivery
  vi.spyOn(api, 'caseReviewRequest').mockResolvedValue({ ...safe, demo_delivery: { ...delivery, status: 'released', revision: 2 } })
  const request = vi.spyOn(api, 'demoDeliveryRequest').mockResolvedValue({ ...delivery, status: 'acknowledged', revision: 3 })
  render(<CaseReviewView value={value} session={{ ...session, account: { ...session.account, role: 'patient', assurance_level: 'aal1' } }} emergency={vi.fn()} />)
  fireEvent.click(await screen.findByRole('button', { name: 'Acknowledge viewing simulated output' }))
  await waitFor(() => expect(request).toHaveBeenCalledOnce())
  expect(request.mock.calls[0]?.[4]).not.toHaveProperty('approval_sha256')
  expect(screen.queryByText(/Content SHA-256:/)).toBeNull()
  expect(screen.queryByRole('button', { name: 'Release exact simulated artifact to patient' })).toBeNull()
  expect(screen.getByText(api.fictionalMedication)).toBeTruthy()
})

it('rejects private fields, missing simulation labels and changed medication content', () => {
  const patient = { ...session, account: { ...session.account, role: 'patient' as const, assurance_level: 'aal1' as const } }
  expect(() => api.validateDemoDelivery({ ...preview, status: 'released' }, patient, 'case')).toThrow()
  expect(() => api.validateDemoDelivery({ ...preview, prescription: { ...preview.prescription!, medication_placeholder: 'Changed regimen' } }, session, 'case')).toThrow()
  expect(() => api.validateDemoDelivery({ ...preview, label: 'Different label' } as unknown as DemoDelivery, session, 'case')).toThrow()
})
