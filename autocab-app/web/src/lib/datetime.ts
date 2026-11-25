// TODO(@aiops/brand): import from the @aiops/brand package once published
/*
 * Dates for people: Asia/Ho_Chi_Minh, dd/MM/yyyy HH:mm (bo-nhan-dien.md section 7).
 * The BFF sends ISO 8601 with offset; never format with the browser time zone.
 */
export const TIME_ZONE = 'Asia/Ho_Chi_Minh'

const parts = new Intl.DateTimeFormat('en-GB', {
  timeZone: TIME_ZONE,
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})

function pick(date: Date): Record<string, string> {
  const out: Record<string, string> = {}
  for (const part of parts.formatToParts(date)) {
    out[part.type] = part.value
  }
  return out
}

function toDate(value: string | Date): Date | null {
  const date = typeof value === 'string' ? new Date(value) : value
  return Number.isNaN(date.getTime()) ? null : date
}

/** "28/10/2026 10:00"; "" for an invalid value. */
export function formatDateTime(value: string | Date): string {
  const date = toDate(value)
  if (!date) return ''
  const p = pick(date)
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}`
}

/** "28/10/2026". */
export function formatDate(value: string | Date): string {
  return formatDateTime(value).slice(0, 10)
}

/** "10:00". */
export function formatTime(value: string | Date): string {
  return formatDateTime(value).slice(11)
}
