// Render every formula to HTML before the build, so that the page needs no maths library.
import { readFileSync, writeFileSync } from 'node:fs'
import katex from 'katex'

const read = (name) => JSON.parse(readFileSync(new URL(`../src/data/${name}.json`, import.meta.url)))
const formulas = JSON.parse(readFileSync(new URL('../src/formulas.json', import.meta.url)))

const name = (text) => (text.length === 1 ? text : `\\mathrm{${text}}`)
const rate = (state, time) => `\\frac{d${name(state)}}{d${name(time)}}`

const kepler = read('kepler')
const noise = read('noise')
const out = { ...formulas }
kepler.candidates.forEach((c, i) => {
  out[`kepler${i}`] = c.latex.replaceAll('\\mathrm{distance}', 'a')
})
read('wave').steps.forEach((s, i) => (out[`wave${i}`] = `y = ${s.latex.replaceAll('\\frac', '\\dfrac')}`))
out.keplerLaw = `P = ${out.kepler2}`
out.noise = `y = ${noise.candidate.latex}`
read('lynx').equations.forEach((e) => (out[`lynx_${e.state}`] = `${rate(e.state, 't')} = ${e.latex}`))
read('lorenz').equations.forEach((e) => (out[`lorenz_${e.state}`] = `${rate(e.state, 't')} = ${e.latex}`))

const html = Object.fromEntries(
  Object.entries(out).map(([key, tex]) => [key, katex.renderToString(tex, { throwOnError: true })]),
)
writeFileSync(new URL('../src/data/tex.json', import.meta.url), `${JSON.stringify(html, null, 1)}\n`)
console.log(`Rendered ${Object.keys(html).length} formulas`)
