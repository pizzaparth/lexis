import { useEffect, useState } from 'react'
import { api, type Run, type RunBrief } from './api'
import { Checks, Verdicts } from './RunView'
import { go } from './route'
import { lhs, Tex } from './Tex'

/** Two finished runs next to each other. */
export function Compare({ ids, runs }: { ids: (string | undefined)[]; runs: RunBrief[] }) {
  const finished = runs.filter((r) => r.status === 'done')
  if (finished.length < 2)
    return (
      <section className="page narrow">
        <h1>Compare runs</h1>
        <p className="lead">Finish two runs to compare them here.</p>
        <a className="button" href="#/">Start a run</a>
      </section>
    )
  const picked = [ids[0] ?? finished[1]?.id ?? '', ids[1] ?? finished[0]?.id ?? '']
  return (
    <section className="page">
      <h1>Compare runs</h1>
      <div className="pair even">
        {picked.map((id, side) => (
          <div key={side}>
            <label className="pick">
              {side === 0 ? 'First run' : 'Second run'}
              <select
                value={id}
                onChange={(e) => {
                  const next = [...picked]
                  next[side] = e.target.value
                  go(`/compare/${next.join('/')}`)
                }}
              >
                {finished.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name}, {when(r.id)}
                  </option>
                ))}
              </select>
            </label>
            <Side key={id} id={id} />
          </div>
        ))}
      </div>
    </section>
  )
}

export const when = (id: string) => {
  const m = /^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)/.exec(id)
  if (!m) return id
  const date = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]), Number(m[4]), Number(m[5]))
  return date.toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

function Side({ id }: { id: string }) {
  const [run, setRun] = useState<Run | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.run(id).then(setRun, (e: Error) => setError(e.message))
  }, [id])
  if (error) return <p className="problem">{error}</p>
  const result = run?.result
  if (!run || !result) return <p className="hint">Opening the run</p>
  const best = result.kind === 'static' ? result.candidates.find((c) => c.chosen) : undefined
  const settings = run.config.search as { operators?: string[] } | undefined
  return (
    <>
      <div className="equation small">
        {run.equations.map((e) => (
          <Tex key={e.name} display tex={`${lhs(e.name, result.kind === 'ode' ? result.time : undefined)} = ${e.latex}`} />
        ))}
      </div>
      {run.verdict && <Verdicts verdict={run.verdict} />}
      <dl className="facts">
        {best && (
          <>
            <dt>Held-out R²</dt>
            <dd>{best.test?.r2 == null ? 'none' : best.test.r2.toFixed(5)}</dd>
            <dt>Complexity</dt>
            <dd>{best.complexity}</dd>
            <dt>Operations</dt>
            <dd>{settings?.operators?.join(' ')}</dd>
          </>
        )}
        <dt>Units</dt>
        <dd>{{ off: 'not used', infer: 'checked', strict: 'checked, constants without units' }[run.config.unit_mode ?? 'off']}</dd>
        <dt>Seed</dt>
        <dd>{run.config.seed}</dd>
      </dl>
      <Checks checks={best?.checks ?? (result.kind === 'ode' ? result.checks : [])} />
    </>
  )
}
