<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
import type { PrimitiveProps } from "reka-ui"
import type { HTMLAttributes } from "vue"
import type { BadgeVariants } from "."
import { reactiveOmit } from "@vueuse/core"
import { cn } from "@/lib/utils"
import { Primitive } from "reka-ui"
import { badgeVariants } from "."

const props = defineProps<PrimitiveProps & {
  variant?: BadgeVariants["variant"]
  tone?: BadgeVariants["tone"]
  class?: HTMLAttributes["class"]
}>()

const delegatedProps = reactiveOmit(props, "class", "variant", "tone")
</script>

<template>
  <Primitive
    data-slot="badge"
    :data-tone="tone"
    :class="cn(badgeVariants({ variant, tone }), props.class)"
    v-bind="delegatedProps"
  >
    <slot />
  </Primitive>
</template>
