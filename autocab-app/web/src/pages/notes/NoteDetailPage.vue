<script setup lang="ts">
/*
 * Sample "detail" page: the fields of one note, Edit and Delete (outline danger button,
 * confirm dialog). The buttons follow `can_edit` of the note (owner, writer of the app or
 * admin), not `can_write` of /me: the author of a note may edit it without being a writer.
 * `can_edit: null` (OpenFGA did not answer) hides them and reports the source, unless the
 * shell already reports it from /me. A missing note shows a not-found state, other errors an error state.
 * After a delete the page leaves first, then drops the note from the cache: dropping it while
 * the page is still mounted would refetch it and flash "not found".
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { toast } from 'vue-sonner'

import IconArrowLeft from '~icons/lucide/arrow-left'
import IconFileQuestion from '~icons/lucide/file-question'
import IconLoader from '~icons/lucide/loader-circle'
import IconPencil from '~icons/lucide/pencil'
import IconTrash from '~icons/lucide/trash-2'

import { api, ApiError, problemText, unwrap, type SourceStatus } from '@/api/client'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import SourceError from '@/components/common/SourceError.vue'
import { Button, buttonVariants } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useMe } from '@/composables/useMe'
import { formatDateTime } from '@/lib/datetime'

import { notesKeys } from './notes'

const props = defineProps<{ noteId: string }>()

const router = useRouter()
const queryClient = useQueryClient()
const { permissionUnknown } = useMe()

const note = useQuery({
  queryKey: computed(() => notesKeys.detail(props.noteId)),
  queryFn: () => api.GET('/api/v1/notes/{note_id}', { params: { path: { note_id: props.noteId } } }).then(unwrap),
  retry: false,
})
const notFound = computed(() => note.error.value instanceof ApiError && note.error.value.status === 404)
const canEdit = computed(() => note.data.value?.can_edit === true)
// One openfga box on screen: the shell shows its own when /me could not check either.
const authzSources = computed<SourceStatus[]>(() =>
  note.data.value?.can_edit === null && !permissionUnknown.value
    ? [
        {
          name: 'openfga',
          state: 'unavailable',
          checked_at: new Date(note.dataUpdatedAt.value).toISOString(),
          detail: 'Không kiểm được quyền sửa ghi chú này (openfga): nút sửa, xoá đang ẩn.',
        },
      ]
    : [],
)

const confirmOpen = ref(false)
function setConfirmOpen(open: boolean): void {
  if (!remove.isPending.value) confirmOpen.value = open
}
const remove = useMutation({
  mutationFn: () => api.DELETE('/api/v1/notes/{note_id}', { params: { path: { note_id: props.noteId } } }).then(unwrap),
  onSuccess: async () => {
    const noteId = props.noteId
    confirmOpen.value = false
    toast.success('Đã xoá ghi chú')
    await router.push('/')
    queryClient.removeQueries({ queryKey: notesKeys.detail(noteId) })
    void queryClient.invalidateQueries({ queryKey: notesKeys.all })
  },
  onError: (e) => {
    toast.error(`Chưa xoá được ghi chú: ${problemText(e)}`)
  },
})
</script>

<template>
  <section class="grid gap-6" data-testid="note-detail-page">
    <RouterLink to="/" class="text-subtle hover:text-text inline-flex w-fit items-center gap-1.5 no-underline">
      <IconArrowLeft class="size-4" aria-hidden="true" />Ghi chú
    </RouterLink>

    <div v-if="note.isPending.value" class="text-subtle flex items-center gap-2 py-6" role="status">
      <IconLoader class="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      Đang tải ghi chú
    </div>

    <EmptyState
      v-else-if="notFound"
      :icon="IconFileQuestion"
      title="Không tìm thấy ghi chú"
      description="Ghi chú này không có hoặc đã bị xoá."
      data-testid="note-not-found"
    />

    <ErrorState
      v-else-if="note.isError.value"
      title="Không tải được ghi chú"
      :detail="problemText(note.error.value)"
      retryable
      :retrying="note.isFetching.value"
      @retry="note.refetch()"
    />

    <template v-else-if="note.data.value">
      <SourceError :sources="authzSources" :retrying="note.isFetching.value" :on-retry="() => note.refetch()" />
      <PageHeader :title="note.data.value.title">
        <template v-if="canEdit" #actions>
          <RouterLink
            :to="`/notes/${encodeURIComponent(noteId)}/edit`"
            :class="buttonVariants({ variant: 'outline' })"
            class="no-underline"
            data-testid="edit-note"
          >
            <IconPencil aria-hidden="true" />Sửa
          </RouterLink>
          <Button variant="destructive" data-testid="delete-note" @click="confirmOpen = true">
            <IconTrash aria-hidden="true" />Xoá
          </Button>
        </template>
      </PageHeader>

      <dl class="bg-base m-0 grid gap-x-6 gap-y-3 rounded-lg border p-4 sm:grid-cols-[10rem_minmax(0,1fr)] sm:p-5">
        <dt class="text-subtle">Mã ghi chú</dt>
        <dd class="m-0 font-mono break-all">{{ note.data.value.note_id }}</dd>
        <dt class="text-subtle">Người tạo</dt>
        <dd class="m-0">{{ note.data.value.created_by }}</dd>
        <dt class="text-subtle">Tạo lúc</dt>
        <dd class="m-0 tabular-nums">{{ formatDateTime(note.data.value.created_at) }}</dd>
        <dt class="text-subtle">Cập nhật lúc</dt>
        <dd class="m-0 tabular-nums">{{ formatDateTime(note.data.value.updated_at) }}</dd>
        <dt class="text-subtle">Nội dung</dt>
        <dd class="m-0 break-words whitespace-pre-wrap">
          <template v-if="note.data.value.body">{{ note.data.value.body }}</template>
          <span v-else class="text-subtle">Không có nội dung</span>
        </dd>
      </dl>
    </template>

    <Dialog :open="confirmOpen" @update:open="setConfirmOpen">
      <DialogContent class="sm:max-w-md" data-testid="delete-dialog">
        <DialogHeader>
          <DialogTitle>Xoá ghi chú?</DialogTitle>
          <DialogDescription>
            <span class="text-text font-medium">{{ note.data.value?.title }}</span> sẽ bị xoá hẳn, không khôi phục được.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter class="gap-2">
          <Button type="button" variant="outline" :disabled="remove.isPending.value" @click="setConfirmOpen(false)">Huỷ</Button>
          <Button
            type="button"
            variant="destructive"
            :disabled="remove.isPending.value"
            data-testid="confirm-delete"
            @click="remove.mutate()"
          >
            <IconLoader v-if="remove.isPending.value" class="animate-spin motion-reduce:animate-none" aria-hidden="true" />
            <IconTrash v-else aria-hidden="true" />
            Xoá ghi chú
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </section>
</template>
