import Lenis from 'lenis'
import { type RefObject, useEffect, useRef } from 'react'
import { calm } from './chart'

let lenis: Lenis | null = null

/** Even out the steps of a mouse wheel. Touch screens and reduced motion keep native scrolling. */
export function useSmoothScroll() {
  useEffect(() => {
    if (calm()) return
    const smooth = new Lenis({ autoRaf: true, anchors: true, lerp: 0.11 })
    lenis = smooth
    return () => {
      smooth.destroy()
      lenis = null
    }
  }, [])
}

export const clamp = (v: number) => Math.min(1, Math.max(0, v))

/**
 * Follow how far the page has moved through a tall element that holds a sticky child:
 * 0 when the child starts to stick, 1 when it lets go.
 */
export function useProgress(ref: RefObject<HTMLElement | null>, onChange: (progress: number) => void) {
  const latest = useRef(onChange)
  latest.current = onChange
  useEffect(() => {
    if (calm()) return
    let frame = 0
    let last = -1
    const read = () => {
      frame = 0
      const box = ref.current?.getBoundingClientRect()
      if (!box) return
      const progress = clamp(-box.top / Math.max(1, box.height - window.innerHeight))
      if (progress === last) return
      last = progress
      latest.current(progress)
    }
    const queue = () => {
      frame ||= requestAnimationFrame(read)
    }
    read()
    window.addEventListener('scroll', queue, { passive: true })
    window.addEventListener('resize', queue)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('scroll', queue)
      window.removeEventListener('resize', queue)
    }
  }, [ref])
}

/** Scroll to the place inside a tall element that matches `progress`. */
export function goTo(element: HTMLElement | null, progress: number) {
  if (!element) return
  const box = element.getBoundingClientRect()
  const top = window.scrollY + box.top + progress * (box.height - window.innerHeight)
  if (lenis) lenis.scrollTo(top, { duration: 1.3 })
  else window.scrollTo({ top, behavior: 'smooth' })
}

/** Call back once, when the element is well inside the screen. */
export function useArrival(ref: RefObject<Element | null>, onArrive: () => void, margin = '-22%') {
  const latest = useRef(onArrive)
  latest.current = onArrive
  useEffect(() => {
    const element = ref.current
    if (!element) return
    const sight = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return
        sight.disconnect()
        latest.current()
      },
      { rootMargin: `0px 0px ${margin} 0px` },
    )
    sight.observe(element)
    return () => sight.disconnect()
  }, [ref, margin])
}
