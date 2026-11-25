<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
/*
 * "<source> không trả lời lúc HH:mm" for every source of an envelope that is not ok.
 * Colour is only on the icon; the text uses the text colour (bo-nhan-dien.md section 3).
 * Optional: `lastOkAt` (time of the last good answer still on screen) and a retry button,
 * shown when the parent listens to `retry`.
 */
import { computed } from 'vue'

import IconError from '~icons/lucide/circle-x'
import IconRefresh from '~icons/lucide/refresh-cw'
import IconWarn from '~icons/lucide/triangle-alert'

import type { SourceStatus } from '@/api/client'
import { Button } from '@/components/ui/button'
import { useSourceState } from '@/composables/useSourceState'
import { formatDateTime, formatTime } from '@/lib/datetime'

const props = defineProps<{
  sources: SourceStatus[] | undefined
  lastOkAt?: number | string | null
  retrying?: boolean
  onRetry?: () => void
}>()
const { problems } = useSourceState(() => props.sources)
const lastOk = computed(() => (props.lastOkAt ? new Date(props.lastOkAt) : null))
</script>

<template>
  <div v-if="problems.length" class="grid gap-2" data-testid="source-error">
    <div
      v-for="(p, i) in problems"
      :key="p.name"
      role="alert"
      class="bg-elevated flex flex-wrap items-start gap-2.5 rounded-lg border px-3 py-2.5"
    >
      <IconError v-if="p.state === 'unavailable'" class="text-danger mt-0.5 size-4 flex-none" aria-hidden="true" />
      <IconWarn v-else class="text-warn mt-0.5 size-4 flex-none" aria-hidden="true" />
      <div class="min-w-0 flex-1">
        <div class="font-semibold">{{ p.message }}</div>
        <div v-if="p.detail" class="text-subtle text-small break-words">{{ p.detail }}</div>
        <div v-if="lastOk" class="text-subtle text-small" data-testid="source-last-ok">
          Dữ liệu tốt gần nhất lúc <time :datetime="lastOk.toISOString()" :title="formatDateTime(lastOk)">{{ formatTime(lastOk) }}</time>
        </div>
      </div>
      <Button
        v-if="onRetry && i === 0"
        variant="outline"
        size="sm"
        :disabled="retrying"
        data-testid="source-retry"
        @click="onRetry()"
      >
        <IconRefresh :class="retrying ? 'motion-safe:animate-spin' : ''" aria-hidden="true" />
        Thử lại
      </Button>
    </div>
  </div>
</template>
