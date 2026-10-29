import { useEffect, useState } from 'react'
import './App.css'

type CocktailIngredient = {
  name: string
  amount: string
}

type Cocktail = {
  id: string
  name: string
  slug: string
  difficulty?: string
  preparationMethod?: string
  glassware?: string
  garnish?: string
  ingredients?: CocktailIngredient[]
  steps?: string[]
  tags?: string[]
}

function App() {
  const [cocktails, setCocktails] = useState<Cocktail[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState('')

  const fetchCocktails = async () => {
    setIsLoading(true)
    setError('')

    try {
      const response = await fetch('/api/v1/cocktails')

      if (!response.ok) {
        throw new Error(`Request failed with status ${response.status}`)
      }

      const data = await response.json()
      setCocktails(Array.isArray(data?.cocktails) ? data.cocktails : data)
    } catch (loadError) {
      setCocktails([])
      setError(
        loadError instanceof Error
          ? loadError.message
          : 'Unable to load cocktails right now.',
      )
    } finally {
      setIsLoading(false)
    }
  }

  useEffect(() => {
    void fetchCocktails()
  }, [])

  return (
    <main className="cocktail-app">
      <header className="topbar">
        <div>
          <p className="eyebrow">Cocktail Wiki</p>
          <h1>Discover drinks</h1>
        </div>

        <button type="button" onClick={() => void fetchCocktails()} disabled={isLoading}>
          {isLoading ? 'Loading...' : 'Load cocktails'}
        </button>
      </header>

      {error ? <p className="error">{error}</p> : null}

      {!isLoading && cocktails.length === 0 && !error ? (
        <p className="empty">No cocktails found.</p>
      ) : null}

      <section className="cocktail-grid">
        {cocktails.map((cocktail) => (
          <article key={cocktail.id} className="cocktail-card">
            <div className="card-header">
              <span className="pill">{cocktail.difficulty ?? 'Classic'}</span>
              <span className="pill">{cocktail.preparationMethod ?? 'Build'}</span>
            </div>

            <h2>{cocktail.name}</h2>
            <p className="meta">
              {cocktail.glassware ?? 'Any glass'} · {cocktail.garnish ?? 'No garnish'}
            </p>

            <ul className="ingredient-list">
              {(cocktail.ingredients ?? []).map((ingredient) => (
                <li key={`${cocktail.slug}-${ingredient.name}`}>
                  <span>{ingredient.name}</span>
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
        ))}
      </section>
    </main>
  )
}

export default App
