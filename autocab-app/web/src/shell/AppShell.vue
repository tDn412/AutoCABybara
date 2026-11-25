<script setup lang="ts">
/*
 * Layout of every page of the app (handbook 05, rule 3): a top bar (logo, app title, current
 * user, light/dark) and a short nav, then the page. Inside the portal iframe the portal
 * already shows its own sidebar and top bar, so the top bar and logo are hidden.
 */
import { computed } from 'vue'
import { RouterLink, RouterView } from 'vue-router'

import IconMoon from '~icons/lucide/moon'
import IconSun from '~icons/lucide/sun'
import IconUser from '~icons/lucide/circle-user'
import IconWarn from '~icons/lucide/triangle-alert'

import { ApiError, problemText } from '@/api/client'
import Logo from '@/brand/Logo.vue'
import ErrorState from '@/components/common/ErrorState.vue'
import SourceError from '@/components/common/SourceError.vue'
import { TooltipProvider } from '@/components/ui/tooltip'
import { useMe } from '@/composables/useMe'
import { isEmbedded } from '@/lib/embed'
import { useTheme } from '@/lib/theme'

const NAV = [
  { id: 'notes', to: '/', label: 'Ghi chú', exact: true, writersOnly: false },
  { id: 'new', to: '/notes/new', label: 'Tạo ghi chú', exact: true, writersOnly: true },
  { id: 'dashboard', to: '/dashboard', label: 'Tổng quan', exact: false, writersOnly: false },
] as const

const title = import.meta.env.VITE_APP_TITLE
const embedded = isEmbedded()
const { me, error: meError, canWrite, authzSources, refetch: refetchMe, isFetching: meFetching } = useMe()
const { theme, toggle: toggleTheme } = useTheme()

const nav = computed(() => NAV.filter((item) => !item.writersOnly || canWrite.value))
const unauthenticated = computed(() => meError.value instanceof ApiError && meError.value.status === 401)
const meFailed = computed(() => meError.value !== null && !unauthenticated.value)

/*
 * The skip link moves focus itself: with history routing a "#main" hash would become a route
 * change (and a new history entry) instead of a jump inside the page.
 */
function skipToMain(): void {
  document.getElementById('main')?.focus()
}
const groupsText = computed(() => me.value?.groups.join(', ') ?? '')
const themeLabel = computed(() => (theme.value === 'dark' ? 'Chuyển sang sáng' : 'Chuyển sang tối'))
</script>

<template>
  <TooltipProvider :delay-duration="300">
    <a
      href="#main"
      class="bg-primary text-accent-fg fixed top-2 left-2 z-[60] -translate-y-16 rounded-md px-3 py-1.5 font-medium no-underline focus:translate-y-0"
      @click.prevent="skipToMain"
    >Bỏ qua tới nội dung</a>

    <div class="flex min-h-screen flex-col" data-testid="app-shell" :data-embedded="embedded">
      <header
        v-if="!embedded"
        class="bg-base/90 border-hairline supports-[backdrop-filter]:bg-base/75 sticky top-0 z-30 flex h-[var(--topbar-h)] items-center justify-between gap-3 border-b px-4 backdrop-blur-md md:px-6"
        data-testid="topbar"
      >
        <RouterLink to="/" class="flex min-w-0 items-center gap-2 no-underline" :aria-label="`${title}, về trang Ghi chú`">
          <Logo :show-word="false" :size="24" />
          <span class="text-strong truncate font-semibold">{{ title }}</span>
        </RouterLink>
        <div class="flex flex-none items-center gap-1.5">
          <span
            v-if="me"
            class="text-subtle text-small inline-flex max-w-[40vw] items-center gap-1.5"
            :title="groupsText ? `Nhóm: ${groupsText}` : 'Chưa thuộc nhóm nào'"
            data-testid="me"
          >
            <IconUser class="size-4 flex-none" aria-hidden="true" />
            <span class="text-text truncate font-medium">{{ me.username }}</span>
            <span v-if="groupsText" class="hidden truncate md:inline">{{ groupsText }}</span>
          </span>
          <button
            type="button"
            class="text-subtle hover:bg-recessed hover:text-text grid size-8 cursor-pointer place-items-center rounded-md border-0 bg-transparent"
            :title="themeLabel"
            :aria-label="themeLabel"
            data-testid="theme-toggle"
            @click="toggleTheme"
          >
            <IconSun v-if="theme === 'dark'" class="size-4" aria-hidden="true" />
            <IconMoon v-else class="size-4" aria-hidden="true" />
          </button>
        </div>
      </header>

      <nav class="border-hairline relative overflow-x-auto border-b px-4 md:px-6" aria-label="Điều hướng">
        <ul class="m-0 flex list-none gap-1 p-0">
          <li v-for="item in nav" :key="item.id">
            <RouterLink
              v-slot="{ href, navigate, isActive, isExactActive }"
              :to="item.to"
              custom
            >
              <a
                :href="href"
                class="-mb-px inline-flex h-10 items-center border-b-2 px-2 whitespace-nowrap no-underline focus-visible:-outline-offset-2"
                :class="(item.exact ? isExactActive : isActive)
                  ? 'text-accent-text border-primary font-medium'
                  : 'text-subtle hover:text-text border-transparent'"
                :aria-current="(item.exact ? isExactActive : isActive) ? 'page' : undefined"
                :data-testid="`nav-${item.id}`"
                @click="navigate"
              >{{ item.label }}</a>
            </RouterLink>
          </li>
        </ul>
      </nav>

      <main id="main" class="mx-auto grid w-full max-w-[1240px] gap-6 px-4 pt-5 pb-10 outline-none md:px-6" tabindex="-1">
        <div v-if="unauthenticated" class="bg-elevated flex items-start gap-2.5 rounded-lg border px-3 py-2.5" role="alert">
          <IconWarn class="text-danger mt-0.5 size-4 flex-none" aria-hidden="true" />
          <div>
            <div class="font-semibold">Chưa đăng nhập hoặc phiên đã hết</div>
            <div class="text-small text-subtle">Tải lại trang để đăng nhập.</div>
          </div>
        </div>
        <ErrorState
          v-if="meFailed"
          title="Không tải được thông tin người dùng"
          retryable
          :retrying="meFetching"
          data-testid="me-error"
          @retry="refetchMe()"
        >
          <span class="block">{{ problemText(meError) }}</span>
          <span class="block">Nút tạo, sửa, xoá chỉ hiện khi tải được nhóm của bạn.</span>
        </ErrorState>
        <SourceError :sources="authzSources" :retrying="meFetching" :on-retry="() => refetchMe()" />
        <RouterView v-slot="{ Component, route }">
          <component :is="Component" :key="route.path" />
        </RouterView>
      </main>
    </div>
  </TooltipProvider>
</template>
