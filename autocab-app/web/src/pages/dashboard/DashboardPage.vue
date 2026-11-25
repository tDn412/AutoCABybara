<script setup lang="ts">
/*
 * Sample "dashboard" page: three tiles from /api/v1/notes/stats. A real 0 shows "0"; an
 * error shows the error state, never a 0 in place of missing data (handbook 05 checklist 5).
 * A failed refresh keeps the last tiles and shows the error above them.
 */
import { useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import IconLoader from '~icons/lucide/loader-circle'
import IconRefresh from '~icons/lucide/refresh-cw'

import { api, problemText, unwrap } from '@/api/client'
import ErrorState from '@/components/common/ErrorState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { Button } from '@/components/ui/button'
import { formatDateTime } from '@/lib/datetime'

import { notesKeys } from '../notes/notes'

const stats = useQuery({
  queryKey: notesKeys.stats,
  queryFn: () => api.GET('/api/v1/notes/stats').then(unwrap),
})

const number = new Intl.NumberFormat('vi-VN')
const data = computed(() => stats.data.value)
const lastOkAt = computed(() => (stats.dataUpdatedAt.value ? new Date(stats.dataUpdatedAt.value) : null))
</script>

<template>
  <section class="grid gap-6" data-testid="dashboard-page">
    <PageHeader title="Tổng quan">
      <template #description>
        <template v-if="data">Số liệu lúc {{ formatDateTime(data.generated_at) }}</template>
        <template v-else>Số liệu ghi chú của nhóm</template>
      </template>
      <template #actions>
        <Button variant="outline" :disabled="stats.isFetching.value" @click="stats.refetch()">
          <IconRefresh :class="stats.isFetching.value ? 'motion-safe:animate-spin' : ''" aria-hidden="true" />Làm mới
        </Button>
      </template>
    </PageHeader>

    <div v-if="stats.isPending.value" class="text-subtle flex items-center gap-2 py-6" role="status">
      <IconLoader class="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      Đang tải số liệu
    </div>

    <ErrorState
      v-else-if="stats.isError.value && !data"
      title="Không tải được số liệu ghi chú"
      :detail="problemText(stats.error.value)"
      retryable
      :retrying="stats.isFetching.value"
      @retry="stats.refetch()"
    />

    <ErrorState
      v-if="stats.isRefetchError.value"
      title="Không làm mới được số liệu"
      :detail="problemText(stats.error.value)"
      :last-ok-at="lastOkAt"
      retryable
      :retrying="stats.isFetching.value"
      @retry="stats.refetch()"
    />

    <div v-if="data" class="grid gap-4 md:grid-cols-3">
      <div class="bg-base grid content-start gap-1 rounded-lg border p-4" data-testid="tile-total">
        <div class="text-subtle text-small">Tổng số ghi chú</div>
        <div class="text-strong text-page-title font-semibold tabular-nums">{{ number.format(data.total) }}</div>
      </div>
      <div class="bg-base grid content-start gap-1 rounded-lg border p-4" data-testid="tile-week">
        <div class="text-subtle text-small">Tạo trong 7 ngày qua</div>
        <div class="text-strong text-page-title font-semibold tabular-nums">{{ number.format(data.created_last_7_days) }}</div>
      </div>
      <div class="bg-base grid content-start gap-2 rounded-lg border p-4" data-testid="tile-authors">
        <div class="text-subtle text-small">Người tạo nhiều nhất</div>
        <ol v-if="data.top_authors.length" class="m-0 grid list-none gap-1 p-0">
          <li v-for="a in data.top_authors" :key="a.username" class="flex items-baseline justify-between gap-3">
            <span class="truncate">{{ a.username }}</span>
            <span class="tabular-nums">{{ number.format(a.count) }} <span class="text-subtle">ghi chú</span></span>
          </li>
        </ol>
        <p v-else class="text-subtle m-0">Chưa có ai tạo ghi chú.</p>
      </div>
    </div>
  </section>
</template>
