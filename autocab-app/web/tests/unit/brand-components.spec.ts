// Component colours of the red brand (spec docs/spec/2026-11-02-brand-do.md, Dot 3): the main
// button is accent, the destructive one an outline in danger, badges put the role
// colour on the matching -soft background, rows never use accent-soft. The pairs themselves are
// checked by brand-contrast.spec.ts.
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { h } from 'vue'

import { Badge, BADGE_TONES, badgeVariants } from '@/components/ui/badge'
import { buttonVariants } from '@/components/ui/button'
import { TableRow } from '@/components/ui/table'

const SOFT = {
  ok: ['bg-ok-soft', 'text-ok'],
  warn: ['bg-warn-soft', 'text-warn'],
  info: ['bg-info-soft', 'text-info'],
  danger: ['bg-danger-soft', 'text-danger'],
  neutral: ['bg-neutral-soft', 'text-subtle'],
  accent: ['bg-accent-soft', 'text-accent-text'],
} as const

function classes(value: string): string[] {
  return value.split(/\s+/)
}

describe('Button variants', () => {
  it('default is the accent button with accent-hover', () => {
    const c = classes(buttonVariants({ variant: 'default' }))
    expect(c).toEqual(expect.arrayContaining(['bg-primary', 'text-primary-foreground', 'hover:bg-accent-hover']))
  })

  it('destructive is an outline in danger, not a filled red', () => {
    const c = classes(buttonVariants({ variant: 'destructive' }))
    expect(c).toEqual(expect.arrayContaining(['border', 'border-danger', 'text-danger', 'bg-base', 'hover:bg-danger-soft']))
    expect(c).not.toContain('bg-primary')
    expect(c).not.toContain('bg-destructive')
  })

  it('focus uses the focus token', () => {
    const c = classes(buttonVariants())
    expect(c).toContain('focus-visible:outline-focus')
    expect(c.some((x) => /(outline|ring)-primary/.test(x))).toBe(false)
  })
})

describe('Badge tones', () => {
  it('has the six tones', () => {
    expect([...BADGE_TONES].sort()).toEqual(Object.keys(SOFT).sort())
  })

  it.each(Object.entries(SOFT))('tone %s puts the role colour on its -soft background', (tone, expected) => {
    const wrapper = mount(Badge, { props: { tone: tone as keyof typeof SOFT }, slots: { default: () => 'x' } })
    const c = wrapper.classes()
    expect(c).toEqual(expect.arrayContaining([...expected]))
    const other: string[] = Object.values(SOFT).flat().filter((x) => !(expected as readonly string[]).includes(x))
    expect(c.filter((x) => other.includes(x))).toEqual([])
    expect(wrapper.attributes('data-tone')).toBe(tone)
  })

  it('without a tone keeps the default variant', () => {
    expect(classes(badgeVariants())).toEqual(expect.arrayContaining(['bg-accent-soft', 'text-accent-text']))
  })
})

describe('TableRow', () => {
  it('hover and selected use recessed, never accent-soft', () => {
    const wrapper = mount({ render: () => h('table', [h('tbody', [h(TableRow, () => h('td', 'x'))])]) })
    const c = wrapper.find('tr').classes()
    expect(c).toEqual(expect.arrayContaining(['hover:bg-recessed', 'data-[state=selected]:bg-recessed']))
    expect(c.some((x) => x.includes('accent-soft'))).toBe(false)
  })
})
