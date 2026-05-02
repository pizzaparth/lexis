import '@fontsource-variable/figtree/index.css'
import '@fontsource-variable/gabarito/index.css'
import 'katex/dist/katex.min.css'
import './style.css'
import { StrictMode, useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, type RunBrief } from './api'
import { Compare, when } from './Compare'
import { Logo } from './Logo'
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
          <Logo />
          Lexis
        </a>
        <a className="button primary" href="#/" aria-current={!page ? 'page' : undefined}>
          <svg className="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M8 3v10M3 8h10" /></svg>
          New run
        </a>
        <a className="link" href="#/compare" aria-current={page === 'compare' ? 'page' : undefined}>
          <svg className="icon" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 3h4v10H3zM9.5 3h4v10h-4z" /></svg>
          Compare runs
        </a>
        <h2>History</h2>
        {offline && <p className="problem">{offline}</p>}
        {!runs.length && !offline && <p className="hint">Your runs will be listed here.</p>}
        <ul>
          {runs.map((r) => (
            <li key={r.id}>
              <a href={`#/run/${r.id}`} aria-current={rest[0] === r.id && page === 'run' ? 'page' : undefined}>
                <Mark state={r.verdict ?? r.status} />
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

const MARKS: Record<string, string> = {
  supported: 'M4.5 8.3l2.4 2.4 4.6-5',
  tentative: 'M4.5 8.6q1.7-2 3.5-.6t3.5-.6',
  unsupported: 'M5.3 5.3l5.4 5.4M10.7 5.3l-5.4 5.4',
  failed: 'M8 4.5v4.2M8 11.3v.1',
}

function Mark({ state }: { state: string }) {
  return (
    <svg className={`mark ${state}`} viewBox="0 0 16 16" aria-hidden="true">
      <circle cx="8" cy="8" r="8" />
      <path d={MARKS[state] ?? 'M5 8h6'} />
    </svg>
  )
}

const root = document.getElementById('root')
if (root)
  createRoot(root).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
