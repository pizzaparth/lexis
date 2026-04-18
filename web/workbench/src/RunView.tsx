import { useCallback, useEffect, useState } from 'react'
import { api, type Check, type FrontRow, type OdeResult, type Run, type RunEvent, type StaticResult, type Verdict } from './api'
import { Fit, Front, Legend, Phase, ROLES, States } from './charts'
import { compact } from './Plot'
import { lhs, Tex } from './Tex'

const MEANING: Record<Verdict, string> = {
  supported: 'Every check that could be run passed. It is still a candidate and not a proven law.',
  tentative: 'The critical checks passed, but at least one other check did not.',
  unsupported: 'At least one critical check failed. Do not rely on this equation.',
}

const STAGES: Record<string, string> = {
  search: 'Searching',
  sparse: 'Trying sparse regression',
  validate: 'Checking on data the search never saw',
  'null test': 'Searching shuffled copies of the data',
  derivatives: 'Estimating derivatives',
  simulate: 'Simulating the equations',
  'compare estimators': 'Repeating with other derivative methods',
}

export function RunView({ id, onChange }: { id: string; onChange: () => void }) {
  const [run, setRun] = useState<Run | null>(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    api.run(id).then(setRun, (e: Error) => setError(e.message))
  }, [id])
  useEffect(load, [load])

  if (error) return <section className="page"><p className="problem" role="alert">{error}</p></section>
  if (!run) return <section className="page" aria-busy="true"><p className="hint">Opening the run</p></section>
  if (run.status === 'running')
    return (
      <Live
        run={run}
        onEnd={() => {
          load()
          onChange()
        }}
      />
    )
  if (!run.result)
    return (
      <section className="page narrow">
        <h1>{run.name}</h1>
        <p className={run.status === 'failed' ? 'problem' : 'lead'} role="status">
          {run.status === 'failed'
            ? `The run stopped: ${run.error ?? 'the process ended without a message. See output.log in the run folder.'}`
            : run.status === 'cancelled'
              ? 'You stopped this run before it finished.'
              : 'The program was closed before this run finished.'}
        </p>
        <a className="button" href="#/">Start another run</a>
      </section>
    )
  return (
    <section className="page">
      <header className="run-head">
        <h1>{run.name}</h1>
        <a className="button" href={`/api/runs/${run.id}/report`} target="_blank" rel="noreferrer">
          Open report
        </a>
      </header>
      {run.result.kind === 'static' ? <Static result={run.result} /> : <Ode result={run.result} />}
    </section>
  )
}

