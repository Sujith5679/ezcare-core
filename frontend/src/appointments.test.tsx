import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { AppointmentConfirmation, Appointments } from './Appointments'
import { appointmentLabel, validAppointments } from './api/appointments'
import type { AppointmentProposal, AppointmentWorkspace } from './api/appointments'
import type { Session } from './api/client'

const proposal: AppointmentProposal = { id: 'proposal', action: 'reschedule', state: 'proposed', details: { label: appointmentLabel, provider_name: 'SYNTHETIC Sky Hospital', provider_kind: 'hospital', appointment_id: 'appointment', slot: '2099-01-02T04:30:00Z', previous_slot: '2099-01-01T04:30:00Z', timezone: 'Asia/Kolkata', duration_minutes: 30, expected_revision: 1 }, details_sha256: 'a'.repeat(64), expires_at: Math.floor(Date.now() / 1000) + 300, reason: null }
const workspace: AppointmentWorkspace = { contract: 'ezcare.appointments.0.5.2.1', label: appointmentLabel, profile_id: 'profile', consent_revision: 1, consented: true, interrupted: false, upcoming: [], past: [], proposals: [proposal], slots: ['2099-01-02T04:30:00Z'], real_booking_enabled: false, reminders_enabled: false, manual_handoff: null }
const session: Session = { access_token: 'synthetic-token', expires_at: Date.now() / 1000 + 600, account: { account_id: 'actor', role: 'patient', status: 'active', assurance_level: 'aal1' } }
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('requires a fresh explicit confirmation of exact details and displays old and new slots', () => {
  const confirm = vi.fn()
  render(<AppointmentConfirmation proposal={proposal} disabled={false} confirm={confirm} />)
  const button = screen.getByRole('button', { name: 'Confirm simulated reschedule' }) as HTMLButtonElement
  expect(button.disabled).toBe(true)
  expect(screen.getByText(/Current slot:/)).toBeTruthy()
  expect(screen.getByText(proposal.details_sha256)).toBeTruthy()
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(button)
  expect(confirm).toHaveBeenCalledOnce()
})

it('blocks expired proposals and invalid simulated or unconsented payloads', () => {
  render(<AppointmentConfirmation proposal={{ ...proposal, expires_at: 1 }} disabled={false} confirm={vi.fn()} />)
  expect((screen.getByRole('checkbox') as HTMLInputElement).disabled).toBe(true)
  expect(validAppointments(workspace)).toBe(true)
  expect(validAppointments({ ...workspace, real_booking_enabled: true } as unknown as AppointmentWorkspace)).toBe(false)
  expect(validAppointments({ ...workspace, consented: false })).toBe(false)
})

it('keeps source-backed real handoff manual and never offers a booking action', async () => {
  const v = { ...workspace, consented: false, proposals: [], slots: [], manual_handoff: { name: 'Mocked official source', website: 'https://dgehs.delhi.gov.in/', phone: null, sources: [{ id: 'source', url: 'https://dgehs.delhi.gov.in/', attribution: 'Official source', retrieved_at: 1000 }], notice: 'MANUAL HANDOFF ONLY. No booking.' } }
  const fetch = vi.fn().mockResolvedValue(new Response(JSON.stringify(v), { status: 200 }))
  vi.stubGlobal('fetch', fetch)
  render(<Appointments session={session} end={vi.fn()} disabled={false} />)
  await waitFor(() => expect(screen.getByText('Real listing — manual handoff only')).toBeTruthy())
  expect(screen.getByText('Available slots and booking confirmation: unknown.')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Propose simulated booking' })).toBeNull()
  expect(fetch.mock.calls[0]?.[1]).toMatchObject({ cache: 'no-store', credentials: 'omit', redirect: 'error' })
})

it('binds confirmation to proposal/profile/consent/hash and does not retry failed writes', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify(workspace), { status: 200 })).mockRejectedValueOnce(new Error('lost response'))
  vi.stubGlobal('fetch', fetch)
  render(<Appointments session={session} end={vi.fn()} disabled={false} />)
  await screen.findByRole('checkbox')
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(screen.getByRole('button', { name: 'Confirm simulated reschedule' }))
  await screen.findByRole('alert')
  expect(fetch).toHaveBeenCalledTimes(2)
  expect(JSON.parse(fetch.mock.calls[1]?.[1].body)).toMatchObject({ profile_id: 'profile', consent_revision: 1, proposal_id: 'proposal', details_sha256: proposal.details_sha256, confirmed: true })
  expect(screen.getByRole('alert').textContent).toContain('No automatic retry')
})
