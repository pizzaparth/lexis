import { useEffect, useRef, useState } from 'react'

const COLUMNS = 20
const ROWS = 200
const PARTS = { train: [0, 120], validation: [120, 160], test: [160, 200] } as const

const STEPS = [
  {
    part: 'train',
    title: 'Search with 120 rows',
    text: 'Eight populations of equations evolve side by side and trade their best members. Exact derivatives fit the constants in each one.',
  },
  {
    part: 'validation',
    title: 'Choose with 40 others',
    text: 'Longer equations always fit better, so accuracy alone is not enough. Lexis takes the shortest equation that is not clearly worse than the best.',
  },
  {
    part: 'test',
    title: 'Test on the last 40',
    text: 'The chosen equation meets these rows once, at the very end. No earlier step has read them. Yellow means unseen, here and everywhere else on this page.',
  },
] as const

const partOf = (i: number) => (i < PARTS.train[1] ? 'train' : i < PARTS.validation[1] ? 'validation' : 'test')

export function How() {
  const [active, setActive] = useState(0)
  const steps = useRef<(HTMLLIElement | null)[]>([])
  useEffect(() => {
    const sight = new IntersectionObserver(
      (entries) => {
        for (const entry of entries)
          if (entry.isIntersecting) setActive(steps.current.indexOf(entry.target as HTMLLIElement))
      },
      { rootMargin: '-48% 0px -48% 0px' },
    )
    for (const step of steps.current) if (step) sight.observe(step)
    return () => sight.disconnect()
  }, [])
  const part = STEPS[active]?.part ?? 'train'
  return (
    <section className="how" id="how">
      <h2>One fifth of your data stays locked away until the end</h2>
      <div className="how-body">
        <div className="beads-hold">
          <div className="panel beads" role="img" aria-label={`200 rows of data. This step reads rows ${PARTS[part][0] + 1} to ${PARTS[part][1]}.`}>
            {Array.from({ length: ROWS }, (_, i) => {
              const mine = partOf(i)
              const row = Math.floor(i / COLUMNS)
              return (
                <i
                  key={i}
                  className={`${mine} ${mine === part ? 'on' : ''}`}
                  style={{ transitionDelay: `${((i % COLUMNS) + (row % 4)) * 14}ms` }}
                />
              )
            })}
          </div>
        </div>
        <ol>
          {STEPS.map((s, i) => (
            <li
              key={s.part}
              ref={(e) => {
                steps.current[i] = e
              }}
              className={i === active ? 'on' : ''}
            >
              <h3>{s.title}</h3>
              <p>{s.text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}
