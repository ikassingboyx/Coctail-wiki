import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'

import './App.css'
import { type Cocktail, cocktailSvgUrl, ingredientSvgUrl, slugify, useCocktails } from './cocktails'
import { CocktailTile } from './CocktailTile'
import { EmptyCoupe } from './EmptyCoupe'
import { FilterMenu } from './FilterMenu'
import { describeFromBar, describeResults, groupByDifficulty, groupByMissing, METHODS, SORTS, SPIRITS } from './filters'
import { preloadInBackground } from './ingredientPreloader'
import {
  type IngredientSuggestion,
  type IngredientTerm,
  joinNames,
  useCocktailsFromBar,
  useCocktailsWithIngredients,
  useIngredientSuggestions,
} from './ingredientSearch'
import { rememberListUrl } from './listLocation'
import { SearchBar } from './SearchBar'
import { matchRange, searchByName } from './searchCocktails'

/** The niches light up once per visit, not again every time the user comes back to the list. */
let lightsOnPlayed = false
/** Longer than the last niche's delay + duration in App.css (120 + 12 × 70 + 900 ms). */
const LIGHTS_ON_MS = 2000

type ParamKey = 'q' | 'by' | 'ing' | 'spirit' | 'method' | 'sort'

/** By name; by ingredient (drinks using every chosen one); what I have (drinks you can make, or nearly). */
type Mode = 'name' | 'ingredient' | 'bar'

const MODES = [
  ['name', 'By name'],
  ['ingredient', 'By ingredient'],
  ['bar', 'What I have'],
] as const

const modeFromParams = (params: URLSearchParams): Mode => {
  const by = params.get('by')
  if (by === 'bar') return 'bar'
  return by === 'ingredient' || params.has('ing') ? 'ingredient' : 'name'
}

/** `?ing=vodka+mint+sugar-syrup` (spaces; commas work too) -> ids, each once. */
const parseIngredients = (value: string | null) => [...new Set((value ?? '').split(/[\s,]+/).filter(Boolean))]

/** "orange-juice" -> "Orange juice": a chip's label until the API has said the real name. */
const nameFromId = (id: string) => id.charAt(0).toUpperCase() + id.slice(1).replace(/-/g, ' ')

