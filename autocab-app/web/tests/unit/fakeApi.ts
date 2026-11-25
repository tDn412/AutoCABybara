// A fake backend for component tests: answers /api/v1/* from in-memory state, so pages run
// their real client, vue-query and router code without a server.
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { flushPromises, mount } from '@vue/test-utils'
import { vi } from 'vitest'
import type { Component } from 'vue'
import { createMemoryHistory } from 'vue-router'

import { makeRouter } from '@/router'

export type Handler = (request: Request, url: URL) => Response | Promise<Response> | undefined

export function json(body: unknown, status = 200): Response {
  const type = status >= 400 ? 'application/problem+json' : 'application/json'
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': type } })
}

const OPENFGA_OK = [{ name: 'openfga', state: 'ok', checked_at: '2026-11-02T10:00:00+07:00', detail: null }]

// can_write comes from OpenFGA (writer on the app), not from the groups.
export const ME_WRITER = { username: 'an', groups: ['aiops-users', 'team-aiops'], can_write: true, sources: OPENFGA_OK }
export const ME_READER = { username: 'binh', groups: ['aiops-users'], can_write: false, sources: OPENFGA_OK }
// OpenFGA did not answer: can_write is null and the source is reported.
export const ME_AUTHZ_DOWN = {
  username: 'an',
  groups: ['aiops-users', 'team-aiops'],
  can_write: null,
  sources: [{ name: 'openfga', state: 'unavailable', checked_at: '2026-11-02T10:00:00+07:00', detail: null }],
}

export function note(i: number) {
  return {
    note_id: `n${i}`,
    title: `Ghi chú số ${i}`,
    body: 'Nội dung có dấu tiếng Việt',
    created_by: 'an',
    created_at: '2026-10-28T03:00:00Z',
    updated_at: '2026-10-28T03:15:00Z',
  }
}

/** GET /notes/{id}: the note plus can_edit (OpenFGA on note:<id>; null = did not answer). */
export function noteDetail(i: number, canEdit: boolean | null = true) {
  return { ...note(i), can_edit: canEdit }
}

/** Stubs fetch; `handler` answers first, then /api/v1/me, then a 404 problem. */
export function installFakeApi(handler: Handler, me: unknown = ME_WRITER) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const request = input instanceof Request ? input : new Request(String(input))
    const url = new URL(request.url)
    const answer = await handler(request, url)
    if (answer) return answer
    if (url.pathname === '/api/v1/me') return json(me)
    return json({ type: 'urn:aiops:problem:not-found', title: 'Không tìm thấy', status: 404 }, 404)
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

export async function mountAt(root: Component, path: string) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = makeRouter(createMemoryHistory('/'))
  await router.push(path)
  const wrapper = mount(root, {
    global: { plugins: [[VueQueryPlugin, { queryClient }], router] },
    attachTo: document.body,
  })
  await router.isReady()
  await flushPromises()
  await flushPromises()
  return { wrapper, router, queryClient }
}
