import { useState } from 'react'
import { path, scale, useSize } from './chart'
import kepler from './data/kepler.json'
import lynx from './data/lynx.json'
import noise from './data/noise.json'
import { Seal } from './Seal'
import { Tex } from './Tex'

interface Check {
  name: string
  passed: boolean | null
  detail: string
}

const planets = kepler.candidates.find((c) => c.chosen)
const percent = (v: number) => `${Math.round(v * 100)}%`

const CASES = [
  {
    id: 'planets',
    tab: 'Six planets',
    formulas: ['keplerLaw'],
    verdict: planets?.verdict ?? '',
    summary: 'Found from the figures Kepler had in 1618. Eight orbits measured since then lie on the curve.',
    checks: (planets?.checks ?? []) as Check[],
  },
  {
    id: 'lynx',
    tab: 'Lynx and hare',
    formulas: ['lynx_lynx', 'lynx_hare'],
    verdict: lynx.verdict,
    summary:
      'Twenty-one years of fur trade records give the classic predator and prey equations, and those follow the last eight years. We allowed only growth, decay, and one interaction term, so this shows less than a free search would.',
    checks: lynx.checks as Check[],
  },
  {
    id: 'noise',
    tab: 'Random numbers',
    formulas: ['noise'],
    verdict: noise.candidate.verdict,
    summary: `There is no law here. One candidate was still a wave that explains ${percent(
      1 - noise.candidate.train_error,
    )} of the spread in the training rows. On held-out rows it does worse than guessing the average. Lexis chose a constant instead.`,
    checks: noise.candidate.checks as Check[],
  },
] as const

export function Doubt() {
  const [index, setIndex] = useState(2)
  const shown = CASES[index] ?? CASES[0]
  return (
    <section className="doubt">
      <div className="intro">
        <h2>A long enough search will fit anything, even noise</h2>
        <p>So a good fit counts for little here. Each equation gets a verdict from checks it can fail.</p>
      </div>
      <div className="tabs" role="group" aria-label="Recorded runs">
        {CASES.map((c, i) => (
          <button key={c.id} type="button" aria-pressed={i === index} onClick={() => setIndex(i)}>
            {c.tab}
          </button>
        ))}
      </div>
      <div className={`panel case ${shown.id}`}>
        <div className="case-chart">
          {shown.id === 'planets' && <Planets />}
          {shown.id === 'lynx' && <Lynx />}
          {shown.id === 'noise' && <Noise />}
        </div>
        <div className="case-text">
          <Seal verdict={shown.verdict} />
          <div className="case-formula">
            {shown.formulas.map((f) => (
              <Tex key={f} id={f} />
            ))}
          </div>
          <p>
            <strong className={shown.verdict}>
              {shown.verdict.charAt(0).toUpperCase() + shown.verdict.slice(1)}.
            </strong>{' '}
            {shown.summary}
          </p>
          <ul>
            {shown.checks
              .filter((c) => c.passed !== null)
              .map((c) => (
                <li key={c.name} className={c.passed ? 'passed' : 'failed'}>
                  <svg viewBox="0 0 16 16" aria-hidden="true">
                    <path d={c.passed ? 'M3 8.5l3.4 3.4L13 4.6' : 'M4 4l8 8M12 4l-8 8'} />
                  </svg>
                  <span>
                    {c.name}
                    <span className="sr">{c.passed ? ', passed' : ', failed'}</span>
                    <small>{c.detail}</small>
                  </span>
                </li>
              ))}
          </ul>
        </div>
      </div>
    </section>
  )
}

const M = { left: 46, right: 12, top: 14, bottom: 42 }

