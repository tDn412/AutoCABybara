// TODO(@aiops/brand): import from the @aiops/brand package once published
import { computed, type MaybeRefOrGetter, toValue } from 'vue'

import type { SourceStatus } from '@/api/client'
import { formatTime } from '@/lib/datetime'
import { sourceLabel } from '@/lib/sources'

export interface SourceProblem {
  name: string
  label: string
  state: 'unavailable' | 'stale'
  at: string
  detail: string | null
  message: string
}

/**
 * Sources of an envelope that are not ok, ready to show. A page never shows an empty
 * list or a zero in place of a failed source (bo-nhan-dien.md section 7, rule 4).
 */
export function useSourceState(sources: MaybeRefOrGetter<SourceStatus[] | undefined>) {
  const problems = computed<SourceProblem[]>(() =>
    (toValue(sources) ?? [])
      .filter((s) => s.state !== 'ok')
      .map((s) => {
        const label = sourceLabel(s.name)
        const at = formatTime(s.checked_at)
        const state = s.state === 'stale' ? 'stale' : 'unavailable'
        const message =
          state === 'stale'
            ? `${label} không trả lời lúc ${at}, đang hiện dữ liệu cũ`
            : `${label} không trả lời lúc ${at}`
        return { name: s.name, label, state, at, detail: s.detail ?? null, message }
      }),
  )
  const unavailable = computed(() => problems.value.filter((p) => p.state === 'unavailable'))
  const isDown = (name: string) => unavailable.value.some((p) => p.name === name)
  return { problems, unavailable, isDown }
}
