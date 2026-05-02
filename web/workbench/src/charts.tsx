import type { OdeResult, Role, StaticResult } from './api'
import { extent, line, Plot } from './Plot'

export const ROLES: [Role, string][] = [
  ['train', 'Training'],
  ['validation', 'Validation'],
  ['test', 'Held out'],
]

export function Legend({ roles }: { roles: Role[] }) {
  return (
    <ul className="legend">
      {ROLES.filter(([role]) => roles.includes(role)).map(([role, label]) => (
        <li key={role}>
          <i className={`dot ${role}`} />
          {label}
        </li>
      ))}
    </ul>
  )
}

export interface FrontPoint {
  complexity: number
  error: number
}

/** Error against complexity. Points are buttons that select a candidate. */
export function Front(props: {
  points: FrontPoint[]
  selected: number
  onSelect?: (index: number) => void
}) {
  const { points, selected, onSelect } = props
  const floor = 1e-32
  const errors = points.map((p) => Math.max(p.error, floor))
  return (
    <Plot
      label="Error against complexity"
      xLabel="Complexity"
      yLabel="Error"
      logY
      height={300}
      xDomain={extent(points.map((p) => p.complexity))}
      yDomain={extent(errors)}
    >
      {(f) => (
        <>
          <path className="front-line" d={line(points.map((p) => p.complexity), errors, f)} />
          {points.map((p, i) => (
            <g
              key={p.complexity}
              className={`front-point ${i === selected ? 'on' : ''} ${onSelect ? 'live' : ''}`}
              transform={`translate(${f.x(p.complexity)} ${f.y(errors[i] ?? floor)})`}
              role={onSelect ? 'button' : undefined}
              tabIndex={onSelect ? 0 : undefined}
              aria-label={onSelect ? `Candidate with complexity ${p.complexity}` : undefined}
              aria-pressed={onSelect ? i === selected : undefined}
              onClick={() => onSelect?.(i)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault()
                  onSelect?.(i)
                }
              }}
            >
              <circle className="hit" r="14" />
              <circle r={i === selected ? 10 : 6} />
            </g>
          ))}
        </>
      )}
    </Plot>
  )
}

/** Measured values and predictions against one input, or predicted against measured. */
export function Fit(props: {
  result: StaticResult
  predicted: number[]
  view: 'fit' | 'residuals'
}) {
  const { result, predicted, view } = props
  const { points, target, inputs } = result
  const only = inputs.length === 1 ? inputs[0] : undefined
  const residual = view === 'residuals'
  const xs = only ? (points.x[only] ?? []) : residual ? predicted : points.y
  const ys = residual ? points.y.map((y, i) => y - (predicted[i] ?? 0)) : only ? points.y : predicted
  const order = only ? xs.map((_, i) => i).sort((a, b) => (xs[a] ?? 0) - (xs[b] ?? 0)) : []
  return (
    <Plot
      readout={{ x: xs, y: ys }}
      label={residual ? 'Residuals' : 'Measured and predicted values'}
      xLabel={only ?? (residual ? `Predicted ${target}` : `Measured ${target}`)}
      yLabel={residual ? 'Residual' : only ? target : `Predicted ${target}`}
      xDomain={extent(xs)}
      yDomain={residual ? extent(ys, [0]) : extent(ys, only ? predicted : points.y)}
    >
      {(f) => (
        <>
          {residual && <path className="reference" d={line(extent(xs), [0, 0], f)} />}
          {!residual && !only && <path className="reference" d={line(extent(points.y), extent(points.y), f)} />}
          {!residual && only && (
            <>
            <path
              className="under"
              d={`${line(order.map((i) => xs[i] ?? 0), order.map((i) => predicted[i] ?? 0), f)}L${f.x(xs[order.at(-1) ?? 0] ?? 0)} ${f.height - 46}L${f.x(xs[order[0] ?? 0] ?? 0)} ${f.height - 46}Z`}
            />
            <path
              className="curve"
              d={line(order.map((i) => xs[i] ?? 0), order.map((i) => predicted[i] ?? 0), f)}
            />
            </>
          )}
          {xs.map((v, i) => (
            <circle key={i} className={`dot ${points.role[i]}`} cx={f.x(v)} cy={f.y(ys[i] ?? 0)} r={xs.length > 80 ? 4 : 5.5} />
          ))}
        </>
      )}
    </Plot>
  )
}

export function States({ result }: { result: OdeResult }) {
  return (
    <>
      {result.states.map((state) => {
        const seen = result.observed.states[state] ?? []
        const [low, high] = extent(seen)
        const room = high - low
        const near = (ys: number[]) => ys.map((y) => Math.min(high + room, Math.max(low - room, y)))
        return (
          <Plot
            key={state}
            label={`${state} over time`}
            xLabel={result.time}
            yLabel={state}
            height={result.states.length > 2 ? 190 : 250}
            xDomain={extent(result.observed.t)}
            yDomain={[low, high]}
          >
            {(f) => (
              <>
                <rect
                  className="held-area"
                  x={f.x(result.split_time)}
                  y={30}
                  rx="12"
                  width={Math.max(0, f.width - 14 - f.x(result.split_time))}
                  height={f.height - 76}
                />
                {seen.map((v, i) => (
                  <circle key={i} className="dot observed" cx={f.x(result.observed.t[i] ?? 0)} cy={f.y(v)} r="1.7" />
                ))}
                <path className={`curve ${seen.length > 200 ? 'fine' : ''}`} d={line(result.fitted.t, near(result.fitted.states[state] ?? []), f)} />
                <path className={`curve held ${seen.length > 200 ? 'fine' : ''}`} d={line(result.predicted.t, near(result.predicted.states[state] ?? []), f)} />
              </>
            )}
          </Plot>
        )
      })}
    </>
  )
}

export function Phase({ result }: { result: OdeResult }) {
  const [first, second] = [result.states[0] ?? '', result.states.at(-1) ?? '']
  const seen = result.observed.states
  return (
    <Plot
      label="Phase portrait"
      xLabel={first}
      yLabel={second}
      height={360}
      xDomain={extent(seen[first])}
      yDomain={extent(seen[second])}
    >
      {(f) => (
        <>
          {(seen[first] ?? []).map((v, i) => (
            <circle key={i} className="dot observed" cx={f.x(v)} cy={f.y(seen[second]?.[i] ?? 0)} r="1.7" />
          ))}
          <path className="curve fine" d={line(result.fitted.states[first] ?? [], result.fitted.states[second] ?? [], f)} />
          <path
            className="curve held fine"
            d={line(result.predicted.states[first] ?? [], result.predicted.states[second] ?? [], f)}
          />
        </>
      )}
    </Plot>
  )
}
