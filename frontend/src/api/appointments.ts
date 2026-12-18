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
  const origin = new URL(import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000')
  if (!['http:', 'https:'].includes(origin.protocol) || !['127.0.0.1', 'localhost', '[::1]'].includes(origin.hostname) || origin.username || origin.password || origin.pathname !== '/' || origin.search || origin.hash || !['', '/consent', '/proposals', '/confirm', '/reconcile'].includes(path)) throw new ApiError(502)
  const response = await fetch(new URL('/api/v1/appointments' + path, origin), { method: body ? 'POST' : 'GET', headers: { Authorization: `Bearer ${session.access_token}`, ...(session.family_context ? { 'X-EzCare-Profile-Context': session.family_context } : {}), ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body ? JSON.stringify(body) : undefined, signal: AbortSignal.any([signal, AbortSignal.timeout(15_000)]), credentials: 'omit', cache: 'no-store', redirect: 'error' })
  if (!response.ok) throw new ApiError(response.status)
  const value = await response.json() as AppointmentWorkspace
  if (!validAppointments(value)) throw new ApiError(502)
  return value
}

export async function interruptAppointments(session: Session, message: string) {
  // Best effort latch; fixed emergency guidance never waits for this call.
  const origin = new URL(import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000')
  if (!['http:', 'https:'].includes(origin.protocol) || !['127.0.0.1', 'localhost', '[::1]'].includes(origin.hostname) || origin.username || origin.password || origin.pathname !== '/' || origin.search || origin.hash) return
  await fetch(new URL('/api/v1/appointments/emergency', origin), { method: 'POST', headers: { Authorization: `Bearer ${session.access_token}`, ...(session.family_context ? { 'X-EzCare-Profile-Context': session.family_context } : {}), 'Content-Type': 'application/json' }, body: JSON.stringify({ message }), signal: AbortSignal.timeout(2000), credentials: 'omit', cache: 'no-store', redirect: 'error' }).catch(() => {})
}
