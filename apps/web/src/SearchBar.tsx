import { useId, useMemo, useState } from 'react'

import { searchByName } from './searchCocktails'

type Searchable = { slug: string; name: string }

type SearchBarProps<T extends Searchable> = {
  items: T[]
  /** Called when the user picks one suggestion (click or Enter on a highlighted row). */
  onSelect: (item: T) => void
  /** Called on every keystroke with the current query (empty string when cleared). */
  onQueryChange?: (query: string) => void
  maxSuggestions?: number
}

/** Unstyled combobox: text input + suggestion list, keyboard navigable (↑ ↓ Enter Esc). */
export function SearchBar<T extends Searchable>({
  items,
  onSelect,
  onQueryChange,
  maxSuggestions = 8,
}: SearchBarProps<T>) {
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const listId = useId()

  const suggestions = useMemo(
    () => searchByName(items, query, maxSuggestions),
    [items, query, maxSuggestions],
  )
  const showList = open && query.trim() !== ''

  const updateQuery = (value: string) => {
    setQuery(value)
    setOpen(true)
    setActive(-1)
    onQueryChange?.(value)
  }

  const choose = (item: T) => {
    setQuery(item.name)
    setOpen(false)
    setActive(-1)
    onSelect(item)
  }

  const onKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setOpen(true)
      setActive((i) => (suggestions.length ? (i + 1) % suggestions.length : -1))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((i) => (suggestions.length ? (i <= 0 ? suggestions.length - 1 : i - 1) : -1))
    } else if (event.key === 'Enter') {
      const pick = suggestions[active] ?? (suggestions.length === 1 ? suggestions[0] : undefined)
      if (pick) {
        event.preventDefault()
        choose(pick)
      }
    } else if (event.key === 'Escape') {
      setOpen(false)
      setActive(-1)
    }
  }

  return (
    <div className="search-bar">
      <label htmlFor={`${listId}-input`}>Search cocktails</label>{' '}
      <input
        id={`${listId}-input`}
        type="search"
        role="combobox"
        autoComplete="off"
        placeholder="e.g. Mojito"
        value={query}
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={active >= 0 ? `${listId}-${active}` : undefined}
        onChange={(event) => updateQuery(event.target.value)}
        onFocus={() => setOpen(true)}
        // Delay so a click on a suggestion lands before the list closes.
        onBlur={() => setTimeout(() => setOpen(false), 100)}
        onKeyDown={onKeyDown}
      />

      {showList ? (
        <ul id={listId} role="listbox">
          {suggestions.length === 0 ? (
            <li role="option" aria-disabled="true" aria-selected="false">
              No cocktails match “{query.trim()}”
            </li>
          ) : (
            suggestions.map((item, index) => (
              <li
                key={item.slug}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose(item)}
                onMouseEnter={() => setActive(index)}
              >
                {index === active ? <strong>{item.name}</strong> : item.name}
              </li>
            ))
          )}
        </ul>
      ) : null}
    </div>
  )
}
