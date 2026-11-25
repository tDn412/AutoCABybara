<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script setup lang="ts">
/*
 * variant="default" is the main action (accent, accent-hover). variant="destructive" is an
 * outline button in danger (darker than accent) and MUST hold an icon (Trash2, Lock...), so a
 * delete never differs from the main button by colour alone (spec brand-do section 5.4).
 * tests/unit/destructive-icon.spec.ts enforces it in src/; in dev a missing icon also warns.
 */
import type { PrimitiveProps } from "reka-ui"
import type { HTMLAttributes } from "vue"
import type { ButtonVariants } from "."
import { cn } from "@/lib/utils"
import { Primitive } from "reka-ui"
import { onMounted, onUpdated, useTemplateRef } from "vue"
import { buttonVariants } from "."

interface Props extends PrimitiveProps {
  variant?: ButtonVariants["variant"]
  size?: ButtonVariants["size"]
  class?: HTMLAttributes["class"]
}

const props = withDefaults(defineProps<Props>(), {
  as: "button",
})

const root = useTemplateRef<{ $el?: unknown }>("root")

function warnWithoutIcon(): void {
  if (!import.meta.env.DEV || props.variant !== "destructive") return
  const el = root.value?.$el
  if (el instanceof Element && !el.querySelector("svg")) {
    console.warn("[Button] variant=\"destructive\" needs an icon (spec brand-do 5.4):", el.textContent?.trim())
  }
}

onMounted(warnWithoutIcon)
onUpdated(warnWithoutIcon)
</script>

<template>
  <Primitive
    ref="root"
    data-slot="button"
    :data-variant="variant"
    :data-size="size"
    :as="as"
    :as-child="asChild"
    :class="cn(buttonVariants({ variant, size }), props.class)"
  >
    <slot />
  </Primitive>
</template>
