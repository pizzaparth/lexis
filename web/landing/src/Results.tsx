import { type ReactNode, useEffect, useRef, useState } from 'react'
import bench from './data/bench.json'
import { useArrival } from './scroll'

const percent = (v: number) => `${Math.round(v * 100)}%`
const levels = bench.laws.map((l) => (l.noise ? `${percent(l.noise)} noise` : 'No noise'))
const total = (row: { recovered: number[] }) => row.recovered.reduce((a, b) => a + b, 0)

/** A table row whose dots fill in when it scrolls into view. */
function Row({ children }: { children: ReactNode }) {
  const row = useRef<HTMLTableRowElement>(null)
  const [waiting, setWaiting] = useState(false)
  useEffect(() => {
    // Rows that are already on screen, or rendered without scripts, are simply shown.
    if (row.current && row.current.getBoundingClientRect().top > window.innerHeight) setWaiting(true)
  }, [])
  useArrival(row, () => setWaiting(false), '-14%')
  return (
    <tr ref={row} className={waiting ? 'waiting' : ''}>
      {children}
    </tr>
  )
}

export function Results() {
  const laws = [...bench.per_law].sort((a, b) => total(b) - total(a))
  const right = bench.supported_and_right
  return (
    <section className="results" id="results">
      <h2>Tested on {bench.per_law.length} laws of physics, misses included</h2>
      <p className="lead">
        A law counts as recovered only if the equation is the law itself, in any algebraic form. A close fit
        does not count. Each dot is one run with its own data and seed.
      </p>
      <div className="panel matrix-scroll">
        <table>
          <thead>
            <tr>
              <th scope="col">Law</th>
              {levels.map((l) => (
                <th key={l} scope="col">
                  {l}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {laws.map((law) => (
              <Row key={law.name}>
                <th scope="row">{law.title}</th>
                {law.recovered.map((hits, i) => (
                  <td key={i}>
                    <span className="sr">
                      {hits} of {bench.settings.seeds}
                    </span>
                    <span className="runs" aria-hidden="true">
                      {Array.from({ length: bench.settings.seeds }, (_, s) => (
                        <i key={s} className={s < hits ? 'hit' : ''} />
                      ))}
                    </span>
                  </td>
                ))}
              </Row>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">All laws</th>
              {bench.laws.map((l) => (
                <td key={l.noise}>{percent(l.rate)}</td>
              ))}
            </tr>
            <tr>
              <th scope="row">Five systems of differential equations</th>
              {bench.systems.map((l) => (
                <td key={l.noise}>{percent(l.rate)}</td>
              ))}
            </tr>
          </tfoot>
        </table>
      </div>
      <dl>
        <div>
          <dt>What if there is nothing to find?</dt>
          <dd>
            Lexis ran on {bench.random.runs} tables of random numbers. It called {bench.random.supported} of the
            results supported, {bench.random.tentative} tentative, and {bench.random.unsupported} unsupported.
          </dd>
        </div>
        <div>
          <dt>Can “supported” be wrong?</dt>
          <dd>
            Yes. Of {right.supported} law results with that verdict, {right.recovered} were the true law. The rest
            fit the data well in another form, which is why Lexis never calls a result a law.
          </dd>
        </div>
        <div>
          <dt>How long does it take?</dt>
          <dd>
            Half of these runs finished within {Math.round(bench.median_seconds)} seconds on a laptop with an{' '}
            {bench.environment.processor}. One command repeats the whole benchmark.
          </dd>
        </div>
      </dl>
    </section>
  )
}
