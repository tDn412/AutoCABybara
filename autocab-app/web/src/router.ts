/*
 * Routes of the app. History uses the app base (import.meta.env.BASE_URL) so the app works
 * under /a/<id>/ as well as at /. Add a page: one entry here (with meta.title), one file
 * under src/pages/.
 */
import { nextTick } from 'vue'
import { createRouter, createWebHistory, START_LOCATION, type RouteRecordRaw } from 'vue-router'

declare module 'vue-router' {
  interface RouteMeta {
    /** Page name, shown in the browser tab as "<title> · <VITE_APP_TITLE>". */
    title?: string
  }
}

export const routes: RouteRecordRaw[] = [
  { path: '/', component: () => import('@/pages/notes/NotesListPage.vue'), meta: { title: 'Ghi chú' } },
  { path: '/notes/new', component: () => import('@/pages/notes/NoteFormPage.vue'), meta: { title: 'Tạo ghi chú' } },
  {
    path: '/notes/:noteId',
    component: () => import('@/pages/notes/NoteDetailPage.vue'),
    props: true,
    meta: { title: 'Chi tiết ghi chú' },
  },
  {
    path: '/notes/:noteId/edit',
    component: () => import('@/pages/notes/NoteFormPage.vue'),
    props: true,
    meta: { title: 'Sửa ghi chú' },
  },
  { path: '/dashboard', component: () => import('@/pages/dashboard/DashboardPage.vue'), meta: { title: 'Tổng quan' } },
  {
    path: '/:pathMatch(.*)*',
    component: () => import('@/pages/errors/NotFoundPage.vue'),
    meta: { title: 'Không tìm thấy trang' },
  },
]

export function pageTitle(title: string | undefined, appTitle: string = import.meta.env.VITE_APP_TITLE ?? ''): string {
  return title ? `${title} · ${appTitle}` : appTitle
}

/*
 * After each navigation: the tab shows the page name, and focus moves to <main> so screen
 * readers and keyboard users start on the new page (not on the first load: focus stays where
 * the browser puts it).
 */
export function makeRouter(history = createWebHistory(import.meta.env.BASE_URL)) {
  const router = createRouter({
    history,
    routes,
    scrollBehavior: (_to, _from, saved) => saved ?? { top: 0 },
  })
  router.afterEach((to, from, failure) => {
    if (failure) return
    document.title = pageTitle(to.meta.title)
    if (from === START_LOCATION) return
    void nextTick(() => document.getElementById('main')?.focus({ preventScroll: true }))
  })
  return router
}
