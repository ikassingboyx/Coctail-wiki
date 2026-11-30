import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'

import { useCocktailAnimation } from './cocktails'

/** Where each recipe step plays in the animation's loop, in seconds. */
type Timeline = {
  duration: number
  /** `start`: its caption starts to appear. `settled`: the step is done, just before the next begins. */
  steps: { start: number; settled: number }[]
}

/** The loop length from the shared SMIL timeline (every animation has the same `dur`), or 0. */
function loopLength(svg: SVGSVGElement): number {
  return parseFloat(svg.querySelector('animate, animateTransform')?.getAttribute('dur') ?? '') || 0
}

/** A moment in the final hold (~3 s, then a 0.5 s fade; animationsvg.md, "Final hold and loop"). */
const finishedAt = (duration: number) => Math.max(0, duration - 1.5)

/** Just after the 0.5 s fade-in: the opening scene (counter, empty glass), shown until the stage is watched. */
const OPENING_AT = 0.6

/** How much of the stage must be on screen to count as watched. */
const IN_VIEW = 0.6

/** Scrolling counts as over this long after the last scroll event. */
const SCROLL_SETTLE_MS = 250

/**
 * Turns the animation file into an element for the page. It is our own pipeline output (assets/animationsvg.md),
 * but it goes straight into the DOM, so only drawing and SMIL are kept. The caption band under the counter
 * is cropped off: the numbered steps beside the stage show the same text, larger, and follow the animation.
 */
function prepareSvg(markup: string): SVGSVGElement | null {
  const parsed = new DOMParser().parseFromString(markup, 'image/svg+xml')
  const svg = parsed.documentElement
  if (!(svg instanceof SVGSVGElement) || parsed.querySelector('parsererror')) return null

  for (const element of svg.querySelectorAll('script, foreignObject, title, desc')) element.remove()
  for (const element of [svg, ...svg.querySelectorAll('*')]) {
    for (const { name, value } of [...element.attributes]) {
      if (/^on/i.test(name) || (/href$/i.test(name) && !value.startsWith('#'))) element.removeAttribute(name)
    }
  }

  // The steps list carries the same information for screen readers.
  svg.removeAttribute('role')
  svg.removeAttribute('aria-label')
  svg.setAttribute('aria-hidden', 'true')
  svg.setAttribute('focusable', 'false')
  svg.removeAttribute('width')
  svg.removeAttribute('height')

  const counter = svg.querySelector('[id$="-counter"]')
  const counterBottom = Number(counter?.getAttribute('y')) + Number(counter?.getAttribute('height'))
  const [, , width] = (svg.getAttribute('viewBox') ?? '0 0 320 280').split(/\s+/).map(Number)
  if (counterBottom > 0) svg.setAttribute('viewBox', `0 0 ${width} ${counterBottom}`)

  return document.importNode(svg, true)
}

/** When a caption or label group is on screen, in seconds: starts to appear, fully shown, starts to fade, gone. */
type Window = { appear: number; shown: number; fading: number; gone: number }

function visibleWindow(group: Element, duration: number): Window | null {
  const fade = group.querySelector(':scope > animate[attributeName="opacity"]')
  if (!fade) return null
  const values = (fade.getAttribute('values') ?? '').split(';').map(Number)
  const times = (fade.getAttribute('keyTimes') ?? '').split(';').map((time) => Number(time) * duration)
  const shown = values.indexOf(1)
  const hidden = values.findIndex((value, i) => i > shown && value === 0)
  if (shown < 1 || hidden < 1) return null
  return { appear: times[shown - 1], shown: times[shown], fading: times[hidden - 1], gone: times[hidden] }
}

/**
 * Reads the step timings from the "STEP n / N" captions' opacity keyframes, then hides those captions.
 * A step's still frame (paused, reduced motion) is the last moment its last action label ("Garnish",
 * "Campari · 30 ml") is fully shown: the action is done or nearly, and the label still says what it was.
 */
