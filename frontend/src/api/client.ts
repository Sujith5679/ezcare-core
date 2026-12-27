import { request, ApiError, endpoint } from './transport'
import type { RequestOptions } from './transport'
import type { Session } from './session'
export { ApiError, sessionDenied, checkBackendHealth } from './transport'
export type { SessionDenied } from './transport'
export type { Session, Account, Role } from './session'
import type { EmergencyScreen } from '../safety'
import { emergencyGuidance } from '../safety'

export async function screenEmergency(message: string, signal: AbortSignal, current_symptoms = '', current_location = ''): Promise<EmergencyScreen> {
  const value = await request<EmergencyScreen>('/safety/emergency', { method: 'POST', body: { message, current_symptoms, current_location }, signal, timeoutMs: 2000 })
  if (!value || typeof value.urgent !== 'boolean' || value.clinical_use_enabled !== false ||
      value.message !== (value.urgent ? emergencyGuidance : null) || !Array.isArray(value.signals) || value.signals.length > 12 ||
      value.signals.some(s => !s || typeof s.rule_id !== 'string' || typeof s.reason !== 'string' || typeof s.matched_text !== 'string' || typeof s.evidence_url !== 'string' || !s.evidence_url.startsWith('https://www.nhs.uk/'))) {
    throw new Error('Unexpected emergency screening response.')
  }
  return value
}

export type ProfileInput = { display_name: string; date_of_birth: string; preferred_language: 'en' }
export type Profile = ProfileInput & { id: string }
export type ConsentAction = 'grant' | 'revoke'
export type ConsentEvent = {
  id: string; action: ConsentAction; notice_version: string; occurred_at: string
}
type ConsentState = {
  granted: boolean; revision: string; current_notice_version: string; latest_event: ConsentEvent | null
}
export type ConsentHistory = { state: ConsentState; history: ConsentEvent[] }
export type ConsentChange = {
  operation_id: string; expected_revision: string; notice_version: string
}

export const familyRequest = <T,>(session: Session, path: string, signal: AbortSignal, body?: object) => request<T>(`/family${path}`, { session, signal, timeoutMs: path === '/emergency' ? 7000 : 70_000, ...(body ? { method: 'POST', body } : {}) })
export async function attachFamilySession(token: string, signal: AbortSignal): Promise<Session> {
  const s = await familyRequest<Session>({ access_token: token } as Session, '/session', signal, {})
  if (s.family_enabled !== true || s.access_token !== token || s.account?.status !== 'active' || !['patient','caregiver','doctor','admin'].includes(s.account.role) || !['aal1','aal2'].includes(s.account.assurance_level) || ['doctor','admin'].includes(s.account.role) && s.account.assurance_level !== 'aal2') throw new ApiError(403)
  return s
}

export const sendCode = (email: string, signal: AbortSignal) =>
  request<void>('/auth/otp', { method: 'POST', body: { email }, signal })

export async function verifyCode(email: string, code: string, signal: AbortSignal): Promise<Session> {
  const session = await request<Session>('/auth/verify', { method: 'POST', body: { email, code }, signal })
  if (!session || typeof session.access_token !== 'string' || !session.access_token ||
      !Number.isSafeInteger(session.expires_at) || session.expires_at * 1000 <= Date.now() ||
      !session.account || session.account.status !== 'active' ||
      !['patient', 'doctor', 'admin'].includes(session.account.role) ||
      !['aal1', 'aal2'].includes(session.account.assurance_level) ||
      (session.account.role !== 'patient' && session.account.assurance_level !== 'aal2')) {
    throw new ApiError(403)
  }
  return session
}

export const signOut = (session: Session) =>
  request<void>('/auth/logout', { method: 'POST', session })

export async function attachStaffSession(token: string, signal: AbortSignal): Promise<Session> {
  const session = await request<Session>('/auth/session', {
    method: 'POST', session: { access_token: token } as Session, signal,
  })
  if (!session?.account || !['doctor', 'admin'].includes(session.account.role) ||
      session.account.status !== 'active' || session.account.assurance_level !== 'aal2' ||
      session.access_token !== token || !Number.isSafeInteger(session.expires_at) || session.expires_at * 1000 <= Date.now()) {
    throw new ApiError(403)
  }
  return session
}

export const getProfile = (session: Session, signal: AbortSignal) =>
  request<Profile | null>('/patient/profile', { session, signal })

export const saveProfile = (session: Session, body: ProfileInput, signal: AbortSignal) =>
  request<Profile>('/patient/profile', { method: 'PUT', session, body, signal })

const consentPath = '/patient/consent/synthetic_record_storage_and_access'

export const getConsent = (session: Session, signal: AbortSignal) =>
  request<ConsentHistory>(`${consentPath}/history`, { session, signal })

export const changeConsent = (session: Session, action: ConsentAction, body: ConsentChange, signal: AbortSignal) =>
  request<{ state: ConsentState }>(`${consentPath}/${action}`, { method: 'POST', session, body, signal })

export const maxChatMessage = 1000

