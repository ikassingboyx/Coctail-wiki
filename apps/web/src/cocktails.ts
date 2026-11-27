import { useQuery, useQueryClient } from '@tanstack/react-query'

export type CocktailIngredient = {
  name: string
  amount: string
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

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) {
    throw new Error(`Request failed with status ${response.status}`)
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

const EXTRA: Record<string, string> = { ł: 'l', Ł: 'L', ø: 'o', Ø: 'O', æ: 'ae', Æ: 'AE', ß: 'ss', œ: 'oe', Œ: 'OE', đ: 'd', Đ: 'D' }

/** Same rule as slugify() in apps/api/src/recipes.ts and scripts/pipeline/check_new.py. */
function slugify(name: string): string {
  return [...name]
    .map((c) => EXTRA[c] ?? c)
    .join('')
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

export function ingredientSvgUrl(ingredientName: string): string {
  const slug = slugify(ingredientName)
  return `/svg/ingredients/${slug}/${slug}.svg`
}
