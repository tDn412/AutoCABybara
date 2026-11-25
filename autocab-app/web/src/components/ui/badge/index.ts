// TODO(@aiops/brand): import from the @aiops/brand package once published
import type { VariantProps } from "class-variance-authority"
import { cva } from "class-variance-authority"

export { default as Badge } from "./Badge.vue"

/*
 * tone (spec brand-do, wave 3): strong text on the matching -soft background, every pair checked
 * by tests/unit/brand-contrast.spec.ts. A tone overrides the colours of variant. Colour never
 * carries the meaning alone: the label says it in words.
 */
export const BADGE_TONES = ["ok", "warn", "info", "danger", "neutral", "accent"] as const
export type BadgeTone = (typeof BADGE_TONES)[number]

export const badgeVariants = cva(
  "inline-flex items-center justify-center rounded-full border px-2 py-0.5 text-xs font-medium w-fit whitespace-nowrap shrink-0 [&>svg]:size-3 gap-1 [&>svg]:pointer-events-none outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus transition-colors overflow-hidden",
  {
    variants: {
      variant: {
        default:
          "border-transparent bg-accent-soft text-accent-text",
        secondary:
          "border-transparent bg-secondary text-secondary-foreground [a&]:hover:bg-secondary/90",
        destructive:
         "border-line bg-base text-text [&>svg]:text-danger",
        outline:
          "text-foreground [a&]:hover:bg-accent [a&]:hover:text-accent-foreground",
      },
      tone: {
        ok: "border-transparent bg-ok-soft text-ok",
        warn: "border-transparent bg-warn-soft text-warn",
        info: "border-transparent bg-info-soft text-info",
        danger: "border-transparent bg-danger-soft text-danger [&>svg]:text-danger",
        neutral: "border-transparent bg-neutral-soft text-subtle",
        accent: "border-transparent bg-accent-soft text-accent-text",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  },
)
export type BadgeVariants = VariantProps<typeof badgeVariants>
