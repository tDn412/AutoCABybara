// Dates for people: dd/MM/yyyy HH:mm in Asia/Ho_Chi_Minh, whatever the browser time zone.
import { describe, expect, it } from 'vitest'

import { formatDate, formatDateTime, formatTime } from '@/lib/datetime'

describe('formatDateTime', () => {
  it.each([
    ['2026-10-28T03:00:00Z', '28/10/2026 10:00'],
    ['2026-10-28T10:00:00+07:00', '28/10/2026 10:00'],
    ['2026-12-31T17:30:00Z', '01/01/2027 00:30'],
    ['2026-01-05T00:05:00-05:00', '05/01/2026 12:05'],
  ])('%s -> %s', (value, text) => {
    expect(formatDateTime(value)).toBe(text)
  })

  it('accepts a Date', () => {
    expect(formatDateTime(new Date('2026-03-01T16:59:00Z'))).toBe('01/03/2026 23:59')
  })

  it.each(['', 'not a date', '2026-13-45T99:00:00Z'])('returns "" for %j', (value) => {
    expect(formatDateTime(value)).toBe('')
  })

  it('date and time parts', () => {
    expect(formatDate('2026-10-28T20:00:00Z')).toBe('29/10/2026')
    expect(formatTime('2026-10-28T20:00:00Z')).toBe('03:00')
  })
})
