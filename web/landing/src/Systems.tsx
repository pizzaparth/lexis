import { useEffect, useRef } from 'react'
import { calm } from './chart'
import lorenz from './data/lorenz.json'
import { Tex } from './Tex'

export function Systems() {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    let stop: (() => void) | undefined
    let gone = false
    const target = canvas.current
    if (!target) return
    // Load the scene just before it comes into view.
    const sight = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting) return
        sight.disconnect()
        void import('./flow')
          .then(({ createFlow }) => {
            if (!gone) stop = createFlow(target, calm())
          })
          .catch(() => target.remove())
      },
      { rootMargin: '600px' },
    )
    sight.observe(target)
    return () => {
      gone = true
      sight.disconnect()
      stop?.()
    }
  }, [])
  return (
    <section className="systems">
      <div className="flow">
        <canvas ref={canvas} aria-hidden="true" />
      </div>
      <div className="systems-text">
        <h2>It can learn how things move</h2>
        <p>
          From {lorenz.rows.total.toLocaleString('en')} noisy samples of a chaotic system, Lexis recovered these
          three equations. They now steer all 1,500 particles you see here.
        </p>
        <div className="systems-formulas">
          {lorenz.equations.map((e) => (
            <Tex key={e.state} id={`lorenz_${e.state}`} />
          ))}
        </div>
        <p>
          Run alone from a single starting state, the equations also stay with the {lorenz.rows.test} samples
          that were held out.
        </p>
      </div>
    </section>
  )
}
