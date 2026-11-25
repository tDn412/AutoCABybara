// List page: loading, error (with retry), empty and data are four distinct states; "Tải thêm"
// follows next_cursor; the create button only for team-aiops / aiops-admins.
import { flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import NotesListPage from '@/pages/notes/NotesListPage.vue'
import { notesKeys } from '@/pages/notes/notes'

import { installFakeApi, json, ME_READER, mountAt, note } from './fakeApi'

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
})

const isList = (url: URL) => url.pathname === '/api/v1/notes'

describe('NotesListPage', () => {
  it('shows loading while the API has not answered', async () => {
    installFakeApi((_r, url) => (isList(url) ? new Promise<Response>(() => {}) : undefined))
    const { wrapper } = await mountAt(NotesListPage, '/')
    expect(wrapper.find('[data-testid="notes-loading"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="notes-empty"]').exists()).toBe(false)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('shows an error with retry, not an empty list, and retry reloads', async () => {
    let fail = true
    installFakeApi((_r, url) => {
      if (!isList(url)) return undefined
      if (fail) return json({ type: 'urn:aiops:problem:internal', title: 'Lỗi máy chủ', status: 500 }, 500)
      return json({ items: [note(1)], next_cursor: null })
    })
    const { wrapper } = await mountAt(NotesListPage, '/')
    const alert = wrapper.get('[role="alert"]')
    expect(alert.text()).toContain('Không tải được danh sách ghi chú')
    expect(wrapper.find('[data-testid="notes-empty"]').exists()).toBe(false)
    expect(wrapper.find('table').exists()).toBe(false)
    fail = false
    await alert.get('button').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.get('table').text()).toContain('Ghi chú số 1')
    wrapper.unmount()
  })

  it('shows the empty state when there is no note', async () => {
    installFakeApi((_r, url) => (isList(url) ? json({ items: [], next_cursor: null }) : undefined))
    const { wrapper } = await mountAt(NotesListPage, '/')
    expect(wrapper.find('[data-testid="notes-empty"]').text()).toContain('Chưa có ghi chú nào')
    expect(wrapper.find('table').exists()).toBe(false)
    wrapper.unmount()
  })

  it('shows rows with dates in dd/MM/yyyy HH:mm and loads more with next_cursor', async () => {
    const seen: (string | null)[] = []
    installFakeApi((_r, url) => {
      if (!isList(url)) return undefined
      const cursor = url.searchParams.get('cursor')
      seen.push(cursor)
      return cursor === 'c2'
        ? json({ items: [note(3)], next_cursor: null })
        : json({ items: [note(1), note(2)], next_cursor: 'c2' })
    })
    const { wrapper } = await mountAt(NotesListPage, '/')
    expect(wrapper.findAll('tbody tr')).toHaveLength(2)
    expect(wrapper.get('tbody').text()).toContain('28/10/2026 10:15')
    await wrapper.get('[data-testid="load-more"]').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(wrapper.findAll('tbody tr')).toHaveLength(3)
    expect(seen).toEqual([null, 'c2'])
    expect(wrapper.find('[data-testid="load-more"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('sends the filter q after the debounce', async () => {
    const queries: (string | null)[] = []
    installFakeApi((_r, url) => {
      if (!isList(url)) return undefined
      queries.push(url.searchParams.get('q'))
      return json({ items: [], next_cursor: null })
    })
    const { wrapper } = await mountAt(NotesListPage, '/')
    await wrapper.get('[data-testid="notes-filter"]').setValue('  báo cáo ')
    await new Promise((r) => setTimeout(r, 400))
    await flushPromises()
    expect(queries).toEqual([null, 'báo cáo'])
    wrapper.unmount()
  })

  it('shows "Tạo ghi chú" to a writer only', async () => {
    installFakeApi((_r, url) => (isList(url) ? json({ items: [], next_cursor: null }) : undefined))
    const writer = await mountAt(NotesListPage, '/')
    expect(writer.wrapper.find('[data-testid="create-note"]').exists()).toBe(true)
    writer.wrapper.unmount()
    installFakeApi((_r, url) => (isList(url) ? json({ items: [], next_cursor: null }) : undefined), ME_READER)
    const reader = await mountAt(NotesListPage, '/')
    expect(reader.wrapper.find('[data-testid="create-note"]').exists()).toBe(false)
    reader.wrapper.unmount()
  })
  it('refetching an older filter sends that filter, not the current one', async () => {
    const queries: (string | null)[] = []
    installFakeApi((_r, url) => {
      if (!isList(url)) return undefined
      queries.push(url.searchParams.get('q'))
      return json({ items: [note(1)], next_cursor: null })
    })
    const { wrapper, queryClient } = await mountAt(NotesListPage, '/')
    await wrapper.get('[data-testid="notes-filter"]').setValue('mới')
    await new Promise((r) => setTimeout(r, 400))
    await flushPromises()
    await queryClient.refetchQueries({ queryKey: notesKeys.list(''), exact: true })
    await flushPromises()
    expect(queries).toEqual([null, 'mới', null])
    wrapper.unmount()
  })

  it('keeps the current rows on screen while a new filter loads', async () => {
    installFakeApi((_r, url) => {
      if (!isList(url)) return undefined
      return url.searchParams.get('q') ? new Promise<Response>(() => {}) : json({ items: [note(1)], next_cursor: null })
    })
    const { wrapper } = await mountAt(NotesListPage, '/')
    await wrapper.get('[data-testid="notes-filter"]').setValue('chậm')
    await new Promise((r) => setTimeout(r, 400))
    await flushPromises()
    expect(wrapper.find('[data-testid="notes-loading"]').exists()).toBe(false)
    expect(wrapper.get('table').text()).toContain('Ghi chú số 1')
    wrapper.unmount()
  })

  it('keeps the rows and shows an error when a refresh fails', async () => {
    let fail = false
    installFakeApi((_r, url) => {
      if (!isList(url)) return undefined
      if (fail) return json({ type: 'urn:aiops:problem:internal', title: 'Lỗi máy chủ', status: 500 }, 500)
      return json({ items: [note(1)], next_cursor: null })
    })
    const { wrapper, queryClient } = await mountAt(NotesListPage, '/')
    fail = true
    await queryClient.refetchQueries({ queryKey: notesKeys.list('') })
    await flushPromises()
    expect(wrapper.get('table').text()).toContain('Ghi chú số 1')
    expect(wrapper.get('[role="alert"]').text()).toContain('Không làm mới được danh sách ghi chú')
    wrapper.unmount()
  })
})
