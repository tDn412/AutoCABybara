import { queryOptions, useQuery } from '@tanstack/vue-query'
import { computed } from 'vue'

import { api, unwrap, type Me, type SourceStatus } from '@/api/client'

export const meQueryOptions = queryOptions({
  queryKey: ['me'] as const,
  queryFn: (): Promise<Me> => api.GET('/api/v1/me').then(unwrap),
  staleTime: 5 * 60_000,
})

/**
 * The caller (username, groups from the gateway headers) and whether they may write notes;
 * cached for the session.
 *
 * - `canWrite`: the API answered `can_write: true` (writer on the app in OpenFGA). The UI
 *   only hides buttons; the backend checks again and answers 403.
 * - `permissionUnknown`: `can_write: null`, OpenFGA did not answer. Write buttons stay
 *   hidden and `authzSources` holds the failed source for SourceError: never shown as
 *   "no permission".
 */
export function useMe() {
  const query = useQuery(meQueryOptions)
  const me = computed(() => query.data.value)
  const canWrite = computed(() => me.value?.can_write === true)
  const permissionUnknown = computed(() => me.value !== undefined && me.value.can_write === null)
  const authzSources = computed<SourceStatus[]>(() =>
    permissionUnknown.value
      ? (me.value?.sources ?? [])
          .filter((s) => s.name === 'openfga' && s.state !== 'ok')
          .map((s) => ({ ...s, detail: 'Không kiểm được quyền (openfga): nút tạo, sửa, xoá đang ẩn.' }))
      : [],
  )
  return { ...query, me, canWrite, permissionUnknown, authzSources }
}
