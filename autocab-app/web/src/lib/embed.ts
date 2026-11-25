/*
 * Inside the portal the app runs in an iframe (handbook 05 section 3). The portal already
 * shows a sidebar and a top bar there, so AppShell hides its own top bar and logo.
 */

/** True when the page is in a frame. A cross-origin top that cannot be read counts as framed. */
export function isEmbedded(win: Window = window): boolean {
  try {
    return win.top !== win
  } catch {
    return true
  }
}
