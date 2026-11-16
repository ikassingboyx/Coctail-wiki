import { useLayoutEffect, useRef } from 'react'

import { ingredientSvgUrl } from './cocktails'
import { hold } from './ingredientPreloader'

/** High-priority ingredient picture. The background preload pauses until it has loaded. */
export function IngredientIcon({ name }: { name: string }) {
  const url = ingredientSvgUrl(name)
  const imgRef = useRef<HTMLImageElement>(null)
  const releaseRef = useRef<() => void>(() => {})

  // Layout effect: runs before the browser can fire `load`, so a cached image can't slip past the hold.
  useLayoutEffect(() => {
    const release = hold(url)
    releaseRef.current = release
    if (imgRef.current?.complete) release()
    return release
  }, [url])

  return (
    <img
      ref={imgRef}
      className="ingredient-icon"
      src={url}
      alt=""
      width={32}
      height={32}
      fetchPriority="high"
      decoding="async"
      onLoad={() => releaseRef.current()}
      onError={(event) => {
        releaseRef.current()
        event.currentTarget.hidden = true
      }}
    />
  )
}
