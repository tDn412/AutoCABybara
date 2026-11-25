// The bundle must not reach the Internet at runtime (spec 1.3): fail on any http(s) URL
// to a host other than localhost / 127.0.0.1, or the XML namespaces of w3.org.
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join } from 'node:path'

const root = process.argv[2] ?? 'dist'
const allowed = /^(localhost|127\.0\.0\.1|www\.w3\.org|w3\.org)$/
const found = []

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) {
      walk(path)
    } else if (/\.(html|js|css|mjs|json|svg|txt|map)$/.test(name)) {
      const text = readFileSync(path, 'utf8')
      // CSP font-src 'self' refuses data: fonts (vite.config.ts assetsInlineLimit).
      if (/\.css$/.test(name) && /url\(\s*["']?data:font/i.test(text)) {
        found.push(`${path}: inlined data: font`)
      }
      for (const match of text.matchAll(/https?:\/\/([a-z0-9.-]+)/gi)) {
        if (!allowed.test(match[1].toLowerCase())) {
          found.push(`${path}: ${match[0]}`)
        }
      }
    }
  }
}

walk(root)
if (found.length) {
  console.error(`check-bundle-urls: ${found.length} external URL(s) or inlined font(s) in ${root}`)
  for (const line of [...new Set(found)].slice(0, 50)) console.error(`  ${line}`)
  process.exit(1)
}
console.log(`check-bundle-urls: ok, no external URL in ${root}`)
