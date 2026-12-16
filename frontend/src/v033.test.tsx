import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { PatientChat } from './PatientChat'
import { ReportReviewControls } from './ReportReviewControls'
import { screenEmergency } from './api/client'
import type { ReportResult, Session } from './api/client'
import { emergencyGuidance, localEmergency } from './safety'
import reportFixture from './report-fixture.test.json'

const session: Session = { access_token: 'synthetic', expires_at: Date.now() / 1000 + 600,
  account: { account_id: 'synthetic', role: 'doctor', status: 'active', assurance_level: 'aal2' } }
afterEach(() => { cleanup(); vi.unstubAllGlobals() })

it('interrupts in the existing chatbot with the whole backend unavailable', async () => {
  const fetcher = vi.fn<typeof fetch>().mockResolvedValueOnce(Response.json({ conversation_id: 'demo', revision: 0, turns: [] }))
    .mockRejectedValue(new Error('Whole backend offline'))
  vi.stubGlobal('fetch', fetcher)
  render(<PatientChat session={session} go={vi.fn()} end={vi.fn()} />)
  const input = await screen.findByLabelText('Your message')
  fireEvent.change(input, { target: { value: 'I cannot breathe' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
  expect(await screen.findByText(emergencyGuidance)).toBeTruthy()
  expect((input as HTMLTextAreaElement).readOnly).toBe(true)
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(screen.queryByLabelText('Synthetic symptom intake')).toBeNull()
})

it('keeps negation narrow and combines pain/location across intake turns', () => {
  expect(localEmergency('No chest pain').urgent).toBe(false)
  expect(localEmergency('No chest pain but difficulty breathing').urgent).toBe(true)
  expect(localEmergency('I am not breathing').urgent).toBe(true)
  expect(localEmergency('in my chest', 'pain', 'in my chest').urgent).toBe(true)
  expect(localEmergency('not in my chest', 'pain', 'not in my chest').urgent).toBe(false)
})

it('rejects altered emergency guidance from the public screening response', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ urgent: true, message: 'Continue intake', signals: [], clinical_use_enabled: false })))
  await expect(screenEmergency('warning', new AbortController().signal)).rejects.toThrow('Unexpected emergency')
})

it('requires explicit source review and retains the original correction wording', async () => {
  const report = reportFixture as ReportResult
  const onReviewed = vi.fn()
  const fetcher = vi.fn().mockImplementation(async (_input: unknown, options: RequestInit) => {
    const body = JSON.parse(String(options.body))
    expect(body).toMatchObject({ expected_revision: 0, source_sha256: report.extraction!.sha256, action: 'correct', replacement: '8.50' })
    return Response.json({ document_id: report.document_id, source_sha256: report.extraction!.sha256, revision: 1,
      corrections: [{ finding_index: 0, field: 'value', original: '8.2', replacement: '8.50', revision: 1, origin: 'user_reported_correction', clinically_verified: false }], confirmed_findings: [] })
  })
  vi.stubGlobal('fetch', fetcher)
  render(<ReportReviewControls value={{ ...report, expires_at: Math.floor(Date.now() / 1000) + 600 }} session={session} end={vi.fn()} onReviewed={onReviewed} />)
  const button = screen.getByRole('button', { name: 'Record transcription correction' }) as HTMLButtonElement
  expect(button.disabled).toBe(true)
  fireEvent.change(screen.getByLabelText('Corrected source wording (blank means unreadable)'), { target: { value: '8.50' } })
  fireEvent.click(screen.getByRole('checkbox'))
  fireEvent.click(button)
  expect(await screen.findByText(/original.*8.2.*reported correction.*8.50/)).toBeTruthy()
  expect(onReviewed.mock.calls.every(([, confirmed]) => confirmed === false)).toBe(true)
})
