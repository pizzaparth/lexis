import { useEffect, useRef, useState } from 'react'

/** Width and height of an element, updated when it changes. */
export function useSize<T extends HTMLElement>(initial: [number, number]) {
  const ref = useRef<T>(null)
  const [size, setSize] = useState(initial)
  useEffect(() => {
    const element = ref.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setSize([entry.contentRect.width, entry.contentRect.height])
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [])
  return [ref, size] as const
}

export const scale = (d0: number, d1: number, r0: number, r1: number) => (v: number) =>
  r0 + ((v - d0) / (d1 - d0)) * (r1 - r0)

export const mix = (a: number, b: number, t: number) => a + (b - a) * t

/** Interpolate sizes by ratio, which makes a zoom look even. */
export const zoom = (a: number, b: number, t: number) => a * (b / a) ** t

export const path = (points: [number, number][]) =>
  points.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('')

/** Round tick values that cover a range. */
export function ticks(max: number, count: number): number[] {
  const rough = max / count
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = ([1, 2, 5, 10].find((m) => m * power >= rough) ?? 10) * power
  const out = []
  for (let v = step; v <= max; v += step) out.push(v)
  return out
}

export const calm = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches
