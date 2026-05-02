/** A small drawing for each example dataset. */
import type { ReactNode } from 'react'

const curve = (f: (t: number) => [number, number], n = 90) =>
  Array.from({ length: n + 1 }, (_, i) => {
    const [x, y] = f(i / n)
    return `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`
  }).join('')

function lorenz(): string {
  let [x, y, z] = [-8, 7, 27]
  let out = ''
  for (let i = 0; i < 1500; i++) {
    const [dx, dy, dz] = [10 * (y - x), x * (28 - z) - y, x * y - (8 / 3) * z]
    x += dx * 0.008
    y += dy * 0.008
    z += dz * 0.008
    if (i % 2 === 0) out += `${out ? 'L' : 'M'}${(120 + x * 3.6).toFixed(1)} ${(124 - z * 2.35).toFixed(1)}`
  }
  return out
}

function vanDerPol(): string {
  let [x, v] = [2, 0]
  let out = ''
  for (let i = 0; i < 1500; i++) {
    const a = 1.6 * (1 - x * x) * v - x
    x += v * 0.01
    v += a * 0.01
    if (i > 500 && i % 5 === 0) out += `${out ? 'L' : 'M'}${(120 + x * 34).toFixed(1)} ${(66 - v * 14).toFixed(1)}`
  }
  return out
}

const ART: Record<string, { tint: string; art: ReactNode }> = {
  kepler_1618: {
    tint: 'sky',
    art: (
      <g className="tilt">
        <ellipse cx="120" cy="66" rx="104" ry="44" />
        <ellipse cx="120" cy="66" rx="68" ry="28" />
        <ellipse cx="120" cy="66" rx="38" ry="15" />
        <circle className="coral" cx="120" cy="64" r="15" />
        <circle className="cobalt orbit-1" cx="157" cy="69" r="6" />
        <circle className="lilac orbit-2" cx="60" cy="53" r="9" />
        <circle className="sun orbit-3" cx="203" cy="40" r="11" />
      </g>
    ),
  },
  lynx_hare: {
    tint: 'peach',
    art: (
      <>
        <path className="thick coral-line" d={curve((t) => [14 + t * 212, 74 - 42 * Math.sin(t * 11 + 0.6)])} />
        <path className="thick cobalt-line" d={curve((t) => [14 + t * 212, 82 - 30 * Math.sin(t * 11 - 0.7)])} />
        {[0.1, 0.34, 0.67, 0.9].map((t) => (
          <circle key={t} className="coral ringed" cx={14 + t * 212} cy={74 - 42 * Math.sin(t * 11 + 0.6)} r="6" />
        ))}
      </>
    ),
  },
  pendulum: {
    tint: 'mint',
    art: (
      <>
        <path className="dots" d="M58 88Q120 132 182 88" />
        <g className="swing">
          <path className="thick" d="M120 8L168 92" />
          <circle className="coral" cx="170" cy="96" r="16" />
        </g>
        <circle className="ink" cx="120" cy="8" r="5" />
      </>
    ),
  },
  gravity: {
    tint: 'lilac-bg',
    art: (
      <>
        <path className="dots" d="M96 66H176" />
        <circle className="cobalt" cx="76" cy="66" r="34" />
        <circle className="coral pull" cx="186" cy="66" r="15" />
      </>
    ),
  },
  decay: {
    tint: 'sky',
    art: (
      <>
        {Array.from({ length: 9 }, (_, i) => {
          const h = 96 * Math.exp(-i * 0.3)
          return <rect key={i} className={i > 6 ? 'sun' : 'cobalt'} x={20 + i * 23} y={118 - h} width="15" height={h} rx="7.5" />
        })}
      </>
    ),
  },
  energy_total: {
    tint: 'peach',
    art: (
      <>
        <path className="hill" d={`${curve((t) => [t * 240, 62 + 36 * Math.cos(t * 6.28)])}L240 132L0 132Z`} />
        <circle className="lilac roll" cx="44" cy="58" r="14" />
      </>
    ),
  },
  lorenz: { tint: 'night', art: <path className="glow" d={lorenz()} /> },
  van_der_pol: {
    tint: 'mint',
    art: (
      <>
        <path className="thick cobalt-line" d={vanDerPol()} />
        <circle className="sun ringed" cx="188" cy="66" r="8" />
      </>
    ),
  },
}

export function Art({ name }: { name: string }) {
  const { tint, art } = ART[name] ?? { tint: 'sky', art: null }
  return (
    <span className={`art ${tint}`} aria-hidden="true">
      <svg viewBox="0 0 240 132" preserveAspectRatio={tint === 'peach' && name !== 'lynx_hare' ? 'xMidYMid slice' : 'xMidYMid meet'}>
        {art}
      </svg>
    </span>
  )
}
