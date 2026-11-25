/*
 * Light / dark theme: class .dark on <html> switches the brand tokens. The choice is kept in
 * localStorage under the portal key: under /a/<id>/ the app shares the portal origin, so inside
 * the portal it follows the portal choice, also when it changes in the other document.
 * Storage may be blocked (private window), so every access is guarded.
 */
import { ref } from 'vue'

export type Theme = 'light' | 'dark'

export const STORAGE_KEY = 'aiops.theme'

function parseTheme(value: string | null): Theme | null {
  return value === 'dark' || value === 'light' ? value : null
}

function systemTheme(): Theme {
  return typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light'
}

export function rememberedTheme(): Theme | null {
  try {
    return parseTheme(window.localStorage.getItem(STORAGE_KEY))
  } catch {
    return null
  }
}

const current = ref<Theme>(typeof window === 'undefined' ? 'light' : (rememberedTheme() ?? systemTheme()))

function setClass(theme: Theme): void {
  current.value = theme
  document.documentElement.classList.toggle('dark', theme === 'dark')
}

/**
 * Sets the theme of the page at start: the remembered choice, else the system one. Nothing is
 * stored, so the page keeps following the system until the user picks a theme.
 */
export function initTheme(): void {
  setClass(rememberedTheme() ?? systemTheme())
}

export function applyTheme(theme: Theme): void {
  setClass(theme)
  try {
    window.localStorage.setItem(STORAGE_KEY, theme)
  } catch {
    // Storage can be blocked: the theme still applies for this page.
  }
}

/**
 * Follows changes of the theme key made by another document of the same origin (the portal
 * around the iframe, another tab). Returns a function that stops listening.
 */
export function followStoredTheme(win: Window = window): () => void {
  function onStorage(event: StorageEvent): void {
    if (event.key !== STORAGE_KEY) return
    const theme = parseTheme(event.newValue)
    if (theme) setClass(theme)
  }
  win.addEventListener('storage', onStorage)
  return () => win.removeEventListener('storage', onStorage)
}

/** Current theme (remembered, else system) and a toggle that applies and remembers it. */
export function useTheme() {
  function toggle(): void {
    applyTheme(current.value === 'dark' ? 'light' : 'dark')
  }
  return { theme: current, toggle }
}
