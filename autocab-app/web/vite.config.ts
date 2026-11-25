import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'
import Icons from 'unplugin-icons/vite'
import { defineConfig, type Plugin } from 'vite'

// Text-only URLs of dependencies that are never fetched: the Vue production error
// reference and the Tailwind license banner. They are shortened to a bare host so the
// bundle has no http(s) URL at all (`make bundle-check` greps dist). Any other URL
// still fails scripts/check-bundle-urls.mjs.
const KNOWN_TEXT_URLS: [RegExp, string][] = [
  [/https:\/\/vuejs\.org\/error-reference\//g, 'vuejs.org/error-reference/'],
  [/https:\/\/tailwindcss\.com/g, 'tailwindcss.com'],
]

function stripKnownTextUrls(): Plugin {
  return {
    name: 'aiops-strip-known-text-urls',
    apply: 'build',
    enforce: 'post',
    generateBundle(_options, bundle) {
      for (const file of Object.values(bundle)) {
        if (file.type === 'chunk') {
          for (const [pattern, text] of KNOWN_TEXT_URLS) file.code = file.code.replace(pattern, text)
        } else if (typeof file.source === 'string') {
          for (const [pattern, text] of KNOWN_TEXT_URLS) file.source = file.source.replace(pattern, text)
        }
      }
    },
  }
}

// Base path of the app. Local dev: '/'. On the platform the app may live under /a/<id>/
// (no own domain yet): the build sets VITE_BASE=/a/<id>/. Router and API client read
// import.meta.env.BASE_URL, so pages never hard-code the prefix.
const base = process.env.VITE_BASE ?? '/'

export default defineConfig({
  base,
  plugins: [
    vue(),
    tailwindcss(),
    // Icons are compiled into the bundle from @iconify-json/lucide: nothing is fetched at runtime.
    Icons({ compiler: 'vue3', autoInstall: false }),
    stripKnownTextUrls(),
  ],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    // `make run` starts the backend on 127.0.0.1:8000; API_URL points elsewhere if needed.
    proxy: {
      [`${base}api`]: { target: process.env.API_URL ?? 'http://127.0.0.1:8000' },
    },
  },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true },
  build: {
    sourcemap: false,
    chunkSizeWarningLimit: 900,
    // Fonts stay files: an inlined data: font is blocked by the CSP font-src 'self'.
    // Other small assets keep the default.
    assetsInlineLimit: (file: string) => (/\.(woff2?|ttf|otf)$/.test(file) ? false : undefined),
  },
})
