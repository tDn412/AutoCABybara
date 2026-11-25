/*
 * Typed client of the app API. Types come from src/api/schema.d.ts, generated from
 * openapi.json by `make openapi` (never edit it by hand). Paths start at /api/v1; the base
 * URL is the app base (import.meta.env.BASE_URL: '/' locally, '/a/<id>/' on the platform).
 */
import createClient from 'openapi-fetch'

import { ApiError, isProblem } from './problem'
import type { components, paths } from './schema'

export { ApiError, fieldErrors, problemText, type Problem } from './problem'

export type Schemas = components['schemas']
export type Me = Schemas['MeOut']
export type Note = Schemas['NoteOut']
/** GET /notes/{id}: the note plus `can_edit` (null when OpenFGA did not answer). */
export type NoteDetail = Schemas['NoteDetailOut']
export type NotePage = Schemas['NotePage']
export type NoteStats = Schemas['NoteStats']

/** Health of a data source, shown by components/common/SourceError.vue. */
export interface SourceStatus {
  name: string
  state: 'ok' | 'stale' | 'unavailable'
  checked_at: string
  detail?: string | null
}

// Absolute base (same origin): Request() outside a browser refuses relative URLs.
const baseUrl = new URL(import.meta.env.BASE_URL, window.location.origin).href.replace(/\/$/, '')

export const api = createClient<paths>({
  baseUrl,
  headers: { Accept: 'application/json' },
  // Looked up per call so tests can stub globalThis.fetch.
  fetch: (request: Request) => globalThis.fetch(request),
})

/*
 * The backend rejects mutating requests that are not application/json (CSRF guard).
 * openapi-fetch only sets the type when a body is sent, so a body-less DELETE gets it here.
 */
api.use({
  onRequest({ request }) {
    if (!['GET', 'HEAD', 'OPTIONS'].includes(request.method) && !request.headers.has('Content-Type')) {
      request.headers.set('Content-Type', 'application/json')
    }
    return request
  },
})

/** Data of an openapi-fetch result, or throw ApiError with the problem+json body. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.response.ok) return result.data as T
  throw new ApiError(result.response.status, isProblem(result.error) ? result.error : undefined)
}
