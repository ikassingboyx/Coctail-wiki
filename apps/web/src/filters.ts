import type { Cocktail } from './cocktails'
import { joinNames } from './ingredientSearch'

/** Base spirit (or no alcohol). Matched on ingredient names, so new recipes sort themselves. */
export type Spirit = {
  id: string
  label: string
  /** Fills "34 cocktails …" in the results heading, e.g. "with gin". */
  withPhrase?: string
  /** Goes before "cocktails" in the results heading, e.g. "alcohol-free". */
  adjective?: string
  /** Ingredient names that count as this spirit (not set for alcohol-free, which goes by tags). */
  pattern?: RegExp
  matches: (cocktail: Cocktail) => boolean
}

/** A spirit recognised by its ingredient names, e.g. /whiske?y|bourbon|scotch/ for whiskey. */
function bySpiritName(id: string, label: string, withPhrase: string, pattern: RegExp): Spirit {
  return {
    id,
    label,
    withPhrase,
    pattern,
    matches: (cocktail) => (cocktail.ingredients ?? []).some((ingredient) => pattern.test(ingredient.name)),
  }
}

export const SPIRITS: Spirit[] = [
  bySpiritName('gin', 'Gin', 'with gin', /\bgin\b/i),
  bySpiritName('rum', 'Rum', 'with rum', /\brum\b/i),
  bySpiritName('whiskey', 'Whiskey', 'with whiskey', /whiske?y|bourbon|scotch/i),
  bySpiritName('vodka', 'Vodka', 'with vodka', /vodka/i),
  bySpiritName('tequila', 'Tequila & mezcal', 'with tequila or mezcal', /tequila|mezcal/i),
  bySpiritName('brandy', 'Brandy', 'with brandy', /brandy|cognac|calvados|pisco|armagnac/i),
  {
    id: 'alcohol-free',
    label: 'Alcohol-free',
    adjective: 'alcohol-free',
    matches: (cocktail) => (cocktail.tags ?? []).some((tag) => tag === 'non-alcoholic' || tag === 'mocktail'),
  },
]

/** How the drink is made: the recipe's `preparationMethod` (newCocktailSchema in apps/api/src/recipes.ts). */
export type Method = { id: string; label: string }

export const METHODS: Method[] = [
  { id: 'shake', label: 'Shaken' },
  { id: 'stir', label: 'Stirred' },
  { id: 'build', label: 'Built' },
  { id: 'blend', label: 'Blended' },
  { id: 'layer', label: 'Layered' },
  { id: 'muddle', label: 'Muddled' },
]

export type SortId = 'name' | 'easy' | 'hard'
export type Sort = { id: SortId; label: string; phrase?: string }

/** "Name" keeps the search ranking while typing, A–Z otherwise. */
export const SORTS: Sort[] = [
  { id: 'name', label: 'Name' },
  { id: 'easy', label: 'Easiest first', phrase: 'easiest first' },
  { id: 'hard', label: 'Hardest first', phrase: 'hardest first' },
]

const DIFFICULTIES = [
  { id: 'easy', label: 'Easy' },
  { id: 'medium', label: 'Medium' },
  { id: 'hard', label: 'Hard' },
]

export type DifficultyGroup = { id: string; label: string; cocktails: Cocktail[] }

/** Splits a list into Easy / Medium / Hard (reversed for "hardest first"); each keeps the list's order. */
export function groupByDifficulty(cocktails: Cocktail[], sort: SortId): DifficultyGroup[] {
  const levels = sort === 'hard' ? [...DIFFICULTIES].reverse() : DIFFICULTIES
  const groups = levels.map((level) => ({
    ...level,
    cocktails: cocktails.filter((cocktail) => cocktail.difficulty === level.id),
  }))
  const unrated = cocktails.filter((cocktail) => !DIFFICULTIES.some((level) => level.id === cocktail.difficulty))
  if (unrated.length) groups.push({ id: 'unrated', label: 'Not rated', cocktails: unrated })
  return groups.filter((group) => group.cocktails.length > 0)
}

const SHORT_LABELS = ['Ready to make', 'One ingredient short', 'Two ingredients short', 'Three ingredients short']

/**
 * "What I have": Ready to make, then One ingredient short, then Two. Each group keeps the list's order
 * (the API's best match first), or goes easiest / hardest first when sorted by difficulty.
 */
export function groupByMissing(
  cocktails: Cocktail[],
  missingCount: (cocktail: Cocktail) => number,
  sort: SortId,
): DifficultyGroup[] {
  const rank = (cocktail: Cocktail) => {
    const at = DIFFICULTIES.findIndex((level) => level.id === cocktail.difficulty)
    return at === -1 ? DIFFICULTIES.length : at
  }
  const ordered =
    sort === 'name'
      ? cocktails
      : [...cocktails].sort((a, b) => (sort === 'hard' ? rank(b) - rank(a) : rank(a) - rank(b)))
  const groups = new Map<number, Cocktail[]>()
  for (const cocktail of ordered) {
    const count = missingCount(cocktail)
    groups.set(count, [...(groups.get(count) ?? []), cocktail])
  }
  return [...groups.entries()]
    .sort(([a], [b]) => a - b)
    .map(([count, list]) => ({
      id: count === 0 ? 'ready' : `short-${count}`,
      label: SHORT_LABELS[count] ?? `${count} ingredients short`,
      cocktails: list,
    }))
}

