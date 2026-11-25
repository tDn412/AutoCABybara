/*
 * Shared by the note pages: limits (same as NoteCreate in openapi.json) and query keys.
 * Keys start with 'notes' so one invalidateQueries({queryKey: ['notes']}) refreshes all.
 */
export const TITLE_MAX = 200
export const BODY_MAX = 5000
export const PAGE_SIZE = 50

export const notesKeys = {
  all: ['notes'] as const,
  list: (q: string) => ['notes', 'list', q] as const,
  detail: (noteId: string) => ['notes', 'detail', noteId] as const,
  stats: ['notes', 'stats'] as const,
}
