import katex from 'katex'
import { memo } from 'react'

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
