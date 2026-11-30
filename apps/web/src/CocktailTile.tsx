import type { CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import drinkColors from 'virtual:drink-colors'

import { type Cocktail, cocktailSvgUrl } from './cocktails'

/** Lamplight: used for drinks the pipeline hasn't drawn yet. */
const FALLBACK_COLOR = '#C27A35'

/** "Wściekły Pies (Mad Dog)" -> ["Wściekły Pies", "(Mad Dog)"], so the aside can be set quieter. */
function splitName(name: string): [main: string, aside?: string] {
  const match = name.match(/^(.+?)\s*(\([^)]*\))$/)
  return match ? [match[1], match[2]] : [name]
}

type CocktailTileProps = {
  cocktail: Cocktail
  /** Position in the grid; staggers the lights coming on when the page first loads. */
  index: number
  /** h3 in a plain grid, h4 when the grid sits under a difficulty heading. */
  headingLevel?: 3 | 4
}

/**
 * Home-page grid card: one arched frame with the drink standing in a niche lit in its own colour, and
 * its name and ingredients on the "bar top" below. The whole card links to the drink's page.
 */
export function CocktailTile({ cocktail, index, headingLevel = 3 }: CocktailTileProps) {
  const [name, aside] = splitName(cocktail.name)
  const ingredients = (cocktail.ingredients ?? []).map((ingredient) => ingredient.name).join(', ')
  const Heading = headingLevel === 4 ? 'h4' : 'h3'
  const style = {
    '--drink': drinkColors[cocktail.slug] ?? FALLBACK_COLOR,
    '--i': index,
  } as CSSProperties

  return (
    <li className="tile" style={style}>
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
          {ingredients ? <p className="tile-ingredients">{ingredients}</p> : null}
        </div>
      </div>
    </li>
  )
}
