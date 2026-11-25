// Contrast of the red brand (spec docs/spec/2026-11-02-brand-do.md, Dot 1). Same file in the
// portal and the app starter. It reads src/brand/tokens.css and checks every pair that
// docs/review/brand-do-demo/contrast.py checks (WCAG 2.2: 4.5 for text, 3.0 for UI parts).
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

import { cn } from '@/lib/utils'

const CSS = readFileSync(resolve(__dirname, '../../src/brand/tokens.css'), 'utf8')
const DOMAINS = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => `domain-${n}`)

function block(selector: ':root' | '.dark'): Record<string, string> {
  const start = CSS.indexOf(`${selector} {`)
  expect(start, `${selector} block`).toBeGreaterThanOrEqual(0)
  const body = CSS.slice(start, CSS.indexOf('\n}', start))
  const out: Record<string, string> = {}
  for (const m of body.matchAll(/--([a-z0-9-]+):\s*(#[0-9A-Fa-f]{6});/g)) out[m[1]!] = m[2]!
  return out
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!
}

function ratio(fg: string, bg: string): number {
  const [a, b] = [luminance(fg), luminance(bg)].sort((x, y) => y - x)
  return (a! + 0.05) / (b! + 0.05)
}

type Pair = [label: string, fg: string, bg: string, target: number]

function pairs(theme: 'light' | 'dark', t: Record<string, string>): Pair[] {
  const get = (name: string): string => {
    const v = t[name]
    if (!v) throw new Error(`${theme}: token --${name} missing`)
    return v
  }
  const out: Pair[] = []
  for (const bg of ['base', 'elevated', 'recessed']) {
    out.push([`text / ${bg}`, get('text'), get(bg), 4.5])
    out.push([`subtle / ${bg}`, get('subtle'), get(bg), 4.5])
  }
  out.push(['accent-fg / accent', get('accent-fg'), get('accent'), 4.5])
  out.push(['accent-fg / accent-hover', get('accent-fg'), get('accent-hover'), 4.5])
  out.push(['accent-text / base', get('accent-text'), get('base'), 4.5])
  out.push(['accent-text / accent-soft', get('accent-text'), get('accent-soft'), 4.5])
  out.push(['focus / base', get('focus'), get('base'), 3])
  out.push(['focus / elevated', get('focus'), get('elevated'), 3])
  out.push(['input / base', get('input'), get('base'), 3])
  for (const role of ['ok', 'warn', 'info', 'danger']) {
    out.push([`${role} / ${role}-soft`, get(role), get(`${role}-soft`), 4.5])
    out.push([`${role} / base`, get(role), get('base'), 4.5])
  }
  out.push(['subtle / neutral-soft', get('subtle'), get('neutral-soft'), 4.5])
  out.push(['danger / base (outline border)', get('danger'), get('base'), 3])
  for (const stop of ['side-1', 'side-2', 'side-3']) {
    out.push([`side-fg / ${stop}`, get('side-fg'), get(stop), 4.5])
    out.push([`side-subtle / ${stop}`, get('side-subtle'), get(stop), 4.5])
  }
  out.push(['side-fg / side-active', get('side-fg'), get('side-active'), 4.5])
  for (const d of DOMAINS) {
    out.push([`white / ${d} (detail header)`, '#FFFFFF', get(d), 4.5])
    out.push([`${d}-text / base`, get(`${d}-text`), get('base'), 4.5])
    out.push([`${d}-text / ${d}-soft`, get(`${d}-text`), get(`${d}-soft`), 4.5])
    out.push([`${d}-text bar / recessed`, get(`${d}-text`), get('recessed'), 3])
  }
  // Pairs used by the portal pages beyond contrast.py (review 02/11): GTLL on a hovered card,
  // the grey detail header of a domain without colour.
  for (const d of DOMAINS) out.push([`${d}-text / elevated (card hover)`, get(`${d}-text`), get('elevated'), 4.5])
  out.push(['text / neutral-soft (grey detail header)', get('text'), get('neutral-soft'), 4.5])
  return out
}

describe('brand tokens (red, 02/11)', () => {
  const light = block(':root')
  const darkOnly = block('.dark')
  const dark = { ...light, ...darkOnly }

  it.each([
    ['light', light],
    ['dark', dark],
  ] as const)('every %s pair reaches its WCAG AA target', (theme, tokens) => {
    const failed = pairs(theme, tokens)
      .map(([label, fg, bg, target]) => ({ label, r: ratio(fg, bg), target }))
      .filter((p) => p.r < p.target)
      .map((p) => `${p.label}: ${p.r.toFixed(2)} < ${p.target}`)
    expect(failed).toEqual([])
  })

  it('keeps the decided anchors', () => {
    expect(light.accent).toBe('#C8102E')
    expect(dark.accent).toBe('#C8102E')
    expect(light['brand-red']).toBe('#EE0033')
    expect(dark['brand-red']).toBe('#EE0033')
    expect(dark['accent-fg']).toBe('#FFFFFF')
    expect(light.danger).not.toBe(light.accent)
  })

  it('declares the 8 domain colours in both themes', () => {
    for (const d of DOMAINS) {
      for (const suffix of ['', '-soft', '-text']) {
        expect(light[`${d}${suffix}`], `light --${d}${suffix}`).toMatch(/^#/)
        expect(darkOnly[`${d}${suffix}`], `dark --${d}${suffix}`).toMatch(/^#/)
      }
    }
  })
})

// Trap 60: tailwind-merge must not drop the new colour classes next to sizes or widths.
describe('cn() with the new token classes', () => {
  it('keeps size, width and colour classes of different groups', () => {
    expect(cn('border-t-3', 'border-t-(--d)')).toBe('border-t-3 border-t-(--d)')
    expect(cn('border-t-[3px]', 'border-t-domain-5')).toBe('border-t-[3px] border-t-domain-5')
    expect(cn('text-body', 'text-domain-1-text')).toBe('text-body text-domain-1-text')
    expect(cn('text-small', 'text-(--d-text)')).toBe('text-small text-(--d-text)')
    expect(cn('rounded-lg', 'bg-(--d-hero)', 'text-(--d-hero-fg)')).toBe('rounded-lg bg-(--d-hero) text-(--d-hero-fg)')
    expect(cn('bg-side-1', 'hover:bg-side-hover')).toBe('bg-side-1 hover:bg-side-hover')
  })

  it('still lets a later colour win over an earlier one', () => {
    expect(cn('bg-accent-soft', 'bg-info-soft')).toBe('bg-info-soft')
    expect(cn('text-subtle', 'text-side-fg')).toBe('text-side-fg')
  })
})
