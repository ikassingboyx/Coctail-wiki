/** Lowercase + strip accents so "pina" matches "Piña Colada". */
export function normalize(text: string): string {
  return text
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .trim()
}

/**
 * Where the query first matches inside `text`, as [start, end) in the original string, using the same
 * folding as normalize() ("pina" -> the "Piña" in "Piña Colada"). Null when it doesn't match.
 */
export function matchRange(text: string, query: string): [start: number, end: number] | null {
  const q = normalize(query)
  if (!q) return null

  // Fold one character at a time so every folded position points back at the character it came from.
  let folded = ''
  const origin: number[] = []
  for (let i = 0; i < text.length; i++) {
    const piece = text[i].normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
    folded += piece
    for (let k = 0; k < piece.length; k++) origin.push(i)
  }

  const at = folded.indexOf(q)
  if (at === -1) return null
  return [origin[at], origin[at + q.length - 1] + 1]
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
