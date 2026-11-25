// AppShell: top bar with logo, title, user and theme outside the portal; inside the portal
// iframe (window.top !== window) the top bar and logo are hidden (handbook 05 section 3).
import { flushPromises } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from '@/App.vue'
import { isEmbedded } from '@/lib/embed'

import { installFakeApi, json, ME_AUTHZ_DOWN, ME_READER, ME_WRITER, mountAt } from './fakeApi'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  document.body.innerHTML = ''
  document.documentElement.classList.remove('dark')
  try {
    window.localStorage.clear()
  } catch {
    // jsdom always has storage; kept for symmetry with the app code.
  }
})

function stats() {
  return json({ total: 0, created_last_7_days: 0, top_authors: [], generated_at: '2026-10-28T03:00:00Z' })
}

describe('isEmbedded', () => {
  it('is false when the window is its own top', () => {
    const win = {} as Window & { top: unknown }
    win.top = win
    expect(isEmbedded(win)).toBe(false)
  })

  it('is true when the top window is another one', () => {
    expect(isEmbedded({ top: {} } as unknown as Window)).toBe(true)
  })

  it('is true when reading top throws (cross-origin parent)', () => {
    const win = Object.defineProperty({}, 'top', {
      get() {
        throw new Error('SecurityError')
      },
    }) as Window
    expect(isEmbedded(win)).toBe(true)
  })
})

describe('AppShell', () => {
  it('shows the top bar with logo, app title, user and groups outside a frame', async () => {
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/stats' ? stats() : undefined))
    const { wrapper } = await mountAt(App, '/dashboard')
    const bar = wrapper.find('[data-testid="topbar"]')
    expect(bar.exists()).toBe(true)
    expect(bar.find('[data-testid="logo"]').exists()).toBe(true)
    expect(bar.text()).toContain(import.meta.env.VITE_APP_TITLE)
    expect(bar.get('[data-testid="me"]').text()).toContain('an')
    expect(bar.get('[data-testid="me"]').attributes('title')).toContain('team-aiops')
    expect(wrapper.findAll('[data-testid^="nav-"]').map((n) => n.text())).toEqual(['Ghi chú', 'Tạo ghi chú', 'Tổng quan'])
    wrapper.unmount()
  })

  it('hides the top bar and logo inside the portal iframe, keeps nav and content', async () => {
    vi.spyOn(window, 'top', 'get').mockReturnValue({} as Window)
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/stats' ? stats() : undefined))
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.find('[data-testid="topbar"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="logo"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="nav-notes"]').exists()).toBe(true)
    expect(wrapper.find('main').text()).toContain('Tổng quan')
    wrapper.unmount()
  })

  it('theme toggle sets .dark and remembers it', async () => {
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/stats' ? stats() : undefined))
    const { wrapper } = await mountAt(App, '/dashboard')
    await wrapper.get('[data-testid="theme-toggle"]').trigger('click')
    await flushPromises()
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(window.localStorage.getItem('aiops.theme')).toBe('dark')
    await wrapper.get('[data-testid="theme-toggle"]').trigger('click')
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(window.localStorage.getItem('aiops.theme')).toBe('light')
    wrapper.unmount()
  })

  it('says the user is not identified on 401', async () => {
    installFakeApi((_r, url) => {
      if (url.pathname === '/api/v1/me') return json({ type: 'urn:aiops:problem:unauthenticated', title: 'Chưa xác định người dùng', status: 401 }, 401)
      if (url.pathname === '/api/v1/notes/stats') return stats()
      return undefined
    })
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.text()).toContain('Chưa đăng nhập hoặc phiên đã hết')
    wrapper.unmount()
  })
  it('shows an error with retry when /me fails for another reason than 401', async () => {
    let fail = true
    installFakeApi((_r, url) => {
      if (url.pathname === '/api/v1/me' && fail) return json({ type: 'urn:aiops:problem:internal', title: 'Lỗi máy chủ', status: 500 }, 500)
      if (url.pathname === '/api/v1/notes/stats') return stats()
      return undefined
    })
    const { wrapper } = await mountAt(App, '/dashboard')
    const alert = wrapper.get('[data-testid="me-error"]')
    expect(alert.text()).toContain('Không tải được thông tin người dùng')
    fail = false
    await alert.get('button').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(wrapper.find('[data-testid="me-error"]').exists()).toBe(false)
    expect(wrapper.get('[data-testid="me"]').text()).toContain('an')
    wrapper.unmount()
  })

  it('hides "Tạo ghi chú" from the nav for a reader', async () => {
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/stats' ? stats() : undefined), ME_READER)
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.findAll('[data-testid^="nav-"]').map((n) => n.text())).toEqual(['Ghi chú', 'Tổng quan'])
    wrapper.unmount()
  })

  it('follows can_write from the API, not the groups', async () => {
    const teamButNotWriter = { ...ME_WRITER, can_write: false }
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/stats' ? stats() : undefined), teamButNotWriter)
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.findAll('[data-testid^="nav-"]').map((n) => n.text())).toEqual(['Ghi chú', 'Tổng quan'])
    expect(wrapper.find('[data-testid="source-error"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('hides write actions and reports openfga when the permission check failed', async () => {
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/stats' ? stats() : undefined), ME_AUTHZ_DOWN)
    const { wrapper } = await mountAt(App, '/dashboard')
    expect(wrapper.findAll('[data-testid^="nav-"]').map((n) => n.text())).toEqual(['Ghi chú', 'Tổng quan'])
    const alert = wrapper.get('[data-testid="source-error"]')
    expect(alert.text()).toContain('Không kiểm được quyền (openfga)')
    expect(alert.text()).toContain('10:00')
    wrapper.unmount()
  })

  it('sets the page title on load and moves focus to main after a navigation', async () => {
    installFakeApi((_r, url) => {
      if (url.pathname === '/api/v1/notes/stats') return stats()
      if (url.pathname === '/api/v1/notes') return json({ items: [], next_cursor: null })
      return undefined
    })
    const { wrapper } = await mountAt(App, '/')
    expect(document.title).toBe(`Ghi chú · ${import.meta.env.VITE_APP_TITLE}`)
    await wrapper.get('[data-testid="nav-dashboard"]').trigger('click')
    await flushPromises()
    await flushPromises()
    expect(document.title).toBe(`Tổng quan · ${import.meta.env.VITE_APP_TITLE}`)
    expect(document.activeElement).toBe(wrapper.get('main').element)
    wrapper.unmount()
  })

  it('skip link focuses main without changing the route', async () => {
    installFakeApi((_r, url) => (url.pathname === '/api/v1/notes/stats' ? stats() : undefined))
    const { wrapper, router } = await mountAt(App, '/dashboard')
    await wrapper.get('a[href="#main"]').trigger('click')
    expect(document.activeElement).toBe(wrapper.get('main').element)
    expect(router.currentRoute.value.fullPath).toBe('/dashboard')
    wrapper.unmount()
  })
})
