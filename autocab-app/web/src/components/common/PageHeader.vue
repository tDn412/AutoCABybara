<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
/*
 * Title row of a page (checklist 1, 3): h1 20/28 semibold, an optional grey sentence about
 * the data, and the actions on the right (one primary at most). Wraps under 640px.
 */
defineProps<{ title: string; description?: string }>()
</script>

<template>
  <div class="flex flex-wrap items-end justify-between gap-x-4 gap-y-3" data-slot="page-header">
    <div class="grid min-w-0 gap-0.5">
      <slot name="before" />
      <h1>{{ title }}<slot name="title-suffix" /></h1>
      <p v-if="description || $slots.description" class="text-subtle m-0 max-w-[72ch]">
        <slot name="description">{{ description }}</slot>
      </p>
    </div>
    <div v-if="$slots.actions" class="flex w-full flex-wrap items-center gap-2 sm:w-auto">
      <slot name="actions" />
    </div>
  </div>
</template>
