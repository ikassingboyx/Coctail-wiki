import { type ReactNode, useId, useMemo, useRef, useState } from 'react'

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
  /** Suggestions worked out elsewhere (the API's ingredient hints); by default `items` are searched by name. */
  suggestions?: T[]
  /** True while `suggestions` for the current text are still loading: no "nothing matches" row yet. */
  loading?: boolean
  /** The row shown when nothing matches. */
  emptyText?: (query: string) => ReactNode
  /** Picking a suggestion empties the field instead of filling it with the name (adding a chip, say). */
  clearOnSelect?: boolean
  /** Enter with no row highlighted picks the first suggestion, not only a single one. */
  enterPicksFirst?: boolean
  /** Backspace in an empty field (to remove the last chip). */
  onBackspaceEmpty?: () => void
  /** The key that focuses the field, shown in it while it is empty (the page listens for it). */
  shortcut?: string
  /** Shown when the pointer rests on the shortcut key; the key is then lit, to be noticed. Also the field's description. */
  shortcutHint?: ReactNode
}

/** Search field + suggestion list, keyboard navigable (↑ ↓ Enter Esc). The page focuses it on `shortcut`. */
export function SearchBar<T extends Searchable>({
  items,
  query,
  onQueryChange,
  onSelect,
  label = 'Search cocktails',
  placeholder,
  maxSuggestions = 8,
  renderOption,
  suggestions: givenSuggestions,
  loading = false,
  emptyText = (typed) => `No cocktails match “${typed}”`,
  clearOnSelect = false,
  enterPicksFirst = false,
  onBackspaceEmpty,
  shortcut = '/',
  shortcutHint,
}: SearchBarProps<T>) {
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const inputRef = useRef<HTMLInputElement>(null)
  const listId = useId()

  const nameMatches = useMemo(
    () => (givenSuggestions ? [] : searchByName(items, query, maxSuggestions)),
    [givenSuggestions, items, query, maxSuggestions],
  )
  const suggestions = givenSuggestions ?? nameMatches
  const showList = open && query.trim() !== '' && (suggestions.length > 0 || !loading)

  const updateQuery = (value: string) => {
    setOpen(true)
    setActive(-1)
    onQueryChange(value)
  }

  const choose = (item: T) => {
    setOpen(false)
    setActive(-1)
    onQueryChange(clearOnSelect ? '' : item.name)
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
      const pick =
        suggestions[active] ?? (suggestions.length === 1 || (enterPicksFirst && !loading) ? suggestions[0] : undefined)
      if (pick) {
        event.preventDefault()
        choose(pick)
      }
    } else if (event.key === 'Backspace' && query === '' && onBackspaceEmpty) {
      onBackspaceEmpty()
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
          aria-describedby={shortcutHint && !query ? `${listId}-tip` : undefined}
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
          shortcutHint ? (
            <span className="search-key-wrap">
              <kbd className="search-key search-key-lit" aria-hidden="true">
                {shortcut}
              </kbd>
              <span className="search-key-tip" id={`${listId}-tip`} role="tooltip">
                {shortcutHint}
              </span>
            </span>
          ) : (
            <kbd className="search-key" aria-hidden="true">
              {shortcut}
            </kbd>
          )
        )}
      </div>

      {showList ? (
        <ul id={listId} role="listbox" className="search-list" aria-label={label}>
          {suggestions.length === 0 ? (
            loading ? null : (
              <li className="search-none" role="option" aria-disabled="true" aria-selected="false">
                {emptyText(query.trim())}
              </li>
            )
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
