import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react'
import { api, type Check, type FrontRow, type OdeResult, type Run, type RunEvent, type StaticResult, type Verdict } from './api'
import { Fit, Front, Legend, Phase, ROLES, States } from './charts'
import { compact } from './Plot'
import { Seal } from './Seal'
import { Equation, lhs, Tex } from './Tex'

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
  const share = !limit || run.kind !== 'static' ? null : stage === 'Searching' ? Math.min(1, (progress?.elapsed ?? 0) / limit) : 1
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
      <div className="hero-card live">
        <div className="live-top">
          <Orbiting />
          <p role="status">
            <strong>{stage}</strong>
            <span>
              {progress ? `${progress.evaluated.toLocaleString('en')} equations tried so far` : 'Warming up the first equations'}
            </span>
          </p>
        </div>
        {best ? (
          <Equation lines={[`${target ? `${lhs(target)} = ` : ''}${best.latex}`]} />
        ) : (
          <div className="equation ghost" aria-hidden="true"><i /><i /><i /></div>
        )}
        {share !== null && (
          <div
            className="track"
            role="progressbar"
            aria-label="Search time used"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={Math.round(share * 100)}
            style={{ '--share': share } as React.CSSProperties}
          >
            <i />
          </div>
        )}
      </div>
      {best && (
        <div className="pair">
          <div className="card">
            <h2>Accuracy bought by each extra piece</h2>
            <Front points={front} selected={front.length - 1} />
          </div>
          <div className="card">
            <h2>Best so far at each length</h2>
            <Ladder rows={front.map((r) => ({ latex: r.latex, error: r.error, key: r.complexity }))} />
          </div>
        </div>
      )}
    </section>
  )
}

function Orbiting() {
  return (
    <svg className="orbiting" viewBox="0 0 64 64" aria-hidden="true">
      <circle className="path" cx="32" cy="32" r="27" />
      <circle className="path" cx="32" cy="32" r="16" />
      <circle className="coral" cx="32" cy="32" r="8" />
      <g className="fast"><circle className="cobalt" cx="48" cy="32" r="4.5" /></g>
      <g className="slow"><circle className="sun" cx="32" cy="5" r="5" /></g>
    </svg>
  )
}

/** Candidates from shortest to longest, with a bar for how much error is left. */
function Ladder(props: {
  rows: { latex: string; error: number | null; key: number; note?: string }[]
  selected?: number
  onSelect?: (index: number) => void
}) {
  const { rows, selected, onSelect } = props
  const logs = rows.map((r) => Math.log10(Math.max(r.error ?? 1, 1e-32)))
  const [low, high] = [Math.min(...logs), Math.max(...logs)]
  return (
    <ol className="ladder">
      {rows.map((r, i) => {
        const inside = (
          <>
            <Tex tex={r.latex} />
            <span className="ladder-end">
              <span className="bar" style={{ '--left': high > low ? 0.06 + (0.94 * ((logs[i] ?? low) - low)) / (high - low) : 1 } as React.CSSProperties} />
              <span className="ladder-error">{r.error?.toExponential(1) ?? 'none'}</span>
            </span>
          </>
        )
        return (
          <li key={r.key}>
            {onSelect ? (
              <button type="button" aria-pressed={i === selected} title={r.note} onClick={() => onSelect(i)}>
                {inside}
              </button>
            ) : (
              <div>{inside}</div>
            )}
          </li>
        )
      })}
    </ol>
  )
}

