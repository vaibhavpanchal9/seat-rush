// Asking the service once. The rules when to ask are in board.ts and buyer.ts.

export type Evening = { id: number; title: string; starts_at: string; free_seats: number }
export type Seat = { id: number; row: string; number: number; state: 'free' | 'held' | 'booked' }

export type Answer<T> =
  | { kind: 'good'; data: T }
  // Nobody answered, or only the host of the service did (502). Then the service is asleep.
  | { kind: 'silent' }
  | Refusal

// The service answered with an error: its status, its fixed code word, its sentence for people, how
// long to wait, the fields that are wrong, and the seats of an order that are taken.
export type Refusal = {
  kind: 'error'
  status: number
  code: string
  sentence: string
  seconds: number
  fields: string[]
  taken: number[]
}

export type Request = {
  method?: 'POST' | 'PUT' | 'DELETE'
  body?: object
  token?: string
  key?: string // the Idempotency-Key
}

export const UNKNOWN = 'Something went wrong.'

// Why there was no answer. The browser knows if this device has no connection at all.
export const isOffline = () => !navigator.onLine
export const silence = () =>
  isOffline() ? 'This device is offline.' : 'The service does not answer.'

export async function ask<T>(
  path: string,
  stop: AbortSignal,
  request: Request = {},
): Promise<Answer<T>> {
  const { method = 'GET', body: sent, token, key } = request
  const headers: Record<string, string> = {}
  if (sent) headers['Content-Type'] = 'application/json'
  if (token) headers['Authorization'] = `Bearer ${token}`
  if (key) headers['Idempotency-Key'] = key
  try {
    const answer = await fetch(import.meta.env.VITE_SERVICE + path, {
      method,
      headers,
      body: sent ? JSON.stringify(sent) : null,
      signal: stop,
    })
    if (answer.status === 204) return { kind: 'good', data: undefined as T } // it has no text
    const body: unknown = await answer.json().catch(() => null)
    if (answer.ok && body !== null) return { kind: 'good', data: body as T }
    if (typeof body === 'object' && body !== null && 'detail' in body) {
      return {
        kind: 'error',
        status: answer.status,
        code: 'code' in body ? String(body.code) : '',
        sentence: typeof body.detail === 'string' ? body.detail : UNKNOWN,
        seconds: Number(answer.headers.get('Retry-After')) || 0,
        fields: 'fields' in body ? names(body.fields) : [],
        taken: 'seat_ids' in body && Array.isArray(body.seat_ids) ? body.seat_ids : [],
      }
    }
    // An error without our shape does not come from our service.
    if (answer.status >= 502 && answer.status <= 504) return { kind: 'silent' }
    const nothing = { code: '', sentence: UNKNOWN, seconds: 0, fields: [], taken: [] }
    return { kind: 'error', status: answer.status, ...nothing }
  } catch {
    return { kind: 'silent' }
  }
}

const names = (fields: unknown) =>
  Array.isArray(fields) ? fields.map((one: { field?: unknown }) => String(one.field)) : []
