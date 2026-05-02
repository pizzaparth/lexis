import katex from 'katex'
import { memo, useLayoutEffect, useRef } from 'react'

const name = (text: string) => {
  const [base = '', ...rest] = text.split('_')
  const head = base.length === 1 ? base : `\\mathrm{${base}}`
  return rest.length ? `${head}_{\\mathrm{${rest.join('\\,')}}}` : head
}

/** Left-hand side of an equation: a column name, or its time derivative. */
export const lhs = (target: string, time?: string) =>
  time ? `\\frac{d\\,${name(target)}}{d\\,${name(time)}}` : name(target)

export const Tex = memo(function Tex({ tex, display = false }: { tex: string; display?: boolean }) {
  const html = katex.renderToString(tex, { displayMode: display, throwOnError: false })
  return <span className="tex" dangerouslySetInnerHTML={{ __html: html }} />
})

/** Equations in large type that shrink until they fit, and scroll only if they are still too wide. */
export function Equation({ lines, className = '' }: { lines: string[]; className?: string }) {
  const box = useRef<HTMLDivElement>(null)
  const key = lines.join('\n')
  useLayoutEffect(() => {
    const element = box.current
    if (!element) return
    const fit = () => {
      element.style.setProperty('--fit', '1')
      const ratio = element.clientWidth / element.scrollWidth
      element.style.setProperty('--fit', String(Math.max(0.42, Math.min(1, ratio * 0.985))))
    }
    fit()
    // The maths fonts load late and are wider than the fallback.
    void document.fonts.ready.then(fit)
    const observer = new ResizeObserver(fit)
    observer.observe(element)
    return () => observer.disconnect()
  }, [key])
  return (
    <div className={`equation ${className}`} ref={box}>
      {lines.map((tex) => (
        <Tex key={tex} display tex={tex} />
      ))}
    </div>
  )
}
