import '@fontsource-variable/archivo/wdth.css'
import 'katex/dist/katex.min.css'
import './style.css'
import { StrictMode, useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, type RunBrief } from './api'
import { Compare, when } from './Compare'
import { NewRun } from './NewRun'
import { RunView } from './RunView'
import { useRoute } from './route'

function App() {
  const route = useRoute()
  const [runs, setRuns] = useState<RunBrief[]>([])
  const [offline, setOffline] = useState('')
  const refresh = useCallback(() => {
    api.runs().then(
      (list) => {
        setRuns(list)
        setOffline('')
      },
      (e: Error) => setOffline(e.message),
    )
  }, [])
  useEffect(refresh, [refresh, route])

  const [, page, ...rest] = route.split('/')
  return (
    <div className="shell">
      <nav aria-label="Runs">
        <a className="brand" href="#/">
          <svg viewBox="0 0 32 32" aria-hidden="true">
            <ellipse cx="16" cy="16" rx="13" ry="8.5" transform="rotate(-24 16 16)" />
            <circle cx="21.6" cy="13.4" r="3.4" />
          </svg>
          Lexis
        </a>
        <a className="button primary" href="#/" aria-current={!page ? 'page' : undefined}>
          New run
        </a>
        <a className="link" href="#/compare" aria-current={page === 'compare' ? 'page' : undefined}>
          Compare runs
        </a>
        <h2>History</h2>
        {offline && <p className="problem">{offline}</p>}
        {!runs.length && !offline && <p className="hint">Your runs will be listed here.</p>}
        <ul>
          {runs.map((r) => (
            <li key={r.id}>
              <a href={`#/run/${r.id}`} aria-current={rest[0] === r.id && page === 'run' ? 'page' : undefined}>
                <i className={`mark ${r.verdict ?? r.status}`} />
                <span>
                  {r.name}
                  <small>
                    {when(r.id)}, {r.verdict ?? r.status}
                  </small>
                </span>
              </a>
            </li>
          ))}
        </ul>
      </nav>
      <main>
        {page === 'run' && rest[0] ? (
          <RunView key={rest[0]} id={rest[0]} onChange={refresh} />
        ) : page === 'compare' ? (
          <Compare ids={rest} runs={runs} />
        ) : (
          <NewRun />
        )}
      </main>
    </div>
  )
}

const root = document.getElementById('root')
if (root)
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
