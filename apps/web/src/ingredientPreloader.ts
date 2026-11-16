/**
 * Approach C: warm the browser cache with every ingredient SVG in the background, but let the drink
 * the user opened go first.
 *
 * - The background queue starts when the browser is idle and keeps at most CONCURRENCY low-priority
 *   requests in flight. That leaves free connections even on HTTP/1.1, which allows 6 per host.
 * - While any ingredient icon on screen is still loading (hold()), the queue starts nothing new.
 *   Requests already in flight finish. When the icons are done, the queue continues.
 * - Skipped when the user has Data Saver on.
 */

const CONCURRENCY = 3
/** Safety net: an icon that never fires load/error stops holding the queue after this long. */
const HOLD_TIMEOUT_MS = 4000

const pending: string[] = []
const known = new Set<string>()
const done = new Set<string>()
let active = 0
let holds = 0
let started = false
let scheduled = false

function saveData(): boolean {
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection
  return connection?.saveData === true
}

function pump() {
  while (holds === 0 && active < CONCURRENCY && pending.length > 0) {
    const url = pending.shift()!
    if (done.has(url)) continue

    active++
    const image = new Image()
    image.fetchPriority = 'low'
    image.decoding = 'async'
    image.onload = image.onerror = () => {
      active--
      done.add(url)
      pump()
    }
    image.src = url
  }
}

function whenIdle(callback: () => void) {
  if ('requestIdleCallback' in window) {
    window.requestIdleCallback(callback, { timeout: 2000 })
  } else {
    setTimeout(callback, 1000)
  }
}

/** Queue URLs for background loading. Safe to call repeatedly; duplicates are ignored. */
export function preloadInBackground(urls: Iterable<string>) {
  if (saveData()) return
  let added = false
  for (const url of urls) {
    if (!known.has(url)) {
      known.add(url)
      pending.push(url)
      added = true
    }
  }
  if (!added) return
  if (started) {
    pump()
  } else if (!scheduled) {
    scheduled = true
    whenIdle(() => {
      started = true
      pump()
    })
  }
}

/**
 * Called by an icon that is on screen and loading. Pauses the background queue until the returned
 * release() is called (on load/error) or HOLD_TIMEOUT_MS passes. release() is safe to call more than once.
 */
export function hold(url: string): () => void {
  holds++
  let released = false
  const timer = setTimeout(() => release(), HOLD_TIMEOUT_MS)

  function release() {
    if (released) return
    released = true
    clearTimeout(timer)
    holds--
    done.add(url)
    pump()
  }

  return release
}
