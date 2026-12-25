import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'
import { intakeFields } from './api/client'
import type { ChatHistory, ChatMessage, ChatReply, IntakeState } from './api/client'
import medicalFixture from './medical-fixture.test.json'
import medicationFixture from './medication-fixture.test.json'
import reportFixture from './report-fixture.test.json'

const fetchHealth = vi.fn<typeof fetch>()

function healthyResponse() {
  return Response.json({ status: 'ok', mode: 'sandbox' })
}

beforeEach(() => {
  window.history.replaceState(null, '', '/')
  fetchHealth.mockReset()
  vi.stubGlobal('fetch', fetchHealth)
  vi.stubEnv('VITE_API_BASE_URL', 'http://localhost:8100')
  vi.stubEnv('VITE_EZCARE_DEVELOPMENT', '1')
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
})

describe('backend connection', () => {
  it('shows a loading message until the configured health request succeeds', async () => {
    fetchHealth.mockResolvedValueOnce(healthyResponse())

    render(<App />)

    expect(screen.getByRole('status').textContent).toBe('Checking connection…')
    expect(screen.getByText('Sandbox mode').textContent).toBeTruthy()
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Healthcare feels better with a little clarity.')
    const [url, options] = fetchHealth.mock.calls[0] ?? []
    expect(url?.toString()).toBe('http://localhost:8100/api/v1/health')
    expect(options).toMatchObject({ cache: 'no-store', credentials: 'omit' })
    expect(await screen.findByText('Application server connected')).toBeTruthy()
  })

  it.each([
    ['an HTTP error', () => Response.json({ status: 'ok', mode: 'sandbox' }, { status: 503 })],
    ['an invalid health payload', () => Response.json({ status: 'ok', mode: 'live' })],
    ['an invalid JSON response', () => new Response('<html>Wrong server</html>')],
  ])('shows unavailable for %s', async (_label, makeResponse) => {
    fetchHealth.mockResolvedValueOnce(makeResponse())

    render(<App />)

    expect(await screen.findByText('Backend unavailable')).toBeTruthy()
    expect(screen.getByText('Sandbox mode').textContent).toBeTruthy()
  })

  it('recovers from a network failure when the user checks again', async () => {
    fetchHealth.mockRejectedValueOnce(new TypeError('Fetch failed'))
    fetchHealth.mockResolvedValueOnce(healthyResponse())
    render(<App />)
    const retry = screen.getByRole('button', { name: 'Check again' })

    expect(retry.getAttribute('aria-disabled')).toBe('true')
    fireEvent.click(retry)
    expect(fetchHealth).toHaveBeenCalledTimes(1)
    expect(await screen.findByText('Backend unavailable')).toBeTruthy()
    expect(retry.getAttribute('aria-disabled')).toBe('false')

    fireEvent.click(retry)
    expect(screen.getByRole('status').textContent).toBe('Checking connection…')
    expect(await screen.findByText('Application server connected')).toBeTruthy()
    expect(fetchHealth).toHaveBeenCalledTimes(2)
  })

  it('aborts the in-flight request when the page unmounts', async () => {
    fetchHealth.mockImplementationOnce(
      (_url, options) => new Promise((_resolve, reject) => {
        options?.signal?.addEventListener('abort', () => reject(options.signal?.reason))
      }),
    )
    const { unmount } = render(<App />)
    const signal = fetchHealth.mock.calls[0]?.[1]?.signal

    expect(signal?.aborted).toBe(false)
    unmount()
    await waitFor(() => expect(signal?.aborted).toBe(true))
  })
})

const profile = {
  id: 'd6b2fbed-4449-4fb6-96ab-51a44833bcea', display_name: 'Demo Reader',
  date_of_birth: '1960-06-15', preferred_language: 'en',
}

const initialChat: ChatHistory = { conversation_id: 'synthetic-conversation', revision: 0, turns: [] }

function chatApi(route: MockRoute) {
  api((path, options) => {
    if (path === '/auth/otp') return new Response(null, { status: 202 })
    if (path === '/auth/verify') return Response.json(session())
    if (path === '/patient/profile') return Response.json(profile)
    if (path.startsWith('/chat')) {
      expect(new Headers(options.headers).get('Authorization')).toBe('Bearer synthetic-bearer')
      expect(options).toMatchObject({ cache: 'no-store', credentials: 'omit' })
    }
    return route(path, options)
  })
}

async function openChat() {
  render(<App />)
  await requestCode()
  await enterCode()
  fireEvent.click(await screen.findByRole('link', { name: 'Chat' }))
  expect(await screen.findByRole('heading', { name: 'EzCare chat' })).toBeTruthy()
}

function completedChat(body: ChatMessage, reply: ChatReply) {
  return Response.json({ ...initialChat, revision: 1, turns: [{ ...body, reply }] })
}

