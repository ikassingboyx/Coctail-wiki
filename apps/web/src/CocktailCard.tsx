import { Link } from 'react-router-dom'

import { type Cocktail, cocktailSvgUrl } from './cocktails'
import { IngredientIcon } from './IngredientIcon'

type CocktailCardProps = {
  cocktail: Cocktail
  /** Title links to /cocktails/:slug (grid). */
  linkName?: boolean
  /** Show an SVG next to each ingredient (detail page). */
  showIngredientIcons?: boolean
}

/** Recipe card used by the grid and the detail page. */
export function CocktailCard({ cocktail, linkName = false, showIngredientIcons = false }: CocktailCardProps) {
  return (
    <article className="cocktail-card">
      <img
        className="cocktail-image"
        src={cocktailSvgUrl(cocktail.slug)}
        alt=""
        width={128}
        height={128}
        loading="lazy"
        decoding="async"
        // Drinks added through the admin API have no picture until the pipeline draws one.
        onError={(event) => {
          event.currentTarget.hidden = true
        }}
      />

      <div className="card-header">
        <span className="pill">{cocktail.difficulty ?? 'Classic'}</span>
        <span className="pill">{cocktail.preparationMethod ?? 'Build'}</span>
      </div>

      <h2>{linkName ? <Link to={`/cocktails/${cocktail.slug}`}>{cocktail.name}</Link> : cocktail.name}</h2>
      <p className="meta">
        {cocktail.glassware ?? 'Any glass'} · {cocktail.garnish ?? 'No garnish'}
      </p>

      <ul className="ingredient-list">
        {(cocktail.ingredients ?? []).map((ingredient) => (
          <li key={`${cocktail.slug}-${ingredient.name}`}>
            <span>
              {showIngredientIcons ? <IngredientIcon name={ingredient.name} /> : null}
              {ingredient.name}
            </span>
            <strong>{ingredient.amount}</strong>
          </li>
        ))}
      </ul>

      {cocktail.steps?.length ? (
        <ol className="steps">
          {cocktail.steps.map((step, index) => (
            <li key={`${cocktail.slug}-step-${index}`}>{step}</li>
          ))}
        </ol>
      ) : null}
    </article>
  )
}
