<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
import type { HTMLAttributes } from "vue"
import { cn } from "@/lib/utils"

const props = defineProps<{
  class?: HTMLAttributes["class"]
}>()
</script>

<template>
  <tr
    data-slot="table-row"
    :class="cn('border-hairline hover:bg-recessed data-[state=selected]:bg-recessed border-b transition-colors duration-(--dur-fast)', props.class)"
  >
    <slot />
  </tr>
</template>
