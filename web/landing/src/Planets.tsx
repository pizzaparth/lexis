import { useEffect, useRef, useState } from 'react'
import { calm } from './chart'
import kepler from './data/kepler.json'
import { clamp, goTo, useProgress } from './scroll'
import type { Orrery } from './orrery'

const law = kepler.candidates.find((c) => c.chosen)
const years = (days: number) => (days / 365.25).toFixed(days > 3652 ? 1 : 2)

// Halley's comet is left out of the scene because its orbit is far from a circle.
const BODIES = kepler.bodies
  .map((name, i) => ({
    name,
    distance: kepler.distance[i] ?? 0,
    unseen: kepler.role[i] === 'test',
    measured: kepler.period[i] ?? 0,
    predicted: law?.predicted?.[i] ?? 0,
  }))
  .filter((b) => b.name !== 'Halley')
const NAMED = new Set(['Earth', 'Mars', 'Jupiter', 'Saturn', 'Uranus', 'Neptune', 'Pluto', 'Makemake', 'Eris'])

export function Planets() {
  const canvas = useRef<HTMLCanvasElement>(null)
  const tags = useRef<Record<string, HTMLDivElement | null>>({})
  const scene = useRef<Orrery | null>(null)
  const wanted = useRef(0)
  const [state, setState] = useState<'waiting' | 'ready' | 'failed'>('waiting')
  const [far, setFar] = useState(false)
  const [hovered, setHovered] = useState<string | null>(null)

  const track = useRef<HTMLDivElement>(null)

  // Scrolling through the pinned panel pulls the camera back.
  const zoom = (out: number) => {
    setFar(out > 0.5)
    scene.current?.zoom(out)
  }
  useProgress(track, (p) => {
    wanted.current = clamp((p - 0.12) / 0.6)
    zoom(wanted.current)
  })
  const look = (out: boolean) => {
    if (calm()) zoom(out ? 1 : 0)
    else goTo(track.current, out ? 0.85 : 0.02)
  }

  useEffect(() => {
    let gone = false
    const still = calm()
    const target = canvas.current
    if (!target) return
    const start = () => void import('./orrery')
      .then(({ createOrrery }) => {
        if (gone || !canvas.current) return
        scene.current = createOrrery({
          canvas: canvas.current,
          bodies: BODIES,
          still,
          onHover: setHovered,
          onReady: () => {
            setState('ready')
            if (still) setFar(true)
            else scene.current?.zoom(wanted.current)
          },
          onFrame: (name, x, y, radius, shown) => {
            const tag = tags.current[name]
            if (!tag) return
            tag.style.transform = `translate(${x.toFixed(1)}px, ${(y + radius + 7).toFixed(1)}px) translateX(-50%)`
            tag.style.opacity = shown > 0.9 ? '1' : '0'
          },
        })
      })
      .catch(() => setState('failed'))
    // Load just before the panel comes into view.
    const near = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return
        near.disconnect()
        start()
      },
      { rootMargin: '900px' },
    )
    near.observe(target)
    return () => {
      gone = true
      near.disconnect()
      scene.current?.dispose()
      scene.current = null
    }
  }, [])

  const shown = BODIES.find((b) => b.name === (hovered ?? 'Neptune')) ?? BODIES[0]
  return (
    <div className="pin planets-pin" ref={track}>
    <div className={`panel planets-panel ${state} ${far ? 'far' : 'near'}`}>
      <div className="sky">
        <canvas ref={canvas} aria-hidden="true" />
        <div className="tags" aria-hidden="true">
          {BODIES.map((b) => (
            <div
              key={b.name}
              ref={(e) => {
                tags.current[b.name] = e
              }}
              className={`tag ${b.unseen ? 'unseen' : ''} ${
                hovered === b.name ? 'on' : (NAMED.has(b.name) && (far ? b.unseen : true)) ? '' : 'off'
              }`}
            >
              {b.name}
            </div>
          ))}
        </div>
      </div>
      <div className="dock">
        <div className="toggle" role="group" aria-label="Bodies to show">
          <button type="button" aria-pressed={!far} onClick={() => look(false)}>
            Six planets it saw
          </button>
          <button type="button" aria-pressed={far} onClick={() => look(true)}>
            Worlds it predicts
          </button>
        </div>
        {shown && (
          <dl className={`reading ${shown.unseen ? 'unseen' : ''}`}>
            <div>
              <dt>{shown.name}, by the equation</dt>
              <dd>{years(shown.predicted)} years</dd>
            </div>
            <div>
              <dt>Measured</dt>
              <dd>{years(shown.measured)} years</dd>
            </div>
          </dl>
        )}
      </div>
    </div>
    </div>
  )
}
