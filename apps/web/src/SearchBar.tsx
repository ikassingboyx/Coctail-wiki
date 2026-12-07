import { type ReactNode, useEffect, useId, useMemo, useRef, useState } from 'react'

import { searchByName } from './searchCocktails'

type Searchable = { slug: string; name: string }

type SearchBarProps<T extends Searchable> = {
  items: T[]
  /** Current text in the field (controlled). */
  query: string
  /** Called on every keystroke with the new text (empty string when cleared). */
  onQueryChange: (query: string) => void
  /** Called when the user picks one suggestion (click or Enter on a highlighted row). */
  onSelect: (item: T) => void
  label?: string
  placeholder?: string
  maxSuggestions?: number
  /** Content of one suggestion row. Defaults to the item's name. */
  renderOption?: (item: T, query: string) => ReactNode
}

/** Search field + suggestion list, keyboard navigable (↑ ↓ Enter Esc). Press "/" anywhere to focus it. */
export function SearchBar<T extends Searchable>({
  items,
  query,
  onQueryChange,
  onSelect,
  label = 'Search cocktails',
  placeholder,
  maxSuggestions = 8,
  renderOption,
}: SearchBarProps<T>) {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const inputRef = useRef<HTMLInputElement>(null)
  const listId = useId()

  const suggestions = useMemo(
    () => searchByName(items, query, maxSuggestions),
    [items, query, maxSuggestions],
  )
  const showList = open && query.trim() !== ''

  // "/" focuses the field from anywhere on the page, unless the user is already typing somewhere.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) return
      const target = event.target as HTMLElement | null
      if (target?.isContentEditable || target?.closest('input, textarea, select')) return
      event.preventDefault()
      inputRef.current?.focus()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  const updateQuery = (value: string) => {
    setOpen(true)
    setActive(-1)
    onQueryChange(value)
  }

  const choose = (item: T) => {
    setOpen(false)
    setActive(-1)
    onQueryChange(item.name)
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
    <div className="search">
      <label className="visually-hidden" htmlFor={`${listId}-input`}>
        {label}
      </label>
      <div className="search-field">
        <svg className="search-icon" viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
          <circle cx="10.5" cy="10.5" r="6.5" />
          <path d="M15.5 15.5 L20.5 20.5" />
        </svg>
        <input
          ref={inputRef}
          id={`${listId}-input`}
          type="search"
          role="combobox"
          autoComplete="off"
          spellCheck={false}
          enterKeyHint="search"
          placeholder={placeholder}
          value={query}
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={showList && active >= 0 ? `${listId}-${active}` : undefined}
          onChange={(event) => updateQuery(event.target.value)}
          onFocus={() => setOpen(true)}
          // Delay so a click on a suggestion lands before the list closes.
          onBlur={() => setTimeout(() => setOpen(false), 100)}
          onKeyDown={onKeyDown}
        />
        {query ? (
          <button
            type="button"
            className="search-clear"
            aria-label="Clear search"
            onClick={() => {
              updateQuery('')
              inputRef.current?.focus()
            }}
          >
            <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
              <path d="M6.5 6.5 L17.5 17.5 M17.5 6.5 L6.5 17.5" />
            </svg>
          </button>
        ) : (
          <kbd className="search-key" aria-hidden="true">
            /
          </kbd>
        )}
      </div>

      {showList ? (
        <ul id={listId} role="listbox" className="search-list" aria-label={label}>
          {suggestions.length === 0 ? (
            <li className="search-none" role="option" aria-disabled="true" aria-selected="false">
              No cocktails match “{query.trim()}”
            </li>
          ) : (
            suggestions.map((item, index) => (
              <li
                key={item.slug}
                id={`${listId}-${index}`}
                className="search-option"
                role="option"
                aria-selected={index === active}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose(item)}
                onMouseEnter={() => setActive(index)}
              >
                {renderOption ? renderOption(item, query) : item.name}
              </li>
            ))
          )}
        </ul>
      ) : null}
    </div>
  )
}
