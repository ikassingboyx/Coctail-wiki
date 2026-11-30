import { useEffect, useId, useRef, useState } from 'react'

import { METHODS, type SortId, SORTS, SPIRITS } from './filters'

type FilterKey = 'spirit' | 'method' | 'sort'

type FilterMenuProps = {
  spiritId?: string
  methodId?: string
  sortId: SortId
  /** Counts per option given the search and the other filter; null while the list is loading. */
  counts: { spirits: number[]; anySpirit: number; methods: number[]; anyMethod: number } | null
  resultCount: number
  onChange: (key: FilterKey, value?: string) => void
  onReset: () => void
}

/** "Filters" button next to the search field; opens a panel to sort and to filter by spirit and method. */
export function FilterMenu({ spiritId, methodId, sortId, counts, resultCount, onChange, onReset }: FilterMenuProps) {
  const [open, setOpen] = useState(false)
  const panelId = useId()
  const buttonRef = useRef<HTMLButtonElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const activeCount = (spiritId ? 1 : 0) + (methodId ? 1 : 0) + (sortId !== 'name' ? 1 : 0)

  const close = (returnFocus: boolean) => {
    setOpen(false)
    if (returnFocus) buttonRef.current?.focus()
  }

  // A click anywhere else closes the panel.
  useEffect(() => {
    if (!open) return
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node
      if (panelRef.current?.contains(target) || buttonRef.current?.contains(target)) return
      setOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    return () => document.removeEventListener('pointerdown', onPointerDown)
  }, [open])

  // Opening moves focus to the selected sort, so arrow keys work straight away.
  useEffect(() => {
    if (open) panelRef.current?.querySelector<HTMLInputElement>('input:checked')?.focus()
  }, [open])

  return (
    <div
      className="filter"
      onKeyDown={(event) => {
        if (event.key === 'Escape' && open) {
          event.stopPropagation()
          close(true)
        }
      }}
    >
      <button
        ref={buttonRef}
        type="button"
        className="filter-button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        <svg className="filter-icon" viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
          <path d="M4 7.5 H13.5 M18.5 7.5 H20 M4 16.5 H6.5 M11.5 16.5 H20" />
          <circle cx="16" cy="7.5" r="2.5" />
          <circle cx="9" cy="16.5" r="2.5" />
        </svg>
        <span className="filter-button-label">Filters</span>
        {activeCount ? (
          <span className="filter-badge">
            {activeCount}
            <span className="visually-hidden"> active</span>
          </span>
        ) : null}
      </button>

      {open ? (
        <div ref={panelRef} id={panelId} className="filter-panel" role="dialog" aria-label="Filter and sort">
          <OptionGroup
            legend="Sort"
            name={`${panelId}-sort`}
            value={sortId}
            options={SORTS.map((sort) => ({ value: sort.id, label: sort.label }))}
            onSelect={(value) => onChange('sort', value === 'name' ? undefined : value)}
          />
          <OptionGroup
            legend="Spirit"
            name={`${panelId}-spirit`}
            value={spiritId ?? ''}
            options={[
              { value: '', label: 'All', count: counts?.anySpirit },
              ...SPIRITS.map((spirit, i) => ({ value: spirit.id, label: spirit.label, count: counts?.spirits[i] })),
            ]}
            onSelect={(value) => onChange('spirit', value || undefined)}
          />
          <OptionGroup
            legend="Method"
            name={`${panelId}-method`}
            value={methodId ?? ''}
            options={[
              { value: '', label: 'Any', count: counts?.anyMethod },
              ...METHODS.map((method, i) => ({ value: method.id, label: method.label, count: counts?.methods[i] })),
            ]}
            onSelect={(value) => onChange('method', value || undefined)}
          />

          <div className="filter-actions">
            <button type="button" className="text-button" onClick={onReset} disabled={activeCount === 0}>
              Reset filters
            </button>
            <button type="button" className="button" onClick={() => close(true)}>
              Show {resultCount} {resultCount === 1 ? 'cocktail' : 'cocktails'}
            </button>
          </div>
        </div>
      ) : null}
    </div>
  )
}

type Option = { value: string; label: string; count?: number }

/** A row of pill-shaped radio buttons. Native radios, so arrow keys move between options. */
function OptionGroup({
  legend,
  name,
  value,
  options,
  onSelect,
}: {
  legend: string
  name: string
  value: string
  options: Option[]
  onSelect: (value: string) => void
}) {
  return (
    <fieldset className="filter-group">
      <legend>{legend}</legend>
      <div className="filter-options">
        {options.map((option) => (
          <label
            key={option.value}
            className="filter-option"
            data-empty={option.count === 0 && option.value !== value ? '' : undefined}
          >
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={option.value === value}
              onChange={() => onSelect(option.value)}
            />
            <span>
              {option.label}
              {option.count !== undefined ? <span className="filter-count">{option.count}</span> : null}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
