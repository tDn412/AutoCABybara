<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
/*
 * A block whose data could not be loaded (checklist 15, bo-nhan-dien.md section 7 rule 4):
 * says what failed, in the block itself, with "Thử lại" when a retry is given. Colour only
 * on the icon.
 */
import IconError from '~icons/lucide/circle-x'
import IconRetry from '~icons/lucide/rotate-cw'

import { formatDateTime } from '@/lib/datetime'

defineProps<{
  title: string
  detail?: string | null
  /** Time of the last good data, shown as "Dữ liệu đúng lần cuối lúc dd/MM/yyyy HH:mm". */
  lastOkAt?: string | Date | null
  retryable?: boolean
  retrying?: boolean
}>()
const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <div class="bg-base flex flex-wrap items-start gap-x-3 gap-y-2 rounded-lg border px-4 py-3" role="alert">
    <IconError class="text-danger mt-0.5 size-4 flex-none" aria-hidden="true" />
    <div class="min-w-0 flex-1">
      <div class="font-semibold">{{ title }}</div>
      <div v-if="detail || $slots.default" class="text-subtle text-small break-words">
        <slot>{{ detail }}</slot>
      </div>
      <div v-if="lastOkAt" class="text-subtle text-label num mt-0.5">
        Dữ liệu đúng lần cuối lúc {{ formatDateTime(lastOkAt) }}
      </div>
    </div>
    <button
      v-if="retryable"
      type="button"
      class="border-input bg-base text-text hover:bg-recessed inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-md border px-3 text-sm font-medium disabled:opacity-50"
      :disabled="retrying"
      :aria-busy="retrying"
      @click="emit('retry')"
    >
      <IconRetry class="size-4" :class="retrying ? 'animate-spin' : ''" aria-hidden="true" />Thử lại
    </button>
  </div>
</template>
