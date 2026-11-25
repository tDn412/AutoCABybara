import './styles/main.css'
import 'vue-sonner/style.css'

import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'
import { createApp, nextTick } from 'vue'

import App from './App.vue'
import { announceReady } from './lib/ready'
import { followStoredTheme, initTheme } from './lib/theme'
import { makeRouter } from './router'

// Apply the theme (remembered, else system) before the first paint so a reload does not flash.
initTheme()
followStoredTheme()

/*
 * No staleTime on purpose: every page refetches its data when it mounts, so the sample always
 * shows fresh data. Set staleTime per query (as useMe does) when a refetch on each visit costs
 * too much. retry: 1 retries a failed request once before the page shows its error state.
 */
const queryClient = new QueryClient({
  defaultOptions: { queries: { refetchOnWindowFocus: false, retry: 1 } },
})
const router = makeRouter()

createApp(App).use(VueQueryPlugin, { queryClient }).use(router).mount('#app')

// The first page is on screen once the router resolved and Vue rendered it: tell the portal.
void router.isReady().then(() => nextTick(() => announceReady()))
