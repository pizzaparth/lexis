// Put the rendered page into index.html, so that it shows before any script has loaded.
import { readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { render } from '../.ssr/server.js'

const file = new URL('../dist/index.html', import.meta.url)
const font = readdirSync(new URL('../dist/assets/', import.meta.url)).find((f) => f.startsWith('gabarito-latin-wght'))
if (!font) throw new Error('the headline font is missing from the build')
const preload = `<link rel="preload" href="/assets/${font}" as="font" type="font/woff2" crossorigin />`
const page = readFileSync(file, 'utf8')
  .replace('<!--app-->', () => render())
  .replace('</head>', () => `  ${preload}\n  </head>`)
writeFileSync(file, page)
rmSync(new URL('../.ssr', import.meta.url), { recursive: true })
console.log(`Prerendered index.html, ${Math.round(page.length / 1024)} kB`)