function Frame(props: {
  label: string
  x: [number, number]
  y: [number, number]
  xTicks: number[]
  yTicks: number[]
  xName: string
  yName: string
  children: (x: (v: number) => number, y: (v: number) => number, height: number) => React.ReactNode
}) {
  const [ref, [width]] = useSize<HTMLDivElement>([620, 420])
  const height = Math.min(430, Math.max(280, width * 0.68))
  const x = scale(props.x[0], props.x[1], M.left, width - M.right)
  const y = scale(props.y[0], props.y[1], height - M.bottom, M.top)
  return (
    <div ref={ref}>
      <svg width={width} height={height} role="img" aria-label={props.label}>
        {props.yTicks.map((t) => (
          <g key={t}>
            <line className="rule" x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} />
            <text x={M.left - 9} y={y(t)} dy="0.32em" textAnchor="end">
              {t.toLocaleString('en')}
            </text>
          </g>
        ))}
        {props.xTicks.map((t) => (
          <text key={t} x={x(t)} y={height - M.bottom + 20} textAnchor="middle">
            {t}
          </text>
        ))}
        <text className="name" x={width - M.right} y={height - 4} textAnchor="end">
          {props.xName}
        </text>
        <text className="name" x={M.left} y={M.top - 2}>
          {props.yName}
        </text>
        {props.children(x, y, height)}
      </svg>
    </div>
  )
}

function Planets() {
  const curve = planets?.curve ?? []
  return (
    <Frame
      label="Year length in Earth years against distance, with the fitted curve"
      x={[0, 72]}
      y={[0, 640]}
      xTicks={[0, 20, 40, 60]}
      yTicks={[0, 200, 400, 600]}
      xName="Distance, in Earth distances"
      yName="Year length, in Earth years"
    >
      {(x, y) => (
        <>
          <path
            className="curve"
            d={path(curve.map((v, i) => [x(0.02 + (i / (curve.length - 1)) * 71.98), y(v / 365.25)]))}
          />
          {kepler.distance.map((d, i) => (
            <circle
              key={i}
              className={kepler.role[i]}
              cx={x(d)}
              cy={y((kepler.period[i] ?? 0) / 365.25)}
              r={kepler.role[i] === 'test' ? 8 : 5}
            />
          ))}
        </>
      )}
    </Frame>
  )
}

function Noise() {
  const curve = noise.candidate.curve
  return (
    <Frame
      label="Random points with a wavy fitted curve that misses the held-out points"
      x={[0, 10]}
      y={[0, 10]}
      xTicks={[0, 2, 4, 6, 8, 10]}
      yTicks={[0, 5, 10]}
      xName="x"
      yName="y"
    >
      {(x, y) => (
        <>
          <path className="curve" d={path(curve.map((v, i) => [x((i / (curve.length - 1)) * 10), y(v)]))} />
          {noise.x.map((v, i) => (
            <circle
              key={i}
              className={noise.role[i]}
              cx={x(v)}
              cy={y(noise.y[i] ?? 0)}
              r={noise.role[i] === 'test' ? 8 : 5.5}
            />
          ))}
        </>
      )}
    </Frame>
  )
}

function Lynx() {
  const years = lynx.observed.t
  return (
    <Frame
      label="Hare and lynx pelts from 1900 to 1920 with simulated curves"
      x={[1899.5, 1920.5]}
      y={[0, 100]}
      xTicks={[1900, 1905, 1910, 1915, 1920]}
      yTicks={[0, 50, 100]}
      xName="Year"
      yName="Pelts, in thousands"
    >
      {(x, y, height) => (
        <>
          <rect
            className="locked"
            rx="14"
            x={x(lynx.split_time - 0.5)}
            y={M.top}
            width={x(1920.5) - x(lynx.split_time - 0.5)}
            height={height - M.top - M.bottom}
          />
          {(['hare', 'lynx'] as const).map((animal) => (
            <g key={animal} className={animal}>
              <path className="curve" d={path(lynx.fitted.t.map((t, i) => [x(t), y(lynx.fitted.states[animal][i] ?? 0)]))} />
              <path className="curve" d={path(lynx.predicted.t.map((t, i) => [x(t), y(lynx.predicted.states[animal][i] ?? 0)]))} />
              {years.map((t, i) => (
                <circle
                  key={t}
                  className={t >= lynx.split_time ? 'test' : 'train'}
                  cx={x(t)}
                  cy={y(lynx.observed.states[animal][i] ?? 0)}
                  r={t >= lynx.split_time ? 7.5 : 5.5}
                />
              ))}
            </g>
          ))}
          <text className="name" x={x(1903)} y={y(86)} textAnchor="middle">
            Hare
          </text>
          <text className="name" x={x(1905.4)} y={y(56)}>
            Lynx
          </text>
        </>
      )}
    </Frame>
  )
}
