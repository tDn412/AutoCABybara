<script setup lang="ts">
/*
 * Sample "form" page, create (/notes/new) and edit (/notes/:noteId/edit). Length hints on
 * the client; the server stays the judge: a 422 problem is shown next to its field
 * (errors[].loc), other problems above the form. Submit is disabled while saving.
 * The server copy fills the form once, and again on a refetch only while the user has not
 * typed anything. Create follows `can_write` of /me, edit follows `can_edit` of the note
 * (its owner, a writer of the app or an admin). Without the right the page shows a
 * no-permission state (the backend still answers 403); null (OpenFGA did not answer) is a
 * "could not check" state, never "no permission".
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'
import { computed, nextTick, ref, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { toast } from 'vue-sonner'

import IconError from '~icons/lucide/circle-x'
import IconLoader from '~icons/lucide/loader-circle'
import IconLock from '~icons/lucide/lock'

import { api, ApiError, fieldErrors, problemText, unwrap, type Note, type NoteDetail } from '@/api/client'
import EmptyState from '@/components/common/EmptyState.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import PageHeader from '@/components/common/PageHeader.vue'
import { Button, buttonVariants } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { useMe } from '@/composables/useMe'

import { BODY_MAX, notesKeys, TITLE_MAX } from './notes'

const FIELDS = ['title', 'body'] as const
type Field = (typeof FIELDS)[number]

const props = defineProps<{ noteId?: string }>()
const isEdit = computed(() => props.noteId !== undefined)

const router = useRouter()
const queryClient = useQueryClient()
const { me, permissionUnknown: meUnknown } = useMe()

const title = ref('')
const body = ref('')
const serverErrors = ref<Partial<Record<Field, string>>>({})
const formError = ref('')
const errorBox = ref<HTMLElement | null>(null)

const existing = useQuery({
  queryKey: computed(() => notesKeys.detail(props.noteId ?? '')),
  queryFn: () =>
    api.GET('/api/v1/notes/{note_id}', { params: { path: { note_id: props.noteId ?? '' } } }).then(unwrap),
  enabled: isEdit,
  retry: false,
})

// The right that applies: can_edit of the note (edit) or can_write of /me (create).
// Undefined while it loads; null means OpenFGA did not answer, which is not "no permission".
const right = computed<boolean | null | undefined>(() =>
  isEdit.value ? existing.data.value?.can_edit : me.value?.can_write,
)
const forbidden = computed(() => right.value === false)
const permissionUnknown = computed(() => (isEdit.value ? right.value === null : meUnknown.value))

const loaded = ref<{ title: string; body: string } | null>(null)
const dirty = computed(
  () => loaded.value !== null && (title.value !== loaded.value.title || body.value !== loaded.value.body),
)
watch(
  () => existing.data.value,
  (note) => {
    if (!note || dirty.value) return
    loaded.value = { title: note.title, body: note.body }
    title.value = note.title
    body.value = note.body
  },
  { immediate: true },
)

const titleHint = computed(() => {
  const n = title.value.trim().length
  if (n === 0) return 'Bắt buộc nhập tiêu đề'
  if (n > TITLE_MAX) return `Tiêu đề dài hơn ${TITLE_MAX} ký tự`
  return null
})
const bodyHint = computed(() => (body.value.length > BODY_MAX ? `Nội dung dài hơn ${BODY_MAX} ký tự` : null))
const valid = computed(() => titleHint.value === null && bodyHint.value === null)

watch([title, body], () => {
  serverErrors.value = {}
  formError.value = ''
})

const save = useMutation({
  mutationFn: (): Promise<Note> => {
    const payload = { title: title.value.trim(), body: body.value }
    if (props.noteId === undefined) return api.POST('/api/v1/notes', { body: payload }).then(unwrap)
    return api
      .PATCH('/api/v1/notes/{note_id}', { params: { path: { note_id: props.noteId } }, body: payload })
      .then(unwrap)
  },
  onSuccess: async (note) => {
    toast.success(isEdit.value ? 'Đã lưu ghi chú' : 'Đã tạo ghi chú')
    // POST and PATCH answer NoteOut: whoever just created or changed the note may edit it
    // (owner, writer or admin); the refetch below brings the server's answer.
    const detail: NoteDetail = { ...note, can_edit: true }
    queryClient.setQueryData(notesKeys.detail(note.note_id), detail)
    await queryClient.invalidateQueries({ queryKey: notesKeys.all })
    await router.push(`/notes/${encodeURIComponent(note.note_id)}`)
  },
  onError: async (e) => {
    const mapped = e instanceof ApiError && e.status === 422 ? fieldErrors(e.problem, FIELDS) : null
    serverErrors.value = mapped?.fields ?? {}
    formError.value = mapped ? mapped.other.join('; ') : problemText(e)
    await nextTick()
    errorBox.value?.focus()
  },
})

function submit(): void {
  formError.value = ''
  if (valid.value && !save.isPending.value) save.mutate()
}

const cancelTo = computed(() => (props.noteId ? `/notes/${encodeURIComponent(props.noteId)}` : '/'))
</script>

<template>
  <section class="grid max-w-3xl gap-6" data-testid="note-form-page">
    <PageHeader :title="isEdit ? 'Sửa ghi chú' : 'Tạo ghi chú'" />

    <EmptyState
      v-if="forbidden"
      :icon="IconLock"
      :title="isEdit ? 'Bạn không có quyền sửa ghi chú' : 'Bạn không có quyền tạo ghi chú'"
      :description="
        isEdit
          ? 'Chỉ người tạo ghi chú, người được cấp quyền ghi của ứng dụng (mặc định nhóm team-aiops) hoặc quản trị nền tảng sửa được ghi chú này.'
          : 'Chỉ người được cấp quyền ghi của ứng dụng (mặc định nhóm team-aiops) hoặc quản trị nền tảng tạo được ghi chú.'
      "
      data-testid="no-permission"
    />

    <EmptyState
      v-else-if="permissionUnknown"
      :icon="IconLock"
      title="Không kiểm được quyền (openfga)"
      description="Dịch vụ phân quyền không trả lời nên chưa mở được biểu mẫu. Thử lại sau."
      data-testid="permission-unknown"
    />

    <div v-else-if="isEdit && existing.isPending.value" class="text-subtle flex items-center gap-2 py-6" role="status">
      <IconLoader class="size-4 animate-spin motion-reduce:animate-none" aria-hidden="true" />
      Đang tải ghi chú
    </div>

    <ErrorState
      v-else-if="isEdit && existing.isError.value"
      :title="existing.error.value instanceof ApiError && existing.error.value.status === 404 ? 'Không tìm thấy ghi chú' : 'Không tải được ghi chú'"
      :detail="problemText(existing.error.value)"
      :retryable="!(existing.error.value instanceof ApiError && existing.error.value.status === 404)"
      :retrying="existing.isFetching.value"
      @retry="existing.refetch()"
    />

    <form v-else class="grid gap-6" novalidate @submit.prevent="submit">
      <div
        v-if="formError"
        ref="errorBox"
        tabindex="-1"
        role="alert"
        class="bg-base flex items-start gap-2.5 rounded-lg border px-3 py-2.5 focus-visible:outline-none"
        data-testid="form-error"
      >
        <IconError class="text-danger mt-0.5 size-4 flex-none" aria-hidden="true" />
        <div class="grid gap-0.5">
          <div class="font-medium">Chưa lưu được ghi chú</div>
          <div class="text-small">{{ formError }}</div>
        </div>
      </div>

      <fieldset class="bg-base m-0 grid gap-4 rounded-lg border p-4 sm:p-5">
        <legend class="sr-only">Nội dung ghi chú</legend>
        <div class="grid gap-1.5">
          <div class="flex items-baseline justify-between gap-2">
            <label for="note-title" class="font-medium">Tiêu đề <span class="text-subtle font-normal">(bắt buộc)</span></label>
            <span class="text-subtle text-label tabular-nums" aria-hidden="true">{{ title.trim().length }}/{{ TITLE_MAX }}</span>
          </div>
          <Input
            id="note-title"
            v-model="title"
            autocomplete="off"
            :aria-invalid="Boolean(serverErrors.title) || undefined"
            aria-describedby="note-title-hint"
            data-testid="title"
          />
          <span
            id="note-title-hint"
            class="text-small"
            :class="serverErrors.title ? 'text-text' : 'text-subtle'"
            data-testid="title-hint"
          >
            <IconError v-if="serverErrors.title" class="text-danger mr-1 inline size-3.5 align-[-2px]" aria-hidden="true" />{{ serverErrors.title ?? titleHint ?? `Tối đa ${TITLE_MAX} ký tự` }}
          </span>
        </div>
        <div class="grid gap-1.5">
          <div class="flex items-baseline justify-between gap-2">
            <label for="note-body" class="font-medium">Nội dung</label>
            <span class="text-subtle text-label tabular-nums" aria-hidden="true">{{ body.length }}/{{ BODY_MAX }}</span>
          </div>
          <Textarea
            id="note-body"
            v-model="body"
            class="min-h-40"
            :aria-invalid="Boolean(serverErrors.body) || undefined"
            aria-describedby="note-body-hint"
            data-testid="body"
          />
          <span
            id="note-body-hint"
            class="text-small"
            :class="serverErrors.body ? 'text-text' : 'text-subtle'"
            data-testid="body-hint"
          >
            <IconError v-if="serverErrors.body" class="text-danger mr-1 inline size-3.5 align-[-2px]" aria-hidden="true" />{{ serverErrors.body ?? bodyHint ?? `Không bắt buộc, tối đa ${BODY_MAX} ký tự` }}
          </span>
        </div>
      </fieldset>

      <div class="flex flex-wrap justify-end gap-2">
        <RouterLink :to="cancelTo" :class="buttonVariants({ variant: 'ghost' })" class="no-underline">Huỷ</RouterLink>
        <Button type="submit" :disabled="!valid || save.isPending.value" :aria-busy="save.isPending.value" data-testid="save-note">
          <IconLoader v-if="save.isPending.value" class="animate-spin motion-reduce:animate-none" aria-hidden="true" />
          {{ isEdit ? 'Lưu ghi chú' : 'Tạo ghi chú' }}
        </Button>
      </div>
    </form>
  </section>
</template>
