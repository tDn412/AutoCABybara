<script setup lang="ts">
// Any path without a route: 404 inside the shell, with a way back.
import { RouterLink } from 'vue-router'

import IconArrowLeft from '~icons/lucide/arrow-left'
import IconFileQuestion from '~icons/lucide/file-question'

import { buttonVariants } from '@/components/ui/button'
</script>

<template>
  <section class="grid min-h-[50vh] place-items-center" data-testid="page-404">
    <div class="grid max-w-md justify-items-center gap-3 text-center">
      <span class="bg-elevated border-line text-subtle grid size-12 place-items-center rounded-xl border" aria-hidden="true">
        <IconFileQuestion class="size-6" />
      </span>
      <h1>Không tìm thấy trang</h1>
      <p class="text-subtle m-0">Đường dẫn này không có trong ứng dụng, hoặc đã bị đổi (lỗi 404).</p>
      <RouterLink to="/" :class="buttonVariants({ variant: 'outline' })" class="mt-2 no-underline">
        <IconArrowLeft aria-hidden="true" />Về trang Ghi chú
      </RouterLink>
    </div>
  </section>
</template>