export type ChatReply = { inference_origin?: 'deterministic' | 'live_groq';
  kind: 'conversation' | 'application_help' | 'capability_unavailable' | 'unsupported' | 'emergency' | 'medical_knowledge' | 'medication' | 'report' | 'intake' | 'triage' | 'clinical_draft' | 'discovery' | 'appointment' | 'monitoring'
  message: string
  knowledge?: GroundedAnswer | null
  knowledge_topic?: string | null
  medication?: MedicationResult | null
  report?: ReportResult | null
  intake?: IntakeState | null
  triage?: TriageResult | null
  draft?: DraftOutcome | null
  discovery?: DiscoveryResult | null
}
export const intakeFields = ['symptoms', 'onset', 'duration', 'severity', 'location', 'progression', 'associated_symptoms', 'medical_history', 'allergies', 'medications', 'risk_factors'] as const
export type IntakeField = typeof intakeFields[number]
export type IntakeFact = {
  value: string | null; origin: 'user_reported' | 'extracted' | 'ai_inference' | 'unknown'
  uncertainty: 'unverified' | 'needs_confirmation' | 'not_provided'
  source: string | null; source_turn: number | null; addressed: boolean
}
export type IntakeState = {
  contract: 'ezcare.intake.0.3.1.1'; status: 'collecting' | 'summary' | 'limit_reached' | 'interrupted'
  turns: number; facts: Record<IntakeField, IntakeFact>; pending: IntakeField | null
  question: string | null; notice: string; patient_delivery_enabled: false; clinical_use_enabled: false
  observations?: { field: IntakeField; value: string; source: string; start: number; end: number; source_turn: number; assertion: 'present' | 'absent' | 'historical' | 'uncertain'; origin: string; superseded: boolean }[]
  extraction_mode?: 'deterministic' | 'gateway_assisted' | 'fallback'; model_calls?: number
}
export type ReportReference = { document_id: string; review_revision: number; expires_at: number }
export type TriageResult = {
  contract: 'ezcare.triage.0.3.3.1'; urgency: 'emergency' | 'urgent_review' | 'clinical_review' | 'insufficient_information'
  message: string; reasons: { rule_id: string; reason: string; source_ref: string; evidence_url: string | null }[]
  missing_information: string[]; uncertainty: string[]; context_used: string[]; report_references: ReportReference[]
  memory_profile: string | null; memory_revision: number | null; rules_review_status: 'prototype_not_clinically_validated'
  patient_delivery_enabled: false; clinical_use_enabled: false
}
function validTriage(value: TriageResult): boolean {
  return !!value && value.contract === 'ezcare.triage.0.3.3.1' && value.patient_delivery_enabled === false && value.clinical_use_enabled === false &&
    value.rules_review_status === 'prototype_not_clinically_validated' && ['emergency', 'urgent_review', 'clinical_review', 'insufficient_information'].includes(value.urgency) &&
    typeof value.message === 'string' && Array.isArray(value.reasons) && value.reasons.length <= 32 && value.reasons.every(r => typeof r.reason === 'string' && typeof r.source_ref === 'string' && (r.evidence_url === null || /^https:\/\/www\.nhs\.uk\//.test(r.evidence_url))) &&
    Array.isArray(value.missing_information) && Array.isArray(value.uncertainty) && Array.isArray(value.context_used) && value.context_used.length <= 32 && Array.isArray(value.report_references) && value.report_references.length <= 2
}
function validIntake(value: IntakeState): boolean {
  if (!value || value.contract !== 'ezcare.intake.0.3.1.1' || value.patient_delivery_enabled !== false ||
      value.clinical_use_enabled !== false || !['collecting', 'summary', 'limit_reached', 'interrupted'].includes(value.status) ||
      !Number.isInteger(value.turns) || value.turns < 0 || value.turns > 24 || !value.facts ||
      typeof value.notice !== 'string' || !(value.question === null || typeof value.question === 'string') ||
      !(value.pending === null || intakeFields.includes(value.pending))) return false
  if (value.model_calls !== undefined && (!Number.isInteger(value.model_calls) || value.model_calls < 0 || value.model_calls > 12) ||
      value.extraction_mode !== undefined && !['deterministic', 'gateway_assisted', 'fallback'].includes(value.extraction_mode) ||
      value.observations !== undefined && (!Array.isArray(value.observations) || value.observations.length > 48 || value.observations.some(o =>
        !o || !intakeFields.includes(o.field) || typeof o.source !== 'string' || o.source.length > 1000 || typeof o.value !== 'string' ||
        !Number.isInteger(o.start) || !Number.isInteger(o.end) || o.start < 0 || o.end <= o.start || o.end > Array.from(o.source).length ||
        Array.from(o.source).slice(o.start, o.end).join('') !== o.value || !['present', 'absent', 'historical', 'uncertain'].includes(o.assertion) ||
        !['user_reported', 'extracted'].includes(o.origin) || typeof o.superseded !== 'boolean' || !Number.isInteger(o.source_turn) || o.source_turn < 1 || o.source_turn > value.turns))) return false
  return Object.keys(value.facts).length === intakeFields.length && intakeFields.every(key => {
    const fact = value.facts[key]
    return fact && typeof fact.addressed === 'boolean' &&
      ['user_reported', 'extracted', 'ai_inference', 'unknown'].includes(fact.origin) &&
      ['unverified', 'needs_confirmation', 'not_provided'].includes(fact.uncertainty) &&
      (fact.value === null || typeof fact.value === 'string' && fact.value.length <= 1000) &&
      (fact.source === null || typeof fact.source === 'string' && fact.source.length <= 1000) &&
      (fact.source_turn === null || Number.isInteger(fact.source_turn) && fact.source_turn >= 1 && fact.source_turn <= value.turns) &&
      (fact.origin === 'unknown' ? fact.value === null : fact.value !== null && fact.source !== null)
  })
}
type Located = { text: string; page: number; line: number; start: number; end: number; confidence?: number | null }
export type ReportReview = { document_id: string; source_sha256: string; revision: number;
  corrections: { finding_index: number; field: string; original: string | null; replacement: string | null; revision: number; origin: 'user_reported_correction'; clinically_verified: false }[]
  confirmed_findings: { finding_index: number; test_name: string | null; value: string | null; unit: string | null; reference_range: string | null; report_flag: string | null; comparison: string; uncertainty: string[]; confirmation: 'synthetic_user_transcription_review'; clinically_verified: false }[] }
export type ReportResult = {
  contract: 'ezcare.report.0.2.4.1' | 'ezcare.report.0.3.3.1'; document_id: string; expires_at: number
  status: 'completed' | 'needs_review' | 'denied' | 'unavailable' | 'emergency'; message: string
  report_type: 'laboratory' | 'printed_prescription' | 'unknown'
  extraction: { sha256: string; pages: { number: number; method: string; confidence: number | null; language?: string | null; rotation?: number; deskew?: number; preprocessing?: string[]; confidence_source?: string; coordinate_space?: string | null; lines: { text: string; words: { text: string; bbox: number[] | null; confidence?: number | null; start?: number; end?: number; block?: number }[] }[] }[] } | null
  headings: Located[]; dates: Located[]; qualifications: Located[]
  findings: { test_name: Located; value: Located | null; unit: Located | null; reference_range: Located | null; report_flag: Located | null; comparison: string; uncertainty: string[]; confidence?: number | null }[]
  education: GroundedAnswer | null; medication: MedicationResult | null; limitations: string[]
  uncertainty: string[]
  review?: ReportReview | null
  patient_delivery_enabled: false; clinical_use_enabled: false
}
export type DocumentStatus = { id: string; state: 'processing' | 'ready' | 'failed'; expires_at: number; processing_deadline?: number | null; message: string; screening: 'synthetic_allowlist_only' | 'verified_scanner' }

export async function uploadDocument(session: Session, file: File, signal: AbortSignal, id: string): Promise<DocumentStatus> {
  const headers: Record<string, string> = { Authorization: `Bearer ${session.access_token}`, 'Content-Type': file.type || 'text/plain', 'X-EzCare-Synthetic': 'true', 'X-Document-ID': id }
  if (session.family_context) headers['X-EzCare-Profile-Context'] = session.family_context
  const response = await fetch(endpoint('/documents'), {
    method: 'POST', body: file, headers,
    signal: AbortSignal.any([signal, AbortSignal.timeout(70_000)]), cache: 'no-store', credentials: 'omit', redirect: 'error', referrerPolicy: 'no-referrer',
  })
  if (!response.ok) throw new ApiError(response.status)
  return await response.json() as DocumentStatus
}
export const getDocument = (session: Session, id: string, signal: AbortSignal) => request<DocumentStatus>(`/documents/${encodeURIComponent(id)}`, { session, signal })
export const deleteDocument = (session: Session, id: string) => request<void>(`/documents/${encodeURIComponent(id)}`, { method: 'DELETE', session })
export async function reviewDocument(session: Session, id: string, source_sha256: string, body: object, signal: AbortSignal) {
  const result = await request<ReportReview>(`/documents/${encodeURIComponent(id)}/review`, { session, method: 'POST', signal, body: { ...body, source_sha256 } })
  if (result.document_id !== id || result.source_sha256 !== source_sha256 || !Number.isInteger(result.revision) || result.revision > 64 ||
      !Array.isArray(result.corrections) || !Array.isArray(result.confirmed_findings) || result.corrections.some(c => c.clinically_verified !== false || c.origin !== 'user_reported_correction') ||
      result.confirmed_findings.some(f => f.clinically_verified !== false || f.confirmation !== 'synthetic_user_transcription_review')) throw new ApiError(502)
  return result
}
type SourceSpan = { document: string; version: string; section: number; start: number; end: number; sha256: string }
type EvidenceContext = { id: string; span: SourceSpan; text: string }
export type Medicine = {
  id: string; brand: string; generic: string; composition: string[]; strength: string; form: string
  fictional: boolean; identity_verified: boolean; permitted: true; valid_until: string
  citation: { span: SourceSpan; url: string; publisher: string; license: string; license_url: string; attribution: string; jurisdiction: string }
  context: EvidenceContext; education_sources: string[]
}
type Resolution = { status: 'resolved' | 'ambiguous' | 'spelling_suggestion' | 'not_found' | 'conflicting_details'; candidates: Medicine[]; selected: Medicine | null }
export type MedicationResult = {
  contract: 'ezcare.medication.0.2.3.1'
  status: 'completed' | 'clarification' | 'denied' | 'unavailable' | 'timeout' | 'emergency'
  message: string; resolution: Resolution | null; education: GroundedAnswer | null
  reference_names?: { name: string; rxcui: string; term_type: string; source_url: string; source_version: string; retrieved_at: number; source_sha256: string; clinical_identity_verified: false; india_availability: 'unknown' }[]
  prescription: { kind: 'synthetic_text_extract'; original_instructions_modified: false; valid_prescription: false; lines: {
    raw: string; extracts: { field: string; text: string; start: number; end: number }[]
    resolution: Resolution; uncertainties: string[]; unparsed: string
  }[] } | null
  clarifications: string[]; limitations: string[]; safety_outcome: 'educational_sandbox' | 'blocked' | 'disabled' | 'emergency'
  patient_delivery_enabled: false; clinical_use_enabled: false
}
export type GroundedAnswer = {
  contract: 'ezcare.grounded-answer.f.1' | 'ezcare.grounded-answer.d.1'
  status: 'completed' | 'abstained' | 'denied' | 'unavailable' | 'timeout' | 'cancelled' | 'invalid'
  answer: { title: string; introduction: string; format: 'source_attributed_extracts' | 'evidence_grounded_explanation'; statements: { text: string; citation_id: string; required_context: EvidenceContext[]; source_text?: string | null; synthesis_checked?: boolean }[] } | null
  citations: { id: string; required_context_ids: string[]; citation: { span: SourceSpan; url: string; publisher: string; license: string; license_url: string; attribution: string; jurisdiction: string } }[]
  evidence_availability: 'not_checked' | 'candidate' | 'insufficient' | 'irrelevant' | 'conflicting'
  safety_outcome: 'research_only' | 'emergency' | 'blocked' | 'disabled'
  uncertainty: string[]
  limitations: string[]
  clinical_review: 'pending'
  patient_delivery_enabled: false
}

function safeSource(url: unknown): url is string {
  if (typeof url !== 'string') return false
  try { const value = new URL(url); return value.protocol === 'https:' && !!value.hostname && !value.username && !value.password } catch { return false }
}

// The API validates source hashes and complete context. Reject malformed display contracts too.
function validKnowledge(value: GroundedAnswer): boolean {
  try { return validKnowledgeContent(value) } catch { return false }
}

function validKnowledgeContent(value: GroundedAnswer): boolean {
  if (!value || !['ezcare.grounded-answer.f.1', 'ezcare.grounded-answer.d.1'].includes(value.contract) || value.clinical_review !== 'pending' || value.patient_delivery_enabled !== false ||
      !['completed', 'abstained', 'denied', 'unavailable', 'timeout', 'cancelled', 'invalid'].includes(value.status) ||
      !['research_only', 'emergency', 'blocked', 'disabled'].includes(value.safety_outcome) ||
      !['not_checked', 'candidate', 'insufficient', 'irrelevant', 'conflicting'].includes(value.evidence_availability) ||
      !Array.isArray(value.uncertainty) || !value.uncertainty.every(x => typeof x === 'string') ||
      !Array.isArray(value.limitations) || !value.limitations.every(x => typeof x === 'string') || !Array.isArray(value.citations)) return false
  if (!value.answer) return value.citations.length === 0
  const answer = value.answer
  if (value.status !== 'completed' || value.safety_outcome !== 'research_only' || value.evidence_availability !== 'candidate' ||
      typeof answer.title !== 'string' || typeof answer.introduction !== 'string' || !['source_attributed_extracts', 'evidence_grounded_explanation'].includes(answer.format) ||
      !Array.isArray(answer.statements) || !answer.statements.length || !value.citations.length || value.citations.length > 5) return false
  const refs = new Map(value.citations.map(ref => [ref.id, ref]))
  if (refs.size !== value.citations.length || !value.citations.every(ref => ref && typeof ref.id === 'string' && ref.citation &&
      safeSource(ref.citation.url) && safeSource(ref.citation.license_url) &&
      ['publisher', 'license', 'attribution', 'jurisdiction'].every(key => typeof ref.citation[key as keyof typeof ref.citation] === 'string') &&
      ref.citation.span && Array.isArray(ref.required_context_ids))) return false
  return new Set(answer.statements.map(s => s.citation_id)).size === refs.size && answer.statements.every(statement => {
    const generated = answer.format === 'evidence_grounded_explanation'
    if (generated && (value.contract !== 'ezcare.grounded-answer.d.1' || statement.synthesis_checked !== true || typeof statement.source_text !== 'string')) return false
    const ref = refs.get(statement.citation_id)
    if (!ref || typeof statement.text !== 'string' || !Array.isArray(statement.required_context) ||
        statement.required_context.length !== ref.required_context_ids.length) return false
    const ids = new Set(statement.required_context.map(c => c.id))
    return ids.size === ref.required_context_ids.length && ref.required_context_ids.every(id => ids.has(id)) &&
      statement.required_context.every(c => c.span && typeof c.text === 'string' && c.span.document === ref.citation.span.document && c.span.version === ref.citation.span.version) &&
      statement.required_context.some(c => c.span.section === ref.citation.span.section &&
        Array.from(c.text).slice(ref.citation.span.start, ref.citation.span.end).join('') === (generated ? statement.source_text : statement.text))
  })
}

function validMedicine(m: Medicine): boolean {
  return !!m && ['id', 'brand', 'generic', 'strength', 'form'].every(k => typeof m[k as keyof Medicine] === 'string') &&
    typeof m.fictional === 'boolean' && typeof m.identity_verified === 'boolean' && m.permitted === true &&
    Array.isArray(m.composition) && m.composition.length > 0 && m.composition.every(c => typeof c === 'string') &&
    Array.isArray(m.education_sources) && m.education_sources.every(s => typeof s === 'string') &&
    !!m.citation && safeSource(m.citation.url) && safeSource(m.citation.license_url) &&
    ['publisher', 'license', 'attribution', 'jurisdiction'].every(k => typeof m.citation[k as keyof typeof m.citation] === 'string') &&
    !!m.context && typeof m.context.text === 'string' && !!m.context.span &&
    ['document', 'version', 'sha256', 'section', 'start', 'end'].every(k => m.citation.span[k as keyof SourceSpan] === m.context.span[k as keyof SourceSpan]) &&
    m.context.span.start === 0 && m.context.span.end === Array.from(m.context.text).length &&
    [m.brand, m.generic, m.strength, m.form, ...m.composition].every(s => m.context.text.includes(s)) &&
    (!m.fictional || m.citation.span.document.startsWith('synthetic:')) && (m.fictional || m.identity_verified)
}

function validResolution(r: Resolution): boolean {
  return !!r && ['resolved', 'ambiguous', 'spelling_suggestion', 'not_found', 'conflicting_details'].includes(r.status) &&
    Array.isArray(r.candidates) && r.candidates.length <= 6 && r.candidates.every(validMedicine) &&
    (r.status === 'resolved' ? r.candidates.length === 1 && !!r.selected && validMedicine(r.selected) &&
      JSON.stringify(r.selected) === JSON.stringify(r.candidates[0]) : r.selected === null)
}

function validMedication(m: MedicationResult): boolean {
  try {
    if (!m || m.contract !== 'ezcare.medication.0.2.3.1' || m.patient_delivery_enabled !== false || m.clinical_use_enabled !== false ||
      !['completed', 'clarification', 'denied', 'unavailable', 'timeout', 'emergency'].includes(m.status) ||
      !['educational_sandbox', 'blocked', 'disabled', 'emergency'].includes(m.safety_outcome) || typeof m.message !== 'string' ||
      !Array.isArray(m.clarifications) || !m.clarifications.every(s => typeof s === 'string') ||
      !Array.isArray(m.limitations) || !m.limitations.every(s => typeof s === 'string')) return false
    if (m.resolution !== null && !validResolution(m.resolution)) return false
    if (m.reference_names !== undefined && (!Array.isArray(m.reference_names) || m.reference_names.length > 8 || !m.reference_names.every(n => typeof n.name === 'string' && /^\d{1,12}$/.test(n.rxcui) && ['SCD','SBD','GPCK','BPCK','IN','BN'].includes(n.term_type) && n.source_url.startsWith('https://rxnav.nlm.nih.gov/REST/') && safeSource(n.source_url) && /^[a-f0-9]{64}$/.test(n.source_sha256) && typeof n.source_version === 'string' && Number.isFinite(n.retrieved_at) && n.clinical_identity_verified === false && n.india_availability === 'unknown'))) return false
    if (['denied', 'unavailable', 'timeout', 'emergency'].includes(m.status) && (m.resolution || m.education || m.prescription)) return false
    if (m.education && (!validKnowledge(m.education) || !m.resolution?.selected || m.prescription ||
      !m.education.citations.every(r => m.resolution!.selected!.education_sources.includes(r.citation.span.document)))) return false
    if (m.prescription) {
      const p = m.prescription
      if (p.kind !== 'synthetic_text_extract' || p.original_instructions_modified !== false || p.valid_prescription !== false ||
        !Array.isArray(p.lines) || p.lines.length < 1 || p.lines.length > 6 || !p.lines.every(line =>
          typeof line.raw === 'string' && typeof line.unparsed === 'string' && validResolution(line.resolution) &&
          Array.isArray(line.uncertainties) && line.uncertainties.every(s => typeof s === 'string') &&
          Array.isArray(line.extracts) && line.extracts.every(e =>
            ['name', 'strength', 'form', 'dose_quantity', 'dispense_quantity', 'frequency', 'duration', 'abbreviation'].includes(e.field) &&
            Number.isSafeInteger(e.start) && Number.isSafeInteger(e.end) && e.start >= 0 && e.end > e.start &&
            e.end <= Array.from(line.raw).length && Array.from(line.raw).slice(e.start, e.end).join('') === e.text))) return false
    }
    return true
  } catch { return false }
}

function validReport(r: ReportResult): boolean {
  try {
    if (!r || !['ezcare.report.0.2.4.1', 'ezcare.report.0.3.3.1'].includes(r.contract) || r.patient_delivery_enabled !== false || r.clinical_use_enabled !== false ||
      !['completed', 'needs_review', 'denied', 'unavailable', 'emergency'].includes(r.status) || typeof r.document_id !== 'string' ||
      !Array.isArray(r.findings) || r.findings.length > 100 || !Array.isArray(r.headings) || !Array.isArray(r.dates) || !Array.isArray(r.qualifications) ||
      !Array.isArray(r.limitations) || !r.limitations.every(s => typeof s === 'string') || typeof r.message !== 'string' || !Array.isArray(r.uncertainty) || !r.uncertainty.every(s => typeof s === 'string')) return false
    if (['denied', 'unavailable', 'emergency'].includes(r.status) && (r.extraction || r.findings.length || r.education || r.medication)) return false
    if (r.education && !validKnowledge(r.education) || r.medication && !validMedication(r.medication)) return false
    const pages = r.extraction?.pages
    if (pages && (!Array.isArray(pages) || pages.length > 3 || !pages.length || !pages.every(p => Array.isArray(p.lines) && p.lines.every(l => typeof l.text === 'string') &&
      ['plain_text', 'embedded_pdf_text', 'windows_ocr', 'tesseract_ocr', 'paddle_ocr'].includes(p.method) && (p.confidence === null || typeof p.confidence === 'number' && p.confidence >= 0 && p.confidence <= 1)))) return false
    const fields = [...r.headings, ...r.dates, ...r.qualifications]
    for (const f of r.findings) {
      if (!['within_report_range', 'below_report_range', 'above_report_range', 'outside_report_range', 'not_compared'].includes(f.comparison) || !Array.isArray(f.uncertainty) || !f.uncertainty.every(s => typeof s === 'string')) return false
      fields.push(...[f.test_name, f.value, f.unit, f.reference_range, f.report_flag].filter(v => v !== null))
    }
    return fields.every(f => {
      const text = pages?.find(p => p.number === f.page)?.lines[f.line]?.text
      return typeof text === 'string' && Number.isInteger(f.start) && Number.isInteger(f.end) && f.start >= 0 && f.end > f.start &&
        f.end <= Array.from(text).length && Array.from(text).slice(f.start, f.end).join('') === f.text
    })
  } catch { return false }
}
export type ChatTurn = { turn_id: string; revision: number; message: string; reply: ChatReply }
export type ChatHistory = { medical_tools_enabled?: boolean; synthetic_intake_enabled?: boolean; synthetic_documents_enabled?: boolean; conversation_archive_enabled?: boolean; inference_mode?: 'offline' | 'live_groq'; knowledge_origin?: 'synthetic' | 'permitted_sources'; conversation_id: string; revision: number; turns: ChatTurn[]; intake?: IntakeState | null; memory_enabled?: boolean; drafts_enabled?: boolean; care_enabled?: boolean; appointments_enabled?: boolean; monitoring_enabled?: boolean; discovery_enabled?: boolean; discovery?: DiscoveryResult | null }
export type ChatMessage = { conversation_id: string; turn_id: string; revision: number; message: string; document_id?: string; intake_action?: 'start' | 'answer' | 'summary' | 'continue' | 'triage' | 'draft'; synthetic_consent?: boolean; use_memory?: boolean; memory_profile?: string; memory_revision?: number; report_context?: ReportReference[]; discovery_command?: DiscoveryCommand }

export type DiscoveryPreferences = { place?: string | null; latitude?: number | null; longitude?: number | null; radius_km?: number | null; kinds: ('hospital' | 'clinic' | 'doctor')[]; specialty?: string | null; language?: string | null; budget_inr?: number | null; wheelchair?: boolean | null; preferred_id?: string | null; directory_query?: string | null; live?: boolean }
export type DiscoveryCommand = { action: 'search' | 'select'; preferences?: DiscoveryPreferences; search_id?: string; listing_id?: string; result_sha256?: string; confirmed?: boolean }
type DiscoverySource = { id: string; url: string; retrieved_at: number; attribution: string; license: string; license_url: string; origin: 'openstreetmap' | 'official' | 'synthetic'; source_updated_at: string | null }
export type DiscoveryCard = { listing: { id: string; aliases: string[]; kind: 'hospital' | 'clinic' | 'doctor'; name: string; address: string | null; latitude: number | null; longitude: number | null; phone: string | null; website: string | null; specialties: string[]; languages: string[]; consultation_fee_inr: number | null; wheelchair: string | null; credentials: null; ratings: null; appointment_availability: null; sources: DiscoverySource[]; field_sources: Record<string, string[]>; conflicts: string[]; uncertainty: string[] }; distance_km: number | null; reasons: string[]; unknown: string[]; preferred: boolean; directions_url: string | null }
export type DiscoveryResult = { contract: 'ezcare.discovery.0.5.1.1'; status: 'clarification' | 'completed' | 'unavailable' | 'gated' | 'selected'; mode: 'offline_synthetic' | 'live_read_only'; message: string; search_id: string; preferences: DiscoveryPreferences; cards: DiscoveryCard[]; missing: string[]; notices: string[]; excluded_count: number; expires_at: number; result_sha256: string; manual_sources: string[]; booking_enabled: false; clinical_use_enabled: false; handoff: { contract: 'ezcare.discovery-handoff.0.5.1.1'; search_id: string; listing_id: string; result_sha256: string; source_urls: string[]; expires_at: number; synthetic: boolean; booking_enabled: false; patient_identifiers_included: false; clinical_context_included: false } | null }

export function discoveryLink(value: unknown): value is string {
  if (typeof value !== 'string' || value.length > 500) return false
  try { const u = new URL(value); return ['https:', 'http:'].includes(u.protocol) && !u.username && !u.password && u.hostname.includes('.') && !/^(localhost|127\.|10\.|192\.168\.|169\.254\.)/.test(u.hostname) && !u.hostname.endsWith('.local') } catch { return false }
}
export function validDiscovery(value: DiscoveryResult): boolean {
  try {
    if (!value || value.contract !== 'ezcare.discovery.0.5.1.1' || value.booking_enabled !== false || value.clinical_use_enabled !== false || !['offline_synthetic', 'live_read_only'].includes(value.mode) || !['clarification', 'completed', 'unavailable', 'gated', 'selected'].includes(value.status) || typeof value.search_id !== 'string' || !Number.isInteger(value.expires_at) || !Array.isArray(value.cards) || value.cards.length > 8 || !Array.isArray(value.manual_sources) || !value.manual_sources.every(discoveryLink) || !Array.isArray(value.notices) || !Array.isArray(value.missing)) return false
    if (!value.cards.every(c => c.listing && typeof c.listing.name === 'string' && typeof c.listing.id === 'string' && ['hospital', 'clinic', 'doctor'].includes(c.listing.kind) && c.listing.credentials === null && c.listing.ratings === null && c.listing.appointment_availability === null && Array.isArray(c.listing.sources) && c.listing.sources.length > 0 && c.listing.sources.length <= 4 && c.listing.sources.every(s => discoveryLink(s.url) && discoveryLink(s.license_url) && Number.isInteger(s.retrieved_at) && ['openstreetmap', 'official', 'synthetic'].includes(s.origin)) && (value.mode !== 'offline_synthetic' || c.listing.sources.every(s => s.origin === 'synthetic')) && (!c.listing.website || discoveryLink(c.listing.website)) && (!c.directions_url || discoveryLink(c.directions_url)) && Array.isArray(c.reasons) && Array.isArray(c.unknown))) return false
    const h = value.handoff
    return !h || (h.contract === 'ezcare.discovery-handoff.0.5.1.1' && h.search_id === value.search_id && h.result_sha256 === value.result_sha256 && value.cards.some(c => c.listing.id === h.listing_id) && h.booking_enabled === false && h.patient_identifiers_included === false && h.clinical_context_included === false)
  } catch { return false }
}

export const memoryCategories = ['demographics', 'medical_history', 'allergies', 'current_medications', 'previous_medications', 'symptom_assessment', 'report_finding', 'document_reference', 'observation', 'risk_factors'] as const
export type MemoryCategory = typeof memoryCategories[number]
export type MemoryProfile = { id: string; label: string; synthetic: true; revision: number; consent: boolean; consent_epoch: number; created_at: string }
export type ClinicalRecord = {
  profile_id: string; fact_id: string; revision: number; category: MemoryCategory; key: string; value: string
  origin: 'patient_reported' | 'extracted' | 'ai_inference' | 'clinician_verified'
  source: string; source_ref: string; uncertainty: string; verification: 'unverified' | 'review_required' | 'verified_simulated'
  recorded_at: string; observed_at: string; review_after: string | null; source_expires_at: string | null; tags: string[]
  consent_scope: 'synthetic_record_storage_and_access'; consent_epoch: number
}
export type ClinicalContext = {
  contract: 'ezcare.clinical-context.0.3.2.1'; profile_id: string; revision: number; consent_epoch: number
  items: { fact: ClinicalRecord; stale: boolean; conflicting: boolean; confirmation_required: true; source_unavailable: boolean }[]
  missing: string[]; truncated: boolean; patient_delivery_enabled: false; clinical_use_enabled: false
}
export type MemoryView = { profiles: MemoryProfile[]; active: MemoryProfile | null; records: ClinicalRecord[]; context: ClinicalContext | null }

function validRecord(f: ClinicalRecord, profile: MemoryProfile): boolean {
  return !!f && f.profile_id === profile.id && f.consent_epoch === profile.consent_epoch &&
    typeof f.fact_id === 'string' && Number.isInteger(f.revision) && f.revision > 0 &&
    memoryCategories.includes(f.category) && typeof f.key === 'string' && typeof f.value === 'string' && f.value.length <= 1000 &&
    typeof f.source === 'string' && f.source.length <= 1000 && typeof f.source_ref === 'string' && f.source_ref.startsWith('synthetic:') &&
    ['patient_reported', 'extracted', 'ai_inference', 'clinician_verified'].includes(f.origin) &&
    ['unverified', 'review_required', 'verified_simulated'].includes(f.verification) &&
    f.consent_scope === 'synthetic_record_storage_and_access' &&
    Number.isFinite(Date.parse(f.recorded_at)) && Number.isFinite(Date.parse(f.observed_at)) && Array.isArray(f.tags)
}
export async function memoryRequest(session: Session, path = '', body?: object, signal?: AbortSignal): Promise<MemoryView> {
  const value = await request<MemoryView>(`/chat/memory${path}`, { session, signal, ...(body ? { method: 'POST', body } : {}) })
  const profile = value?.active
  if (!(sessionIsStaff(session) || sessionOwnsMemory(session)) || !value || !Array.isArray(value.profiles) || value.profiles.length > 8 ||
      !value.profiles.every(p => p.synthetic === true && typeof p.id === 'string' && p.label.startsWith('SYNTHETIC ') && Number.isInteger(p.revision)) ||
      !Array.isArray(value.records) || value.records.length > 512 ||
      (profile ? profile.synthetic !== true || !value.profiles.some(p => p.id === profile.id) || !value.records.every(f => validRecord(f, profile)) || (!profile.consent && (value.records.length > 0 || value.context !== null)) : value.records.length > 0 || value.context !== null) ||
      (value.context && (!profile || value.context.contract !== 'ezcare.clinical-context.0.3.2.1' || value.context.profile_id !== profile.id ||
        value.context.revision !== profile.revision || value.context.patient_delivery_enabled !== false || value.context.clinical_use_enabled !== false ||
        !Array.isArray(value.context.items) || value.context.items.length > 20 || !value.context.items.every(i => validRecord(i.fact, profile) && i.confirmation_required === true)))) throw new ApiError(502)
  return value
}
export const createMemoryProfile = (session: Session, label: string, operation_id: string, signal: AbortSignal) =>
  request<{ profile_id: string }>('/chat/memory/profiles', { session, signal, method: 'POST', body: { label, operation_id, synthetic: true } })
export async function memoryHistory(session: Session, fact: string, profile: MemoryProfile, signal: AbortSignal) {
  const result = await request<{ facts: ClinicalRecord[] }>('/chat/memory/facts/' + encodeURIComponent(fact) + '/history', { session, signal })
  if (!(sessionIsStaff(session) || sessionOwnsMemory(session)) || !Array.isArray(result.facts) || result.facts.length > 20 || !result.facts.every(f => f.fact_id === fact && validRecord(f, profile))) throw new ApiError(502)
  return result
}

async function chatRequest(path: string, options: RequestOptions): Promise<ChatHistory> {
  const history = await request<ChatHistory>(path, { ...options, timeoutMs: 70_000 })
  const medicalPermitted = sessionIsStaff(options.session) && history?.medical_tools_enabled !== false
  const educationalPermitted = (options.session?.account.role === 'patient' || sessionIsStaff(options.session)) && options.session?.education_enabled === true && history?.knowledge_origin === 'permitted_sources'
  const patientSample = options.session?.account.role === 'patient' && options.session.test_workflows === true && history?.synthetic_intake_enabled === true
  const intakePermitted = medicalPermitted || options.session?.account.role === 'patient' && history?.synthetic_intake_enabled === true
  if (!history || typeof history.conversation_id !== 'string' || !Number.isSafeInteger(history.revision) ||
      (history.drafts_enabled === true && !sessionIsDoctor(options.session)) ||
      history.revision < 0 || !Array.isArray(history.turns) || history.turns.length > 8 || (history.discovery != null && !validDiscovery(history.discovery)) ||
      (history.intake != null && !(intakePermitted && validIntake(history.intake))) ||
      !history.turns.every(turn => turn && typeof turn.turn_id === 'string' &&
        typeof turn.message === 'string' && turn.reply && typeof turn.reply.message === 'string' &&
        ['conversation', 'application_help', 'capability_unavailable', 'unsupported', 'emergency', 'medical_knowledge', 'medication', 'report', 'intake', 'triage', 'clinical_draft', 'discovery', 'appointment', 'monitoring'].includes(turn.reply.kind) &&
        (turn.reply.kind !== 'conversation' || (sessionIsStaff(options.session) || intakePermitted) && ['live_groq', 'deterministic'].includes(turn.reply.inference_origin ?? '')) &&
        (turn.reply.kind === 'discovery' ? validDiscovery(turn.reply.discovery!) : !turn.reply.discovery) &&
        (turn.reply.kind === 'clinical_draft' ? sessionIsDoctor(options.session) && validDraftOutcome(turn.reply.draft!) : !turn.reply.draft) &&
        (turn.reply.kind === 'triage' ? medicalPermitted && validTriage(turn.reply.triage!) : !turn.reply.triage) &&
        (turn.reply.kind === 'intake' ? intakePermitted && validIntake(turn.reply.intake!) : !turn.reply.intake) &&
        (turn.reply.kind === 'medical_knowledge' ? (medicalPermitted || educationalPermitted) && validKnowledge(turn.reply.knowledge!) : !turn.reply.knowledge) &&
        (turn.reply.kind === 'medication' ? (medicalPermitted || patientSample) && validMedication(turn.reply.medication!) : !turn.reply.medication) &&
        (turn.reply.kind === 'report' ? medicalPermitted && validReport(turn.reply.report!) : !turn.reply.report))) {
    throw new ApiError(502)
  }
  return history
}

function sessionIsStaff(session?: Session) { return !!session && ['doctor', 'admin'].includes(session.account.role) && session.account.assurance_level === 'aal2' }
function sessionOwnsMemory(session?: Session) { return session?.account.role === 'patient' && session.retained_sources_enabled === true && session.family_enabled === true && !!session.family_context }
function sessionIsDoctor(session?: Session) { return session?.account.role === 'doctor' && session?.account.assurance_level === 'aal2' }

export const getChat = (session: Session, signal: AbortSignal) =>
  chatRequest('/chat', { session, signal })

export const sendChat = (session: Session, body: ChatMessage, signal: AbortSignal) =>
  chatRequest('/chat/messages', { method: 'POST', session, body, signal })

export const resetChat = (session: Session, conversation_id: string, signal: AbortSignal) =>
  chatRequest('/chat/reset', { method: 'POST', session, body: { conversation_id }, signal })

export async function monitoringRequest<T>(session: Session, path: string, signal: AbortSignal, body?: object): Promise<T> {
  if (!/^(?:|\/appointment-targets|\/emergency|\/[a-f0-9-]{36}(?:\/decision|\/checkins|\/review|\/alerts)?)$/.test(path)) throw new ApiError(502)
  return request<T>('/monitoring' + path, { session, signal, method: body ? 'POST' : 'GET', body, timeoutMs: 70_000 })
}

export async function attachAppointmentSession(token: string, signal: AbortSignal): Promise<Session> {
  const session = await request<Session>('/appointments/session', { method: 'POST', session: { access_token: token } as Session, signal })
  if (session.appointments_enabled !== true || session.access_token !== token || session.account?.role !== 'patient' || session.account.status !== 'active' || !['aal1', 'aal2'].includes(session.account.assurance_level)) throw new ApiError(502)
  return session
}

export type DraftReference = { id: string; version: number; content_sha256: string; expires_at: number }
export type DraftOutcome = { status: 'generated' | 'abstained'; reference: DraftReference | null; missing_information: string[]; uncertainty: string[]; patient_delivery_enabled: false }
type DraftFact = { label: string; value: string | null; origin: string; verification: string; uncertainty: string[]; source_ref: string }
type DraftEvidence = { source_ref: string; text: string; origin: string; uncertainty: string[] }
type FictionalProposal = { id: string; kind: 'differential' | 'mock_investigation' | 'mock_treatment'; text: string; citation_id: string; supporting_refs: string[]; conflicting_refs: string[]; synthetic_only: true; executable: false; valid_prescription: false }
export type ClinicalDraft = {
  contract: 'ezcare.clinical-draft.0.3.4.1'; id: string; version: number; status: 'generated' | 'awaiting_review'; lifecycle: string[]; label: string; expires_at: number
  sources: { profile: string; profile_revision: number; consent_epoch: number; consent_scope: string; intake_sha256: string; context_sha256: string; reports: { document_id: string; review_revision: number; source_sha256: string }[]; evidence_sha256: string; policy_version: string; model_version: string }
  clinical_case_summary: DraftFact[]; differential_considerations: FictionalProposal[]; mock_investigations: FictionalProposal[]; mock_treatment_proposals: FictionalProposal[]
  intake_observations: NonNullable<IntakeState['observations']>
  supporting_evidence: DraftEvidence[]; conflicting_evidence: DraftEvidence[]; allergies_and_medications: DraftFact[]; safety_flags: string[]; missing_information: string[]; uncertainty: string[]
  triage: TriageResult; grounded_evidence: GroundedAnswer
  educational_reference?: GroundedAnswer | null; educational_reference_generation?: string | null
  review_target: { draft_id: string; version: number; content_sha256: string; sources_sha256: string; clinician_review_required: true; review_actions_enabled: false; release_enabled: false }
  patient_delivery_enabled: false; clinical_execution_enabled: false
}
function validDraftOutcome(value: DraftOutcome): boolean {
  return !!value && value.patient_delivery_enabled === false && Array.isArray(value.missing_information) && Array.isArray(value.uncertainty) &&
    (value.status === 'abstained' ? value.reference === null : value.status === 'generated' && !!value.reference && typeof value.reference.id === 'string' && Number.isInteger(value.reference.version) && value.reference.version >= 1 && value.reference.version <= 3 && /^[a-f0-9]{64}$/.test(value.reference.content_sha256) && Number.isInteger(value.reference.expires_at))
}
export async function loadClinicalDraft(session: Session, ref: DraftReference, signal: AbortSignal, awaitReview = false): Promise<ClinicalDraft> {
  if (!sessionIsDoctor(session)) throw new ApiError(403)
  const result = await request<ClinicalDraft>(`/chat/drafts/${encodeURIComponent(ref.id)}${awaitReview ? '/await-review' : ''}`, { session, signal,
    ...(awaitReview ? { method: 'POST', body: { version: ref.version, content_sha256: ref.content_sha256 } } : {}) })
  return validateClinicalDraft(result, ref)
}

function validateClinicalDraft(result: ClinicalDraft, ref: DraftReference): ClinicalDraft {
  try {
    if (result.contract !== 'ezcare.clinical-draft.0.3.4.1' || result.id !== ref.id || result.version !== ref.version || result.patient_delivery_enabled !== false || result.clinical_execution_enabled !== false ||
        !['generated', 'awaiting_review'].includes(result.status) || result.label !== 'SYNTHETIC CLINICAL DRAFT — NOT A DIAGNOSIS OR PRESCRIPTION' || result.expires_at * 1000 <= Date.now() || result.expires_at !== ref.expires_at ||
        result.review_target.draft_id !== ref.id || result.review_target.version !== ref.version || result.review_target.content_sha256 !== ref.content_sha256 || result.review_target.clinician_review_required !== true || result.review_target.review_actions_enabled !== false || result.review_target.release_enabled !== false ||
        result.sources.policy_version !== 'ezcare-draft-policy-0.3.4.1' || !['synthetic-draft-v034', 'openai/gpt-oss-20b', 'openai/gpt-oss-120b'].includes(result.sources.model_version) || result.sources.consent_scope !== 'synthetic_record_storage_and_access' ||
        !validTriage(result.triage) || !validKnowledge(result.grounded_evidence) || !result.grounded_evidence.answer ||
        (result.educational_reference != null && (!validKnowledge(result.educational_reference) || !/^[a-f0-9]{64}$/.test(result.educational_reference_generation ?? ''))) ||
        !Array.isArray(result.intake_observations) || result.intake_observations.length > 48 || result.intake_observations.some(o => !o || typeof o.source !== 'string' || typeof o.value !== 'string' || !['present', 'absent', 'historical', 'uncertain'].includes(o.assertion) || typeof o.superseded !== 'boolean' || !Number.isInteger(o.start) || !Number.isInteger(o.end) || o.start < 0 || o.end <= o.start || Array.from(o.source).slice(o.start, o.end).join('') !== o.value) ||
        ![result.clinical_case_summary, result.allergies_and_medications].every(list => Array.isArray(list) && list.length <= 48 && list.every(f => typeof f.label === 'string' && (f.value === null || typeof f.value === 'string') && typeof f.origin === 'string' && typeof f.verification === 'string' && typeof f.source_ref === 'string' && Array.isArray(f.uncertainty))) ||
        ![result.supporting_evidence, result.conflicting_evidence].every(list => Array.isArray(list) && list.length <= 48 && list.every(e => typeof e.text === 'string' && typeof e.source_ref === 'string' && Array.isArray(e.uncertainty))) ||
        ![result.safety_flags, result.missing_information, result.uncertainty].every(list => Array.isArray(list) && list.every(s => typeof s === 'string'))) throw new Error()
    const statements = new Map(result.grounded_evidence.answer.statements.map(s => [s.citation_id, s.text]))
    const support = new Set(result.supporting_evidence.map(e => e.source_ref)), conflicts = new Set(result.conflicting_evidence.map(e => e.source_ref))
    const groups = [result.differential_considerations, result.mock_investigations, result.mock_treatment_proposals]
    if (!groups.every((list, i) => Array.isArray(list) && list.length === (i ? 1 : 2) && list.every(p => p.kind === ['differential', 'mock_investigation', 'mock_treatment'][i] && p.synthetic_only === true && p.executable === false && p.valid_prescription === false && statements.get(p.citation_id) === p.text && Array.isArray(p.supporting_refs) && p.supporting_refs.length > 0 && p.supporting_refs.every(r => support.has(r)) && Array.isArray(p.conflicting_refs) && p.conflicting_refs.every(r => conflicts.has(r))))) throw new Error()
  } catch { throw new ApiError(502) }
  return result
}

export async function attachCareSession(token: string, signal: AbortSignal): Promise<Session> {
  const session = await request<Session>('/care/session', { method: 'POST', session: { access_token: token } as Session, signal })
  if (session.care_enabled !== true || session.access_token !== token || session.account?.status !== 'active' || !['patient', 'doctor', 'admin'].includes(session.account.role) ||
      !['aal1', 'aal2'].includes(session.account.assurance_level) || session.account.role !== 'patient' && session.account.assurance_level !== 'aal2' || !Number.isSafeInteger(session.expires_at) || session.expires_at * 1000 <= Date.now()) throw new ApiError(403)
  return session
}
export type CareDoctor = { id: string; revision: number; verification_revision: number; status: 'pending' | 'simulated_verified' | 'rejected' | 'suspended'; verification_label: string;
  profile: { synthetic: true; display_name: string; qualifications: string; registration: string; specialties: string[]; languages: string[]; location: string; fee_inr: number; available_from: string | null; available_until: string | null } }
export type CareCase = { id: string; patient_id: string; patient_profile: string; creator: string; source_profile: string; access_expires: string; target: ClinicalDraft['review_target']; state: 'offered' | 'assigned' | 'withdrawn' | 'cancelled' | 'invalidated'; revision: number; doctor_id: string | null; doctor_revision: number | null; verification_revision: number | null; consent: boolean; consent_revision: number }
export type CareState = { enabled: true; synthetic_only: true; actor_id: string; profile_id: string | null; doctors: CareDoctor[]; cases: CareCase[]; clinical_execution_enabled: false }
export type CareMatches = { eligible: (CareDoctor & { preferred: boolean; reasons: string[] })[]; excluded: { doctor_id: string; reasons: string[] }[]; target: ClinicalDraft['review_target']; revision: number; specialty_basis: string; confirmation_required: true }
export const careRequest = <T,>(session: Session, path: string, signal: AbortSignal, body?: object) => request<T>(`/care${path}`, { session, signal, timeoutMs: 70_000, ...(body ? { method: 'POST', body } : {}) })
export async function getCareState(session: Session, signal: AbortSignal) {
  const value = await careRequest<CareState>(session, '/state', signal)
  if (!value || value.enabled !== true || value.synthetic_only !== true || value.clinical_execution_enabled !== false || value.actor_id !== session.account.account_id || !Array.isArray(value.doctors) || !Array.isArray(value.cases) ||
      value.doctors.some(d => !d || typeof d.id !== 'string' || d.profile?.synthetic !== true || typeof d.profile.display_name !== 'string' || !d.profile.display_name.startsWith('SYNTHETIC ') || !Array.isArray(d.profile.specialties) || !Array.isArray(d.profile.languages) || !Number.isSafeInteger(d.profile.fee_inr)) ||
      value.cases.some(c => !c || typeof c.id !== 'string' || !Number.isSafeInteger(c.revision) || !c.target || c.target.release_enabled !== false)) throw new ApiError(502)
  return value
}
export async function loadAssignedDraft(session: Session, caseId: string, reference: DraftReference, signal: AbortSignal): Promise<ClinicalDraft> {
  if (!sessionIsDoctor(session)) throw new ApiError(403)
  const value = await careRequest<{ case_id: string; assignment_revision: number; draft: ClinicalDraft; clinical_execution_enabled: false }>(session, `/cases/${encodeURIComponent(caseId)}`, signal)
  if (value.case_id !== caseId || value.clinical_execution_enabled !== false || !Number.isInteger(value.assignment_revision)) throw new ApiError(502)
  return validateClinicalDraft(value.draft, reference)
}

export type ReviewMessage = { id: string; sequence: number; role: 'doctor' | 'patient'; kind: 'info_request' | 'info_response' | 'consultation'; code: string; text: string; reply_to: string | null; recorded_at: string }
export type ReviewSelection = { differentials: ('pattern_alpha' | 'pattern_beta')[]; include_investigation: boolean; include_mock_treatment: boolean; note: 'fixture_reviewed' | 'needs_reconciliation' }
export type ReviewState = {
  contract: 'ezcare.case-review.0.4.2.1'; case_id: string; assignment_revision: number; sequence: number; context_revision: number
  review_state: 'pending' | 'modified' | 'simulated_approved' | 'rejected' | 'needs_information' | 'emergency_interrupted' | 'invalidated'
  consultation: 'none' | 'requested' | 'accepted' | 'active' | 'completed'; emergency: boolean; emergency_message: string | null; fictional: true; release_enabled: false; prescription_enabled: false
  messages: ReviewMessage[]; approval?: Record<string, unknown> | null
  current_revision?: { id: string; revision: number; content_sha256: string; parent_sha256: string | null; created_at: string; content: { source_draft: ClinicalDraft; selection: ReviewSelection; modification_label: string } }
  revision_history?: { id: string; revision: number; content_sha256: string; parent_sha256: string | null; created_at: string }[]
  audit?: { sequence: number; actor: string; role: string; action: string; recorded_at: string; content_sha256: string | null }[]
  demo_delivery?: DemoDelivery
  unread_messages?: number
  attachments?: Record<string, { report_index: number; review_revision: number }>
  shareable_reports?: { index: number; review_revision: number }[]
}

function validReviewMessage(message: ReviewMessage, testWorkflows: boolean) {
  if (!message || typeof message.text !== 'string' || !['doctor', 'patient'].includes(message.role)) return false
  if (message.code === 'case_note') {
    return testWorkflows && message.kind === 'consultation' && message.text.trim() === message.text &&
      message.text.length > 0 && message.text.length <= 500 && !/[\p{Cc}@<>]|https?:\/\/|www\.|\b[0-9]{6,}\b/iu.test(message.text)
  }
  return message.text.startsWith('SYNTHETIC ')
}

export async function caseReviewRequest(session: Session, caseId: string, signal: AbortSignal, path = '', body?: object): Promise<ReviewState> {
  const value = await careRequest<ReviewState>(session, `/cases/${encodeURIComponent(caseId)}/review${path}`, signal, body)
  if (value.contract !== 'ezcare.case-review.0.4.2.1' || value.case_id !== caseId || value.fictional !== true || value.release_enabled !== false || value.prescription_enabled !== false || !Number.isInteger(value.sequence) || !Array.isArray(value.messages) || value.messages.length > 40 ||
      !['pending', 'modified', 'simulated_approved', 'rejected', 'needs_information', 'emergency_interrupted', 'invalidated'].includes(value.review_state) || !['none', 'requested', 'accepted', 'active', 'completed'].includes(value.consultation) ||
      value.messages.some(m => !validReviewMessage(m, session.test_workflows === true)) ||
      (session.account.role === 'patient' && ['current_revision', 'approval', 'revision_history', 'audit'].some(key => key in value))) throw new ApiError(502)
  if (value.demo_delivery) validateDemoDelivery(value.demo_delivery, session, caseId)
  if (value.unread_messages !== undefined && (!session.test_workflows || !Number.isInteger(value.unread_messages) || value.unread_messages < 0 || value.unread_messages > 40)) throw new ApiError(502)
  return value
}

export const simulationLabel = 'SIMULATED — NOT VALID FOR MEDICAL USE.'
export const fictionalMedication = 'FICTIONAL MEDICATION PLACEHOLDER: imaginary display token only; no real medicine or regimen.'
export const fictionalCare = 'FICTIONAL CARE PLACEHOLDER: imaginary display-care token only; no real-world action.'
export const fictionalCaution = 'Software demonstration only. No dose, route, frequency, duration or clinical instruction is supplied.'
export type DemoPrescription = { contract: 'ezcare.demo-prescription.0.4.3.1'; label: typeof simulationLabel; prescription_id: string; case_id: string; patient_profile: string; patient_ref: string; doctor_ref: string; approved_revision: number; approved_proposal: 'mock_care'; issued_at: number; expires_at: number; medication_placeholder: string; care_placeholder: string; caution: string; fictional: true; valid_for_medical_use: false; clinical_execution_enabled: false }
export type DemoDelivery = { contract: 'ezcare.demo-delivery.0.4.3.1'; label: typeof simulationLabel; case_id: string; assignment_revision: number; status: 'not_released' | 'prepared' | 'released' | 'acknowledged' | 'invalidated' | 'interrupted'; revision: number; clinical_execution_enabled: false; printable_export_enabled: false; prescription?: DemoPrescription; artifact_sha256?: string; released_at?: string | null; acknowledged_at?: string | null; approval_sha256?: string; audit?: unknown[] }
export function validateDemoDelivery(value: DemoDelivery, session: Session, caseId: string) {
  const allowed = ['contract', 'label', 'case_id', 'assignment_revision', 'status', 'revision', 'clinical_execution_enabled', 'printable_export_enabled', 'prescription', 'artifact_sha256', 'released_at', 'acknowledged_at', ...(session.account.role === 'doctor' ? ['approval_sha256', 'audit'] : [])]
  if (!value || Object.keys(value).some(key => !allowed.includes(key))) throw new ApiError(502)
  if (!value || value.contract !== 'ezcare.demo-delivery.0.4.3.1' || value.label !== simulationLabel || value.case_id !== caseId || !Number.isInteger(value.revision) || !Number.isInteger(value.assignment_revision) || value.clinical_execution_enabled !== false || value.printable_export_enabled !== false || !['not_released', 'prepared', 'released', 'acknowledged', 'invalidated', 'interrupted'].includes(value.status)) throw new ApiError(502)
  if (session.account.role === 'patient' && (value.status === 'prepared' || ['approval_sha256', 'audit', 'approval', 'source_draft', 'current_revision'].some(key => key in value))) throw new ApiError(502)
  const p = value.prescription
  if (['prepared', 'released', 'acknowledged'].includes(value.status) !== !!p) throw new ApiError(502)
  if (p && (Object.keys(p).some(key => !['contract', 'label', 'prescription_id', 'case_id', 'patient_profile', 'patient_ref', 'doctor_ref', 'approved_revision', 'approved_proposal', 'issued_at', 'expires_at', 'medication_placeholder', 'care_placeholder', 'caution', 'fictional', 'valid_for_medical_use', 'clinical_execution_enabled'].includes(key)) || p.contract !== 'ezcare.demo-prescription.0.4.3.1' || p.label !== simulationLabel || p.case_id !== caseId || typeof p.patient_profile !== 'string' || typeof p.prescription_id !== 'string' || !p.patient_ref?.startsWith('SYNTHETIC-PATIENT:') || !p.doctor_ref?.startsWith('SYNTHETIC-DOCTOR:') || p.approved_proposal !== 'mock_care' || !Number.isInteger(p.approved_revision) || !Number.isInteger(p.issued_at) || !Number.isInteger(p.expires_at) || p.expires_at * 1000 <= Date.now() || p.medication_placeholder !== fictionalMedication || p.care_placeholder !== fictionalCare || p.caution !== fictionalCaution || p.fictional !== true || p.valid_for_medical_use !== false || p.clinical_execution_enabled !== false || !/^[a-f0-9]{64}$/.test(value.artifact_sha256 ?? ''))) throw new ApiError(502)
  return value
}
export async function demoDeliveryRequest(session: Session, caseId: string, signal: AbortSignal, action = '', body?: object) {
  return validateDemoDelivery(await careRequest<DemoDelivery>(session, `/cases/${encodeURIComponent(caseId)}/demo-prescription${action ? `/${action}` : ''}`, signal, body), session, caseId)
}
