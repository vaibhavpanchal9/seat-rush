// Asking the service once. The rules when to ask are in board.ts.

export type Evening = { id: number; title: string; starts_at: string; free_seats: number }
export type Seat = { id: number; row: string; number: number; state: 'free' | 'held' | 'booked' }

export type Answer<T> =
  | { kind: 'good'; data: T }
  // Nobody answered, or only the host of the service did (502). Then the service is asleep.
  | { kind: 'silent' }
  // The service answered with an error: its sentence for people, and how long to wait.
  | { kind: 'error'; sentence: string; seconds: number }

const UNKNOWN = 'Something went wrong. The page asks again.'

export async function ask<T>(path: string, stop: AbortSignal): Promise<Answer<T>> {
  try {
    const answer = await fetch(import.meta.env.VITE_SERVICE + path, { signal: stop })
    const body: unknown = await answer.json().catch(() => null)
    if (answer.ok && body !== null) return { kind: 'good', data: body as T }
    if (typeof body === 'object' && body !== null && 'detail' in body) {
      return {
        kind: 'error',
        sentence: typeof body.detail === 'string' ? body.detail : UNKNOWN,
        seconds: Number(answer.headers.get('Retry-After')) || 0,
      }
    }
    // An error without our shape does not come from our service.
    if (answer.status >= 502 && answer.status <= 504) return { kind: 'silent' }
    return { kind: 'error', sentence: UNKNOWN, seconds: 0 }
  } catch {
    return { kind: 'silent' }
  }
}
