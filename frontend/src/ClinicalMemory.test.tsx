import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ClinicalMemory } from './ClinicalMemory'
import { PatientChat } from './PatientChat'
import { intakeFields } from './api/client'
import type { ChatHistory, IntakeState, MemoryView, Session } from './api/client'

const session: Session = { access_token: 'synthetic-token', expires_at: Math.floor(Date.now()/1000)+600, account: { account_id: 'owner', role: 'doctor', status: 'active', assurance_level: 'aal2' } }
const history: ChatHistory = { conversation_id: 'conversation', revision: 0, turns: [], memory_enabled: true }
const profile = { id: 'profile-alpha', label: 'SYNTHETIC Alpha', synthetic: true as const, revision: 2, consent: true, consent_epoch: 1, created_at: '2026-12-16T00:00:00Z' }
const record = { profile_id: profile.id, fact_id: 'fact-one', revision: 1, category: 'allergies' as const, key: 'allergies', value: 'DEMO-blue rash', origin: 'extracted' as const, source: 'Original fictional report wording', source_ref: 'synthetic:report:page:1', uncertainty: 'needs_confirmation', verification: 'review_required' as const, recorded_at: '2026-12-16T00:00:00Z', observed_at: '2026-12-15T00:00:00Z', review_after: null, source_expires_at: null, tags: [], consent_scope: 'synthetic_record_storage_and_access' as const, consent_epoch: 1 }
function memoryView(): MemoryView { return { profiles: [profile], active: profile, records: [record], context: { contract: 'ezcare.clinical-context.0.3.2.1', profile_id: profile.id, revision: 2, consent_epoch: 1, items: [{ fact: record, stale: false, conflicting: false, confirmation_required: true, source_unavailable: false }], missing: ['medical_history'], truncated: false, patient_delivery_enabled: false, clinical_use_enabled: false } } }
const fetchMock = vi.fn<typeof fetch>()
beforeEach(() => { vi.stubGlobal('fetch', fetchMock); fetchMock.mockReset() })
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

describe('consented clinical memory controls', () => {
  it('requires explicit persistence consent and binds the mutation to the selected profile/revision', async () => {
    const initial = { profiles: [{ ...profile, consent: false }], active: { ...profile, consent: false }, records: [], context: null }
    const changed = vi.fn()
    let body: unknown
    fetchMock.mockImplementation(async (url, options) => {
      if (String(url).includes('/consent')) { body = JSON.parse(String(options?.body)); return Response.json(memoryView()) }
      return Response.json(initial)
    })
    render(<ClinicalMemory session={session} end={vi.fn()} disabled={false} changed={changed} onView={vi.fn()} history={history} />)
    const grant = await screen.findByRole('button', { name: 'Grant memory consent' })
    expect(grant.hasAttribute('disabled')).toBe(true)
    fireEvent.click(screen.getByRole('checkbox', { name: /consent to storing and retrieving/ }))
    fireEvent.click(grant)
    await waitFor(() => expect(changed).toHaveBeenCalled())
    expect(body).toMatchObject({ profile_id: profile.id, expected_revision: 2, action: 'grant', notice_version: 'synthetic-clinical-memory-v1' })
  })

  it('renders unverified provenance and appends an explicit correction to the existing fact', async () => {
    let body: unknown
    const changed = vi.fn()
    fetchMock.mockImplementation(async (_url, options) => {
      if (options?.method === 'POST') body = JSON.parse(String(options.body))
      return Response.json(memoryView())
    })
    render(<ClinicalMemory session={session} end={vi.fn()} disabled={false} changed={changed} onView={vi.fn()} history={history} />)
    const correct = await screen.findByRole('button', { name: 'Correct record allergies' })
    expect(screen.getByText(/extracted · review required/)).toBeTruthy()
    fireEvent.click(correct)
    fireEvent.change(screen.getByLabelText('Reported fact'), { target: { value: 'Corrected fictional allergy' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save correction' }))
    await waitFor(() => expect(changed).toHaveBeenCalled())
    expect(body).toMatchObject({ profile_id: profile.id, fact_id: record.fact_id, expected_revision: 2, value: 'Corrected fictional allergy', origin: 'extracted', source: record.source, source_ref: record.source_ref, observed_at: record.observed_at, source_expires_at: record.source_expires_at, review_after: record.review_after })
  })

  it('withholds records when the response contains a different profile or clinical capability', async () => {
    const bad = memoryView()
    bad.records = [{ ...record, profile_id: 'other-profile' }]
    fetchMock.mockResolvedValue(Response.json(bad))
    render(<ClinicalMemory session={session} end={vi.fn()} disabled={false} changed={vi.fn()} onView={vi.fn()} history={history} />)
    await screen.findByText(/Stored context is withheld/)
    expect(screen.queryByText(record.value)).toBeNull()
  })

  it('sends explicit confirmation of the displayed history through the existing chatbot', async () => {
    let body: Record<string, unknown> | null = null
    fetchMock.mockImplementation(async (url, options) => {
      if (String(url).includes('/chat/memory')) return Response.json(memoryView())
      if (String(url).endsWith('/messages')) {
        body = JSON.parse(String(options?.body)) as Record<string, unknown>
        const intake: IntakeState = { contract: 'ezcare.intake.0.3.1.1', status: 'collecting', turns: 2,
          facts: Object.fromEntries(intakeFields.map(k => [k, { value: null, origin: 'unknown', uncertainty: 'not_provided', source: null, source_turn: null, addressed: false }])) as IntakeState['facts'],
          pending: 'symptoms', question: 'Describe synthetic symptoms.', notice: 'Prior facts confirmed for this intake.', patient_delivery_enabled: false, clinical_use_enabled: false }
        return Response.json({ ...history, revision: 1, intake, turns: [{ ...body, reply: { kind: 'intake', message: intake.question, intake } }] })
      }
      return Response.json(history)
    })
    render(<PatientChat session={session} end={vi.fn()} go={vi.fn()} />)
    const button = await screen.findByRole('button', { name: 'Start intake and confirm displayed history' })
    expect(button.hasAttribute('disabled')).toBe(true)
    fireEvent.click(screen.getByRole('checkbox', { name: /synthetic case and agree/ }))
    fireEvent.click(button)
    await screen.findByText('Prior facts confirmed for this intake.')
    expect(body).toMatchObject({ use_memory: true, memory_profile: profile.id, memory_revision: 2, synthetic_consent: true, intake_action: 'start' })
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })
})
