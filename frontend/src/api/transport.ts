import type { Session } from './session'
const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000'

export function endpoint(path: string) {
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

export type RequestOptions = {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
  signal?: AbortSignal
  body?: object
  session?: Session
  timeoutMs?: number
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', signal, body, session } = options
  const timeout = AbortSignal.timeout(options.timeoutMs ?? 20_000)
  const headers = new Headers({ Accept: 'application/json' })
  if (body) headers.set('Content-Type', 'application/json')
  if (session) headers.set('Authorization', `Bearer ${session.access_token}`)
  if (session?.family_context) headers.set('X-EzCare-Profile-Context', session.family_context)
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

