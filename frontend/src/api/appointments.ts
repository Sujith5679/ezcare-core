import { request } from './transport'
import { ApiError, discoveryLink } from './client'
import type { Session } from './client'

export type AppointmentState = 'proposed' | 'confirmed_by_user' | 'executing' | 'booked' | 'failed' | 'unknown' | 'cancelled' | 'rescheduled'
export type Appointment = { id: string; revision: number; provider_id: string; provider_name: string; provider_kind: string; slot: string; state: AppointmentState; label: string; updated_at: string }
export type AppointmentProposal = { id: string; action: 'book' | 'reschedule' | 'cancel'; state: AppointmentState; details: { label: string; provider_name: string; provider_kind: string; appointment_id: string; slot: string | null; previous_slot?: string | null; timezone: string; duration_minutes: number; expected_revision: number }; details_sha256: string; expires_at: number; reason: string | null }
export type AppointmentWorkspace = { contract: 'ezcare.appointments.0.5.2.1'; label: string; profile_id: string; consent_revision: number; consented: boolean; interrupted: boolean; upcoming: Appointment[]; past: Appointment[]; proposals: AppointmentProposal[]; slots: string[]; real_booking_enabled: false; reminders_enabled: false; manual_handoff: { name: string; website: string | null; phone: string | null; sources: { id: string; url: string; attribution: string; retrieved_at: number }[]; notice: string } | null }
export const appointmentLabel = 'SIMULATED — NOT A REAL APPOINTMENT.'
const states = ['proposed', 'confirmed_by_user', 'executing', 'booked', 'failed', 'unknown', 'cancelled', 'rescheduled']
export function validAppointments(v: AppointmentWorkspace): boolean {
  try {
    return v.contract === 'ezcare.appointments.0.5.2.1' && v.label === appointmentLabel && v.real_booking_enabled === false && v.reminders_enabled === false &&
      typeof v.profile_id === 'string' && Number.isInteger(v.consent_revision) && typeof v.consented === 'boolean' && typeof v.interrupted === 'boolean' &&
      Array.isArray(v.upcoming) && Array.isArray(v.past) && [...v.upcoming, ...v.past].length <= 32 && [...v.upcoming, ...v.past].every(a => a.label === appointmentLabel && a.provider_name.startsWith('SYNTHETIC ') && states.includes(a.state) && Number.isInteger(a.revision) && Number.isFinite(Date.parse(a.slot))) &&
      Array.isArray(v.proposals) && v.proposals.length <= 32 && v.proposals.every(p => states.includes(p.state) && p.details.label === appointmentLabel && p.details.provider_name.startsWith('SYNTHETIC ') && /^[a-f0-9]{64}$/.test(p.details_sha256) && Number.isInteger(p.expires_at)) &&
      Array.isArray(v.slots) && v.slots.length <= 6 && v.slots.every(s => Number.isFinite(Date.parse(s))) &&
      (!v.manual_handoff || ((!v.manual_handoff.website || discoveryLink(v.manual_handoff.website)) && v.manual_handoff.sources.every(s => discoveryLink(s.url)))) &&
      (v.consented || (!v.upcoming.length && !v.past.length && !v.proposals.length && !v.slots.length))
  } catch { return false }
}

export async function appointmentRequest(session: Session, signal: AbortSignal, path = '', body?: object): Promise<AppointmentWorkspace> {
  if (!['', '/consent', '/proposals', '/confirm', '/reconcile', '/resume'].includes(path)) throw new ApiError(502)
  const value = await request<AppointmentWorkspace>('/appointments' + path, { session, signal, timeoutMs: session.retained_sources_enabled ? 70_000 : 15_000, ...(body ? { method: 'POST', body } : {}) })
  if (!validAppointments(value)) throw new ApiError(502)
  return value
}

export async function interruptAppointments(session: Session, message: string) {
  // Best effort latch; fixed emergency guidance never waits for this call.
  await request('/appointments/emergency', { method: 'POST', session, body: { message }, timeoutMs: 2000 }).catch(() => {})
}