/**
 * The results heading for "What I have": "3 cocktails you can make now, 8 more up to three ingredients away",
 * "5 shaken cocktails with gin up to three ingredients away".
 */
export function describeFromBar(
  ready: number,
  short: number,
  { spirit, method }: { spirit?: Spirit; method?: Method },
): string {
  const drinks = (count: number) =>
    [
      count === 0 ? 'No' : String(count),
      method?.label.toLowerCase(),
      spirit?.adjective,
      count === 1 ? 'cocktail' : 'cocktails',
      spirit?.withPhrase,
    ]
      .filter(Boolean)
      .join(' ')
  if (ready && short) return `${drinks(ready)} you can make now, ${short} more up to three ingredients away`
  if (ready) return `${drinks(ready)} you can make now`
  if (short) return `${drinks(short)} up to three ingredients away`
  return `${drinks(0)} within three ingredients of what you have`
}

type ResultFilters = {
  query: string
  /** Names of the ingredients searched for (ingredient search). */
  ingredients?: string[]
  spirit?: Spirit
  method?: Method
  sort?: Sort
}

/**
 * The results heading: "All 162 cocktails", "12 shaken cocktails with gin", "1 alcohol-free cocktail matches
 * “ros”", "No cocktails match “xyz”", "3 cocktails using Vodka and Mint", with ", easiest first" when sorted
 * by difficulty.
 */
export function describeResults(count: number, { query, ingredients = [], spirit, method, sort }: ResultFilters): string {
  const q = query.trim()
  const words: string[] = []
  if (!spirit && !method && !q && ingredients.length === 0) {
    words.push('All', String(count))
  } else {
    words.push(count === 0 ? 'No' : String(count))
    if (method) words.push(method.label.toLowerCase())
    if (spirit?.adjective) words.push(spirit.adjective)
  }
  words.push(count === 1 ? 'cocktail' : 'cocktails')
  if (spirit?.withPhrase) words.push(spirit.withPhrase)
  if (q) words.push(count === 1 ? 'matches' : 'match', `“${q}”`)
  if (ingredients.length) words.push('using', joinNames(ingredients))
  const text = words.join(' ')
  return sort?.phrase ? `${text}, ${sort.phrase}` : text
}

/**
 * The spirit a drink is built on: alcohol-free if it is, otherwise the spirit of its first ingredient that
 * is one (recipes list the base first), e.g. brandy for a Between the Sheets (brandy, rum, triple sec).
 */
export function baseSpirit(cocktail: Cocktail): Spirit | undefined {
  const alcoholFree = SPIRITS.find((spirit) => !spirit.pattern && spirit.matches(cocktail))
  if (alcoholFree) return alcoholFree
  for (const ingredient of cocktail.ingredients ?? []) {
    const spirit = SPIRITS.find((s) => s.pattern?.test(ingredient.name))
    if (spirit) return spirit
  }
  return undefined
}

export type Similar = {
  /** Set when the list is "more with gin"; then `total` is how many drinks the gin filter shows. */
  spirit?: Spirit
  total: number
  cocktails: Cocktail[]
}

/**
 * Drinks to offer after a recipe (SPEC user story 5): others with the same base spirit, those sharing
 * the most tags and the same method first. Without a base spirit, the closest drinks by tags.
 */
export function similarCocktails(cocktail: Cocktail, all: Cocktail[], count = 4): Similar {
  const spirit = baseSpirit(cocktail)
  const pool = (spirit ? all.filter(spirit.matches) : all).filter((other) => other.slug !== cocktail.slug)
  const tags = new Set(cocktail.tags ?? [])
  const score = (other: Cocktail) =>
    (other.tags ?? []).filter((tag) => tags.has(tag)).length +
    (other.preparationMethod === cocktail.preparationMethod ? 1 : 0)
  const ranked = pool
    .map((other) => ({ other, score: score(other) }))
    .filter((entry) => spirit || entry.score > 0)
    .sort((a, b) => b.score - a.score || a.other.name.localeCompare(b.other.name))
  return { spirit, total: pool.length + 1, cocktails: ranked.slice(0, count).map((entry) => entry.other) }
}

/** "Easy", "Medium", "Hard" for a recipe's difficulty. */
export function difficultyLabel(difficulty?: string): string | undefined {
  return DIFFICULTIES.find((level) => level.id === difficulty)?.label
}

/** "Shaken", "Stirred"… for a recipe's `preparationMethod`; unknown methods are shown as written. */
export function methodLabel(preparationMethod?: string): string | undefined {
  if (!preparationMethod) return undefined
  return (
    METHODS.find((method) => method.id === preparationMethod)?.label ??
    preparationMethod.charAt(0).toUpperCase() + preparationMethod.slice(1)
  )
}
