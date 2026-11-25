// "ready" for the portal frame (app contract v0.2 section 7): {type, app_id} to this origin
// only, once, and only inside a frame.
import { afterEach, describe, expect, it, vi } from 'vitest'

import { announceReady } from '@/lib/ready'

function fakeWindow(framed: boolean) {
  const parent = { postMessage: vi.fn() }
  const win = { location: { origin: 'https://portal.test' }, parent } as unknown as Window
  if (!framed) (win as unknown as { parent: unknown }).parent = win
  return { win, parent }
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('announceReady', () => {
  it('posts ready with the app id to this origin', () => {
    const { win, parent } = fakeWindow(true)
    expect(announceReady(win, 'demo-app')).toBe(true)
    expect(parent.postMessage).toHaveBeenCalledExactlyOnceWith(
      { type: 'aiops:ready', app_id: 'demo-app' },
      'https://portal.test',
    )
  })

  it('posts only once per window', () => {
    const { win, parent } = fakeWindow(true)
    announceReady(win, 'demo-app')
    expect(announceReady(win, 'demo-app')).toBe(false)
    expect(parent.postMessage).toHaveBeenCalledTimes(1)
  })

  it('uses VITE_APP_ID by default', () => {
    const { win, parent } = fakeWindow(true)
    announceReady(win)
    expect(parent.postMessage).toHaveBeenCalledWith(
      { type: 'aiops:ready', app_id: import.meta.env.VITE_APP_ID },
      'https://portal.test',
    )
  })

  it('sends nothing outside a frame', () => {
    const { win } = fakeWindow(false)
    expect(announceReady(win, 'demo-app')).toBe(false)
  })

  it.each(['', 'Demo', 'demo_app', '-x', 'x-', 'a/b', 'x'.repeat(64)])('sends nothing for the invalid id %j', (id) => {
    const { win, parent } = fakeWindow(true)
    expect(announceReady(win, id)).toBe(false)
    expect(parent.postMessage).not.toHaveBeenCalled()
  })
  it('warns in dev when the app id is missing or invalid, also outside a frame', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    announceReady(fakeWindow(false).win, '')
    announceReady(fakeWindow(true).win, 'Demo_App')
    expect(warn).toHaveBeenCalledTimes(2)
    expect(String(warn.mock.calls[0]?.[0])).toContain('VITE_APP_ID')
  })

  it('does not warn for a valid id', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    announceReady(fakeWindow(true).win, 'demo-app')
    expect(warn).not.toHaveBeenCalled()
  })
})
