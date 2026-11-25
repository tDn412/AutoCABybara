/*
 * Tells the portal frame that the first page has rendered (app contract v0.2 section 7).
 * Without it, the portal waits 5 seconds and then offers "open in a new tab".
 * Adapted from portal/web/src/placeholder/ready.ts: same message, and it is posted to this
 * origin only (the portal and /a/<id>/ share the origin), never to '*'.
 */
export const READY_TYPE = 'aiops:ready'

// Registry id: kebab-case ASCII, at most 63 characters (namespace name).
const APP_ID = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/

const announced = new WeakSet<Window>()

/**
 * Posts `{type: "aiops:ready", app_id}` to the parent frame once. Nothing is sent outside a
 * frame, a second time, or for an invalid id. Returns whether a message was posted.
 */
export function announceReady(win: Window = window, appId: string = import.meta.env.VITE_APP_ID ?? ''): boolean {
  if (!APP_ID.test(appId)) {
    if (import.meta.env.DEV) {
      console.warn(`aiops:ready not sent: VITE_APP_ID ${JSON.stringify(appId)} is not a registry id (kebab-case, at most 63 characters). Set it in web/.env.`)
    }
    return false
  }
  if (win.parent === win || announced.has(win)) return false
  announced.add(win)
  win.parent.postMessage({ type: READY_TYPE, app_id: appId }, win.location.origin)
  return true
}
