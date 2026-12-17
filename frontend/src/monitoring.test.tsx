import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CheckInForm, DoctorMonitoring, MonitoringPanel } from './Monitoring'
import { monitoringLabel, validMonitoring } from './api/monitoring'
import type { MonitoringView } from './api/monitoring'
import type { CareCase, Session } from './api/client'

const session: Session = { access_token: 'synthetic-token', expires_at: Date.now() / 1000 + 600, account: { account_id: 'patient', role: 'patient', status: 'active', assurance_level: 'aal1' }, monitoring_enabled: true }
const pid = '11111111-1111-4111-8111-111111111111'
const value: MonitoringView = { contract: 'ezcare.monitoring.0.6.1.1', label: monitoringLabel, plan: { id: pid, case_id: pid, doctor_id: 'doctor', profile_id: 'profile', revision: 2, consent_revision: 1, state: 'active', consented: true, in_app_reminders: true, schedule: { starts_at: '2099-01-01T10:00:00+05:30', timezone: 'Asia/Kolkata', frequency_minutes: 1, duration_minutes: 1, response_window_minutes: 60, questions: ['symptoms'], reminder_kinds: ['followup'] }, plan_sha256: 'a'.repeat(64), question_labels: { progress: 'Progress?', adherence: 'Adherence?', symptoms: 'Symptoms?', side_effects: 'Side effects?' }, reason: null, appointment_attached: false }, jobs: [{ id: pid, plan_id: pid, occurrence: 0, due_at: 1000, state: 'delivered', attempts: 1, delivered_at: '2026-12-17T00:00:00Z', responded_at: null }], observations: [], reminders: [pid], notice: 'Missed check-ins never imply recovery.', assessment_enabled: false, external_notifications_enabled: false }
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('requires fictional reporting confirmation and records declined check-ins without answers', () => {
  const send = vi.fn()
  render(<CheckInForm questions={value.plan.question_labels} selected={['symptoms']} disabled={false} send={send} />)
  expect((screen.getByRole('button', { name: 'Submit synthetic check-in' }) as HTMLButtonElement).disabled).toBe(true)
  fireEvent.change(screen.getByLabelText('Check-in symptoms'), { target: { value: 'SYNTHETIC unknown' } })
  fireEvent.click(screen.getByLabelText('Confirm synthetic check-in'))
  fireEvent.click(screen.getByRole('button', { name: 'Decline synthetic check-in' }))
  expect(send).toHaveBeenCalledWith('declined', {})
})

it('rejects external notification, verification or private proof payloads', () => {
  expect(validMonitoring(value)).toBe(true)
  expect(validMonitoring({ ...value, external_notifications_enabled: true } as unknown as MonitoringView)).toBe(false)
  expect(validMonitoring({ ...value, plan: { ...value.plan, approval_sha256: 'private' } } as unknown as MonitoringView)).toBe(false)
  expect(validMonitoring({ ...value, observations: [{ origin: 'clinician_verified', verification: 'verified' }] } as unknown as MonitoringView)).toBe(false)
})

it('interrupts synthetic check-in immediately even if backend delivery is unavailable', async () => {
  const fetch = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ enabled: true, label: monitoringLabel, plans: [value], authorization_unavailable: false, external_notifications_enabled: false }), { status: 200 })).mockRejectedValue(new Error('offline'))
  vi.stubGlobal('fetch', fetch)
  render(<MonitoringPanel session={session} end={vi.fn()} />)
  await screen.findByLabelText('Check-in symptoms')
  fireEvent.change(screen.getByLabelText('Check-in symptoms'), { target: { value: 'I cannot breathe' } })
  fireEvent.click(screen.getByLabelText('Confirm synthetic check-in'))
  fireEvent.click(screen.getByRole('button', { name: 'Submit synthetic check-in' }))
  await screen.findByText('Urgent help')
  expect(screen.queryByLabelText('Synthetic patient check-in')).toBeNull()
  expect(fetch.mock.calls.every(c => !String(c[0]).endsWith('/checkins'))).toBe(true)
})

it('requires doctor confirmation and clears it whenever schedule details change', async () => {
  const doctor = { ...session, account: { ...session.account, role: 'doctor' as const, assurance_level: 'aal2' as const } }
  render(<DoctorMonitoring session={doctor} value={{ id: pid } as CareCase} />)
  const confirm = screen.getByLabelText('Confirm fictional follow-up schedule')
  const submit = screen.getByRole('button', { name: 'Propose synthetic follow-up' }) as HTMLButtonElement
  expect(submit.disabled).toBe(true)
  fireEvent.click(confirm)
  expect(submit.disabled).toBe(false)
  fireEvent.change(screen.getByLabelText('Follow-up frequency minutes'), { target: { value: '2' } })
  await waitFor(() => expect(submit.disabled).toBe(true))
})
