// Detail, form and dashboard pages against the fake backend.
import { flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '@/App.vue'

import { notesKeys } from '@/pages/notes/notes'

import { installFakeApi, json, ME_AUTHZ_DOWN, ME_READER, ME_WRITER, mountAt, noteDetail } from './fakeApi'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

const notFound = { type: 'urn:aiops:problem:not-found', title: 'Không tìm thấy', status: 404 }
const serverError = { type: 'urn:aiops:problem:internal', title: 'Lỗi máy chủ', status: 500 }

function noteRoutes(url: URL, request: Request): Response | undefined {
  const match = /^\/api\/v1\/notes\/(n\d+)$/.exec(url.pathname)
  if (!match || request.method !== 'GET') return undefined
  return json(noteDetail(Number(match[1]?.slice(1))))
}

function inputValue(testId: string): string {
  return document.querySelector<HTMLInputElement | HTMLTextAreaElement>(`[data-testid="${testId}"]`)?.value ?? ''
}

describe('NoteDetailPage', () => {
  it('shows a not-found state on 404', async () => {
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/zzz' ? json(notFound, 404) : undefined))
    const { wrapper } = await mountAt(App, '/notes/zzz')
    expect(wrapper.find('[data-testid="note-not-found"]').text()).toContain('Không tìm thấy ghi chú')
    wrapper.unmount()
  })

  it('shows the fields and deletes after confirm, with Content-Type json on the DELETE', async () => {
    const calls: Request[] = []
    installFakeApi((request, url) => {
      if (url.pathname !== '/api/v1/notes/n1') return undefined
      calls.push(request)
      return request.method === 'DELETE' ? new Response(null, { status: 204 }) : json(noteDetail(1))
    })
    const { wrapper, router } = await mountAt(App, '/notes/n1')
    expect(wrapper.get('main').text()).toContain('Ghi chú số 1')
    expect(wrapper.get('main').text()).toContain('28/10/2026 10:00')
    await wrapper.get('[data-testid="delete-note"]').trigger('click')
    await flushPromises()
    const confirm = document.querySelector<HTMLButtonElement>('[data-testid="confirm-delete"]')
    expect(confirm).not.toBeNull()
    confirm?.click()
    await flushPromises()
    await flushPromises()
    const del = calls.find((c) => c.method === 'DELETE')
    expect(del?.headers.get('Content-Type')).toBe('application/json')
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/'))
    wrapper.unmount()
  })

  it('leaves the page before dropping the deleted note, so it never refetches it or flashes not-found', async () => {
    const calls: string[] = []
    let sawNotFound = false
    const watcher = new MutationObserver(() => {
      if (document.querySelector('[data-testid="note-not-found"]')) sawNotFound = true
    })
    installFakeApi((request, url) => {
      if (url.pathname === '/api/v1/notes') return json({ items: [], next_cursor: null })
      if (url.pathname !== '/api/v1/notes/n1') return undefined
      calls.push(request.method)
      if (request.method === 'DELETE') return new Response(null, { status: 204 })
      return calls.includes('DELETE') ? json(notFound, 404) : json(noteDetail(1))
    })
    const { wrapper, router } = await mountAt(App, '/notes/n1')
    watcher.observe(document.body, { childList: true, subtree: true })
    await wrapper.get('[data-testid="delete-note"]').trigger('click')
    await flushPromises()
    document.querySelector<HTMLButtonElement>('[data-testid="confirm-delete"]')?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/'))
    await flushPromises()
    watcher.disconnect()
    expect(calls).toEqual(['GET', 'DELETE'])
    expect(sawNotFound).toBe(false)
    wrapper.unmount()
  })

  it('navigates away after delete without waiting for the refetch of other note queries', async () => {
    installFakeApi((request, url) => {
      if (url.pathname === '/api/v1/notes') return json({ items: [], next_cursor: null })
      if (url.pathname !== '/api/v1/notes/n1') return undefined
      return request.method === 'DELETE' ? new Response(null, { status: 204 }) : json(noteDetail(1))
    })
    const { wrapper, router, queryClient } = await mountAt(App, '/notes/n1')
    vi.spyOn(queryClient, 'invalidateQueries').mockReturnValue(new Promise<void>(() => {}))
    await wrapper.get('[data-testid="delete-note"]').trigger('click')
    await flushPromises()
    document.querySelector<HTMLButtonElement>('[data-testid="confirm-delete"]')?.click()
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/'))
    expect(queryClient.getQueryData(notesKeys.detail('n1'))).toBeUndefined()
    wrapper.unmount()
  })

  it('keeps the dialog open and "Huỷ" disabled while the delete is running', async () => {
    installFakeApi((request, url) => {
      if (url.pathname !== '/api/v1/notes/n1') return undefined
      return request.method === 'DELETE' ? new Promise<Response>(() => {}) : json(noteDetail(1))
    })
    const { wrapper } = await mountAt(App, '/notes/n1')
    await wrapper.get('[data-testid="delete-note"]').trigger('click')
    await flushPromises()
    document.querySelector<HTMLButtonElement>('[data-testid="confirm-delete"]')?.click()
    await flushPromises()
    const cancel = Array.from(document.querySelectorAll<HTMLButtonElement>('[data-testid="delete-dialog"] button')).find((b) => b.textContent?.trim() === 'Huỷ')
    expect(cancel?.disabled).toBe(true)
    document.querySelector('[data-testid="delete-dialog"]')?.dispatchEvent(
      new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }),
    )
    await flushPromises()
    expect(document.querySelector('[data-testid="delete-dialog"]')).not.toBeNull()
    wrapper.unmount()
  })
})

