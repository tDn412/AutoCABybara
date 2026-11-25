/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Registry id of the app (kebab-case), sent to the portal in "aiops:ready". */
  readonly VITE_APP_ID: string
  /** Name shown in the top bar and the browser tab. */
  readonly VITE_APP_TITLE: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
