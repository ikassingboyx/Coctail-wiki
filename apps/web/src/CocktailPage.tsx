import { Link, useParams } from 'react-router-dom'

import { CocktailCard } from './CocktailCard'
import { useCocktail } from './cocktails'

/** /cocktails/:slug - instant when the list is cached, otherwise one ~1 KB request. */
export function CocktailPage() {
  const { slug = '' } = useParams()
  const { data: cocktail, isPending, error } = useCocktail(slug)

  return (
    <main className="cocktail-app">
      <p>
        <Link to="/">← All cocktails</Link>
      </p>

      {isPending ? <p>Loading...</p> : null}
      {error ? <p className="error">{error.message}</p> : null}
      {cocktail ? (
        <section className="cocktail-grid">
          <CocktailCard cocktail={cocktail} showIngredientIcons />
        </section>
      ) : null}
    </main>
  )
}