function detailWith(canEdit: boolean | null) {
  return (request: Request, url: URL) =>
    url.pathname === '/api/v1/notes/n1' && request.method === 'GET' ? json(noteDetail(1, canEdit)) : undefined
}

describe('NoteDetailPage permissions (can_edit of the note, not can_write of /me)', () => {
  it('shows Edit and Delete when can_edit is true, even for a user who may not create notes', async () => {
    installFakeApi(detailWith(true), ME_READER)
    const { wrapper } = await mountAt(App, '/notes/n1')
    expect(wrapper.find('[data-testid="edit-note"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="delete-note"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="source-error"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('hides Edit and Delete when can_edit is false, even for a writer of the app', async () => {
    installFakeApi(detailWith(false), ME_WRITER)
    const { wrapper } = await mountAt(App, '/notes/n1')
    expect(wrapper.get('main').text()).toContain('Ghi chú số 1')
    expect(wrapper.find('[data-testid="edit-note"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="delete-note"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="source-error"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('hides the buttons and reports openfga when can_edit is null, and still shows the note', async () => {
    installFakeApi(detailWith(null), ME_WRITER)
    const { wrapper } = await mountAt(App, '/notes/n1')
    expect(wrapper.get('main').text()).toContain('Ghi chú số 1')
    expect(wrapper.find('[data-testid="edit-note"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="delete-note"]').exists()).toBe(false)
    const boxes = wrapper.findAll('[data-testid="source-error"]')
    expect(boxes).toHaveLength(1)
    expect(boxes[0]?.text()).toContain('Phân quyền (openfga)')
    wrapper.unmount()
  })

  it('shows the openfga box once when /me already reports it', async () => {
    installFakeApi(detailWith(null), ME_AUTHZ_DOWN)
    const { wrapper } = await mountAt(App, '/notes/n1')
    expect(wrapper.findAll('[data-testid="source-error"]')).toHaveLength(1)
    expect(wrapper.find('[data-testid="edit-note"]').exists()).toBe(false)
    wrapper.unmount()
  })
})

describe('NoteFormPage', () => {
  it('opens the edit form when can_edit is true, even for a user who may not create notes', async () => {
    installFakeApi(detailWith(true), ME_READER)
    const { wrapper } = await mountAt(App, '/notes/n1/edit')
    expect(wrapper.find('form').exists()).toBe(true)
    expect(inputValue('title')).toBe('Ghi chú số 1')
    wrapper.unmount()
  })

  it('tells the user they cannot edit when can_edit is false, even for a writer of the app', async () => {
    installFakeApi(detailWith(false), ME_WRITER)
    const { wrapper } = await mountAt(App, '/notes/n1/edit')
    expect(wrapper.get('[data-testid="no-permission"]').text()).toContain('Bạn không có quyền sửa ghi chú')
    expect(wrapper.find('form').exists()).toBe(false)
    wrapper.unmount()
  })

  it('does not open the edit form when can_edit is null, and does not call it "no permission"', async () => {
    installFakeApi(detailWith(null), ME_WRITER)
    const { wrapper } = await mountAt(App, '/notes/n1/edit')
    expect(wrapper.find('[data-testid="no-permission"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="permission-unknown"]').text()).toContain('Không kiểm được quyền')
    expect(wrapper.find('form').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps can_edit in the cached detail after saving an edit', async () => {
    installFakeApi((request, url) => {
      if (url.pathname !== '/api/v1/notes/n1') return undefined
      // PATCH answers NoteOut (no can_edit), like the API.
      return request.method === 'PATCH' ? json({ ...noteDetail(1), can_edit: undefined, title: 'Mới' }) : json(noteDetail(1))
    }, ME_READER)
    const { wrapper, router } = await mountAt(App, '/notes/n1/edit')
    await wrapper.get('[data-testid="title"]').setValue('Mới')
    await wrapper.get('form').trigger('submit')
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/notes/n1'))
    await flushPromises()
    expect(wrapper.find('[data-testid="edit-note"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('maps a 422 problem to the title field and keeps other messages above the form', async () => {
    let release: (r: Response) => void = () => {}
    installFakeApi((request, url) => {
      if (url.pathname !== '/api/v1/notes' || request.method !== 'POST') return undefined
      return new Promise<Response>((resolve) => {
        release = resolve
      })
    })
    const { wrapper } = await mountAt(App, '/notes/new')
    const save = wrapper.get('[data-testid="save-note"]')
    expect(save.attributes('disabled')).toBeDefined()
    await wrapper.get('[data-testid="title"]').setValue('Tiêu đề có dấu')
    expect(save.attributes('disabled')).toBeUndefined()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="save-note"]').attributes('disabled')).toBeDefined()
    release(
      json(
        {
          type: 'urn:aiops:problem:validation',
          title: 'Dữ liệu không hợp lệ',
          status: 422,
          errors: [
            { loc: ['body', 'title'], msg: 'Tiêu đề đã có' },
            { loc: [], msg: 'Thân yêu cầu sai' },
          ],
        },
        422,
      ),
    )
    await flushPromises()
    await flushPromises()
    expect(wrapper.get('[data-testid="title-hint"]').text()).toContain('Tiêu đề đã có')
    expect(wrapper.get('[data-testid="title"]').attributes('aria-invalid')).toBe('true')
    expect(wrapper.get('[data-testid="form-error"]').text()).toContain('Thân yêu cầu sai')
    wrapper.unmount()
  })

  it('hints when the title is too long and blocks submit', async () => {
    installFakeApi(() => undefined)
    const { wrapper } = await mountAt(App, '/notes/new')
    await wrapper.get('[data-testid="title"]').setValue('x'.repeat(201))
    expect(wrapper.get('[data-testid="title-hint"]').text()).toContain('dài hơn 200')
    expect(wrapper.get('[data-testid="save-note"]').attributes('disabled')).toBeDefined()
    wrapper.unmount()
  })

  it('starts empty on "Tạo ghi chú" after editing a note, and loads B after A', async () => {
    installFakeApi((request, url) => noteRoutes(url, request))
    const { wrapper, router } = await mountAt(App, '/notes/n1/edit')
    expect(inputValue('title')).toBe('Ghi chú số 1')
    await router.push('/notes/n2/edit')
    await flushPromises()
    await flushPromises()
    expect(inputValue('title')).toBe('Ghi chú số 2')
    await router.push('/notes/new')
    await flushPromises()
    expect(inputValue('title')).toBe('')
    expect(inputValue('body')).toBe('')
    wrapper.unmount()
  })

  it('does not overwrite what the user typed when the note is refetched', async () => {
    let version = 1
    installFakeApi((request, url) => {
      if (url.pathname !== '/api/v1/notes/n1' || request.method !== 'GET') return undefined
      return json({ ...noteDetail(1), title: `Bản ${version}` })
    })
    const { wrapper, queryClient } = await mountAt(App, '/notes/n1/edit')
    expect(inputValue('title')).toBe('Bản 1')
    version = 2
    await queryClient.refetchQueries({ queryKey: notesKeys.detail('n1') })
    await flushPromises()
    expect(inputValue('title')).toBe('Bản 2')
    await wrapper.get('[data-testid="title"]').setValue('Đang gõ dở')
    version = 3
    await queryClient.refetchQueries({ queryKey: notesKeys.detail('n1') })
    await flushPromises()
    expect(inputValue('title')).toBe('Đang gõ dở')
    wrapper.unmount()
  })

  it('clears the error above the form once a field changes', async () => {
    installFakeApi((request, url) =>
      url.pathname === '/api/v1/notes' && request.method === 'POST' ? json(serverError, 500) : undefined,
    )
    const { wrapper } = await mountAt(App, '/notes/new')
    await wrapper.get('[data-testid="title"]').setValue('Tiêu đề')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    await flushPromises()
    expect(wrapper.find('[data-testid="form-error"]').exists()).toBe(true)
    await wrapper.get('[data-testid="body"]').setValue('Thêm nội dung')
    expect(wrapper.find('[data-testid="form-error"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('does not call a failed permission check "no permission", and shows no form', async () => {
    installFakeApi(() => undefined, ME_AUTHZ_DOWN)
    const { wrapper } = await mountAt(App, '/notes/new')
    expect(wrapper.find('[data-testid="no-permission"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="permission-unknown"]').text()).toContain('Không kiểm được quyền')
    expect(wrapper.find('form').exists()).toBe(false)
    wrapper.unmount()
  })

  it('shows a 503 from openfga on save as the source that did not answer', async () => {
    installFakeApi((request, url) => {
      if (url.pathname === '/api/v1/notes' && request.method === 'POST') {
        return json(
          { type: 'urn:aiops:problem:source-unavailable', title: 'Nguồn dữ liệu không trả lời', status: 503, detail: 'permission service is not reachable', source: 'openfga' },
          503,
        )
      }
      return undefined
    })
    const { wrapper } = await mountAt(App, '/notes/new')
    await wrapper.get('[data-testid="title"]').setValue('Ghi chú mới')
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    await flushPromises()
    expect(wrapper.get('[data-testid="form-error"]').text()).toContain('Phân quyền (openfga) không trả lời')
    wrapper.unmount()
  })

  it('tells a reader they cannot create a note instead of showing the form', async () => {
    installFakeApi(() => undefined, ME_READER)
    const { wrapper } = await mountAt(App, '/notes/new')
    expect(wrapper.get('[data-testid="no-permission"]').text()).toContain('Bạn không có quyền tạo ghi chú')
    expect(wrapper.find('form').exists()).toBe(false)
    wrapper.unmount()
  })
})

describe('DashboardPage', () => {
  it('shows a real 0 as "0"', async () => {
    installFakeApi((_r, url) =>
      url.pathname === '/api/v1/notes/stats'
        ? json({ total: 0, created_last_7_days: 0, top_authors: [], generated_at: '2026-10-28T03:00:00Z' })
        : undefined,
    )
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.get('[data-testid="tile-total"]').text()).toContain('0')
    expect(wrapper.get('[data-testid="tile-week"]').text()).toContain('0')
    expect(wrapper.get('[data-testid="tile-authors"]').text()).toContain('Chưa có ai tạo ghi chú')
    wrapper.unmount()
  })

  it('shows an error, not zeros, when stats fail', async () => {
    installFakeApi((_r, url) =>
      url.pathname === '/api/v1/notes/stats' ? json({ type: 'x', title: 'Lỗi máy chủ', status: 500 }, 500) : undefined,
    )
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.get('main [role="alert"]').text()).toContain('Không tải được số liệu ghi chú')
    expect(wrapper.find('[data-testid="tile-total"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('keeps the tiles and shows an error when a refresh fails', async () => {
    let fail = false
    installFakeApi((_r, url) => {
      if (url.pathname !== '/api/v1/notes/stats') return undefined
      if (fail) return json(serverError, 500)
      return json({ total: 4, created_last_7_days: 2, top_authors: [], generated_at: '2026-10-28T03:00:00Z' })
    })
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.find('main [role="alert"]').exists()).toBe(false)
    fail = true
    await wrapper.findAll('button').find((b) => b.text().includes('Làm mới'))?.trigger('click')
    await flushPromises()
    await flushPromises()
    expect(wrapper.get('[data-testid="tile-total"]').text()).toContain('4')
    expect(wrapper.get('main [role="alert"]').text()).toContain('Không làm mới được số liệu')
    wrapper.unmount()
  })

  it('unknown paths show the 404 page', async () => {
    installFakeApi(() => undefined)
    const { wrapper } = await mountAt(App, '/khong-co')
    expect(wrapper.find('[data-testid="page-404"]').exists()).toBe(true)
    wrapper.unmount()
  })
})
