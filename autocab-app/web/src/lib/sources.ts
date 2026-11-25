// TODO(@aiops/brand): import from the @aiops/brand package once published
/*
 * Names of data sources for people, used by SourceError. Add the systems your app reads
 * (one key per source name the API reports).
 */
export const SOURCE_LABELS: Record<string, string> = {
  postgres: 'Cơ sở dữ liệu',
  hatchet: 'Hatchet',
  netchat: 'Netchat',
  openfga: 'Phân quyền (openfga)',
}

export function sourceLabel(name: string): string {
  return SOURCE_LABELS[name] ?? name
}
