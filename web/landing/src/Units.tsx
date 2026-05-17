import { useRef, useState } from 'react'
import bench from './data/bench.json'
import { useArrival } from './scroll'
import { Tex } from './Tex'

interface Leaf {
  id: string
  text: string
  x: number
  y: number
  parent?: string
  added?: boolean
}

// Two states of one tree. Nodes marked `added` come from the repair.
const NODES: Leaf[] = [
  { id: 'root', text: '×', x: 200, y: 34 },
  { id: 'n0', text: 'n₀', x: 100, y: 104, parent: 'root' },
  { id: 'exp', text: 'exp', x: 300, y: 104, parent: 'root' },
  { id: 'div', text: '÷', x: 300, y: 178, parent: 'exp', added: true },
  { id: 'top', text: '×', x: 212, y: 252, parent: 'div', added: true },
  { id: 'bottom', text: '×', x: 388, y: 252, parent: 'div', added: true },
  { id: 'm', text: 'm', x: 144, y: 326, parent: 'top', added: true },
  { id: 'g', text: 'g', x: 212, y: 326, parent: 'top', added: true },
  { id: 'x', text: '−x', x: 280, y: 326, parent: 'top' },
  { id: 'k', text: 'k', x: 354, y: 326, parent: 'bottom', added: true },
  { id: 't', text: 'T', x: 422, y: 326, parent: 'bottom', added: true },
]

export function Units() {
  const [fixed, setFixed] = useState(false)
  const touched = useRef(false)
  const tree = useRef<SVGSVGElement>(null)
  // Repair it once when the middle of the tree has scrolled past the middle of the screen.
  useArrival(tree, () => !touched.current && setFixed(true), '-68%')
  const at = (n: Leaf) => (n.id === 'x' && !fixed ? { ...n, x: 300, y: 178, parent: 'exp' } : n)
  const place = new Map(NODES.map((n) => [n.id, at(n)]))
  const { full, 'no units': without } = bench.ablations
  return (
    <section className="units">
      <div className="units-text">
        <h2>Units rule out nonsense, then repair it</h2>
        <p>
          You cannot add metres to seconds, or take the exponential of a length. Most random equations try to.
          Give your columns units and Lexis multiplies the broken part by a product of variables that has the
          missing units.
        </p>
        <p>
          On noise-free data, the search recovered the true law in {full.recovered} of {full.runs} runs with
          units, and in {without.recovered} of {without.runs} without them.
        </p>
      </div>
      <figure className="panel">
        <div className="units-top">
          <Tex id={fixed ? 'after' : 'before'} />
          <button type="button" aria-pressed={fixed} onClick={() => {
              touched.current = true
              setFixed(!fixed)
            }}>
            {fixed ? 'Show the broken equation' : 'Repair the units'}
          </button>
        </div>
        <svg ref={tree} viewBox="70 0 400 360" role="img" aria-label={fixed ? 'Expression tree after the repair' : 'Expression tree with a length inside an exponential'}>
          {!fixed &&
            NODES.filter((n) => n.added && n.id !== 'div').map((n) => {
              const from = place.get(n.parent ?? '')
              return (
                <g key={n.id}>
                  <line className="ghost" x1={from?.x} y1={(from?.y ?? 0) + 26} x2={n.x} y2={n.y - 26} />
                  <circle className="ghost-node" cx={n.x} cy={n.y} r="26" />
                </g>
              )
            })}
          {NODES.map((n) => {
            const from = place.get(at(n).parent ?? '')
            if (!from) return null
            const to = at(n)
            return (
              <line
                key={n.id}
                className={n.added ? 'added' : ''}
                style={{ opacity: n.added && !fixed ? 0 : 1 }}
                x1={from.x}
                y1={from.y}
                x2={to.x}
                y2={to.y}
              />
            )
          })}
          {NODES.map((n) => {
            const to = at(n)
            const bad = !fixed && (n.id === 'exp' || n.id === 'x')
            return (
              <g
                key={n.id}
                className={`node ${n.added ? 'added' : ''} ${bad ? 'bad' : ''}`}
                style={{ transform: `translate(${to.x}px, ${to.y}px)`, opacity: n.added && !fixed ? 0 : 1 }}
              >
                <circle r="26" />
                <text dy="0.34em">{n.text}</text>
              </g>
            )
          })}
        </svg>
        <figcaption>
          {fixed
            ? 'The exponent is now a pure number. This is the barometric formula.'
            : 'exp needs a pure number, but x is in metres.'}
        </figcaption>
      </figure>
    </section>
  )
}
