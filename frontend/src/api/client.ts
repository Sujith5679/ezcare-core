const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000'

function endpoint(path: string) {
  const base = new URL(import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API_BASE_URL)
  if (!['http:', 'https:'].includes(base.protocol) ||
      !['127.0.0.1', 'localhost', '[::1]'].includes(base.hostname) ||
      base.username || base.password || base.pathname !== '/' || base.search || base.hash) {
    throw new Error('The API must use a local loopback origin.')
  }
  return new URL(`/api/v1${path}`, base.origin)
}

export async function checkBackendHealth(signal: AbortSignal): Promise<void> {
  const response = await fetch(endpoint('/health'), {
    cache: 'no-store',
    credentials: 'omit',
    redirect: 'error',
    signal: AbortSignal.any([signal, AbortSignal.timeout(5_000)]),
  })

  if (!response.ok) {
    throw new Error('Backend unavailable.')
  }

  const health: unknown = await response.json()
  if (
    typeof health !== 'object' ||
    health === null ||
    !('status' in health) ||
    health.status !== 'ok' ||
    !('mode' in health) ||
    health.mode !== 'sandbox'
  ) {
    throw new Error('Unexpected health response.')
  }
}

export type Role = 'patient' | 'doctor' | 'admin'
export type Account = {
  account_id: string
  role: Role
  status: 'active'
  assurance_level: 'aal1' | 'aal2'
}
export type Session = { access_token: string; expires_at: number; account: Account }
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

export class ApiError extends Error {
  constructor(readonly status: number) {
    super('The local API could not complete the request.')
  }
}

export type SessionDenied = (message: string) => void

export function sessionDenied(error: unknown, end: SessionDenied) {
  if (!(error instanceof ApiError)) return false
  if (error.status === 401) end('Your session expired. Sign in again to continue.')
  else if (error.status === 403) end('Your session can no longer access this workspace. Sign in again.')
  else return false
  return true
}

type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT'
  signal?: AbortSignal
  body?: object
  session?: Session
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', signal, body, session } = options
  const timeout = AbortSignal.timeout(20_000)
  const headers = new Headers({ Accept: 'application/json' })
  if (body) headers.set('Content-Type', 'application/json')
  if (session) headers.set('Authorization', `Bearer ${session.access_token}`)
  let response: Response
  try {
    response = await fetch(endpoint(path), {
      method, headers, body: body ? JSON.stringify(body) : undefined,
      signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      cache: 'no-store', credentials: 'omit', redirect: 'error', referrerPolicy: 'no-referrer',
    })
  } catch {
    throw new ApiError(0)
  }
  if (!response.ok) throw new ApiError(response.status)
  if (response.status === 202 || response.status === 204) return undefined as T
  try {
    return await response.json() as T
  } catch {
    throw new ApiError(502)
  }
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

export type ChatReply = {
  kind: 'application_help' | 'capability_unavailable' | 'unsupported' | 'emergency'
  message: string
}
export type ChatTurn = { turn_id: string; revision: number; message: string; reply: ChatReply }
export type ChatHistory = { conversation_id: string; revision: number; turns: ChatTurn[] }
export type ChatMessage = { conversation_id: string; turn_id: string; revision: number; message: string }

async function chatRequest(path: string, options: RequestOptions): Promise<ChatHistory> {
  const history = await request<ChatHistory>(path, options)
  if (!history || typeof history.conversation_id !== 'string' || !Number.isSafeInteger(history.revision) ||
      history.revision < 0 || !Array.isArray(history.turns) || history.turns.length > 8 ||
      !history.turns.every(turn => turn && typeof turn.turn_id === 'string' &&
        typeof turn.message === 'string' && turn.reply && typeof turn.reply.message === 'string' &&
        ['application_help', 'capability_unavailable', 'unsupported', 'emergency'].includes(turn.reply.kind))) {
    throw new ApiError(502)
  }
  return history
}

export const getChat = (session: Session, signal: AbortSignal) =>
  chatRequest('/chat', { session, signal })

export const sendChat = (session: Session, body: ChatMessage, signal: AbortSignal) =>
  chatRequest('/chat/messages', { method: 'POST', session, body, signal })

export const resetChat = (session: Session, conversation_id: string, signal: AbortSignal) =>
  chatRequest('/chat/reset', { method: 'POST', session, body: { conversation_id }, signal })
