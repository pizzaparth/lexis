import { useEffect, useRef, useState } from 'react'
import { calm, mix, path, scale, ticks, useSize, zoom } from './chart'
import kepler from './data/kepler.json'
import { Planets } from './Planets'
import { clamp, goTo, useProgress } from './scroll'
import { Tex } from './Tex'

const GRID_LOW = 0.02
const GRID_HIGH = 72
const NEAR = { x: 10.6, y: 11800 }
const FAR = { x: 71, y: 222000 }

/** Steps that fit in the scroll distance, with a pause after the last one. */
const PACE = 3.5

const law = kepler.candidates.find((c) => c.chosen)
const worst = Math.max(
  ...kepler.bodies.map((_, i) =>
    kepler.role[i] === 'test' ? Math.abs((law?.predicted?.[i] ?? 0) / (kepler.period[i] ?? 1) - 1) : 0,
  ),
)

const STEPS = [
  { tex: 'kepler0', title: 'A constant', note: 'Misses by a wide margin' },
  { tex: 'kepler1', title: 'A straight line', note: 'Closer, still wrong' },
  { tex: 'kepler2', title: 'A power law', note: 'Fits all six planets' },
  { tex: 'keplerLaw', title: 'The test', note: `Eight new orbits, each within ${(worst * 100).toFixed(2)}%` },
]

/** Bodies whose names fit without overlapping, and the side of the point the name goes on. */
const LABELS: Record<string, 'below' | 'above'> = {
  Mars: 'below',
  Jupiter: 'below',
  Saturn: 'below',
  Halley: 'above',
  Uranus: 'below',
  Neptune: 'below',
  Pluto: 'below',
  Makemake: 'below',
  Eris: 'below',
}

export function Law() {
  const [step, setStep] = useState(0)
  const [at, setAt] = useState(0)
  const track = useRef<HTMLDivElement>(null)

  // Scrolling through the pinned chart moves it from one candidate to the next, with a rest at each.
  useProgress(track, (p) => {
    const place = p * PACE
    const part = clamp((place % 1) / 0.68)
    const next = Math.min(3, Math.floor(place) + part * part * (3 - 2 * part))
    setAt(next)
    setStep(Math.round(next))
  })
  useEffect(() => {
    if (!calm()) return
    setAt(3)
    setStep(3)
  }, [])
  const choose = (i: number) => {
    if (calm()) {
      setAt(i)
      setStep(i)
    } else goTo(track.current, i ? (i - 0.12) / PACE : 0)
  }

  return (
    <section className="law-section">
      <div className="intro">
        <h2>Give it six planets. It predicts Neptune’s year.</h2>
        <p>
          We gave Lexis the six planets Kepler knew in 1618. It found his law of planetary motion, then matched
          orbits that were measured centuries later. Drag to look around.
        </p>
      </div>
      <Planets />
      <div className="pin law-pin" ref={track}>
      <div className="law-hold">
      <h3 className="law-title">How the search got there</h3>
      <div className="panel sky-panel">
        <Orbits at={at} />
        <ol className="steps" aria-label="Equations from one recorded search">
          {STEPS.map((s, i) => (
            <li key={s.tex}>
              <button
                type="button"
                aria-pressed={step === i}
                onClick={() => choose(i)}
              >
                <span className="steps-title">{s.title}</span>
                <Tex id={s.tex} />
                <span className="steps-note">{s.note}</span>
              </button>
            </li>
          ))}
        </ol>
      </div>
      </div>
      </div>
    </section>
  )
}

function Orbits({ at }: { at: number }) {
  const [ref, [width, height]] = useSize<HTMLDivElement>([1180, 480])
  const small = width < 640
  const far = Math.max(0, at - 2)
  const xMax = zoom(NEAR.x, FAR.x, far)
  const yMax = zoom(NEAR.y, FAR.y, far)
  const left = small ? 18 : 40
  const right = small ? 18 : 84
  const bottom = 58
  const x = scale(0, xMax, left, width - right)
  const y = scale(0, yMax, height - bottom, 22)

  const lower = Math.min(2, Math.floor(at))
  const a = kepler.candidates[lower]?.curve ?? []
  const b = kepler.candidates[Math.min(2, lower + 1)]?.curve ?? a
  const between = Math.min(at, 2) - lower
  const points: [number, number][] = []
  for (let i = 0; i <= 120; i++) {
    const v = (i / 120) * xMax
    const place = ((v - GRID_LOW) / (GRID_HIGH - GRID_LOW)) * (a.length - 1)
    const k = Math.max(0, Math.min(a.length - 2, Math.floor(place)))
    const part = place - k
    const value = (c: number[]) => mix(c[k] ?? 0, c[k + 1] ?? 0, part)
    points.push([x(v), y(Math.max(0, mix(value(a), value(b), between)))])
  }
  const years = ticks((yMax / 365.25) * 0.95, 3)
  return (
    <div className="orbits" ref={ref}>
      <svg
        width={width}
        height={height}
        role="img"
        aria-label="Length of a year against distance from the Sun. A curve found from six planets also passes through eight bodies whose orbits were measured later, from Vesta to Eris."
      >
        <defs>
          <linearGradient id="under" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stopColor="#4361ee" stopOpacity="0.26" />
            <stop offset="1" stopColor="#4361ee" stopOpacity="0.02" />
          </linearGradient>
        </defs>
        {years.map((t) => (
          <g key={t}>
            <line className="rule" x1={left} x2={width - right} y1={y(t * 365.25)} y2={y(t * 365.25)} />
            {!small && (
              <text x={width - right + 12} y={y(t * 365.25)} dy="0.32em">
                {t}
                {t === years.at(-1) ? ' years' : ''}
              </text>
            )}
          </g>
        ))}
        <path className="under" d={`${path(points)}L${x(xMax)} ${y(0)}L${x(0)} ${y(0)}Z`} />
        <line className="base" x1={left} x2={width - right} y1={y(0)} y2={y(0)} />
        {ticks(xMax, small ? 4 : 7).map((t) => (
          <text key={t} x={x(t)} y={y(0) + 22} textAnchor="middle">
            {t}
          </text>
        ))}
        <text className="name" x={left} y={height - 10}>
          Distance from the Sun, in Earth distances
        </text>
        <path className="law" d={path(points)} />
        {kepler.bodies.map((body, i) => {
          const known = kepler.role[i] === 'train'
          const cx = x(kepler.distance[i] ?? 0)
          const cy = y(kepler.period[i] ?? 0)
          const shown = known ? 1 : Math.max(0, Math.min(1, far * 1.6 - 0.5))
          const label = LABELS[body]
          const labelled = known ? 1 - far * 3 : shown
          if (cx > width + 20) return null
          const edge = label === 'above' || (small && cx > width - 90)
          return (
            <g key={body} opacity={shown}>
              <circle className={known ? 'train' : 'test'} cx={cx} cy={cy} r={known ? mix(8, 5, far) : 9} />
              {label && labelled > 0 && !(small && (body === 'Halley' || body === 'Makemake')) && (
                <text
                  className="body"
                  opacity={labelled}
                  x={cx + (edge ? -13 : 13)}
                  y={cy + (label === 'above' ? -13 : 24)}
                  textAnchor={edge ? 'end' : 'start'}
                >
                  {body}
                </text>
              )}
            </g>
          )
        })}
      </svg>
    </div>
  )
}
