import { type DragEvent, useEffect, useState } from 'react'
import { Art } from './Art'
import { api, type Experiment, type Sample, type Table } from './api'
import { go } from './route'

type Use = 'target' | 'input' | 'ignore'
const OPERATORS = ['+', '-', '*', '/', 'pow', 'sqrt', 'exp', 'log', 'sin', 'cos', 'tanh']
const BUDGETS: [number, string][] = [
  [10, '10 seconds'],
  [30, '30 seconds'],
  [120, '2 minutes'],
  [600, '10 minutes'],
]

export function NewRun() {
  const [samples, setSamples] = useState<Sample[]>([])
  const [table, setTable] = useState<Table | null>(null)
  const [busy, setBusy] = useState(false)
  const [over, setOver] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.samples().then(setSamples, (e: Error) => setError(e.message))
  }, [])

  const load = async (request: Promise<Table>) => {
    setBusy(true)
    setError('')
    try {
      setTable(await request)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }
  const drop = (event: DragEvent) => {
    event.preventDefault()
    setOver(false)
    const file = event.dataTransfer.files[0]
    if (file) void load(api.upload(file))
  }

  if (table) return <Setup key={table.file} table={table} onBack={() => setTable(null)} />
  return (
    <section className="page start">
      <h1>What do you want to explain?</h1>
      <p className="lead">
        Bring a table with one column per quantity and one row per measurement. Lexis looks for a short equation
        behind it. Your file stays on this computer.
      </p>
      {error && <p className="problem" role="alert">{error}</p>}
      <label
        className={`drop ${over ? 'over' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
      >
        <input
          type="file"
          accept=".csv,.tsv,.tab,text/csv"
          disabled={busy}
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) void load(api.upload(file))
            e.target.value = ''
          }}
        />
        <span className="drop-art" aria-hidden="true">
          <svg viewBox="0 0 96 72">
            <rect x="8" y="14" width="56" height="52" rx="12" className="sheet back" />
            <rect x="22" y="6" width="56" height="58" rx="12" className="sheet" />
            {[20, 32, 44].map((y, r) => [34, 50, 66].map((x, c) => (
              <circle key={`${x} ${y}`} cx={x} cy={y} r="4.5" className={c === 2 ? 'sun' : r === 1 ? 'lilac' : 'coral'} />
            )))}
          </svg>
        </span>
        <strong>{busy ? 'Reading the file' : 'Drop a CSV file here'}</strong>
        <span>or click to choose one. Headers such as “mass [kg]” set the units.</span>
      </label>
      {['Real data', 'Generated'].map((group) => (
        <div key={group}>
          <h2>{group === 'Real data' ? 'Try it on real data' : 'Or see if it finds a law we already know'}</h2>
          <ul className={`samples ${group === 'Real data' ? 'wide' : ''}`}>
            {samples
              .filter((s) => s.group === group)
              .map((s) => (
                <li key={s.name}>
                  <button type="button" disabled={busy} onClick={() => void load(api.sample(s.name))}>
                    <Art name={s.name} />
                    <strong>{s.title}</strong>
                    <span>{s.about}</span>
                  </button>
                </li>
              ))}
          </ul>
        </div>
      ))}
    </section>
  )
}

function Setup({ table, onBack }: { table: Table; onBack: () => void }) {
  const hint = table.suggested ?? {}
  const numeric = table.columns.filter((c) => c.numeric)
  const hintTarget = hint.data?.target as string | undefined
  const hintInputs = hint.data?.inputs as string[] | null | undefined
  const hintTime = hint.ode?.time as string | undefined
  const lastNumeric = numeric.at(-1)?.name

  const [name, setName] = useState(hint.name ?? table.name.replaceAll('_', ' '))
  const [kind, setKind] = useState<'static' | 'ode'>(hint.kind ?? 'static')
  const [uses, setUses] = useState<Record<string, Use>>(() =>
    Object.fromEntries(
      table.columns.map((c) => {
        const target = hintTarget ?? (kind === 'ode' ? (hintTime ?? numeric[0]?.name) : lastNumeric)
        if (c.name === target) return [c.name, 'target']
        if (!c.numeric || (hintInputs && !hintInputs.includes(c.name))) return [c.name, 'ignore']
        return [c.name, 'input']
      }),
    ),
  )
  const [units, setUnits] = useState<Record<string, string>>(() =>
    Object.fromEntries(table.columns.map((c) => [c.name, c.unit])),
  )
  const [operators, setOperators] = useState<string[]>(
    (hint.search?.operators as string[] | undefined) ?? OPERATORS.filter((o) => o !== 'tanh'),
  )
  const [budget, setBudget] = useState((hint.search?.time_limit_s as number | undefined) ?? 30)
  const [split, setSplit] = useState((hint.data?.split as string | undefined) ?? 'random')
  const [strict, setStrict] = useState(false)
  const [positive, setPositive] = useState(false)
  const [seed, setSeed] = useState(hint.seed ?? 0)
  const [degree, setDegree] = useState((hint.sparse?.degree as number | undefined) ?? 2)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')

  const ode = kind === 'ode'
  const target = table.columns.find((c) => uses[c.name] === 'target')?.name
  const inputs = table.columns.filter((c) => uses[c.name] === 'input').map((c) => c.name)
  const used = target ? [...inputs, target] : inputs
  const withUnits = used.length > 0 && used.every((c) => units[c]?.trim())
  const someUnits = used.some((c) => units[c]?.trim())

  const choose = (column: string, use: Use) =>
    setUses((now) => {
      const next = { ...now, [column]: use }
      if (use === 'target')
        for (const other in next) if (other !== column && next[other] === 'target') next[other] = 'input'
      return next
    })

  const start = async () => {
    if (!target) return setError(ode ? 'Choose the time column.' : 'Choose the column to explain.')
    if (!inputs.length) return setError(ode ? 'Choose at least one state.' : 'Choose at least one input.')
    setStarting(true)
    setError('')
    const unitMode = withUnits ? (strict ? 'strict' : 'infer') : 'off'
    const common = {
      name,
      seed,
      unit_mode: unitMode,
      units: Object.fromEntries(used.filter((c) => units[c]?.trim()).map((c) => [c, units[c] ?? ''])),
    } as const
    const experiment: Experiment = ode
      ? {
          ...common,
          kind: 'ode',
          methods: ['sparse'],
          data: { source: hint.data?.source ?? '', licence: hint.data?.licence ?? '' },
          sparse: { ...hint.sparse, degree },
          ode: { time: target, states: inputs },
        }
      : {
          ...common,
          kind: 'static',
          data: { ...hint.data, target, inputs, split },
          search: { ...hint.search, operators, time_limit_s: budget },
          constraints: { positive },
        }
    try {
      const { id } = await api.start(table.file, experiment)
      go(`/run/${id}`)
    } catch (e) {
      setError((e as Error).message)
      setStarting(false)
    }
  }

  return (
    <section className="page">
      <button type="button" className="quiet" onClick={onBack}>
        Back to all data
      </button>
      <h1>{ode ? 'Find how it changes over time' : 'Say what to explain'}</h1>
      <fieldset className="switch">
        <legend className="sr">Kind of equation</legend>
        {(['static', 'ode'] as const).map((k) => (
          <label key={k} className={kind === k ? 'on' : ''}>
            <input type="radio" name="kind" checked={kind === k} onChange={() => setKind(k)} />
            {k === 'static' ? 'One equation' : 'Equations over time'}
          </label>
        ))}
      </fieldset>
      <div className="setup">
        <div className="card">
          <div className="scroll">
          <table className="columns">
            <thead>
              <tr>
                <th>Column</th>
                <th>Use as</th>
                <th>Unit</th>
                <th colSpan={4}>First rows</th>
              </tr>
            </thead>
            <tbody>
              {table.columns.map((c, i) => (
                <tr key={c.name} className={uses[c.name]}>
                  <th scope="row">{c.name}</th>
                  <td>
                    <select
                      aria-label={`Use ${c.name} as`}
                      value={uses[c.name]}
                      disabled={!c.numeric}
                      onChange={(e) => choose(c.name, e.target.value as Use)}
                    >
                      <option value="target">{ode ? 'Time' : 'Explain this'}</option>
                      <option value="input">{ode ? 'State' : 'Input'}</option>
                      <option value="ignore">Ignore</option>
                    </select>
                  </td>
                  <td>
                    <input
                      className="unit"
                      aria-label={`Unit of ${c.name}`}
                      placeholder="none"
                      disabled={!c.numeric || uses[c.name] === 'ignore'}
                      value={units[c.name] ?? ''}
                      onChange={(e) => setUnits({ ...units, [c.name]: e.target.value })}
                    />
                  </td>
                  {table.preview.slice(0, 4).map((row, r) => (
                    <td key={r} className="value">
                      {typeof row[i] === 'number' ? Number(row[i].toPrecision(5)) : (row[i] ?? 'missing')}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          </div>
          <p className="hint">
            {table.rows} rows.{' '}
            {withUnits
              ? 'Every column in use has a unit, so equations with inconsistent units are rejected.'
              : someUnits
                ? 'Give every column in use a unit to turn on the unit check. Use 1 for pure numbers.'
                : 'Add units to every column in use to reject equations that make no physical sense.'}
          </p>
        </div>
        <form
          className="options card"
          onSubmit={(e) => {
            e.preventDefault()
            void start()
          }}
        >
          <label>
            Name
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          {ode ? (
            <label>
              Highest power of each term
              <select value={degree} onChange={(e) => setDegree(Number(e.target.value))}>
                {[1, 2, 3, 4].map((d) => (
                  <option key={d}>{d}</option>
                ))}
              </select>
            </label>
          ) : (
            <>
              <label>
                Search time
                <select value={budget} onChange={(e) => setBudget(Number(e.target.value))}>
                  {(BUDGETS.some(([s]) => s === budget) ? BUDGETS : [[budget, `${budget} seconds`] as const, ...BUDGETS]).map(
                    ([s, label]) => (
                      <option key={s} value={s}>
                        {label}
                      </option>
                    ),
                  )}
                </select>
              </label>
              <label>
                Test on
                <select
                  value={split}
                  disabled={split === 'manual'}
                  onChange={(e) => setSplit(e.target.value)}
                >
                  {split === 'manual' && <option value="manual">Rows marked in the file</option>}
                  <option value="random">Random rows</option>
                  <option value="extrapolate">Rows at the edge of the data</option>
                  <option value="time">The last rows</option>
                </select>
              </label>
            </>
          )}
          <details>
            <summary>More options</summary>
            {!ode && (
              <fieldset className="operators">
                <legend>Allowed operations</legend>
                {OPERATORS.map((o) => (
                  <label key={o} className={operators.includes(o) ? 'on' : ''}>
                    <input
                      type="checkbox"
                      checked={operators.includes(o)}
                      onChange={(e) =>
                        setOperators(e.target.checked ? [...operators, o] : operators.filter((x) => x !== o))
                      }
                    />
                    {o}
                  </label>
                ))}
              </fieldset>
            )}
            {!ode && (
              <label className="tick-row">
                <input type="checkbox" checked={positive} onChange={(e) => setPositive(e.target.checked)} />
                {target ?? 'The target'} is always positive
              </label>
            )}
            <label className="tick-row">
              <input
                type="checkbox"
                checked={strict}
                disabled={!withUnits}
                onChange={(e) => setStrict(e.target.checked)}
              />
              Fitted constants have no units
            </label>
            <label>
              Random seed
              <input type="number" min={0} step={1} value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
            </label>
          </details>
          {error && <p className="problem" role="alert">{error}</p>}
          <button type="submit" className="primary" disabled={starting}>
            {starting ? 'Starting' : 'Start the search'}
          </button>
        </form>
      </div>
    </section>
  )
}
