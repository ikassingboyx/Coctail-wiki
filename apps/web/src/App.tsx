import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import './App.css'
import { CocktailCard } from './CocktailCard'
import { ingredientSvgUrl, useCocktails } from './cocktails'
import { preloadInBackground } from './ingredientPreloader'
import { SearchBar } from './SearchBar'
import { searchByName } from './searchCocktails'

function App() {
  const navigate = useNavigate()
  const { data: cocktails = [], isFetching, error, refetch } = useCocktails()
  const [query, setQuery] = useState('')

  // Approach C: once the list is here, warm the cache with every ingredient SVG in the background.
  useEffect(() => {
    preloadInBackground(
      cocktails.flatMap((cocktail) => (cocktail.ingredients ?? []).map((i) => ingredientSvgUrl(i.name))),
    )
  }, [cocktails])

  // Typed text -> every match; empty -> all drinks. Picking a suggestion opens its page.
  const visibleCocktails = useMemo(
    () => (query.trim() ? searchByName(cocktails, query) : cocktails),
    [cocktails, query],
  )

  return (
    <main className="cocktail-app">
      <header className="topbar">
        <div>
          <p className="eyebrow">Cocktail Wiki</p>
          <h1>Discover drinks</h1>
        </div>

        <button type="button" onClick={() => void refetch()} disabled={isFetching}>
          {isFetching ? 'Loading...' : 'Load cocktails'}
        </button>
      </header>

      <SearchBar
        items={cocktails}
        onQueryChange={setQuery}
        onSelect={(cocktail) => navigate(`/cocktails/${cocktail.slug}`)}
      />

      {error ? <p className="error">{error.message}</p> : null}

      {!isFetching && visibleCocktails.length === 0 && !error ? (
        <p className="empty">No cocktails found.</p>
      ) : null}

      <section className="cocktail-grid">
        {visibleCocktails.map((cocktail) => (
          <CocktailCard key={cocktail.id} cocktail={cocktail} linkName />
        ))}
      </section>
    </main>
  )
}

export default App
