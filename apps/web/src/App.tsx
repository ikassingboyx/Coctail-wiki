import { useEffect, useMemo, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'

import './App.css'
import { type Cocktail, cocktailSvgUrl, ingredientSvgUrl, useCocktails } from './cocktails'
import { CocktailTile } from './CocktailTile'
import { FilterMenu } from './FilterMenu'
import { describeResults, groupByDifficulty, METHODS, SORTS, SPIRITS } from './filters'
import { preloadInBackground } from './ingredientPreloader'
import { SearchBar } from './SearchBar'
import { matchRange, searchByName } from './searchCocktails'

/** The niches light up once per visit, not again every time the user comes back to the list. */
let lightsOnPlayed = false
/** Longer than the last niche's delay + duration in App.css (120 + 12 × 70 + 900 ms). */
const LIGHTS_ON_MS = 2000

type ParamKey = 'q' | 'spirit' | 'method' | 'sort'

function App() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const spirit = SPIRITS.find((s) => s.id === params.get('spirit'))
  const method = METHODS.find((m) => m.id === params.get('method'))
  const sort = SORTS.find((s) => s.id === params.get('sort')) ?? SORTS[0]
  // The field runs on local state so typing never waits for the router (URL updates are transitions,
  // which would reset the field between keystrokes); the URL follows it. Coming back to "/" remounts
  // this page, which picks the query up from the URL again.
  const [query, setQuery] = useState(() => params.get('q') ?? '')
  const { data: cocktails = [], isPending, isFetching, error, refetch } = useCocktails()
  const [lightsOn, setLightsOn] = useState(() => !lightsOnPlayed)

  // Approach C: once the list is here, warm the cache with every ingredient SVG in the background.
  useEffect(() => {
    preloadInBackground(
      cocktails.flatMap((cocktail) => (cocktail.ingredients ?? []).map((i) => ingredientSvgUrl(i.name))),
    )
  }, [cocktails])

  useEffect(() => {
    if (!lightsOn || cocktails.length === 0) return
    lightsOnPlayed = true
    const timer = setTimeout(() => setLightsOn(false), LIGHTS_ON_MS)
    return () => clearTimeout(timer)
  }, [lightsOn, cocktails.length])

  // Search, filters and sort live in the URL (?q=sour&spirit=gin&method=shake&sort=easy), so Back from a
  // drink returns to the same list. Built from the browser's current URL, not the last render's params:
  // router updates are transitions, so a keystroke right after a filter change would otherwise lose it.
  const updateParams = (changes: Partial<Record<ParamKey, string | undefined>>) => {
    const next = new URLSearchParams(window.location.search)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    try {
      setParams(next, { replace: true })
    } catch {
      // Safari allows 100 replaceState calls per 30 s; past that the URL skips a keystroke, the page is fine.
    }
  }

  const changeQuery = (value: string) => {
    setQuery(value)
    updateParams({ q: value.trim() ? value : undefined })
  }
  const resetFilters = () => updateParams({ spirit: undefined, method: undefined, sort: undefined })
  const showAll = () => {
    setQuery('')
    setParams({}, { replace: true })
  }

  // Typed text -> every match, best first; empty -> all drinks. Then spirit and method.
  const matching = useMemo(
    () => (query.trim() ? searchByName(cocktails, query) : cocktails),
    [cocktails, query],
  )
  const byMethod = (list: Cocktail[]) =>
    method ? list.filter((cocktail) => cocktail.preparationMethod === method.id) : list
  const bySpirit = (list: Cocktail[]) => (spirit ? list.filter(spirit.matches) : list)
  const visible = bySpirit(byMethod(matching))
  const groups = sort.id === 'name' ? null : groupByDifficulty(visible, sort.id)

  // Each group's counts assume the other group's choice, so "Gin 4" means 4 results if you pick Gin.
  const withMethod = byMethod(matching)
  const withSpirit = bySpirit(matching)
  const counts = {
    spirits: SPIRITS.map((s) => withMethod.filter(s.matches).length),
    anySpirit: withMethod.length,
    methods: METHODS.map((m) => withSpirit.filter((cocktail) => cocktail.preparationMethod === m.id).length),
    anyMethod: withSpirit.length,
  }

  const loaded = !isPending && cocktails.length > 0
  const filtered = Boolean(spirit || method || sort.id !== 'name')

  return (
    <div className="home">
      <div className="backdrop" aria-hidden="true" />

      <header className="masthead wrap">
        <div className="brand">
          {/* Logo placeholder: the coupe mark from the favicon until the real icon exists. */}
          <img className="brand-mark" src="/favicon.svg" alt="" width={48} height={48} />
          <h1 className="wordmark">Cocktail Wiki</h1>
        </div>
        <p className="lead">{loaded ? `${cocktails.length} cocktails` : 'Cocktails'} and how to make them.</p>

        <div className="search-row">
          <SearchBar
            items={cocktails}
            query={query}
            onQueryChange={changeQuery}
            onSelect={(cocktail) => navigate(`/cocktails/${cocktail.slug}`)}
            placeholder="Search by name"
            renderOption={(cocktail, typed) => <SuggestionRow cocktail={cocktail} query={typed} />}
          />
          <FilterMenu
            spiritId={spirit?.id}
            methodId={method?.id}
            sortId={sort.id}
            counts={loaded ? counts : null}
            resultCount={visible.length}
            onChange={(key, value) => updateParams({ [key]: value })}
            onReset={resetFilters}
          />
        </div>
      </header>

      <main className="results wrap">
        {isPending || loaded ? (
          <div className="results-bar">
            <h2 className="results-title" aria-live="polite">
              {isPending
                ? 'Loading cocktails…'
                : describeResults(visible.length, { query, spirit, method, sort })}
            </h2>
            {loaded && filtered ? (
              <button type="button" className="text-button" onClick={resetFilters}>
                Reset filters
              </button>
            ) : null}
          </div>
        ) : null}

        {error && !loaded ? (
          <div className="notice" role="alert">
            <p className="notice-title">The cocktail list didn’t load.</p>
            <p className="notice-detail">{error.message}.</p>
            <button type="button" className="button" onClick={() => void refetch()} disabled={isFetching}>
              {isFetching ? 'Trying again…' : 'Try again'}
            </button>
          </div>
        ) : null}

        {isPending ? (
          <ul className="grid" aria-hidden="true">
            {Array.from({ length: 8 }, (_, i) => (
              <li key={i} className="tile tile-placeholder">
                <div className="card">
                  <div className="tile-niche" />
                  <div className="tile-caption">
                    <span className="placeholder-line" />
                    <span className="placeholder-line placeholder-line-short" />
                  </div>
                </div>
              </li>
            ))}
          </ul>
        ) : null}

        {loaded && visible.length > 0 ? (
          <div className={lightsOn ? 'results-body is-lighting' : 'results-body'}>
            {groups ? (
              groups.map((group, g) => {
                const offset = groups.slice(0, g).reduce((sum, previous) => sum + previous.cocktails.length, 0)
                return (
                  <section key={group.id} className="group" aria-labelledby={`group-${group.id}`}>
                    <h3 className="group-title" id={`group-${group.id}`}>
                      {group.label}
                      <span className="group-count">{group.cocktails.length}</span>
                    </h3>
                    <ul className="grid">
                      {group.cocktails.map((cocktail, i) => (
                        <CocktailTile key={cocktail.id} cocktail={cocktail} index={offset + i} headingLevel={4} />
                      ))}
                    </ul>
                  </section>
                )
              })
            ) : (
              <ul className="grid">
                {visible.map((cocktail, index) => (
                  <CocktailTile key={cocktail.id} cocktail={cocktail} index={index} />
                ))}
              </ul>
            )}
          </div>
        ) : null}

        {loaded && visible.length === 0 ? (
          <div className="empty">
            <EmptyCoupe />
            {(spirit || method) && matching.length > 0 ? (
              // The search found drinks, but the filters hide all of them.
              <>
                <p className="empty-hint">
                  {query.trim()
                    ? `Without the filters, ${describeResults(matching.length, { query })}.`
                    : 'No cocktail fits this combination of filters.'}
                </p>
                <button type="button" className="button" onClick={resetFilters}>
                  Reset filters
                </button>
              </>
            ) : (
              <>
                <p className="empty-hint">
                  Search looks at cocktail names. Check the spelling, or try part of a name, like “sour” or
                  “spritz”.
                </p>
                <button type="button" className="button" onClick={showAll}>
                  Show all cocktails
                </button>
              </>
            )}
          </div>
        ) : null}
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

/** One search suggestion: the drink, its name with the typed part marked, and what goes in it. */
function SuggestionRow({ cocktail, query }: { cocktail: Cocktail; query: string }) {
  const range = matchRange(cocktail.name, query)
  return (
    <>
      <img
        className="search-thumb"
        src={cocktailSvgUrl(cocktail.slug)}
        alt=""
        width={40}
        height={40}
        decoding="async"
        onError={(event) => {
          event.currentTarget.style.visibility = 'hidden'
        }}
      />
      <span className="search-text">
        <span className="search-name">
          {range ? (
            <>
              {cocktail.name.slice(0, range[0])}
              <mark>{cocktail.name.slice(range[0], range[1])}</mark>
              {cocktail.name.slice(range[1])}
            </>
          ) : (
            cocktail.name
          )}
        </span>
        <span className="search-ingredients">
          {(cocktail.ingredients ?? []).map((ingredient) => ingredient.name).join(', ')}
        </span>
      </span>
    </>
  )
}

/** An empty coupe, drawn from assets/svg/templates/glasses/coupe.svg so it matches the drinks. */
function EmptyCoupe() {
  return (
    <svg className="empty-glass" viewBox="0 0 128 128" width="128" height="128" aria-hidden="true">
      <ellipse cx="64" cy="116" rx="24" ry="4" fill="#EEF7FB" stroke="#6E98AE" strokeWidth="3" />
      <rect x="62" y="67" width="4" height="47" rx="1" fill="#EEF7FB" stroke="#6E98AE" strokeWidth="2.5" />
      <ellipse cx="64" cy="88" rx="4.5" ry="3" fill="#EEF7FB" stroke="#6E98AE" strokeWidth="2" />
      <path d="M20 36 H108 C108 58 90 68 64 68 C38 68 20 58 20 36 Z" fill="#EEF7FB" />
      <path d="M30 42 C32 52 40 59 50 62 L51 59 C43 56 37 50 36 42 Z" fill="#FFFFFF" opacity="0.6" />
      <path
        d="M20 36 H108 C108 58 90 68 64 68 C38 68 20 58 20 36 Z"
        fill="none"
        stroke="#6E98AE"
        strokeWidth="3"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export default App