/** The equation, its verdict, and what can be done with it. */
export function Verdicts(props: { verdict: Verdict; lines: string[]; bar?: boolean; children?: ReactNode }) {
  const { verdict, lines, bar = false, children } = props
  const card = useRef<HTMLDivElement>(null)
  const [passed, setPassed] = useState(false)
  useEffect(() => {
    const element = card.current
    if (!element || !bar) return
    const sight = new IntersectionObserver(([entry]) => entry && setPassed(!entry.isIntersecting && entry.boundingClientRect.top < 0))
    sight.observe(element)
    return () => sight.disconnect()
  }, [bar])
  return (
    <>
    {bar && (
      <button
        type="button"
        className={`eq-bar ${passed ? 'shown' : ''}`}
        aria-label="Back to the equation"
        tabIndex={passed ? 0 : -1}
        aria-hidden={!passed}
        onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
      >
        <i className={verdict} />
        <Tex tex={lines[0] ?? ''} />
        {lines.length > 1 && <span>and {lines.length - 1} more</span>}
      </button>
    )}
    <div className={`hero-card ${verdict}`} ref={card}>
      <Seal verdict={verdict} />
      <Equation lines={lines} className={lines.length > 1 ? 'system' : ''} />
      <p className="verdict">
        <strong>{verdict[0]?.toUpperCase() + verdict.slice(1)}.</strong> {MEANING[verdict]}
      </p>
      {children}
    </div>
    </>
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
      <Verdicts bar verdict={candidate.verdict} lines={[`${lhs(result.target)} = ${candidate.latex}`]}>
        <dl className="numbers">
          <div>
            <dt>Held-out R²</dt>
            <dd>{candidate.test?.r2 == null ? 'none' : candidate.test.r2 > 0.99995 && candidate.test.r2 < 1 ? '> 0.9999' : candidate.test.r2.toFixed(4)}</dd>
          </div>
          <div>
            <dt>Length</dt>
            <dd>{candidate.complexity} pieces</dd>
          </div>
          <div>
            <dt>Equations tried</dt>
            <dd>{result.search.evaluated.toLocaleString('en')}</dd>
          </div>
        </dl>
      <p className="actions">
        <Copy label="Copy as text" text={`${result.target} = ${candidate.text}`} />
        <Copy label="Copy as LaTeX" text={`${lhs(result.target)} = ${candidate.latex}`} />
        {index !== chosen && (
          <button type="button" className="quiet" onClick={() => setIndex(chosen)}>
            Back to the chosen equation
          </button>
        )}
      </p>
      </Verdicts>
      <div className="pair">
        <div className="card">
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
        <div className="card">
          <h2>Checks it had to survive</h2>
          <Checks checks={candidate.checks} />
        </div>
      </div>
      <div className="pair">
        <div className="card">
          <h2>Accuracy bought by each extra piece</h2>
          <Front
            points={result.candidates.map((c) => ({ complexity: c.complexity, error: c.validation_error ?? 1 }))}
            selected={index}
            onSelect={setIndex}
          />
        </div>
        <div className="card">
          <h2>All candidates</h2>
          <Ladder
            rows={result.candidates.map((c) => ({
              latex: c.latex,
              error: c.validation_error,
              key: c.complexity,
              note: `Held-out R² ${c.test?.r2 == null ? 'not defined' : c.test.r2.toFixed(4)}, ${c.verdict}`,
            }))}
            selected={index}
            onSelect={setIndex}
          />
        </div>
      </div>
      {candidate.constants.length > 0 && (
        <div className="card">
          <h2>Fitted constants</h2>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>Value</th>
                  <th>95% interval</th>
                  <th>SI dimensions</th>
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
        </div>
      )}
      <p className="hint foot">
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
      <Verdicts bar verdict={result.verdict} lines={result.equations.map((e) => `${lhs(e.state, result.time)} = ${e.latex}`)}>
      <p className="actions">
        <Copy label="Copy as text" text={result.equations.map((e) => `d${e.state}/d${result.time} = ${e.short}`).join('\n')} />
      </p>
      </Verdicts>
      <div className="pair">
        <div className="card">
          <h2>Simulated from a starting state only</h2>
          <ul className="legend">
            <li><i className="dot observed" />Measured</li>
            <li><i className="stroke" />Training part</li>
            <li><i className="stroke held" />Held-out part</li>
          </ul>
          <States result={result} />
        </div>
        <div className="stack">
          {result.states.length > 1 && (
            <div className="card">
              <h2>Phase portrait</h2>
              <Phase result={result} />
            </div>
          )}
          <div className="card">
            <h2>Checks it had to survive</h2>
            <Checks checks={result.checks} />
          </div>
        </div>
      </div>
      <div className="card">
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
      </div>
      <p className="hint foot">{result.notes.join(' ')}</p>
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
