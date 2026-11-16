/** Lowercase + strip accents so "pina" matches "Piña Colada". */
export function normalize(text: string): string {
  return text
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .trim()
}

/**
 * Rank items whose name contains the query:
 * 0 = name starts with query, 1 = a word starts with query, 2 = substring anywhere.
 * Ties are broken alphabetically. Returns at most `limit` items.
 */
export function searchByName<T extends { name: string }>(
  items: T[],
  query: string,
  limit = Infinity,
): T[] {
  const q = normalize(query)
  if (!q) return []

  const ranked: { item: T; rank: number }[] = []
  for (const item of items) {
    const name = normalize(item.name)
    const index = name.indexOf(q)
    if (index === -1) continue
    const rank = index === 0 ? 0 : name.split(/[^a-z0-9]+/).some((word) => word.startsWith(q)) ? 1 : 2
    ranked.push({ item, rank })
  }

  ranked.sort((a, b) => a.rank - b.rank || a.item.name.localeCompare(b.item.name))
  return ranked.slice(0, limit).map((entry) => entry.item)
}
