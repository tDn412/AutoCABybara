// The theme key is the portal's: under /a/<id>/ the app shares the portal origin, so inside
// the portal it follows the portal choice, also when it changes in the other document.
import { afterEach, describe, expect, it, vi } from 'vitest'

import { followStoredTheme, initTheme, rememberedTheme, STORAGE_KEY, useTheme } from '@/lib/theme'

afterEach(() => {
  vi.unstubAllGlobals()
  window.localStorage.clear()
  document.documentElement.classList.remove('dark')
})

describe('theme', () => {
  it('uses the portal key', () => {
    expect(STORAGE_KEY).toBe('aiops.theme')
    window.localStorage.setItem('aiops.theme', 'dark')
    expect(rememberedTheme()).toBe('dark')
  })

  it('ignores a junk value', () => {
    window.localStorage.setItem('aiops.theme', 'purple')
    expect(rememberedTheme()).toBeNull()
  })

  it('follows a change made by the portal (storage event)', () => {
    const stop = followStoredTheme()
    window.dispatchEvent(new StorageEvent('storage', { key: 'aiops.theme', newValue: 'dark' }))
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    window.dispatchEvent(new StorageEvent('storage', { key: 'other', newValue: 'light' }))
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    window.dispatchEvent(new StorageEvent('storage', { key: 'aiops.theme', newValue: 'light' }))
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    stop()
    window.dispatchEvent(new StorageEvent('storage', { key: 'aiops.theme', newValue: 'dark' }))
    expect(document.documentElement.classList.contains('dark')).toBe(false)
  })
  it('initTheme applies the system dark theme without storing it', () => {
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === '(prefers-color-scheme: dark)' }))
    initTheme()
    expect(document.documentElement.classList.contains('dark')).toBe(true)
    expect(useTheme().theme.value).toBe('dark')
    expect(window.localStorage.getItem(STORAGE_KEY)).toBeNull()
  })

  it('initTheme prefers the remembered theme over the system one', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    window.localStorage.setItem(STORAGE_KEY, 'light')
    initTheme()
    expect(document.documentElement.classList.contains('dark')).toBe(false)
    expect(useTheme().theme.value).toBe('light')
  })
})
