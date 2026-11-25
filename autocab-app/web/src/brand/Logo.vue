<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
/*
 * Logo sample 1 (docs/plan/bo-nhan-dien.md section 5): the letter A made of three linked
 * network nodes in a rounded red square, then the word "AIOps" with "AI" in red.
 * The square is always --brand-red (#EE0033 in light and dark). On the red sidebar
 * (onSidebar) the square gets a side-line ring so it does not melt into the gradient, and the
 * word turns side-fg: red "AI" on red would vanish.
 */
withDefaults(defineProps<{ showWord?: boolean; size?: number; onSidebar?: boolean }>(), {
  showWord: true,
  size: 28,
  onSidebar: false,
})
</script>

<template>
  <span class="inline-flex min-w-0 items-center gap-2" data-testid="logo">
    <svg
      :width="size"
      :height="size"
      viewBox="0 0 28 28"
      aria-hidden="true"
      class="flex-none rounded-[7px] text-white"
      :class="onSidebar ? 'ring-side-line ring-1' : ''"
      data-testid="logo-mark"
    >
      <rect width="28" height="28" rx="7" fill="var(--brand-red)" />
      <path
        d="M8 21 14 7l6 14M10.6 15h6.8"
        stroke="currentColor"
        stroke-width="2.2"
        fill="none"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
      <circle cx="14" cy="7" r="2.2" fill="currentColor" />
      <circle cx="8" cy="21" r="2.2" fill="currentColor" />
      <circle cx="20" cy="21" r="2.2" fill="currentColor" />
    </svg>
    <span
      v-if="showWord"
      class="truncate text-[15px] font-bold tracking-[-0.2px] whitespace-nowrap"
      :class="onSidebar ? 'text-side-fg' : 'text-strong'"
    ><em class="not-italic" :class="onSidebar ? '' : 'text-brand-red'">AI</em>Ops <span class="font-medium">platform</span></span>
    <span v-else class="sr-only">AIOps platform</span>
  </span>
</template>
