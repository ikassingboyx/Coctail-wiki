import type { Cocktail } from './cocktails'

/** Base spirit (or no alcohol). Matched on ingredient names, so new recipes sort themselves. */
export type Spirit = {
  id: string
  label: string
  /** Fills "34 cocktails …" in the results heading, e.g. "with gin". */
  withPhrase?: string
  /** Goes before "cocktails" in the results heading, e.g. "alcohol-free". */
  adjective?: string
  matches: (cocktail: Cocktail) => boolean
}

const containsIngredient =
  (pattern: RegExp) =>
  (cocktail: Cocktail): boolean =>
    (cocktail.ingredients ?? []).some((ingredient) => pattern.test(ingredient.name))

export const SPIRITS: Spirit[] = [
  { id: 'gin', label: 'Gin', withPhrase: 'with gin', matches: containsIngredient(/\bgin\b/i) },
  { id: 'rum', label: 'Rum', withPhrase: 'with rum', matches: containsIngredient(/\brum\b/i) },
  {
    id: 'whiskey',
    label: 'Whiskey',
    withPhrase: 'with whiskey',
    matches: containsIngredient(/whiske?y|bourbon|scotch/i),
  },
  { id: 'vodka', label: 'Vodka', withPhrase: 'with vodka', matches: containsIngredient(/vodka/i) },
  {
    id: 'tequila',
    label: 'Tequila & mezcal',
    withPhrase: 'with tequila or mezcal',
    matches: containsIngredient(/tequila|mezcal/i),
  },
  {
    id: 'brandy',
    label: 'Brandy',
    withPhrase: 'with brandy',
    matches: containsIngredient(/brandy|cognac|calvados|pisco|armagnac/i),
  },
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

type ResultFilters = { query: string; spirit?: Spirit; method?: Method; sort?: Sort }

/**
 * The results heading: "All 162 cocktails", "12 shaken cocktails with gin", "1 alcohol-free cocktail matches
 * “ros”", "No cocktails match “xyz”", with ", easiest first" when sorted by difficulty.
 */
export function describeResults(count: number, { query, spirit, method, sort }: ResultFilters): string {
  const q = query.trim()
  const words: string[] = []
  if (!spirit && !method && !q) {
    words.push('All', String(count))
  } else {
    words.push(count === 0 ? 'No' : String(count))
    if (method) words.push(method.label.toLowerCase())
    if (spirit?.adjective) words.push(spirit.adjective)
  }
  words.push(count === 1 ? 'cocktail' : 'cocktails')
  if (spirit?.withPhrase) words.push(spirit.withPhrase)
  if (q) words.push(count === 1 ? 'matches' : 'match', `“${q}”`)
  const text = words.join(' ')
  return sort?.phrase ? `${text}, ${sort.phrase}` : text
}
