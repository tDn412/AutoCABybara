// A destructive Button always holds an icon (spec docs/spec/2026-11-02-brand-do.md 5.4, Dot 3):
// the outline danger button must not differ from the main button by colour alone. Same file in
// the portal and the app starter. It scans every .vue under src/ for <Button> tags whose variant
// is "destructive" (static, or a binding that can yield 'destructive') and requires at least one
// icon in the content that is not behind a lone v-if (a loader shown only while pending does not
// count; an icon with v-else / v-else-if, or none, does).
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

const SRC = resolve(__dirname, '../../src')

interface Finding {
  file: string
  line: number
  ok: boolean
}

function vueFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const path = join(dir, e.name)
    if (e.isDirectory()) return vueFiles(path)
    return e.name.endsWith('.vue') ? [path] : []
  })
}

// End of the opening tag that starts at `from` ('<'), skipping '>' inside quoted attributes.
function tagEnd(source: string, from: number): number {
  let quote: string | null = null
  for (let i = from; i < source.length; i++) {
    const ch = source[i]
    if (quote) {
      if (ch === quote) quote = null
    } else if (ch === '"' || ch === "'") {
      quote = ch
    } else if (ch === '>') {
      return i
    }
  }
  return -1
}

function iconTags(source: string, content: string): string[] {
  const names = new Set(['svg'])
  for (const m of source.matchAll(/import\s+(\w+)\s+from\s+['"]~icons\/[^'"]+['"]/g)) names.add(m[1]!)
  const out: string[] = []
  for (const m of content.matchAll(/<([A-Za-z][\w-]*)\b/g)) {
    const name = m[1]!
    if (!names.has(name) && !/^Icon[A-Z]/.test(name)) continue
    const end = tagEnd(content, m.index)
    out.push(content.slice(m.index, end + 1))
  }
  return out
}

function checkSource(source: string, file = 'inline.vue'): Finding[] {
  const template = source.slice(Math.max(0, source.indexOf('<template')))
  const offset = source.length - template.length
  const findings: Finding[] = []
  for (const m of template.matchAll(/<Button(?=[\s>/])/g)) {
    const end = tagEnd(template, m.index)
    const open = template.slice(m.index, end + 1)
    const destructive = /(^|\s)variant="destructive"/.test(open) || /:variant="[^"]*'destructive'[^"]*"/.test(open)
    if (!destructive) continue
    const line = source.slice(0, offset + m.index).split('\n').length
    if (open.endsWith('/>')) {
      findings.push({ file, line, ok: false })
      continue
    }
    const close = template.indexOf('</Button>', end)
    const content = template.slice(end + 1, close)
    const ok = iconTags(source, content).some((tag) => !/\sv-if=/.test(tag))
    findings.push({ file, line, ok })
  }
  return findings
}

describe('destructive Button holds an icon', () => {
  const findings = vueFiles(SRC).flatMap((path) =>
    checkSource(readFileSync(path, 'utf8'), relative(SRC, path)),
  )

  it('finds destructive buttons to check', () => {
    expect(findings.length).toBeGreaterThan(0)
  })

  it('every destructive button in src/ has an icon that is always shown', () => {
    const missing = findings.filter((f) => !f.ok).map((f) => `${f.file}:${f.line}`)
    expect(missing).toEqual([])
  })

  it('flags a destructive button without an icon or with only a pending loader', () => {
    const head = "<script setup>\nimport IconTrash from '~icons/lucide/trash-2'\n</script>\n<template>\n"
    const bad = [
      '<Button variant="destructive">Xoá</Button>',
      '<Button variant="destructive"><IconLoader v-if="busy" aria-hidden="true" />Xoá</Button>',
      `<Button :variant="x ? 'destructive' : 'default'">Khoá</Button>`,
      '<Button variant="destructive" />',
    ]
    for (const b of bad) expect(checkSource(`${head}${b}\n</template>`)[0]?.ok, b).toBe(false)
  })

  it('accepts an icon that is always shown or that takes over from the loader', () => {
    const head = "<script setup>\nimport Trash from '~icons/lucide/trash-2'\n</script>\n<template>\n"
    const good = [
      '<Button variant="destructive"><Trash aria-hidden="true" />Xoá</Button>',
      '<Button variant="destructive"><IconLoader v-if="busy" /><IconTrash v-else />Xoá</Button>',
      `<Button :variant="x ? 'destructive' : 'default'" @click="() => go()"><IconLoader v-if="busy" /><IconLock v-else-if="x" />Khoá</Button>`,
      '<Button variant="destructive"><svg aria-hidden="true" />Xoá</Button>',
    ]
    for (const g of good) expect(checkSource(`${head}${g}\n</template>`)[0]?.ok, g).toBe(true)
  })

  it('ignores buttons that are not destructive', () => {
    expect(checkSource('<template><Button variant="outline">Huỷ</Button></template>')).toEqual([])
  })
})
