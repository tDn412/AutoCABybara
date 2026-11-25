// TODO(@aiops/brand): import from the @aiops/brand package once published
import { type ClassValue, clsx } from 'clsx'
import { extendTailwindMerge } from 'tailwind-merge'

// The theme defines custom font sizes (--text-* in styles/main.css). Without this, tailwind-merge
// treats `text-body` as a color and drops it when a `text-subtle` color class follows.
const twMerge = extendTailwindMerge({
  extend: {
    classGroups: {
      'font-size': [{ text: ['page-title', 'card-title', 'body', 'small', 'label'] }],
    },
  },
})

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs))
}
