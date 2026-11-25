<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
/*
 * A block with nothing to show (checklist 13): keeps its frame, one sentence that says why
 * and what to do next, an optional action. Not for errors: use SourceError or ErrorState.
 */
import type { Component } from 'vue'

defineProps<{ title: string; description?: string; icon?: Component; compact?: boolean }>()
</script>

<template>
  <div
    class="bg-base grid justify-items-center gap-1 rounded-lg border border-dashed text-center"
    :class="compact ? 'px-4 py-6' : 'px-6 py-10'"
  >
    <span
      v-if="icon"
      class="bg-elevated border-hairline text-subtle mb-2 grid size-10 place-items-center rounded-lg border"
      aria-hidden="true"
    >
      <component :is="icon" class="size-5" />
    </span>
    <div class="text-strong font-semibold">{{ title }}</div>
    <p v-if="description || $slots.default" class="text-subtle text-small m-0 max-w-[52ch]">
      <slot>{{ description }}</slot>
    </p>
    <div v-if="$slots.action" class="mt-3 flex flex-wrap justify-center gap-2">
      <slot name="action" />
    </div>
  </div>
</template>
