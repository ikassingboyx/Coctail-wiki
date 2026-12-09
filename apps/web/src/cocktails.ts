import { useQuery, useQueryClient } from '@tanstack/react-query'
import drinkColors from 'virtual:drink-colors'

export type CocktailIngredient = {
  name: string
  amount: string
  /** The registered ingredient's slug, after aliases ("Fresh Lime Juice" -> "lime-juice"). Set by the API. */
  slug?: string
}

export type Cocktail = {
  id: string
  name: string
  slug: string
  difficulty?: string
  preparationMethod?: string
  glassware?: string
  garnish?: string
  ingredients?: CocktailIngredient[]
  steps?: string[]
  tags?: string[]
}

/** Matches the API's Cache-Control max-age, so React Query doesn't refetch sooner than the browser would. */
const STALE_TIME = 5 * 60 * 1000

/** A failed request; `status` tells "no such cocktail" (404) apart from the server being down. */
export class HttpError extends Error {
  readonly status: number

  constructor(status: number) {
    super(`Request failed with status ${status}`)
    this.status = status
  }
}

export const isNotFound = (error: unknown): boolean => error instanceof HttpError && error.status === 404

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) {
    throw new HttpError(response.status)
  }
  return response.json() as Promise<T>
}

/** Every recipe, loaded once and shared by all pages. */
export function useCocktails() {
  return useQuery({
    queryKey: ['cocktails'],
    queryFn: async () => (await getJson<{ cocktails: Cocktail[] }>('/api/v1/cocktails')).cocktails,
    staleTime: STALE_TIME,
  })
}

/**
 * One recipe. If the list is already cached, the recipe is taken from it and no request is made.
 * Only a direct visit or refresh of /cocktails/:slug calls the API.
 */
export function useCocktail(slug: string) {
  const queryClient = useQueryClient()
  return useQuery({
    queryKey: ['cocktail', slug],
    queryFn: () => getJson<Cocktail>(`/api/v1/cocktails/${encodeURIComponent(slug)}`),
    staleTime: STALE_TIME,
    // A wrong address stays wrong: show "not found" at once instead of retrying for seconds.
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
    initialData: () =>
      queryClient.getQueryData<Cocktail[]>(['cocktails'])?.find((c) => c.slug === slug),
    initialDataUpdatedAt: () => queryClient.getQueryState(['cocktails'])?.dataUpdatedAt,
  })
}

export function cocktailSvgUrl(slug: string): string {
  return `/svg/cocktails/${slug}/${slug}.svg`
}

export function cocktailAnimationUrl(slug: string): string {
  return `/animations/${slug}/${slug}.svg`
}

/**
 * The making-of animation's markup, or null when the drink has none yet (the pipeline adds it later).
 * Fetched as text so the page can place it inline and recolour it for the dark page (assets/animationsvg.md §4).
 */
export function useCocktailAnimation(slug: string) {
  return useQuery({
    queryKey: ['animation', slug],
    queryFn: async () => {
      const response = await fetch(cocktailAnimationUrl(slug))
      if (response.status === 404) return null
      if (!response.ok) throw new HttpError(response.status)
      return response.text()
    },
    staleTime: Infinity,
    retry: 1,
  })
}

/** Lamplight: used for drinks the pipeline hasn't drawn yet. */
const FALLBACK_COLOR = '#C27A35'

/** The colour of what is in the glass (`#liquid` in the drink's SVG), which lights its niche. */
export function drinkColor(slug: string): string {
  return drinkColors[slug] ?? FALLBACK_COLOR
}

/** "Wściekły Pies (Mad Dog)" -> ["Wściekły Pies", "(Mad Dog)"], so the aside can be set quieter. */
export function splitName(name: string): [main: string, aside?: string] {
  const match = name.match(/^(.+?)\s*(\([^)]*\))$/)
  return match ? [match[1], match[2]] : [name]
}

const EXTRA: Record<string, string> = { ł: 'l', Ł: 'L', ø: 'o', Ø: 'O', æ: 'ae', Æ: 'AE', ß: 'ss', œ: 'oe', Œ: 'OE', đ: 'd', Đ: 'D' }

/** Same rule as slugify() in apps/api/src/recipes.ts and scripts/pipeline/check_new.py. */
export function slugify(name: string): string {
  return [...name]
    .map((c) => EXTRA[c] ?? c)
    .join('')
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

/** The ingredient's picture. Uses the API's slug, which follows data/ingredients/aliases.json. */
export function ingredientSvgUrl(ingredient: CocktailIngredient): string {
  const slug = ingredient.slug ?? slugify(ingredient.name)
  return `/svg/ingredients/${slug}/${slug}.svg`
}
