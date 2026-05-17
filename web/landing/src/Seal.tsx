import { useRef, useState } from 'react'
import { useArrival } from './scroll'

const petals = 12
const edge = Array.from({ length: petals * 8 + 1 }, (_, i) => {
  const angle = (i / (petals * 8)) * Math.PI * 2
  const r = 44 + 3.6 * Math.cos(angle * petals)
  return `${i ? 'L' : 'M'}${(50 + r * Math.cos(angle)).toFixed(2)} ${(50 + r * Math.sin(angle)).toFixed(2)}`
}).join('')

const MARKS: Record<string, string> = {
  supported: 'M33 51l12 12 23-25',
  tentative: 'M32 53q9-11 18-3t18-3',
  unsupported: 'M36 36l28 28M64 36L36 64',
}

/** The stamp that goes with a verdict. */
export function Seal({ verdict }: { verdict: string }) {
  const mark = useRef<HTMLSpanElement>(null)
  const [landed, setLanded] = useState(false)
  useArrival(mark, () => setLanded(true))
  return (
    <span ref={mark} className={`seal-place ${landed ? 'landed' : ''}`}>
    <svg key={verdict} className={`seal ${verdict}`} viewBox="0 0 100 100" aria-hidden="true">
      <path className="seal-edge" d={`${edge}Z`} />
      <circle cx="50" cy="50" r="33" />
      <path className="seal-mark" d={MARKS[verdict] ?? MARKS.tentative} />
    </svg>
    </span>
  )
}
