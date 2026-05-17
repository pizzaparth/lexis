import '@fontsource-variable/figtree/index.css'
import '@fontsource-variable/gabarito/index.css'
import 'katex/dist/katex.min.css'
import 'lenis/dist/lenis.css'
import './style.css'
import { StrictMode } from 'react'
import { createRoot, hydrateRoot } from 'react-dom/client'
import { App } from './App'

const root = document.getElementById('root')
if (root) {
  const app = (
    <StrictMode>
      <App />
    </StrictMode>
  )
  if (root.firstElementChild) hydrateRoot(root, app)
  else createRoot(root).render(app)
}
