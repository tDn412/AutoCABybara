<script setup lang="ts">
/*
 * Sample "list" page: filter (debounced), table, "Tải thêm" with the cursor of the API.
 * Loading, error, empty and data are four separate states (handbook 05, rule 7). While a new
 * filter loads, the previous rows stay on screen; a failed refresh keeps them and says so.
 */
import { keepPreviousData, useInfiniteQuery } from '@tanstack/vue-query'
import { refDebounced } from '@vueuse/core'
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'

import IconLoader from '~icons/lucide/loader-circle'
import IconNotes from '~icons/lucide/notebook-text'
import IconPlus from '~icons/lucide/plus'
import IconSearch from '~icons/lucide/search'

import { api, problemText, unwrap } from '@/api/client'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { Button, buttonVariants } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useMe } from '@/composables/useMe'
import { formatDateTime } from '@/lib/datetime'

import { notesKeys, PAGE_SIZE } from './notes'

const { canWrite } = useMe()

const filter = ref('')
const q = refDebounced(computed(() => filter.value.trim()), 300)

const notes = useInfiniteQuery({
  queryKey: computed(() => notesKeys.list(q.value)),
  queryFn: ({ pageParam, queryKey: [, , filterText] }) =>
    api
      .GET('/api/v1/notes', {
        params: { query: { limit: PAGE_SIZE, cursor: pageParam ?? undefined, q: filterText || undefined } },
      })
      .then(unwrap),
  initialPageParam: null as string | null,
  getNextPageParam: (last) => last.next_cursor ?? undefined,
  placeholderData: keepPreviousData,
})

const items = computed(() => notes.data.value?.pages.flatMap((p) => p.items) ?? [])
const firstLoad = computed(() => notes.isPending.value)
const lastOkAt = computed(() => (notes.dataUpdatedAt.value ? new Date(notes.dataUpdatedAt.value) : null))
</script>

<template>
  <section class="grid gap-6" data-testid="notes-list-page">
    <PageHeader title="Ghi chú" description="Ghi chú của nhóm, mới nhất trước.">
      <template v-if="canWrite" #actions>
        <RouterLink to="/notes/new" :class="buttonVariants()" class="no-underline" data-testid="create-note">
          <IconPlus aria-hidden="true" />Tạo ghi chú
        </RouterLink>
      </template>
    </PageHeader>

    <div class="relative max-w-sm">
      <IconSearch class="text-subtle pointer-events-none absolute top-2 left-2.5 size-4" aria-hidden="true" />
      <label for="notes-filter" class="sr-only">Lọc theo tiêu đề hoặc nội dung</label>
      <Input
        id="notes-filter"
        v-model="filter"
        type="search"
        class="pl-8"
        placeholder="Lọc theo tiêu đề hoặc nội dung"
        autocomplete="off"
        data-testid="notes-filter"
      />
    </div>

    <div v-if="firstLoad" class="text-subtle flex items-center gap-2 py-6" role="status" data-testid="notes-loading">
      <IconLoader class="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      Đang tải danh sách ghi chú
    </div>

    <ErrorState
      v-else-if="notes.isError.value && items.length === 0"
      title="Không tải được danh sách ghi chú"
      :detail="problemText(notes.error.value)"
      retryable
      :retrying="notes.isFetching.value"
      @retry="notes.refetch()"
    />

    <EmptyState
      v-else-if="items.length === 0"
      :icon="IconNotes"
      :title="q ? 'Không có ghi chú nào khớp bộ lọc' : 'Chưa có ghi chú nào'"
      :description="q ? 'Thử từ khoá khác hoặc xoá bộ lọc.' : 'Ghi chú do nhóm tạo sẽ hiện ở đây.'"
      data-testid="notes-empty"
    />

    <template v-else>
      <ErrorState
        v-if="notes.isRefetchError.value"
        title="Không làm mới được danh sách ghi chú"
        :detail="problemText(notes.error.value)"
        :last-ok-at="lastOkAt"
        retryable
        :retrying="notes.isFetching.value"
        @retry="notes.refetch()"
      />
      <div class="bg-base rounded-lg border" :aria-busy="notes.isPlaceholderData.value">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Tiêu đề</TableHead>
              <TableHead>Người tạo</TableHead>
              <TableHead class="text-right">Cập nhật</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-for="n in items" :key="n.note_id">
              <TableCell class="max-w-[28rem]">
                <RouterLink :to="`/notes/${encodeURIComponent(n.note_id)}`" class="text-text block truncate font-medium">{{ n.title }}</RouterLink>
              </TableCell>
              <TableCell class="text-subtle">{{ n.created_by }}</TableCell>
              <TableCell class="text-subtle text-right tabular-nums">{{ formatDateTime(n.updated_at) }}</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
      <ErrorState
        v-if="notes.isFetchNextPageError.value"
        title="Không tải được trang tiếp theo"
        :detail="problemText(notes.error.value)"
        retryable
        :retrying="notes.isFetchingNextPage.value"
        @retry="notes.fetchNextPage()"
      />
      <div v-if="notes.hasNextPage.value" class="flex justify-center">
        <Button
          variant="outline"
          :disabled="notes.isFetchingNextPage.value"
          data-testid="load-more"
          @click="notes.fetchNextPage()"
        >
          <IconLoader v-if="notes.isFetchingNextPage.value" class="animate-spin motion-reduce:animate-none" aria-hidden="true" />
          Tải thêm
        </Button>
      </div>
    </template>
  </section>
</template>