function readTimeline(svg: SVGSVGElement): Timeline | null {
  const duration = loopLength(svg)
  if (duration <= 0) return null

  const labels: Window[] = []
  const captions: Window[] = []
  for (const text of svg.querySelectorAll('text')) {
    const group = text.parentElement
    const onScreen = group ? visibleWindow(group, duration) : null
    if (!group || !onScreen) continue
    if (text.getAttribute('style')?.includes('--cw-anim-text')) labels.push(onScreen)
    const match = text.textContent?.trim().match(/^STEP (\d+) \/ \d+$/)
    if (match) {
      captions[Number(match[1]) - 1] = onScreen
      group.style.display = 'none'
    }
  }

  // A missing caption (a hole in the array) means the file doesn't follow the spec: show plain steps.
  if (captions.length === 0 || Array.from(captions, Boolean).includes(false)) return null
  const steps = captions.map((caption) => {
    const own = labels.filter((label) => label.appear >= caption.appear - 0.01 && label.appear < caption.fading)
    const last = own.at(-1)
    return {
      start: caption.appear,
      settled: last ? last.fading - 0.05 : (caption.shown + caption.fading) / 2,
    }
  })
  return { duration, steps }
}

/** The step that is playing at `time`: the last one whose caption has started to appear. */
function stepAt(timeline: Timeline, time: number): number {
  const local = time % timeline.duration
  let index = 0
  timeline.steps.forEach((step, i) => {
    if (local >= step.start) index = i
  })
  return index
}

const prefersReducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * "How to make it": the making-of animation on a bar counter, and the recipe steps beside it. The step that
 * is playing is lit; choosing a step plays the animation from there. With reduced motion the stage starts
 * paused on the finished drink, and choosing a step shows that step done.
 */