function submitChat(message: string) {
  fireEvent.change(screen.getByRole('textbox', { name: 'Your message' }), { target: { value: message } })
  fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
}

describe('patient chat', () => {
  it('loads the authenticated chat, sends a suggestion and resets the session conversation', async () => {
    let continueReply: (value: Response) => void = () => { throw new Error('No pending reply') }
    let input: ChatMessage | undefined
    chatApi((path, options) => {
      if (path === '/chat') return Response.json(initialChat)
      if (path === '/chat/messages') {
        input = JSON.parse(String(options.body)) as ChatMessage
        return new Promise<Response>(resolve => { continueReply = resolve })
      }
      expect(path).toBe('/chat/reset')
      expect(JSON.parse(String(options.body))).toEqual({ conversation_id: initialChat.conversation_id })
      return Response.json({ ...initialChat, conversation_id: 'new-synthetic-conversation' })
    })
    await openChat()
    const suggestion = await screen.findByRole('button', { name: 'How do I update my profile?' })
    fireEvent.click(suggestion)
    const textbox = screen.getByRole('textbox', { name: 'Your message' }) as HTMLTextAreaElement
    expect(textbox.value).toBe('How do I update my profile?')
    expect(document.activeElement).toBe(textbox)
    expect(textbox.maxLength).toBe(1000)
    fireEvent.click(screen.getByRole('button', { name: 'Send message' }))
    expect(await screen.findByText('Waiting for a reply…')).toBeTruthy()
    expect(screen.getByRole('log', { name: 'Conversation' }).textContent).toContain('How do I update my profile?')
    expect(input).toMatchObject({ conversation_id: initialChat.conversation_id, revision: 0, message: 'How do I update my profile?' })
    if (!input) throw new Error('No chat request')
    continueReply(completedChat(input, { kind: 'application_help', message: 'Open My profile from the patient menu.' }))
    expect(await screen.findByText('Open My profile from the patient menu.')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Chat' }).getAttribute('aria-current')).toBe('page')
    fireEvent.click(screen.getByRole('button', { name: 'New conversation' }))
    expect(await screen.findByText('New conversation started.')).toBeTruthy()
    expect(screen.queryByText('Open My profile from the patient menu.')).toBeNull()
    expect(screen.getByText('Sandbox mode')).toBeTruthy()
    expect(localStorage.length + sessionStorage.length).toBe(0)
  })

  it('shows an actionable error and retries with the original turn ID and revision', async () => {
    const attempts: ChatMessage[] = []
    chatApi((path, options) => {
      if (path === '/chat') return Response.json(initialChat)
      const posted = JSON.parse(String(options.body)) as ChatMessage
      attempts.push(posted)
      if (attempts.length === 1) return Response.json({ detail: 'upstream-canary' }, { status: 503 })
      return completedChat(posted, { kind: 'capability_unavailable', message: 'Report interpretation is unavailable in this sandbox.' })
    })
    await openChat()
    await screen.findByRole('heading', { name: 'A little clarity, one question at a time.' })
    submitChat('Interpret a report')
    expect((await screen.findByRole('alert')).textContent).toMatch(/couldn’t get a reply/)
    expect(screen.queryByText('upstream-canary')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Retry message' }))
    expect(await screen.findByText('Report interpretation is unavailable in this sandbox.')).toBeTruthy()
    expect(attempts).toHaveLength(2)
    expect(attempts[1]).toEqual(attempts[0])
  })

  it('stops an in-flight reply and can render a report emergency escalation on retry', async () => {
    let signal: AbortSignal | null = null
    let tries = 0
    chatApi((path, options) => {
      if (path === '/chat') return Response.json(initialChat)
      if (tries++ === 0) {
        signal = options.signal ?? null
        return new Promise<Response>((_resolve, reject) => signal?.addEventListener('abort', () => reject(new Error('Stopped'))))
      }
      return completedChat(JSON.parse(String(options.body)), { kind: 'emergency', message: 'If this is happening now, call 112 in India.' })
    })
    await openChat()
    await screen.findByRole('heading', { name: 'A little clarity, one question at a time.' })
    submitChat('Review a synthetic report')
    fireEvent.click(await screen.findByRole('button', { name: 'Stop waiting' }))
    expect(signal).toMatchObject({ aborted: true })
    expect(await screen.findByText(/stopped waiting/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Retry message' }))
    expect(await screen.findByText('Urgent help')).toBeTruthy()
    expect(screen.getByText('If this is happening now, call 112 in India.')).toBeTruthy()
  })

  it('reloads after a conflict and preserves the draft for review', async () => {
    let loads = 0
    chatApi((path) => path === '/chat' ? Response.json({ ...initialChat, revision: loads++ })
      : Response.json({}, { status: 409 }))
    await openChat()
    await screen.findByRole('heading', { name: 'A little clarity, one question at a time.' })
    submitChat('What can you do?')
    expect(await screen.findByText(/This conversation changed/)).toBeTruthy()
    const textbox = await screen.findByRole('textbox', { name: 'Your message' }) as HTMLTextAreaElement
    expect(textbox.value).toBe('What can you do?')
    expect(loads).toBe(2)
  })

  it('clears private messages when an authenticated chat request loses authorization', async () => {
    chatApi((path) => {
      if (path === '/chat') return completedChat({ conversation_id: initialChat.conversation_id, revision: 0, turn_id: 'one-turn', message: 'Private synthetic text' }, { kind: 'application_help', message: 'Help text' })
      return Response.json({}, { status: 403 })
    })
    await openChat()
    expect(await screen.findByText('Private synthetic text')).toBeTruthy()
    submitChat('Another message')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(screen.queryByText('Private synthetic text')).toBeNull()
    expect(screen.queryByRole('log')).toBeNull()
  })
})

async function openStaffChat(waitForTextbox = true) {
  render(<App />)
  fireEvent.click(screen.getByRole('link', { name: 'Get started' }))
  fireEvent.click(screen.getByText('Private staff sandbox'))
  fireEvent.change(screen.getByLabelText('Sandbox staff access token'), { target: { value: 'synthetic-bearer' } })
  fireEvent.click(screen.getByRole('button', { name: 'Open staff workspace' }))
  fireEvent.click(await screen.findByRole('link', { name: 'Chat' }))
  if (waitForTextbox) await screen.findByRole('textbox', { name: 'Your message' })
}

function intakeFixture(): IntakeState {
  return {
    contract: 'ezcare.intake.0.3.1.1', status: 'collecting', turns: 1,
    facts: Object.fromEntries(intakeFields.map(key => [key, { value: null, origin: 'unknown', uncertainty: 'not_provided', source: null, source_turn: null, addressed: false }])) as IntakeState['facts'],
    pending: 'symptoms', question: 'Describe the fictional symptoms.', notice: 'Synthetic facts need review.',
    patient_delivery_enabled: false, clinical_use_enabled: false,
  }
}

describe('private adaptive intake', () => {
  it('requires synthetic consent, shows provenance/unknowns, sends corrections and clears consent on reset', async () => {
    let intake: IntakeState | null = null
    const sent: ChatMessage[] = []
    api((path, options) => {
      if (path === '/auth/session') return Response.json(session('doctor', 'aal2'))
      if (path === '/chat') return Response.json(initialChat)
      if (path === '/chat/reset') { intake = null; return Response.json({ ...initialChat, conversation_id: 'fresh', intake: null }) }
      if (path === '/chat/messages') {
        const body = JSON.parse(String(options.body)) as ChatMessage
        sent.push(body)
        if (!intake) intake = intakeFixture()
        else if (body.message.startsWith('Correct')) {
          intake = { ...intake, turns: 3 }
          intake.facts.severity = { value: 'moderate', origin: 'user_reported', uncertainty: 'unverified', source: body.message, source_turn: 3, addressed: true }
        } else {
          intake = { ...intake, turns: 2, status: 'summary', question: null, pending: null }
          intake.facts.severity = { value: 'mild', origin: 'extracted', uncertainty: 'needs_confirmation', source: body.message, source_turn: 2, addressed: true }
        }
        return Response.json({ ...initialChat, revision: sent.length, intake,
          turns: [{ ...body, reply: { kind: 'intake', message: intake.question ?? 'Review synthetic summary.', intake } }] })
      }
      throw new Error(`Unexpected intake route ${path}`)
    })
    await openStaffChat()
    expect(screen.getByRole('button', { name: 'Start synthetic intake' }).hasAttribute('disabled')).toBe(true)
    fireEvent.click(screen.getByRole('checkbox', { name: /synthetic case/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Start synthetic intake' }))
    await screen.findByRole('region', { name: 'Structured intake summary' })
    expect(sent[0]).toMatchObject({ intake_action: 'start', synthetic_consent: true })
    submitChat('I have a mild headache')
    await screen.findByText('extracted · needs confirmation')
    expect(screen.getAllByText('Unknown / not yet asked').length).toBe(10)
    fireEvent.click(screen.getByRole('button', { name: 'Correct severity' }))
    expect((screen.getByRole('textbox', { name: 'Your message' }) as HTMLTextAreaElement).value).toBe('Correct severity: ')
    submitChat('Correct severity: moderate')
    await screen.findByText('moderate')
    expect(sent[2]).toMatchObject({ intake_action: 'answer', message: 'Correct severity: moderate' })
    expect(screen.getByText('user reported · unverified')).toBeTruthy()
    expect(localStorage.length + sessionStorage.length).toBe(0)
    fireEvent.click(screen.getByRole('button', { name: 'New conversation' }))
    await screen.findByRole('button', { name: 'Start synthetic intake' })
    expect(screen.queryByRole('region', { name: 'Structured intake summary' })).toBeNull()
    expect((screen.getByRole('checkbox', { name: /synthetic case/ }) as HTMLInputElement).checked).toBe(false)
  })

  it('shows emergency interruption and disables further intake corrections', async () => {
    const intake = { ...intakeFixture(), status: 'interrupted', pending: null, question: null } as IntakeState
    api(path => {
      if (path === '/auth/session') return Response.json(session('doctor', 'aal2'))
      if (path === '/chat') return Response.json({ ...initialChat, intake, turns: [{ turn_id: 'urgent', revision: 0, message: 'I cannot breathe', reply: { kind: 'emergency', message: 'Call 112. Do not wait.' } }] })
      throw new Error(`Unexpected route ${path}`)
    })
    await openStaffChat()
    await screen.findByText('Call 112. Do not wait.')
    expect(screen.getByRole('button', { name: 'Correct symptoms' }).hasAttribute('disabled')).toBe(true)
    expect(screen.queryByRole('button', { name: 'Show intake summary' })).toBeNull()
  })

  it('rejects clinical-enabled intake before rendering', async () => {
    api(path => {
      if (path === '/auth/session') return Response.json(session('doctor', 'aal2'))
      if (path === '/chat') return Response.json({ ...initialChat, intake: { ...intakeFixture(), clinical_use_enabled: true } })
      throw new Error(`Unexpected route ${path}`)
    })
    await openStaffChat(false)
    await screen.findByText(/couldn’t load your chat/)
    expect(screen.queryByRole('region', { name: 'Structured intake summary' })).toBeNull()
  })

  it('keeps intake controls and payloads out of patient chat', async () => {
    chatApi(() => Response.json({ ...initialChat, intake: intakeFixture() }))
    await openChat()
    await screen.findByText(/couldn’t load your chat/)
    expect(screen.queryByRole('region', { name: 'Synthetic symptom intake' })).toBeNull()
  })
})

describe('temporary report attachment', () => {
  function reportApi(forged = false, processing = false) {
    let deleted = false
    api((path, options) => {
      if (path === '/auth/session') return Response.json(session('doctor', 'aal2'))
      if (path === '/chat') return Response.json(initialChat)
      if (path === '/documents') {
        expect(new Headers(options.headers).get('X-EzCare-Synthetic')).toBe('true')
        expect(new Headers(options.headers).get('X-Document-ID')).toBeTruthy()
        return Response.json({ id: reportFixture.document_id, expires_at: Math.floor(Date.now()/1000)+120, state: processing ? 'processing' : 'ready', message: processing ? 'Extracting locally.' : 'Local extraction complete.', screening: 'synthetic_allowlist_only' }, { status: 202 })
      }
      if (path.startsWith('/documents/')) {
        expect(options.method).toBe('DELETE'); deleted = true
        return new Response(null, { status: 204 })
      }
      if (path === '/chat/messages') {
        const value = structuredClone(reportFixture)
        value.expires_at = Math.floor(Date.now()/1000)+120
        if (forged) value.findings[0]!.value!.text = 'invented'
        const body = JSON.parse(String(options.body)) as ChatMessage
        expect(body.document_id).toBe(reportFixture.document_id)
        return completedChat(body, { kind: 'report', message: value.message, report: value as never })
      }
      throw new Error(`Unexpected document route ${path}`)
    })
    return () => deleted
  }

  async function attachReport() {
    fireEvent.click(screen.getByRole('checkbox', { name: /This is synthetic data/ }))
    fireEvent.change(screen.getByLabelText('Document attachment'), { target: { files: [new File(['synthetic fixture'], 'synthetic-report.pdf', { type: 'application/pdf' })] } })
    fireEvent.click(screen.getByRole('button', { name: 'Upload and extract' }))
    await screen.findByText(/Attachment ready/)
  }

  it('uploads only with attestation and displays literal fields, uncertainty and citations in chat', async () => {
    reportApi()
    await openStaffChat()
    expect((screen.getByRole('button', { name: 'Upload and extract' }) as HTMLButtonElement).disabled).toBe(true)
    await attachReport()
    submitChat('Review synthetic report')
    await screen.findByRole('region', { name: 'Medical report understanding' })
    expect(screen.getByRole('table')).toBeTruthy()
    expect(screen.getByRole('rowheader', { name: 'DemoMarkerA' })).toBeTruthy()
    expect(screen.getByRole('cell', { name: '8.2' })).toBeTruthy()
    expect(screen.getByRole('cell', { name: '?' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Source [1]' })).toBeTruthy()
    expect(screen.getByText(/Original extracted text/)).toBeTruthy()
    expect(localStorage.length).toBe(0)
  })

  it('deletes the temporary attachment and reloads history without report content', async () => {
    const deleted = reportApi()
    await openStaffChat(); await attachReport(); submitChat('Review synthetic report')
    await screen.findByRole('table')
    fireEvent.click(screen.getByRole('button', { name: 'Delete temporary document' }))
    await waitFor(() => expect(deleted()).toBe(true))
    await waitFor(() => expect(screen.queryByRole('table')).toBeNull())
    expect(screen.queryByText('DemoMarkerA')).toBeNull()
  })

  it('rejects modified extraction values before displaying the report', async () => {
    reportApi(true)
    await openStaffChat(); await attachReport(); submitChat('Review synthetic report')
    await screen.findByRole('button', { name: 'Retry message' })
    expect(screen.queryByRole('table')).toBeNull()
  })

  it('cancels local extraction and deletes its temporary upload', async () => {
    const deleted = reportApi(false, true)
    await openStaffChat()
    fireEvent.click(screen.getByRole('checkbox', { name: /This is synthetic data/ }))
    fireEvent.change(screen.getByLabelText('Document attachment'), { target: { files: [new File(['synthetic'], 'scan.png', { type: 'image/png' })] } })
    fireEvent.click(screen.getByRole('button', { name: 'Upload and extract' }))
    await screen.findByLabelText('Local extraction progress')
    fireEvent.click(screen.getByRole('button', { name: 'Cancel extraction' }))
    await waitFor(() => expect(deleted()).toBe(true))
    await waitFor(() => expect(screen.queryByLabelText('Local extraction progress')).toBeNull())
  })
})

describe('medication and prescription chat', () => {
  function medicationApi(value: unknown) {
    api((path, options) => {
      if (path === '/auth/session') return Response.json(session('doctor', 'aal2'))
      if (path === '/chat') return Response.json(initialChat)
      if (path === '/chat/messages') return completedChat(JSON.parse(String(options.body)), {
        kind: 'medication', message: 'Private fictional medication research.', medication: value as never,
      })
      throw new Error(`Unexpected medication route ${path}`)
    })
  }

  it('shows ambiguous labels and requires an explicit user-confirmed label', async () => {
    medicationApi(medicationFixture.ambiguous)
    await openStaffChat()
    submitChat('Explain DEMO-Luma')
    await screen.findByRole('heading', { name: 'Confirm medicine identity' })
    expect(screen.getByText(/Suggestions are not confirmed identities/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Use label DEMO-Luma 10 mg tablet' }))
    expect((screen.getByRole('textbox', { name: 'Your message' }) as HTMLTextAreaElement).value).toBe('DEMO-Luma 10 mg tablet')
    expect(screen.queryByRole('region', { name: 'Grounded medical response' })).toBeNull()
  })

  it('renders a fictional medication identity and its source-attributed education', async () => {
    medicationApi(medicationFixture.resolved)
    await openStaffChat()
    submitChat('Explain DEMO-Luma 10 mg tablet')
    await screen.findByRole('region', { name: 'Medication research response' })
    expect(screen.getByText('Fictional medicine fixture — not a real medicine')).toBeTruthy()
    expect(screen.getAllByText('fictionalin-a')).toHaveLength(2)
    expect(screen.getByRole('heading', { name: 'Source-attributed general education' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Source [1]' })).toBeTruthy()
  })

  it('keeps written prescription fields and unexpanded abbreviations separate from explanations', async () => {
    medicationApi(medicationFixture.prescription)
    await openStaffChat()
    submitChat('SYNTHETIC RX: Tab DEMO-Luma 10 mg 1 tablet BD for 3 days Qty: 6 tablets')
    await screen.findByRole('heading', { name: 'Synthetic prescription: extracted text only' })
    expect(screen.getByText('Written abbreviation')).toBeTruthy()
    expect(screen.getByText('BD')).toBeTruthy()
    expect(screen.getByText('Written dispense quantity')).toBeTruthy()
    expect(screen.getByText('6 tablets')).toBeTruthy()
    expect(screen.getByText(/Abbreviations are copied only/)).toBeTruthy()
    expect(screen.queryByRole('region', { name: 'Grounded medical response' })).toBeNull()
    expect(screen.queryByText('twice daily')).toBeNull()
  })

  it.each(['source_scope', 'identity', 'clinical_flag', 'prescription_text'])('rejects tampered %s before release', async defect => {
    const data = structuredClone(medicationFixture)
    let value: unknown = data.resolved
    if (defect === 'source_scope') data.resolved.education!.citations[0]!.citation.span.document = 'unrelated:drug'
    if (defect === 'identity') data.resolved.resolution!.selected!.strength = '99 mg'
    if (defect === 'clinical_flag') data.resolved.clinical_use_enabled = true
    if (defect === 'prescription_text') {
      data.prescription.prescription!.lines[0]!.extracts[0]!.text = 'invented'
      value = data.prescription
    }
    medicationApi(value)
    await openStaffChat()
    submitChat('Explain DEMO-Luma 10 mg tablet')
    await screen.findByRole('button', { name: 'Retry message' })
    expect(screen.queryByRole('region', { name: 'Medication research response' })).toBeNull()
  })
})

describe('private knowledge chat', () => {
  function staffApi(makeKnowledge = () => structuredClone(medicalFixture)) {
    api((path, options) => {
      if (path === '/auth/session') return Response.json(session('doctor', 'aal2'))
      if (path === '/chat') return Response.json(initialChat)
      if (path === '/chat/messages') return completedChat(JSON.parse(String(options.body)), {
        kind: 'medical_knowledge', message: 'Source-attributed experimental evidence.', knowledge: makeKnowledge() as never,
      })
      throw new Error(`Unexpected route ${path}`)
    })
  }

  it('attaches a staff session and renders source-bound extracts, citations and qualifications', async () => {
    staffApi()
    await openStaffChat()
    submitChat('What is asthma?')
    expect(await screen.findByRole('region', { name: 'Grounded medical response' })).toBeTruthy()
    expect(screen.getByText('Candidate evidence · Not clinically validated')).toBeTruthy()
    const citation = screen.getByRole('link', { name: 'Source [1]' })
    expect(citation.getAttribute('href')).toContain('#source-')
    const source = screen.getByRole('link', { name: 'EzCare fictional fixture' })
    expect(source.getAttribute('href')).toBe('https://example.test/fictional-asthma-fixture')
    expect(source.getAttribute('rel')).toBe('noopener noreferrer')
    expect(screen.getByText('Required source context and qualifications')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Uncertainty' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Limitations' })).toBeTruthy()
    expect(screen.getAllByText(/fictional adult group, not children/).length).toBe(2)
    expect(window.localStorage.length).toBe(0)
  })

  it.each(['fabricated', 'javascript', 'patient_delivery', 'missing_context'])('rejects invalid %s medical responses before display', async defect => {
    staffApi(() => {
      const value = structuredClone(medicalFixture)
      if (defect === 'fabricated') value.answer!.statements[0]!.citation_id = 'invented'
      if (defect === 'javascript') value.citations[0]!.citation.url = 'javascript:alert(1)'
      if (defect === 'patient_delivery') value.patient_delivery_enabled = true
      if (defect === 'missing_context') value.answer!.statements[0]!.required_context = []
      return value
    })
    await openStaffChat()
    submitChat('What is asthma?')
    await screen.findByRole('button', { name: 'Retry message' })
    expect(screen.queryByRole('region', { name: 'Grounded medical response' })).toBeNull()
    expect(screen.queryByText(/SYNTHETIC FIXTURE:/)).toBeNull()
  })

  it.each(['abstained', 'unavailable', 'timeout'])('displays %s without invented evidence', async status => {
    staffApi(() => ({ ...structuredClone(medicalFixture), status, answer: null, citations: [], evidence_availability: 'insufficient' }) as never)
    await openStaffChat()
    submitChat('What is asthma?')
    await screen.findByRole('region', { name: 'Grounded medical response' })
    expect(screen.getByText(`Request ${status} · Evidence insufficient`)).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Sources' })).toBeNull()
    if (status !== 'abstained') expect(screen.getByRole('button', { name: 'Retry question' })).toBeTruthy()
  })
})

function session(role = 'patient', aal = 'aal1', expiresIn = 600) {
  return {
    access_token: 'synthetic-bearer', expires_at: Math.floor(Date.now() / 1000) + expiresIn,
    account: { account_id: 'synthetic-account', role, status: 'active', assurance_level: aal },
  }
}

type MockRoute = (path: string, options: RequestInit) => Response | Promise<Response>
function api(route: MockRoute) {
  fetchHealth.mockImplementation(async (input, options = {}) => {
    const path = new URL(input.toString()).pathname.replace('/api/v1', '')
    if (path === '/health') return healthyResponse()
    if (path === '/safety/emergency') return Response.json({ urgent: false, message: null, signals: [], clinical_use_enabled: false })
    return route(path, options)
  })
}

async function enterCode(code = '246810') {
  fireEvent.change(screen.getByLabelText('Six-digit sign-in code'), { target: { value: code } })
  fireEvent.click(screen.getByRole('button', { name: 'Verify and sign in' }))
}

async function requestCode() {
  fireEvent.click(screen.getByRole('link', { name: 'Get started' }))
  fireEvent.change(screen.getByLabelText('Test email address'), { target: { value: 'patient@example.test' } })
  fireEvent.click(screen.getByRole('button', { name: 'Send sign-in code' }))
  await screen.findByRole('heading', { name: 'Enter your code' })
}

describe('application journeys', () => {
  it('requests and verifies a code, onboards a patient and opens the profile from the dashboard', async () => {
    api((path, options) => {
      if (path === '/auth/otp') {
        expect(JSON.parse(String(options.body))).toEqual({ email: 'patient@example.test' })
        return new Response(null, { status: 202 })
      }
      if (path === '/auth/verify') {
        expect(JSON.parse(String(options.body))).toEqual({ email: 'patient@example.test', code: '024681' })
        return Response.json(session())
      }
      if (path === '/patient/profile') {
        expect(new Headers(options.headers).get('Authorization')).toBe('Bearer synthetic-bearer')
        if (options.method === 'GET') return Response.json(null)
        expect(options.method).toBe('PUT')
        expect(JSON.parse(String(options.body))).toEqual({
          display_name: profile.display_name, date_of_birth: profile.date_of_birth, preferred_language: 'en',
        })
        return Response.json(profile)
      }
      throw new Error(`Unexpected request ${path}`)
    })
    render(<App />)
    await requestCode()
    expect(window.location.pathname).toBe('/verify')
    expect(window.location.href).not.toContain('patient@example.test')
    expect(document.activeElement?.id).toBe('main')
    await enterCode('024681')
    await screen.findByRole('heading', { name: 'Set up your demo profile' })
    expect(screen.queryByRole('link', { name: 'My consent' })).toBeNull()
    fireEvent.change(screen.getByLabelText('Display name'), { target: { value: profile.display_name } })
    fireEvent.change(screen.getByLabelText('Date of birth'), { target: { value: profile.date_of_birth } })
    fireEvent.click(screen.getByRole('button', { name: 'Save profile and continue' }))
    await screen.findByRole('heading', { name: 'Welcome, Demo Reader' })
    fireEvent.click(screen.getByRole('link', { name: 'Open my profile' }))
    expect(screen.getByRole('link', { name: 'My profile' }).getAttribute('aria-current')).toBe('page')
    expect((screen.getByLabelText('Display name') as HTMLInputElement).value).toBe(profile.display_name)
    expect(screen.getByText('Sandbox mode')).toBeTruthy()
    expect(localStorage.length + sessionStorage.length).toBe(0)
    expect(document.cookie).toBe('')
  })

  it('shows sanitized OTP and resend feedback', async () => {
    api((path) => path === '/auth/otp' ? new Response(null, { status: 202 })
      : Response.json({ detail: 'secret-upstream-status' }, { status: 401 }))
    render(<App />)
    await requestCode()
    await enterCode()
    expect((await screen.findByRole('alert')).textContent).toMatch(/code is invalid or has expired/)
    expect(screen.queryByText('secret-upstream-status')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Request a new code' }))
    expect(await screen.findByText(/Code requested/)).toBeTruthy()
    fireEvent.click(screen.getByRole('link', { name: 'Change email' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeTruthy()
  })

  it.each(['doctor', 'admin'])('shows the %s shell only for an assured fixture and blocks patient navigation', async (role) => {
    api((path) => {
      if (path === '/auth/otp') return new Response(null, { status: 202 })
      if (path === '/auth/verify') return Response.json(session(role, 'aal2'))
      throw new Error(`Unexpected request ${path}`)
    })
    render(<App />)
    await requestCode()
    await enterCode()
    const label = role === 'doctor' ? 'Doctor' : 'Admin'
    await screen.findByRole('heading', { name: `${label} dashboard` })
    expect(screen.getByRole('navigation', { name: `${label} navigation` })).toBeTruthy()
    expect(screen.queryByRole('link', { name: 'My profile' })).toBeNull()
    act(() => {
      window.history.pushState(null, '', '/consent')
      window.dispatchEvent(new PopStateEvent('popstate'))
    })
    expect(screen.getByRole('heading', { name: `${label} dashboard` })).toBeTruthy()
    expect(window.location.pathname).toBe('/workspace')
    expect(fetchHealth.mock.calls.some(([input]) => input.toString().includes('/patient/'))).toBe(false)
  })

  it('rejects a privileged fixture without second-factor assurance', async () => {
    api((path) => path === '/auth/otp' ? new Response(null, { status: 202 }) : Response.json(session('admin', 'aal1')))
    render(<App />)
    await requestCode()
    await enterCode()
    expect((await screen.findByRole('alert')).textContent).toMatch(/cannot open the workspace/)
    expect(screen.queryByRole('heading', { name: 'Admin dashboard' })).toBeNull()
  })

  it.each(['/workspace', '/profile', '/consent', '/verify', '/chat'])('opens %s signed out after a reload or direct visit', (path) => {
    api(() => { throw new Error('Guarded routes must only check health when signed out') })
    window.history.replaceState(null, '', path)
    render(<App />)
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(window.location.pathname).toBe('/sign-in')
    expect(fetchHealth).toHaveBeenCalledTimes(1)
  })

  it('expires a session in memory without attempting a refresh', async () => {
    vi.useFakeTimers({ toFake: ['Date', 'setTimeout', 'clearTimeout'] })
    api((path) => path === '/auth/otp' ? new Response(null, { status: 202 })
      : path === '/auth/verify' ? Response.json(session('patient', 'aal1', 3)) : Response.json(profile))
    render(<App />)
    fireEvent.click(screen.getByRole('link', { name: 'Get started' }))
    fireEvent.change(screen.getByLabelText('Test email address'), { target: { value: 'patient@example.test' } })
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Send sign-in code' })))
    await act(async () => enterCode())
    expect(screen.getByRole('heading', { name: 'Welcome, Demo Reader' })).toBeTruthy()
    const beforeExpiry = fetchHealth.mock.calls.length
    await act(async () => vi.advanceTimersByTimeAsync(3_000))
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(screen.getByText(/Your session expired/)).toBeTruthy()
    expect(fetchHealth).toHaveBeenCalledTimes(beforeExpiry)
  })

  it.each([204, 503])('clears private state at sign out even if Auth returns %s', async (status) => {
    let finish: (response: Response) => void = () => { throw new Error('Logout request did not start') }
    api((path, options) => {
      if (path === '/auth/otp') return new Response(null, { status: 202 })
      if (path === '/auth/verify') return Response.json(session())
      if (path === '/patient/profile') return Response.json(profile)
      expect(path).toBe('/auth/logout')
      expect(new Headers(options.headers).get('Authorization')).toBe('Bearer synthetic-bearer')
      return new Promise<Response>((resolve) => { finish = resolve })
    })
    render(<App />)
    await requestCode()
    await enterCode()
    await screen.findByRole('heading', { name: 'Welcome, Demo Reader' })
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeTruthy()
    expect(screen.queryByText(/Demo Reader/)).toBeNull()
    finish(new Response(null, { status }))
    expect(await screen.findByText(status === 204 ? 'You’re signed out.' : /could not confirm session removal/)).toBeTruthy()
  })

  it('ends the browser session when a protected request is denied', async () => {
    api((path) => path === '/auth/otp' ? new Response(null, { status: 202 })
      : path === '/auth/verify' ? Response.json(session()) : Response.json({}, { status: 403 }))
    render(<App />)
    await requestCode()
    await enterCode()
    expect(await screen.findByText(/session can no longer access this workspace/)).toBeTruthy()
    expect(screen.queryByRole('navigation', { name: 'Patient navigation' })).toBeNull()
  })

  it('retries the same consent ID after an uncertain outcome and reloads after a conflict', async () => {
    const changes: Array<{ operation_id: string; expected_revision: string; notice_version: string }> = []
    let historyReads = 0
    const event = { id: '9007199254740993', action: 'grant', notice_version: 'v1', occurred_at: '2026-12-09T10:00:00Z' }
    api((path, options) => {
      if (path === '/auth/otp') return new Response(null, { status: 202 })
      if (path === '/auth/verify') return Response.json(session())
      if (path === '/patient/profile') return Response.json(profile)
      if (path.endsWith('/history')) {
        const granted = historyReads++ > 0
        return Response.json({ state: { granted, revision: granted ? '1' : '0', current_notice_version: 'v1', latest_event: granted ? event : null }, history: granted ? [event] : [] })
      }
      changes.push(JSON.parse(String(options.body)))
      if (changes.length === 1) throw new Error('Connection dropped')
      if (path.endsWith('/revoke')) return Response.json({}, { status: 409 })
      return Response.json({ state: { granted: true } })
    })
    render(<App />)
    await requestCode()
    await enterCode()
    const consentLink = await screen.findByRole('link', { name: 'Manage my consent' })
    fireEvent.click(consentLink)
    fireEvent.click(await screen.findByRole('button', { name: 'Allow demo record storage and access' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Retry same choice' }))
    expect(await screen.findByText('Consent given')).toBeTruthy()
    expect(changes[1]).toEqual(changes[0])
    expect(changes[0]?.expected_revision).toBe('0')
    fireEvent.click(screen.getByRole('button', { name: 'Withdraw consent' }))
    expect(await screen.findByText(/Review the current status/)).toBeTruthy()
    expect(await screen.findByRole('button', { name: 'Withdraw consent' })).toBeTruthy()
    expect(changes[2]?.expected_revision).toBe('1')
    expect(changes[2]?.operation_id).not.toBe(changes[1]?.operation_id)
    expect(changes).toHaveLength(3)
  })
})
