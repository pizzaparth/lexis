import { useCallback, useEffect, useRef, useState } from 'react'
import { calm } from './chart'
import wave from './data/wave.json'
import { Install } from './Install'
import { Logo } from './Logo'
import type { SurfaceScene } from './surface'
import { Tex } from './Tex'

const LAST = wave.steps.length - 1
const NOTES = ['A constant. Every point is off.', 'It finds a ripple.', 'The ripple fades with time.', 'The simplest formula that fits.']
const errors = wave.steps.map((s) => Math.min(1, s.validation_error))
const unseen = wave.role.filter((r) => r === 'test').length

/** Bar length on a log scale, so that the later improvements stay visible. */
const left = (error: number) => {
  const [low, high] = [Math.log10(Math.min(...errors)), 0]
  return 0.03 + (0.97 * (Math.log10(error) - low)) / (high - low)
}

export function Hero() {
  const canvas = useRef<HTMLCanvasElement>(null)
  const scene = useRef<SurfaceScene | null>(null)
  const timer = useRef(0)
  const [ready, setReady] = useState(false)
  const [step, setStep] = useState(0)

  const show = useCallback((next: number) => {
    setStep(next)
    scene.current?.show(next)
  }, [])

  useEffect(() => {
    let gone = false
    const still = calm()
    // One pass through the search. It ends on the unseen points and stays there.
    const play = (next: number) => {
      timer.current = window.setTimeout(
        () => {
          show(next)
          if (next <= LAST) play(next + 1)
        },
        next === 1 ? 1300 : 2100,
      )
    }
    void import('./surface')
      .then(({ createSurface }) => {
        if (gone || !canvas.current) return
        scene.current = createSurface({
          canvas: canvas.current,
          data: wave,
          still,
          onReady: () => {
            setReady(true)
            if (still) setStep(LAST + 1)
            else play(1)
          },
        })
      })
      .catch(() => setStep(LAST + 1))
    return () => {
      gone = true
      clearTimeout(timer.current)
      scene.current?.dispose()
      scene.current = null
    }
  }, [show])

  const testing = step > LAST
  const shown = Math.min(step, LAST)
  // During the test, show the error on the unseen points and not the one used to choose.
  const error = testing ? 1 - (wave.steps[LAST]?.r2 ?? 0) : (errors[shown] ?? 1)
  return (
    <header className={`hero ${ready ? 'ready' : ''}`} id="top">
      <nav aria-label="Main">
        <a className="brand" href="#top">
          <Logo />
          Lexis
        </a>
        <span className="links">
          <a href="#how">How it works</a>
          <a href="#results">Results</a>
          <a href="#start">Get started</a>
        </span>
        <a className="pill dark" href="https://github.com/pizzaparth/lexis">
          GitHub
        </a>
      </nav>
      <div className="sky">
        <canvas
          ref={canvas}
          role="img"
          aria-label="Data points in space with a surface that bends to fit them as the search finds better formulas."
        />
      </div>
      <div className="pitch">
        <h1>Machine learning that hands you the equation</h1>
        <p>
          Lexis evolves thousands of formulas against your data, keeps the simplest one that fits, and tests it
          on rows it never saw. You get maths you can read, not a black box.
        </p>
        <Install />
        <p className="fine">Symbolic regression in Python. Open source, and it runs on your computer.</p>
      </div>
      <div className="dock">
        <div className={`learn ${testing ? 'testing' : ''}`}>
          <div className="learn-main">
            <p className="learn-title">
              {testing ? `Test on ${unseen} unseen points` : `Candidate ${shown + 1} of ${wave.steps.length}`}
            </p>
            <Tex id={`wave${shown}`} />
            <p className="learn-note">
              {testing
                ? 'The search never touched these. The formula still fits.'
                : NOTES[shown]}
            </p>
          </div>
          <div className="learn-side">
            <span>Error left</span>
            <span className="meter">
              <i style={{ transform: `scaleX(${left(error)})` }} />
            </span>
            <strong>{error >= 1 ? '100%' : `${(error * 100).toPrecision(2)}%`}</strong>
          </div>
          <div className="learn-steps" role="group" aria-label="Steps of the recorded search">
            {[...wave.steps.map((_, i) => `Candidate ${i + 1}`), 'Test on unseen points'].map((label, i) => (
              <button
                key={label}
                type="button"
                aria-label={label}
                aria-pressed={i === step}
                className={i < step ? 'done' : ''}
                onClick={() => {
                  clearTimeout(timer.current)
                  show(i)
                }}
              />
            ))}
          </div>
        </div>
      </div>
    </header>
  )
}
