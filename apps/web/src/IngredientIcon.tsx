import { useLayoutEffect, useRef, useState } from 'react'

import { type CocktailIngredient, ingredientSvgUrl } from './cocktails'
import { hold } from './ingredientPreloader'

/**
 * High-priority ingredient picture. The background preload pauses until it has loaded. An ingredient
 * without a picture (a name the pipeline hasn't registered) gets an outlined bottle, so the shelf has no gap.
 */
export function IngredientIcon({ ingredient }: { ingredient: CocktailIngredient }) {
  const url = ingredientSvgUrl(ingredient)
  const imgRef = useRef<HTMLImageElement>(null)
  const releaseRef = useRef<() => void>(() => {})
  const [missing, setMissing] = useState(false)

  // Layout effect: runs before the browser can fire `load`, so a cached image can't slip past the hold.
  useLayoutEffect(() => {
    const release = hold(url)
    releaseRef.current = release
    if (imgRef.current?.complete) release()
    return release
  }, [url])

  if (missing) return <MissingBottle />

  return (
    <img
      ref={imgRef}
      className="ingredient-icon"
      src={url}
      alt=""
      width={128}
      height={128}
      fetchPriority="high"
      decoding="async"
      onLoad={() => releaseRef.current()}
      onError={() => {
        releaseRef.current()
        setMissing(true)
      }}
    />
  )
}

/** The gin bottle's outline (assets/svg/ingredients/gin), dashed: a place on the shelf, no picture yet. */
function MissingBottle() {
  return (
    <svg className="ingredient-icon ingredient-icon-missing" viewBox="0 0 128 128" aria-hidden="true">
      <path
        d="M58 20 H70 V32 L86 40 V116 C86 118.5 84.5 120 82 120 H46 C43.5 120 42 118.5 42 116 V40 L58 32 Z"
        fill="rgb(241 233 218 / 0.03)"
        stroke="rgb(241 233 218 / 0.3)"
        strokeWidth="2"
        strokeDasharray="5 4"
        strokeLinejoin="round"
      />
    </svg>
  )
}
