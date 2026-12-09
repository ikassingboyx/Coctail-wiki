import { type CSSProperties, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigationType, useParams } from 'react-router-dom'

import './CocktailPage.css'
import {
  type Cocktail,
  cocktailSvgUrl,
  drinkColor,
  isNotFound,
  splitName,
  useCocktail,
  useCocktails,
} from './cocktails'
import { CocktailTile } from './CocktailTile'
import { EmptyCoupe } from './EmptyCoupe'
import { describeResults, difficultyLabel, methodLabel, similarCocktails } from './filters'
import { IngredientIcon } from './IngredientIcon'
import { listUrl } from './listLocation'
import { MakingOf } from './MakingOf'

/**
 * /cocktails/:slug - the home card grown up: the drink in its own lit alcove, what goes in it, and how to
 * make it with the making-of animation. Instant when the list is cached, otherwise one ~1 KB request.
 */
export function CocktailPage() {
  const { slug = '' } = useParams()
  const navigationType = useNavigationType()
  const { data: cocktail, isPending, error, refetch, isFetching } = useCocktail(slug)
  const backRef = useRef<HTMLAnchorElement>(null)
  const [backScrolledAway, setBackScrolledAway] = useState(false)

  // Once "All cocktails" in the top bar has scrolled away, a round back button floats in the corner.
  useEffect(() => {
    const link = backRef.current
    if (!link || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(([entry]) => setBackScrolledAway(!entry.isIntersecting))
    observer.observe(link)
    return () => observer.disconnect()
  }, [])

  // A new drink opens at the top; Back and Forward (POP) leave the browser's own scroll position alone.
  // "instant": the page sets `scroll-behavior: smooth`, which would otherwise scroll up visibly.
  useLayoutEffect(() => {
    if (navigationType !== 'POP') window.scrollTo({ top: 0, behavior: 'instant' })
  }, [slug, navigationType])

  useEffect(() => {
    if (!cocktail) return
    const previous = document.title
    document.title = `${cocktail.name} – Cocktail Wiki`
    return () => {
      document.title = previous
    }
  }, [cocktail])

  return (
    <div className="page">
      <div className="backdrop" aria-hidden="true" />

      <header className="topbar wrap">
        <Link to="/" className="brand-link">
          {/* Logo placeholder, as on the home page. */}
          <img className="brand-mark" src="/favicon.svg" alt="" width={36} height={36} />
          <span className="brand-name">Cocktail Wiki</span>
        </Link>
        <Link to={listUrl()} className="back-link" ref={backRef}>
          <BackArrow />
          All cocktails
        </Link>
      </header>

      {/* Hidden (and out of the tab order) while the top bar's link is on screen. */}
      <Link
        to={listUrl()}
        className="back-float"
        data-shown={backScrolledAway || undefined}
        aria-label="All cocktails"
        title="All cocktails"
      >
        <BackArrow />
      </Link>

      <main className="wrap drink-main">
        {cocktail ? (
          <Recipe cocktail={cocktail} />
        ) : isPending ? (
          <RecipePlaceholder />
        ) : isNotFound(error) ? (
          <div className="empty drink-missing">
            <EmptyCoupe />
            <h1 className="drink-missing-title">This cocktail isn’t on the list</h1>
            <p className="empty-hint">The address may be misspelled, or the drink was renamed.</p>
            <Link to="/" className="button">
              Show all cocktails
            </Link>
          </div>
        ) : (
          <div className="notice" role="alert">
            <h1 className="notice-title">This cocktail didn’t load.</h1>
            <p className="notice-detail">{error?.message}.</p>
            <button type="button" className="button" onClick={() => void refetch()} disabled={isFetching}>
              {isFetching ? 'Trying again…' : 'Try again'}
            </button>
          </div>
        )}
      </main>

      <footer className="footer wrap">
        <p className="footer-mark">Cocktail Wiki</p>
        <button type="button" className="text-button" onClick={() => window.scrollTo({ top: 0 })}>
          Back to top
        </button>
      </footer>
    </div>
  )
}

function BackArrow() {
  return (
    <svg className="back-arrow" viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <path
        d="M12.5 4.5 7 10l5.5 5.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function Recipe({ cocktail }: { cocktail: Cocktail }) {
  const [name, aside] = splitName(cocktail.name)
  const ingredients = cocktail.ingredients ?? []
  const steps = cocktail.steps ?? []
  const facts = [
    { term: 'Glass', value: cocktail.glassware },
    { term: 'Garnish', value: cocktail.garnish ?? 'None' },
    { term: 'Method', value: methodLabel(cocktail.preparationMethod) },
    { term: 'Difficulty', value: difficultyLabel(cocktail.difficulty) },
  ].filter((fact): fact is { term: string; value: string } => Boolean(fact.value))

  return (
    <>
      <article className="drink" style={{ '--drink': drinkColor(cocktail.slug) } as CSSProperties}>
        <div className="drink-hero">
          <div className="alcove">
            <div className="alcove-frame">
              <div className="alcove-niche">
                <img
                  className="alcove-drink"
                  src={cocktailSvgUrl(cocktail.slug)}
                  alt=""
                  width={128}
                  height={128}
                  decoding="async"
                  onError={(event) => {
                    event.currentTarget.hidden = true
                  }}
                />
              </div>
              <div className="alcove-bar" />
            </div>
          </div>

          <div className="drink-intro">
            <h1 className="drink-name">
              {name}
              {aside ? <span className="drink-aside">{aside}</span> : null}
            </h1>

            {facts.length ? (
              <dl className="facts">
                {facts.map((fact) => (
                  <div key={fact.term} className="fact">
                    <dt>{fact.term}</dt>
                    <dd>{fact.value}</dd>
                  </div>
                ))}
              </dl>
            ) : null}

            {ingredients.length ? (
              <section className="ingredients" aria-labelledby="ingredients-title">
                <h2 className="group-title" id="ingredients-title">
                  Ingredients <span className="group-count">{ingredients.length}</span>
                </h2>
                {/* Small arched cards like the home grid: each bottle lit in its niche, zoomed so its label reads. */}
                <ul className="ingredient-grid">
                  {ingredients.map((ingredient) => (
                    <li key={ingredient.name} className="ingredient">
                      <div className="ingredient-niche">
                        <IngredientIcon ingredient={ingredient} />
                      </div>
                      <div className="ingredient-caption">
                        {ingredient.slug ? (
                          // The whole card opens every cocktail that uses this ingredient.
                          <Link
                            className="ingredient-name ingredient-link"
                            to={`/?by=ingredient&ing=${encodeURIComponent(ingredient.slug)}`}
                          >
                            {ingredient.name}
                            <span className="visually-hidden">: all cocktails with it</span>
                          </Link>
                        ) : (
                          <span className="ingredient-name">{ingredient.name}</span>
                        )}
                        <span className="ingredient-amount">{ingredient.amount}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
          </div>
        </div>

        {steps.length ? (
          <section className="method" aria-labelledby="method-title">
            <h2 className="group-title" id="method-title">
              How to make it
            </h2>
            <MakingOf key={cocktail.slug} slug={cocktail.slug} steps={steps} />
          </section>
        ) : null}
      </article>

      <MoreLikeThis cocktail={cocktail} />
    </>
  )
}

/** "More with gin": four drinks on the same base, and a way to the whole filtered list (SPEC user story 5). */
function MoreLikeThis({ cocktail }: { cocktail: Cocktail }) {
  const { data: all } = useCocktails()
  if (!all) return null
  const { spirit, total, cocktails } = similarCocktails(cocktail, all)
  if (cocktails.length === 0) return null

  const title = spirit?.withPhrase
    ? `More ${spirit.withPhrase}`
    : spirit?.adjective
      ? `More ${spirit.adjective} cocktails`
      : 'Similar cocktails'

  return (
    <section className="more" aria-labelledby="more-title">
      <div className="more-head">
        <h2 className="group-title" id="more-title">
          {title}
        </h2>
        {spirit && total > cocktails.length + 1 ? (
          <Link to={`/?spirit=${spirit.id}`} className="more-link">
            Show all {describeResults(total, { query: '', spirit })}
          </Link>
        ) : null}
      </div>
      <ul className="grid">
        {cocktails.map((other, index) => (
          <CocktailTile key={other.slug} cocktail={other} index={index} />
        ))}
      </ul>
    </section>
  )
}

/** Direct visit while the recipe loads: the final layout's shapes, no text. */
function RecipePlaceholder() {
  return (
    <div className="drink drink-placeholder">
      <p className="visually-hidden" role="status">
        Loading the recipe…
      </p>
      <div className="drink-hero" aria-hidden="true">
        <div className="alcove">
          <div className="alcove-frame">
            <div className="alcove-niche" />
            <div className="alcove-bar" />
          </div>
        </div>
        <div className="drink-intro">
          <span className="placeholder-line placeholder-title" />
          <span className="placeholder-line placeholder-line-short" />
          <span className="placeholder-line" />
          <span className="placeholder-line" />
          <span className="placeholder-line placeholder-line-short" />
        </div>
      </div>
    </div>
  )
}
