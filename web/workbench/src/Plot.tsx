import { scaleLinear, scaleLog } from 'd3-scale'
import { type ReactNode, useEffect, useRef, useState } from 'react'

export interface Frame {
  x: (v: number) => number
  y: (v: number) => number
  width: number
  height: number
}

const M = { top: 12, right: 14, bottom: 40, left: 58 }
const SUPERSCRIPT = '⁰¹²³⁴⁵⁶⁷⁸⁹'

export const compact = (v: number) => {
  if (v === 0) return '0'
  const size = Math.abs(v)
  if (size >= 1e5 || size < 1e-3) return v.toExponential(1).replace('.0e', 'e').replace('e+', 'e')
  return String(Number(v.toPrecision(4)))
}

const power = (v: number) => {
  const p = Math.round(Math.log10(v))
  return `10${p < 0 ? '⁻' : ''}${[...String(Math.abs(p))].map((d) => SUPERSCRIPT[Number(d)]).join('')}`
}

const padded = (domain: [number, number], log: boolean): [number, number] => {
  const [a, b] = domain
  if (log) return [a / 3, b * 3]
  const pad = (b - a || Math.abs(a) || 1) * 0.04
  return [a - pad, b + pad]
}

/** Axes, grid, and labels. Children draw the marks with the given scales. */
export function Plot(props: {
  label: string
  xLabel: string
  yLabel: string
  xDomain: [number, number]
  yDomain: [number, number]
  logY?: boolean
  height?: number
  children: (frame: Frame) => ReactNode
}) {
  const { label, xLabel, yLabel, logY = false, height = 300, children } = props
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(520)
  useEffect(() => {
    const element = box.current
    if (!element) return
    const observer = new ResizeObserver(([entry]) => entry && setWidth(entry.contentRect.width))
    observer.observe(element)
    return () => observer.disconnect()
  }, [])

  const x = scaleLinear().domain(padded(props.xDomain, false)).range([M.left, width - M.right])
  const y = (logY ? scaleLog() : scaleLinear())
    .domain(padded(props.yDomain, logY))
    .range([height - M.bottom, M.top])
  const xTicks = x.ticks(Math.max(3, Math.floor(width / 90)))
  let yTicks = y.ticks(5)
  if (logY) {
    const [low = 1, high = 1] = y.domain()
    const all = []
    for (let p = Math.ceil(Math.log10(low)); p <= Math.log10(high); p++) all.push(10 ** p)
    const every = Math.ceil(all.length / 6)
    yTicks = all.filter((_, i) => i % every === 0)
  }
  return (
    <div ref={box} className="plot">
      <svg width={width} height={height} role="img" aria-label={label}>
        {yTicks.map((t) => (
          <g key={t}>
            <line className="grid" x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} />
            <text className="tick" x={M.left - 8} y={y(t)} dy="0.32em" textAnchor="end">
              {logY ? power(t) : compact(t)}
            </text>
          </g>
        ))}
        {xTicks.map((t) => (
          <text key={t} className="tick" x={x(t)} y={height - M.bottom + 17} textAnchor="middle">
            {compact(t)}
          </text>
        ))}
        <text className="axis" x={width - M.right} y={height - 5} textAnchor="end">
          {xLabel}
        </text>
        <text className="axis" transform={`translate(12 ${M.top}) rotate(-90)`} textAnchor="end">
          {yLabel}
        </text>
        {children({ x: (v) => x(v), y: (v) => y(v), width, height })}
      </svg>
    </div>
  )
}

export const extent = (...series: (number[] | undefined)[]): [number, number] => {
  let low = Infinity
  let high = -Infinity
  for (const values of series)
    for (const v of values ?? []) {
      if (v < low) low = v
      if (v > high) high = v
    }
  return low <= high ? [low, high] : [0, 1]
}

export const line = (xs: number[], ys: number[], f: Frame) =>
  xs.map((v, i) => `${i ? 'L' : 'M'}${f.x(v).toFixed(1)} ${f.y(ys[i] ?? 0).toFixed(1)}`).join('')
