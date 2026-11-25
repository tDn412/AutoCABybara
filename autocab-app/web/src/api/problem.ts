/*
 * Errors of the API are application/problem+json:
 *   {type: "urn:aiops:problem:<slug>", title, status, detail?, instance?, errors?: [{loc, msg}]}
 * errors[] comes with 422; loc is the path of the bad value (FastAPI: ["body", "title"],
 * Django: ["title"]).
 */
import { sourceLabel } from '@/lib/sources'

import type { components } from './schema'

export type Problem = components['schemas']['ProblemBody']
type ProblemItem = { loc: (string | number)[]; msg: string }

export function isProblem(value: unknown): value is Problem {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return typeof v.type === 'string' && typeof v.title === 'string' && typeof v.status === 'number'
}

/** An HTTP error of the API, with its problem body when there is one. */
export class ApiError extends Error {
  readonly status: number
  readonly problem: Problem | undefined

  constructor(status: number, problem: Problem | undefined) {
    super(problem?.title ?? `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.problem = problem
  }

  /** "not-found" for urn:aiops:problem:not-found; null without a problem. */
  get slug(): string | null {
    const type = this.problem?.type
    return type ? (type.split(':').pop() ?? null) : null
  }
}

/**
 * One sentence for people: "<source> không trả lời" for a 503 source-unavailable (the same
 * words as SourceError), else detail, else title, else the HTTP status.
 */
export function problemText(error: unknown): string {
  if (error instanceof ApiError) {
    const source = error.problem?.source
    if (error.slug === 'source-unavailable' && source) return `${sourceLabel(source)} không trả lời, thử lại sau`
    return error.problem?.detail || error.problem?.title || `Máy chủ trả lỗi HTTP ${error.status}`
  }
  if (error instanceof TypeError) return 'Không kết nối được máy chủ'
  return 'Có lỗi không xác định'
}

function isItem(value: unknown): value is ProblemItem {
  if (typeof value !== 'object' || value === null) return false
  const v = value as Record<string, unknown>
  return Array.isArray(v.loc) && typeof v.msg === 'string'
}

// FastAPI starts loc with where the value was read; Django does not.
const LOCATIONS = new Set(['body', 'query', 'path', 'header', 'cookie'])

/**
 * 422 messages by form field. The field is the first element of `loc` after an optional
 * FastAPI location ("body", "query"...), when it is one of `fields`; the first message of a
 * field wins. Other messages go to `other`.
 *
 * A one-element loc is read as a field name (Django: ["body"] is the field "body"), so a
 * FastAPI error on the whole request body (loc ["body"]) lands on a field named "body".
 * The form always sends a JSON object, so that error does not happen from the UI.
 */
export function fieldErrors(problem: Problem | undefined, fields: readonly string[]) {
  const out: { fields: Record<string, string>; other: string[] } = { fields: {}, other: [] }
  for (const item of problem?.errors ?? []) {
    if (!isItem(item)) {
      const msg = (item as { msg?: unknown } | null)?.msg
      if (typeof msg === 'string') out.other.push(msg)
      continue
    }
    const head = item.loc.length > 1 && LOCATIONS.has(String(item.loc[0])) ? item.loc[1] : item.loc[0]
    const field = typeof head === 'string' && fields.includes(head) ? head : null
    if (field === null) out.other.push(item.msg)
    else if (!(field in out.fields)) out.fields[field] = item.msg
  }
  return out
}