export function MakingOf({ slug, steps }: { slug: string; steps: string[] }) {
  const { data: markup, isPending } = useCocktailAnimation(slug)
  const artRef = useRef<HTMLDivElement>(null)
  const svgRef = useRef<SVGSVGElement | null>(null)
  /** The viewer's choice (Pause / Play). The animation also waits while it is out of view or the page scrolls. */
  const [playing, setPlaying] = useState(() => !prefersReducedMotion())
  // Without IntersectionObserver (very old browsers) the stage simply counts as watched.
  const [inView, setInView] = useState(() => typeof IntersectionObserver === 'undefined')
  const [scrolling, setScrolling] = useState(false)
  const running = playing && inView && !scrolling
  /** The step being shown; null until the animation or the user picks one. */
  const [current, setCurrent] = useState<number | null>(null)

  const prepared = useMemo(() => {
    const svg = markup ? prepareSvg(markup) : null
    return svg ? { svg, timeline: readTimeline(svg) } : null
  }, [markup])
  const timeline = prepared?.timeline ?? null
  // Paused on the finished drink (reduced motion) the last step is the one on screen.
  const active = current ?? (playing || !timeline ? 0 : timeline.steps.length - 1)

  // Read when the animation is placed, without making `playing` a dependency of that placement.
  const playingRef = useRef(playing)
  useLayoutEffect(() => {
    playingRef.current = playing
  }, [playing])

  // The stage keeps its size until the file is here, so the steps beside it don't jump. Placed paused: on the
  // opening scene, or on the finished drink with reduced motion. It starts once it is watched (below).
  useLayoutEffect(() => {
    const art = artRef.current
    if (!art || !prepared) return
    art.replaceChildren(prepared.svg)
    svgRef.current = prepared.svg
    prepared.svg.pauseAnimations()
    prepared.svg.setCurrentTime(playingRef.current ? OPENING_AT : finishedAt(loopLength(prepared.svg)))
    return () => {
      svgRef.current = null
      art.replaceChildren()
    }
  }, [prepared])

  // Watched = most of the stage on screen (or most of the screen, for a stage taller than that).
  useEffect(() => {
    const art = artRef.current
    if (!art || !prepared || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(
      ([entry]) =>
        setInView(
          entry.intersectionRatio >= IN_VIEW || entry.intersectionRect.height >= window.innerHeight * IN_VIEW,
        ),
      { threshold: [0, 0.2, 0.4, IN_VIEW, 0.8, 1] },
    )
    observer.observe(art)
    return () => observer.disconnect()
  }, [prepared])

  // Hold still while the page scrolls up or down; carry on once it stops.
  useEffect(() => {
    if (!prepared) return
    let timer: ReturnType<typeof setTimeout> | undefined
    const onScroll = () => {
      setScrolling(true)
      clearTimeout(timer)
      timer = setTimeout(() => setScrolling(false), SCROLL_SETTLE_MS)
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      window.removeEventListener('scroll', onScroll)
      clearTimeout(timer)
    }
  }, [prepared])

  useEffect(() => {
    const svg = prepared?.svg
    if (!svg) return
    if (running) svg.unpauseAnimations()
    else svg.pauseAnimations()
  }, [prepared, running])

  // Follow the animation with the lit step while it plays.
  useEffect(() => {
    const svg = prepared?.svg
    if (!svg || !timeline || !running) return
    let frame = requestAnimationFrame(function follow() {
      setCurrent(stepAt(timeline, svg.getCurrentTime()))
      frame = requestAnimationFrame(follow)
    })
    return () => cancelAnimationFrame(frame)
  }, [prepared, timeline, running])

  const showStep = (index: number) => {
    const svg = svgRef.current
    const step = timeline?.steps[index]
    if (!svg || !step) return
    svg.setCurrentTime(playing ? step.start : step.settled)
    setCurrent(index)
  }

  const hasStage = isPending || prepared !== null
  const interactive = hasStage && timeline !== null

  return (
    <div className={hasStage ? 'method-body has-stage' : 'method-body'}>
      {hasStage ? (
        <div className="stage-column">
          <div className="stage">
            <div className="stage-art" ref={artRef} />
          </div>
          {/* Always offered with the animation: it loops for good (WCAG 2.2.2). */}
          {prepared ? (
            <div className="stage-controls">
              <button type="button" className="stage-toggle" onClick={() => setPlaying((value) => !value)}>
                {playing ? <PauseIcon /> : <PlayIcon />}
                {playing ? 'Pause' : 'Play'}
              </button>
              {timeline ? (
                <p id="step-hint" className="stage-hint">
                  Choose a step to see it in the animation.
                </p>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      <ol className="steps">
        {steps.map((step, index) => (
          <li key={index} className="step">
            {interactive && index < timeline.steps.length ? (
              <button
                type="button"
                className="step-row"
                aria-current={index === active ? 'step' : undefined}
                aria-describedby="step-hint"
                onClick={() => showStep(index)}
              >
                <span className="step-number" aria-hidden="true">
                  {index + 1}
                </span>
                <span className="step-text">{step}</span>
              </button>
            ) : (
              <div className="step-row">
                <span className="step-number" aria-hidden="true">
                  {index + 1}
                </span>
                <span className="step-text">{step}</span>
              </div>
            )}
          </li>
        ))}
      </ol>
    </div>
  )
}

function PauseIcon() {
  return (
    <svg className="stage-toggle-icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      <rect x="3.5" y="2.5" width="3" height="11" rx="1" fill="currentColor" />
      <rect x="9.5" y="2.5" width="3" height="11" rx="1" fill="currentColor" />
    </svg>
  )
}

function PlayIcon() {
  return (
    <svg className="stage-toggle-icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true">
      <path d="M4.5 2.8v10.4a.8.8 0 0 0 1.2.7l8.4-5.2a.8.8 0 0 0 0-1.4L5.7 2.1a.8.8 0 0 0-1.2.7Z" fill="currentColor" />
    </svg>
  )
}