function Live({ run, onEnd }: { run: Run; onEnd: () => void }) {
  const [front, setFront] = useState<FrontRow[]>([])
  const [stage, setStage] = useState('Starting')
  const [progress, setProgress] = useState<{ evaluated: number; elapsed: number } | null>(null)
  const [stopping, setStopping] = useState(false)

  useEffect(() => {
    const source = new EventSource(`/api/runs/${run.id}/events`)
    source.onmessage = (message) => {
      const event = JSON.parse(message.data) as RunEvent
      if (event.type === 'stage') setStage(STAGES[event.name] ?? event.name)
      if (event.type === 'epoch') {
        setFront(event.front)
        setProgress(event)
      }
      if (event.type === 'end') {
        source.close()
        onEnd()
      }
    }
    return () => source.close()
    // The stream belongs to the run, so it must not restart when the parent renders again.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run.id])

  const target = (run.config.data?.target as string) || ''
  const best = front.at(-1)
  const limit = run.config.search?.time_limit_s as number | null
  return (
    <section className="page">
      <header className="run-head">
        <h1>{run.name}</h1>
        <button
          type="button"
          disabled={stopping}
          onClick={() => {
            setStopping(true)
            api.cancel(run.id).catch(() => setStopping(false))
          }}
        >
          {stopping ? 'Stopping' : 'Stop'}
        </button>
      </header>
      <p className="lead" role="status">
        {stage}
        {progress && `, ${progress.evaluated.toLocaleString('en')} equations tried`}
      </p>
      {limit && run.kind === 'static' && (
        <progress max={limit} value={stage === 'Searching' ? (progress?.elapsed ?? 0) : limit} aria-label="Search time used" />
      )}
      {best && (
        <>
          <div className="equation">
            <Tex display tex={`${target ? `${lhs(target)} = ` : ''}${best.latex}`} />
          </div>
          <div className="pair">
            <div>
              <h2>Error against complexity</h2>
              <Front points={front} selected={front.length - 1} />
            </div>
            <div>
              <h2>Best so far at each complexity</h2>
              <ol className="front-list">
                {front.map((row) => (
                  <li key={row.complexity}>
                    <Tex tex={row.latex} />
                    <span>{row.error.toExponential(1)}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </>
      )}
    </section>
  )
}

export function Verdicts({ verdict }: { verdict: Verdict }) {
  return (
    <p className="verdict">
      <strong className={verdict}>{verdict[0]?.toUpperCase() + verdict.slice(1)}.</strong> {MEANING[verdict]}
    </p>
  )
}

export function Checks({ checks }: { checks: Check[] }) {
  return (
    <ul className="checks">
      {checks.map((c) => (
        <li key={c.name} className={c.passed === null ? 'skipped' : c.passed ? 'passed' : 'failed'}>
          <svg viewBox="0 0 16 16" aria-hidden="true">
            {c.passed === null ? <path d="M4 8h8" /> : c.passed ? <path d="M3.5 8.5l3 3 6-7" /> : <path d="M4 4l8 8M12 4l-8 8" />}
          </svg>
          <div>
            <strong>{c.name}</strong>
            <span className="sr">{c.passed === null ? ', not run' : c.passed ? ', passed' : ', failed'}</span>
            <span>{c.detail}</span>
          </div>
        </li>
      ))}
    </ul>
  )
}

function Static({ result }: { result: StaticResult }) {
  const chosen = result.candidates.findIndex((c) => c.chosen)
  const [index, setIndex] = useState(chosen)
  const [view, setView] = useState<'fit' | 'residuals'>('fit')
  const candidate = result.candidates[index]
  if (!candidate) return null
  const roles = ROLES.map(([r]) => r).filter((r) => result.points.role.includes(r))
  return (
    <>
      <div className="equation">
        <Tex display tex={`${lhs(result.target)} = ${candidate.latex}`} />
      </div>
      <Verdicts verdict={candidate.verdict} />
      <p className="actions">
        <Copy label="Copy as text" text={`${result.target} = ${candidate.text}`} />
        <Copy label="Copy as LaTeX" text={`${lhs(result.target)} = ${candidate.latex}`} />
        {index !== chosen && (
          <button type="button" className="quiet" onClick={() => setIndex(chosen)}>
            Back to the chosen equation
          </button>
        )}
      </p>
      <div className="pair">
        <div>
          <div className="tabs" role="group" aria-label="Chart">
            <button type="button" aria-pressed={view === 'fit'} onClick={() => setView('fit')}>
              Fit
            </button>
            <button type="button" aria-pressed={view === 'residuals'} onClick={() => setView('residuals')}>
              Residuals
            </button>
            <Legend roles={roles} />
          </div>
          {candidate.predicted ? (
            <Fit result={result} predicted={candidate.predicted} view={view} />
          ) : (
            <p className="hint">This equation is undefined for some rows, so it cannot be drawn.</p>
          )}
        </div>
        <div>
          <h2>Checks</h2>
          <Checks checks={candidate.checks} />
        </div>
      </div>
      <div className="pair">
        <div>
          <h2>Error against complexity</h2>
          <Front
            points={result.candidates.map((c) => ({ complexity: c.complexity, error: c.validation_error ?? 1 }))}
            selected={index}
            onSelect={setIndex}
          />
        </div>
        <div>
          <h2>All candidates</h2>
          <div className="scroll">
            <table className="candidates">
              <thead>
                <tr>
                  <th>Error</th>
                  <th>Held-out R²</th>
                  <th>Equation</th>
                </tr>
              </thead>
              <tbody>
                {result.candidates.map((c, i) => (
                  <tr key={c.complexity} className={i === index ? 'on' : ''}>
                    <td>{c.validation_error?.toExponential(1) ?? 'none'}</td>
                    <td>{c.test?.r2 == null ? 'none' : c.test.r2.toFixed(4)}</td>
                    <td>
                      <button type="button" aria-pressed={i === index} onClick={() => setIndex(i)}>
                        <Tex tex={c.latex} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
      {candidate.constants.length > 0 && (
        <>
          <h2>Fitted constants</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Value</th>
                  <th>95% interval</th>
                  <th>Unit</th>
                </tr>
              </thead>
              <tbody>
                {candidate.constants.map((c, i) => (
                  <tr key={i}>
                    <td>{compact(c.value)}</td>
                    <td>{c.low == null || c.high == null ? 'not found' : `${compact(c.low)} to ${compact(c.high)}`}</td>
                    <td>{c.unit || 'not checked'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <p className="hint">
        {result.rows.train} training, {result.rows.validation} validation, and {result.rows.test} held-out rows.{' '}
        {result.search.evaluated.toLocaleString('en')} equations tried in {result.search.elapsed_s} seconds.{' '}
        {result.notes.join(' ')}
      </p>
    </>
  )
}

function Ode({ result }: { result: OdeResult }) {
  return (
    <>
      <div className="equation system">
        {result.equations.map((e) => (
          <Tex key={e.state} display tex={`${lhs(e.state, result.time)} = ${e.latex}`} />
        ))}
      </div>
      <Verdicts verdict={result.verdict} />
      <p className="actions">
        <Copy label="Copy as text" text={result.equations.map((e) => `d${e.state}/d${result.time} = ${e.short}`).join('\n')} />
      </p>
      <div className="pair">
        <div>
          <h2>Simulated from a starting state only</h2>
          <ul className="legend">
            <li><i className="dot observed" />Measured</li>
            <li><i className="stroke" />Training part</li>
            <li><i className="stroke held" />Held-out part</li>
          </ul>
          <States result={result} />
        </div>
        <div>
          <h2>Checks</h2>
          <Checks checks={result.checks} />
          {result.states.length > 1 && (
            <>
              <h2>Phase portrait</h2>
              <Phase result={result} />
            </>
          )}
        </div>
      </div>
      <h2>Terms</h2>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Equation</th>
              <th>Term</th>
              <th>Coefficient</th>
              <th>95% interval</th>
              <th>Selected in resamples</th>
            </tr>
          </thead>
          <tbody>
            {result.equations.flatMap((e) =>
              e.terms.map((t) => (
                <tr key={`${e.state} ${t.text}`}>
                  <td><Tex tex={lhs(e.state, result.time)} /></td>
                  <td><Tex tex={t.latex} /></td>
                  <td>{compact(t.value)}</td>
                  <td>{compact(t.low)} to {compact(t.high)}</td>
                  <td>{Math.round(t.inclusion * 100)}%</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
      <p className="hint">{result.notes.join(' ')}</p>
    </>
  )
}

function Copy({ label, text }: { label: string; text: string }) {
  const [done, setDone] = useState(false)
  useEffect(() => {
    if (!done) return
    const timer = setTimeout(() => setDone(false), 1600)
    return () => clearTimeout(timer)
  }, [done])
  return (
    <button type="button" onClick={() => void navigator.clipboard.writeText(text).then(() => setDone(true))}>
      {done ? 'Copied' : label}
    </button>
  )
}
