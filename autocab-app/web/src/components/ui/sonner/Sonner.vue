<!-- TODO(@aiops/brand): import from the @aiops/brand package once published -->
<script lang="ts" setup>
import type { ToasterProps } from "vue-sonner"
import CircleCheckIcon from "~icons/lucide/circle-check"
import InfoIcon from "~icons/lucide/info"
import Loader2Icon from "~icons/lucide/loader-circle"
import OctagonXIcon from "~icons/lucide/octagon-x"
import TriangleAlertIcon from "~icons/lucide/triangle-alert"
import XIcon from "~icons/lucide/x"
import { cn } from "@/lib/utils"
import { Toaster as Sonner } from "vue-sonner"

const props = defineProps<ToasterProps>()
</script>

<template>
  <Sonner
    :class="cn('toaster group', props.class)"
    :style="{
      '--normal-bg': 'var(--base)',
      '--normal-text': 'var(--text)',
      '--normal-border': 'var(--line)',
      '--border-radius': 'var(--radius)',
      '--font-family': 'var(--font)',
    }"
    v-bind="props"
  >
    <template #success-icon>
      <CircleCheckIcon class="size-4" />
    </template>
    <template #info-icon>
      <InfoIcon class="size-4" />
    </template>
    <template #warning-icon>
      <TriangleAlertIcon class="size-4" />
    </template>
    <template #error-icon>
      <OctagonXIcon class="size-4" />
    </template>
    <template #loading-icon>
      <div>
        <Loader2Icon class="size-4 animate-spin" />
      </div>
    </template>
    <template #close-icon>
      <XIcon class="size-4" />
    </template>
  </Sonner>
</template>
