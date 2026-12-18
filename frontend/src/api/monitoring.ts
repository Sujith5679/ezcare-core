import { ApiError, monitoringRequest } from './client'
import type { Session } from './client'

export const monitoringLabel = 'SIMULATED — NOT MEDICAL CARE. NO EXTERNAL NOTIFICATION.'
export const monitoringQuestions = ['progress', 'adherence', 'symptoms', 'side_effects'] as const
export type Question = typeof monitoringQuestions[number]
export type Schedule = { starts_at: string; timezone: 'Asia/Kolkata' | 'UTC'; frequency_minutes: number; duration_minutes: number; response_window_minutes: number; questions: Question[]; reminder_kinds: ('followup' | 'medication' | 'appointment')[] }
export type MonitoringJob = { id: string; plan_id: string; occurrence: number; due_at: number; state: string; attempts: number; delivered_at: string | null; responded_at: string | null }
export type MonitoringView = { contract: 'ezcare.monitoring.0.6.1.1'; label: string; plan: { id: string; case_id: string; doctor_id: string; profile_id: string; revision: number; consent_revision: number; state: 'scheduled' | 'active' | 'paused' | 'completed' | 'cancelled' | 'expired'; consented: boolean; in_app_reminders: boolean; schedule: Schedule; plan_sha256: string; question_labels: Record<Question, string>; reason: string | null; appointment_attached: boolean }; jobs: MonitoringJob[]; observations: { id: string; job_id: string; answers: Partial<Record<Question, string>>; status: string; origin: 'patient_reported' | 'caregiver_reported'; verification: 'unverified'; recorded_at: string; source_revision: number; consent_revision: number }[]; reminders: string[]; notice: string; assessment_enabled: false; external_notifications_enabled: false }
export type MonitoringList = { enabled: true; label: string; plans: MonitoringView[]; authorization_unavailable: boolean; external_notifications_enabled: false }
export type AppointmentReference = { appointment: { id: string; revision: number; provider_name: string; slot: string }; content_sha256: string; [key: string]: unknown }

export type ProgressReport = { contract: 'ezcare.recovery-report.0.6.2.1'; reported_status: 'reported_improvement'|'unchanged_symptoms'|'reported_deterioration'|'insufficient_information'; clinical_recovery: 'unknown'; treatment_changes_enabled: false; uncertainty: string; counts: { completed: number; declined: number; missed: number }; timeline: { observation_id: string; job_id: string; recorded_at: string; reported_trend: string; status: string; uncertainty: string; reports: { field: string; wording: string; source_reference: string; origin: string; verification: string; uncertainty: string }[] }[] }
export type ReviewAlert = { id: string; kind: string; revision: number; state: 'pending'|'acknowledged'|'under_review'|'resolved'; finding: { reason: string; uncertainty: string; support: { observation_id?: string; job_id: string; field?: string; wording?: string; recorded_at?: string; due_at?: number; source_reference: string }[] }; updated_at: string }
export type RecoveryReview = { contract: 'ezcare.private-monitoring-review.0.6.2.1'; label: string; plan_id: string; source_sha256: string; assessment: ProgressReport & { findings: unknown[] }; alerts: ReviewAlert[]; clinical_execution_enabled: false; external_notifications_enabled: false }

export function validRecoveryReview(v: RecoveryReview): boolean {
  try { return v.contract === 'ezcare.private-monitoring-review.0.6.2.1' && v.clinical_execution_enabled === false && v.external_notifications_enabled === false && /^[a-f0-9]{64}$/.test(v.source_sha256) && v.assessment.clinical_recovery === 'unknown' && v.assessment.treatment_changes_enabled === false && Array.isArray(v.alerts) && v.alerts.length <= 4 && v.alerts.every(a => ['pending','acknowledged','under_review','resolved'].includes(a.state) && Number.isInteger(a.revision) && a.finding.support.every(s => s.source_reference.startsWith('synthetic:'))) } catch { return false }
}

export function validMonitoring(v: MonitoringView): boolean {
  try {
    return v.contract === 'ezcare.monitoring.0.6.1.1' && v.label === monitoringLabel && v.assessment_enabled === false && v.external_notifications_enabled === false && /^[a-f0-9]{64}$/.test(v.plan.plan_sha256) && ['scheduled', 'active', 'paused', 'completed', 'cancelled', 'expired'].includes(v.plan.state) && Number.isInteger(v.plan.revision) && Array.isArray(v.plan.schedule.questions) && v.plan.schedule.questions.length <= 4 && v.plan.schedule.questions.every(q => monitoringQuestions.includes(q)) && ['Asia/Kolkata', 'UTC'].includes(v.plan.schedule.timezone) && Array.isArray(v.jobs) && v.jobs.length <= 16 && v.jobs.every(j => ['pending','processing','delivered','suppressed','completed','declined','missed','cancelled','failed'].includes(j.state)) && Array.isArray(v.reminders) && v.reminders.every(id => v.jobs.some(j => j.id === id && j.state === 'delivered')) && Array.isArray(v.observations) && v.observations.length <= 16 && v.observations.every(o => ['patient_reported','caregiver_reported'].includes(o.origin) && o.verification === 'unverified') && !('approval_sha256' in v.plan) && !('target' in v.plan) && !('patient_session' in v.plan)
  } catch { return false }
}

export async function monitoringList(session: Session, signal: AbortSignal) {
  const v = await monitoringRequest<MonitoringList>(session, '', signal)
  if (v.enabled !== true || v.external_notifications_enabled !== false || !Array.isArray(v.plans) || v.plans.length > 8 || !v.plans.every(validMonitoring)) throw new ApiError(502)
  return v
}
