import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

/** An ingredient, or a family of them ("Rum": every rum), as the API's ingredient search knows it. */
export type IngredientTerm = {
  /** URL id: "orange-juice", "rum". */
  id: string
  name: string
  kind: 'ingredient' | 'family'
  /** Registered ingredient names it covers. */
  members: string[]
  cocktailCount: number
  /** Ingredient slug whose picture stands for it. */
  picture: string
}

export type IngredientSuggestion = IngredientTerm & {
  /** The wording that matched when it isn't the name, e.g. "Simple Syrup" for Sugar Syrup. */
  matched?: string
  matchType: 'exact' | 'prefix' | 'word' | 'contains' | 'fuzzy'
}

type ByIngredientsResponse = {
  /** How each requested id was read (an id from the URL may be a synonym: "whisky" -> Whiskey). */
  ingredients: { input: string; term: IngredientTerm }[]
  /** Requested ids that match no ingredient. */
  unknown: { input: string }[]
  total: number
  /** How many cocktails there would be without each ingredient (two or more given). */
  withoutEach: { id: string; total: number }[]
  /** Fewest ingredients first; only the slug is used here, the full recipe comes from the list. */
  cocktails: { slug: string }[]
}

const STALE_TIME = 5 * 60 * 1000

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`Request failed with status ${response.status}`)
  return response.json() as Promise<T>
}

/** `value`, once it has stopped changing for `delay` ms. */
function useDebounced<T>(value: T, delay: number): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), delay)
    return () => clearTimeout(timer)
  }, [value, delay])
  return settled
}

/** Search hints for what is typed in the ingredient field (spelling, aliases and families handled by the API). */
export function useIngredientSuggestions(query: string) {
  const q = useDebounced(query.trim(), 120)
  return useQuery({
    queryKey: ['ingredient-suggest', q],
    queryFn: async () =>
      (
        await getJson<{ suggestions: IngredientSuggestion[] }>(
          `/api/v1/ingredients/suggest?${new URLSearchParams({ q, limit: '8' })}`,
        )
      ).suggestions,
    enabled: q !== '',
    staleTime: STALE_TIME,
    // Keep the last hints on screen while the next ones load, so the list doesn't blink on every keystroke.
    placeholderData: keepPreviousData,
  })
}

/** Cocktails that use every one of the ingredients (ids), closest to the selection first. */
export function useCocktailsWithIngredients(ids: string[]) {
  return useQuery({
    queryKey: ['by-ingredients', ids],
    queryFn: () =>
      getJson<ByIngredientsResponse>(`/api/v1/search/by-ingredients?${new URLSearchParams({ ingredients: ids.join(',') })}`),
    enabled: ids.length > 0,
    staleTime: STALE_TIME,
    placeholderData: keepPreviousData,
  })
}

/** "What I have" shows drinks you can make now and those at most this many ingredients short. */
export const MAX_MISSING = 3

/** One drink in a "what I have" search. */
export type BarMatch = {
  slug: string
  /** Ids of the chosen ingredients the drink uses. */
  matched: string[]
  /** Recipe lines (ingredient names as the recipe writes them) not covered by what you have. */
  missing: string[]
  missingCount: number
  /** Share of the recipe covered, 0–1. */
  matchScore: number
}

type FromBarResponse = Omit<ByIngredientsResponse, 'withoutEach' | 'cocktails'> & {
  canMakeNow: number
  /** Best first: share of the recipe covered, then fewest missing. */
  cocktails: BarMatch[]
}

/**
 * "What I have": drinks using some of the ingredients (ids) and at most MAX_MISSING others. Unknown ids are
 * skipped and listed in `unknown`.
 */
export function useCocktailsFromBar(ids: string[]) {
  return useQuery({
    queryKey: ['from-bar', ids],
    queryFn: () =>
      getJson<FromBarResponse>(
        `/api/v1/search/pantry?${new URLSearchParams({ ingredients: ids.join(','), maxMissing: String(MAX_MISSING) })}`,
      ),
    enabled: ids.length > 0,
    staleTime: STALE_TIME,
    placeholderData: keepPreviousData,
  })
}

/** "Vodka", "Vodka and Mint", "Vodka, Mint and Sugar Syrup". */
export function joinNames(names: string[]): string {
  return names.length < 2 ? (names[0] ?? '') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
}
