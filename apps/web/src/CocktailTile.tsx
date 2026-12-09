import { type CSSProperties, Fragment } from 'react'
import { Link } from 'react-router-dom'

import { type Cocktail, cocktailSvgUrl, drinkColor, splitName } from './cocktails'

type CocktailTileProps = {
  cocktail: Cocktail
  /** Position in the grid; staggers the lights coming on when the page first loads. */
  index: number
  /** h3 in a plain grid, h4 when the grid sits under a difficulty heading. */
  headingLevel?: 3 | 4
  /** Ingredient slugs to set brighter in the caption: the ones the user searched for. */
  highlight?: Set<string>
  /** Ingredient names (as the recipe writes them) the user doesn't have: set in red ("What I have" search). */
  missing?: Set<string>
}

/**
 * Home-page grid card: one arched frame with the drink standing in a niche lit in its own colour, and
 * its name and ingredients on the "bar top" below. The whole card links to the drink's page.
 */
export function CocktailTile({ cocktail, index, headingLevel = 3, highlight, missing }: CocktailTileProps) {
  const [name, aside] = splitName(cocktail.name)
  const ingredients = cocktail.ingredients ?? []
  const Heading = headingLevel === 4 ? 'h4' : 'h3'
  const style = {
    '--drink': drinkColor(cocktail.slug),
    '--i': index,
  } as CSSProperties

  return (
    <li className={missing?.size ? 'tile tile-short' : 'tile'} style={style}>
      <div className="card">
        <div className="tile-niche">
          <img
            className="tile-drink"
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
        </div>

        <div className="tile-caption">
          <Heading className="tile-name">
            <Link to={`/cocktails/${cocktail.slug}`}>
              {name}
              {aside ? <span className="tile-aside"> {aside}</span> : null}
            </Link>
          </Heading>
          {ingredients.length ? (
            <p className="tile-ingredients">
              {ingredients.map((ingredient, i) => (
                <Fragment key={ingredient.name}>
                  {i > 0 ? ', ' : null}
                  {missing?.has(ingredient.name) ? (
                    <span className="tile-ingredient-missing">
                      {ingredient.name}
                      <span className="visually-hidden"> (missing)</span>
                    </span>
                  ) : ingredient.slug && highlight?.has(ingredient.slug) ? (
                    <strong className="tile-ingredient-match">{ingredient.name}</strong>
                  ) : (
                    ingredient.name
                  )}
                </Fragment>
              ))}
            </p>
          ) : null}
        </div>
      </div>
    </li>
  )
}