function App() {
  const navigate = useNavigate()
  const { search } = useLocation()
  const [params, setParams] = useSearchParams()
  const spirit = SPIRITS.find((s) => s.id === params.get('spirit'))
  const method = METHODS.find((m) => m.id === params.get('method'))
  const sort = SORTS.find((s) => s.id === params.get('sort')) ?? SORTS[0]
  // The field runs on local state so typing never waits for the router (URL updates are transitions,
  // which would reset the field between keystrokes); the URL follows it. Coming back to "/" remounts
  // this page, which picks the query up from the URL again.
  const [query, setQuery] = useState(() => params.get('q') ?? '')
  // Ingredient search: the chosen ingredients live in the URL (?by=ingredient&ing=vodka+mint), the text being
  // typed to find the next one does not. Ids are joined with spaces, which the URL shows as "+".
  const [mode, setMode] = useState<Mode>(() => modeFromParams(params))
  const [chosen, setChosen] = useState(() => parseIngredients(params.get('ing')))
  const [ingredientQuery, setIngredientQuery] = useState('')
  const { data: cocktails = [], isPending, isFetching, error, refetch } = useCocktails()
  const hints = useIngredientSuggestions(mode !== 'name' ? ingredientQuery : '')
  const byIngredients = useCocktailsWithIngredients(mode === 'ingredient' ? chosen : [])
  const fromBar = useCocktailsFromBar(mode === 'bar' ? chosen : [])
  // Whichever ingredient search is on; both say how they read each chosen id.
  const ingredientSearch = mode === 'bar' ? fromBar : byIngredients
  // Names of ingredients picked from the hints, so a new chip is labelled before the search comes back.
  const picked = useRef(new Map<string, IngredientTerm>())
  const [lightsOn, setLightsOn] = useState(() => !lightsOnPlayed)

  useEffect(() => rememberListUrl(search), [search])

  // "/" jumps to the name search, "?" to the ingredient search, switching if needed, unless the user is already
  // typing somewhere. Keydown is a discrete event, so the switch has rendered by the next frame.
  const searchRowRef = useRef<HTMLDivElement>(null)
  const modeRef = useRef(mode)
  modeRef.current = mode
  const changeModeRef = useRef<(next: Mode) => void>(() => {})
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      // "?" keeps "What I have" if that is on: both are ingredient searches.
      const next = event.key === '/' ? 'name' : event.key === '?' ? (modeRef.current === 'bar' ? 'bar' : 'ingredient') : null
      if (!next || event.metaKey || event.ctrlKey || event.altKey) return
      const target = event.target as HTMLElement | null
      if (target?.isContentEditable || target?.closest('input, textarea, select')) return
      event.preventDefault()
      if (modeRef.current !== next) changeModeRef.current(next)
      requestAnimationFrame(() => searchRowRef.current?.querySelector('input')?.focus())
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  // Approach C: once the list is here, warm the cache with every ingredient SVG in the background.
  useEffect(() => {
    preloadInBackground(
      cocktails.flatMap((cocktail) => (cocktail.ingredients ?? []).map(ingredientSvgUrl)),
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
  const changeChosen = (ids: string[]) => {
    setChosen(ids)
    updateParams({ ing: ids.length ? ids.join(' ') : undefined })
  }
  const addIngredient = (term: IngredientTerm) => {
    picked.current.set(term.id, term)
    if (!chosen.includes(term.id)) changeChosen([...chosen, term.id])
  }
  const removeIngredient = (id: string) => changeChosen(chosen.filter((other) => other !== id))
  const changeMode = (next: Mode) => {
    setMode(next)
    if (next === 'name') {
      setIngredientQuery('')
      setChosen([])
      updateParams({ by: undefined, ing: undefined })
    } else {
      // Between the two ingredient searches the chosen ingredients stay.
      setQuery('')
      updateParams({ by: next, q: undefined })
    }
  }
  changeModeRef.current = changeMode
  // The logo: back to the plain home list. The link clears the URL (search, filters, sort, ingredients);
  // the page stays mounted, so the typed text, chosen ingredients and search mode are reset here.
  const goHome = () => {
    setQuery('')
    setIngredientQuery('')
    setChosen([])
    setMode('name')
    window.scrollTo({ top: 0 })
  }
  const showAll = () => {
    setQuery('')
    setIngredientQuery('')
    setChosen([])
    setParams(mode === 'name' ? {} : { by: mode }, { replace: true })
  }

  // An id from the URL may be a synonym ("whisky" from a drink page): once the API has read it, use its own id.
  useEffect(() => {
    const read = ingredientSearch.data?.ingredients
    if (!read) return
    const ids = [...new Set(chosen.map((id) => read.find((entry) => entry.input === id)?.term.id ?? id))]
    if (ids.join(',') !== chosen.join(',')) changeChosen(ids)
    // Only when an answer arrives; `chosen` is read from the same render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ingredientSearch.data])

  // The chosen ingredients as the API read them (a synonym in the URL, "whisky", comes back as Whiskey).
  const terms: IngredientTerm[] = chosen.map(
    (id) =>
      ingredientSearch.data?.ingredients.find((entry) => entry.input === id)?.term ??
      picked.current.get(id) ?? {
        id,
        name: nameFromId(id),
        kind: 'ingredient',
        members: [],
        cocktailCount: 0,
        picture: id,
      },
  )
  const ingredientNames = terms.map((term) => term.name)
  const highlight = new Set(terms.flatMap((term) => term.members.map(slugify)))
  const searchingIngredients = mode !== 'name' && chosen.length > 0
  const searchingBar = mode === 'bar' && chosen.length > 0
  // "What I have": per drink, the recipe lines you don't have.
  const missingBySlug = useMemo(
    () => new Map((fromBar.data?.cocktails ?? []).map((match) => [match.slug, new Set(match.missing)])),
    [fromBar.data],
  )
  const missingCount = (cocktail: Cocktail) => missingBySlug.get(cocktail.slug)?.size ?? 0

  // Name search: every match, best first. Ingredient search: drinks using every chosen ingredient, closest to
  // the selection first. Nothing typed or chosen: all drinks. Then spirit and method.
  const matching = useMemo(() => {
    if (searchingIngredients) {
      const bySlug = new Map(cocktails.map((cocktail) => [cocktail.slug, cocktail]))
      return (ingredientSearch.data?.cocktails ?? []).flatMap(({ slug }) => bySlug.get(slug) ?? [])
    }
    return mode === 'name' && query.trim() ? searchByName(cocktails, query) : cocktails
  }, [cocktails, query, mode, searchingIngredients, ingredientSearch.data])
  const byMethod = (list: Cocktail[]) =>
    method ? list.filter((cocktail) => cocktail.preparationMethod === method.id) : list
  const bySpirit = (list: Cocktail[]) => (spirit ? list.filter(spirit.matches) : list)
  const visible = bySpirit(byMethod(matching))
  const groups = searchingBar
    ? groupByMissing(visible, missingCount, sort.id)
    : sort.id === 'name'
      ? null
      : groupByDifficulty(visible, sort.id)
  const describeBar = (list: Cocktail[]) => {
    const ready = list.filter((cocktail) => missingCount(cocktail) === 0).length
    return describeFromBar(ready, list.length - ready, { spirit, method })
  }

  // Each group's counts assume the other group's choice, so "Gin 4" means 4 results if you pick Gin.
  const withMethod = byMethod(matching)
  const withSpirit = bySpirit(matching)
  const counts = {
    spirits: SPIRITS.map((s) => withMethod.filter(s.matches).length),
    anySpirit: withMethod.length,
    methods: METHODS.map((m) => withSpirit.filter((cocktail) => cocktail.preparationMethod === m.id).length),
    anyMethod: withSpirit.length,
  }

  const listLoaded = !isPending && cocktails.length > 0
  const ingredientsPending = searchingIngredients && ingredientSearch.isPending
  const loading = isPending || ingredientsPending
  const loaded = listLoaded && !ingredientsPending
  const typedQuery = mode === 'name' ? query : ''
  const resultFilters = { query: typedQuery, ingredients: searchingIngredients ? ingredientNames : [] }
  const filtered = Boolean(spirit || method || sort.id !== 'name')

  return (
    <div className="page">
      <div className="backdrop" aria-hidden="true" />

      <header className="masthead wrap">
        <h1 className="brand-heading">
          <Link to="/" className="brand" onClick={goHome}>
            {/* Logo placeholder: the coupe mark from the favicon until the real icon exists. */}
            <img className="brand-mark" src="/favicon.svg" alt="" width={48} height={48} />
            <span className="wordmark">Cocktail Wiki</span>
          </Link>
        </h1>
        <p className="lead">{listLoaded ? `${cocktails.length} cocktails` : 'Cocktails'} and how to make them.</p>

        <fieldset className="search-mode">
          <legend className="visually-hidden">Search by</legend>
          {MODES.map(([value, label]) => (
            <label key={value} className="search-mode-option">
              <input
                type="radio"
                name="search-mode"
                value={value}
                checked={mode === value}
                onChange={() => changeMode(value)}
              />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>

        <div className="search-row" ref={searchRowRef}>
          {mode === 'name' ? (
            <SearchBar
              key="name"
              items={cocktails}
              query={query}
              onQueryChange={changeQuery}
              onSelect={(cocktail) => navigate(`/cocktails/${cocktail.slug}`)}
              placeholder="Search by name"
              renderOption={(cocktail, typed) => <SuggestionRow cocktail={cocktail} query={typed} />}
            />
          ) : (
            <SearchBar<IngredientSuggestion & { slug: string }>
              key="ingredient"
              label={mode === 'bar' ? 'Add what you have' : 'Add an ingredient'}
              items={[]}
              suggestions={(hints.data ?? []).map((hint) => ({ ...hint, slug: hint.id }))}
              loading={hints.isFetching || ingredientQuery.trim() === ''}
              query={ingredientQuery}
              onQueryChange={setIngredientQuery}
              onSelect={addIngredient}
              clearOnSelect
              enterPicksFirst
              onBackspaceEmpty={() => {
                if (chosen.length) removeIngredient(chosen[chosen.length - 1])
              }}
              placeholder={chosen.length ? 'Add another' : mode === 'bar' ? 'What’s in your bar? Vodka, lime…' : 'Gin, mint, lime…'}
              emptyText={(typed) => `No ingredient called “${typed}”`}
              renderOption={(hint) => <IngredientRow hint={hint} chosen={chosen.includes(hint.id)} />}
              shortcut="?"
              shortcutHint={
                mode === 'bar' ? (
                  <>
                    <span className="search-key-tip-title">What can I make?</span>
                    Add everything you have. Drinks you can make come first, then the ones up to three ingredients
                    short, with what you’re missing in red. Press ? anywhere to come back here.
                  </>
                ) : (
                  <>
                    <span className="search-key-tip-title">Find drinks by ingredient</span>
                    Type an ingredient, like gin or mint, and pick it from the list. Add more to see the drinks that
                    use all of them. “Rum” covers every rum. Press ? anywhere to come back here.
                  </>
                )
              }
            />
          )}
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

        {mode !== 'name' && chosen.length ? (
          <div className="chips">
            <ul className="chip-list" aria-label="Chosen ingredients">
              {terms.map((term) => (
                <li key={term.id} className="chip">
                  <img
                    // A new key per picture: the placeholder's failed picture must not hide the real one.
                    key={term.picture}
                    className="chip-picture"
                    src={ingredientSvgUrl({ name: term.name, amount: '', slug: term.picture })}
                    alt=""
                    width={32}
                    height={32}
                    onError={(event) => {
                      event.currentTarget.style.visibility = 'hidden'
                    }}
                  />
                  <span className="chip-name">{term.name}</span>
                  <button
                    type="button"
                    className="chip-remove"
                    aria-label={`Remove ${term.name}`}
                    onClick={() => removeIngredient(term.id)}
                  >
                    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
                      <path d="M7 7 L17 17 M17 7 L7 17" />
                    </svg>
                  </button>
                </li>
              ))}
            </ul>
            {chosen.length > 1 ? (
              <button type="button" className="text-button" onClick={() => changeChosen([])}>
                Clear all
              </button>
            ) : null}
          </div>
        ) : null}
      </header>

      <main className="results wrap">
        {loading || loaded ? (
          <div className="results-bar">
            <h2 className="results-title" aria-live="polite">
              {loading
                ? 'Loading cocktails…'
                : searchingBar
                  ? describeBar(visible)
                  : describeResults(visible.length, { ...resultFilters, spirit, method, sort })}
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

        {loading ? (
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
                        <CocktailTile
                          key={cocktail.id}
                          cocktail={cocktail}
                          index={offset + i}
                          headingLevel={4}
                          highlight={searchingIngredients ? highlight : undefined}
                          missing={searchingBar ? missingBySlug.get(cocktail.slug) : undefined}
                        />
                      ))}
                    </ul>
                  </section>
                )
              })
            ) : (
              <ul className="grid">
                {visible.map((cocktail, index) => (
                  <CocktailTile
                    key={cocktail.id}
                    cocktail={cocktail}
                    index={index}
                    highlight={searchingIngredients ? highlight : undefined}
                    missing={searchingBar ? missingBySlug.get(cocktail.slug) : undefined}
                  />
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
                  {searchingBar
                    ? `Without the filters: ${describeBar(matching)}.`
                    : typedQuery.trim() || searchingIngredients
                    ? `Without the filters, ${describeResults(matching.length, resultFilters)}.`
                    : 'No cocktail fits this combination of filters.'}
                </p>
                <button type="button" className="button" onClick={resetFilters}>
                  Reset filters
                </button>
              </>
            ) : searchingBar && !fromBar.data?.unknown.length ? (
              <p className="empty-hint">
                Nothing is within three ingredients of this yet. Add more of what you have: juices, syrups and mixers
                open up the most drinks.
              </p>
            ) : searchingIngredients ? (
              <NoDrinkUsesAll
                terms={terms}
                unknown={(ingredientSearch.data?.unknown ?? []).map((entry) => entry.input)}
                withoutEach={byIngredients.data?.withoutEach ?? []}
                onRemove={removeIngredient}
              />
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

/** One ingredient hint: its bottle, its name, what else it covers or the wording that matched, and how many drinks use it. */
function IngredientRow({ hint, chosen }: { hint: IngredientSuggestion; chosen: boolean }) {
  const detail =
    hint.kind === 'family'
      ? `Any of ${hint.members.join(', ')}`
      : hint.matched && slugify(hint.matched) !== slugify(hint.name)
        ? `Also called ${hint.matched}`
        : null
  return (
    <>
      <img
        className="search-thumb"
        src={ingredientSvgUrl({ name: hint.name, amount: '', slug: hint.picture })}
        alt=""
        width={40}
        height={40}
        decoding="async"
        onError={(event) => {
          event.currentTarget.style.visibility = 'hidden'
        }}
      />
      <span className="search-text">
        <span className="search-name">{hint.name}</span>
        {detail ? <span className="search-ingredients">{detail}</span> : null}
      </span>
      <span className="search-count">
        {chosen ? 'Added' : `${hint.cocktailCount} ${hint.cocktailCount === 1 ? 'drink' : 'drinks'}`}
      </span>
    </>
  )
}

/**
 * No drink uses every chosen ingredient: say so, and offer to leave one out where that finds something
 * ("Leave out Mint: 2 cocktails").
 */
function NoDrinkUsesAll({
  terms,
  unknown,
  withoutEach,
  onRemove,
}: {
  terms: IngredientTerm[]
  unknown: string[]
  withoutEach: { id: string; total: number }[]
  onRemove: (id: string) => void
}) {
  if (unknown.length) {
    const names = terms.filter((term) => unknown.includes(term.id)).map((term) => term.name)
    return (
      <>
        <p className="empty-hint">
          {`We don’t know ${joinNames(names.map((name) => `“${name}”`))} as an ingredient. Remove it and search for it in the field above.`}
        </p>
        <div className="empty-actions">
          {terms
            .filter((term) => unknown.includes(term.id))
            .map((term) => (
              <button key={term.id} type="button" className="button button-quiet" onClick={() => onRemove(term.id)}>
                Remove {term.name}
              </button>
            ))}
        </div>
      </>
    )
  }
  const options = withoutEach
    .filter((option) => option.total > 0)
    .sort((a, b) => b.total - a.total)
    .flatMap((option) => {
      const term = terms.find((t) => t.id === option.id)
      return term ? [{ term, total: option.total }] : []
    })
  return (
    <>
      <p className="empty-hint">
        {options.length
          ? 'Leave one out to see what comes close:'
          : 'Not even two of them go together in one drink. Remove some to see more.'}
      </p>
      {options.length ? (
        <div className="empty-actions">
          {options.map(({ term, total }) => (
            <button key={term.id} type="button" className="button button-quiet" onClick={() => onRemove(term.id)}>
              Without {term.name}
              <span className="button-count">{total}</span>
            </button>
          ))}
        </div>
      ) : null}
    </>
  )
}

export default App
