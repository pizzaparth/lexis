export type Verdict = 'supported' | 'tentative' | 'unsupported'
export type Status = 'running' | 'done' | 'failed' | 'cancelled' | 'interrupted'
export type Role = 'train' | 'validation' | 'test'

export interface Column {
  name: string
  unit: string
  numeric: boolean
  missing: number
}

export interface Table {
  file: string
  name: string
  rows: number
  columns: Column[]
  preview: (string | number | null)[][]
  suggested?: Experiment
}

export interface Sample {
  name: string
  title: string
  about: string
  group: string
}

/** A partial experiment. The server fills in the defaults. */
export interface Experiment {
  name?: string
  kind?: 'static' | 'ode'
  methods?: string[]
  seed?: number
  unit_mode?: 'off' | 'infer' | 'strict'
  units?: Record<string, string>
  data?: Record<string, unknown>
  search?: Record<string, unknown>
  sparse?: Record<string, unknown>
  ode?: Record<string, unknown>
  constraints?: Record<string, unknown>
  validate?: Record<string, unknown>
}

export interface RunBrief {
  id: string
  name: string
  kind: 'static' | 'ode'
  status: Status
  verdict: Verdict | null
  equations: { name: string; latex: string }[]
}

export interface Check {
  name: string
  passed: boolean | null
  critical: boolean
  detail: string
}

export interface Candidate {
  text: string
  short: string
  latex: string
  complexity: number
  method: string
  validation_error: number | null
  test: { rmse: number; r2: number | null } | null
  constants: { value: number; low: number | null; high: number | null; unit: string }[]
  checks: Check[]
  verdict: Verdict
  chosen: boolean
  predicted: number[] | null
}

export interface StaticResult {
  kind: 'static'
  target: string
  inputs: string[]
  units: Record<string, string>
  rows: { total: number; train: number; validation: number; test: number }
  cleaning: string
  search: { epochs: number; elapsed_s: number; evaluated: number; stopped_by: string }
  candidates: Candidate[]
  points: { role: Role[]; x: Record<string, number[]>; y: number[] }
  notes: string[]
}

export interface Path {
  t: number[]
  states: Record<string, number[]>
}

export interface OdeResult {
  kind: 'ode'
  time: string
  states: string[]
  equations: {
    state: string
    latex: string
    short: string
    terms: { text: string; latex: string; value: number; low: number; high: number; inclusion: number }[]
  }[]
  observed: Path
  fitted: Path
  predicted: Path
  split_time: number
  checks: Check[]
  verdict: Verdict
  notes: string[]
}

export interface Run extends RunBrief {
  config: Experiment
  result: StaticResult | OdeResult | null
  error: string | null
}

export interface FrontRow {
  complexity: number
  error: number
  latex: string
}

export type RunEvent =
  | { type: 'start' }
  | { type: 'stage'; name: string }
  | { type: 'epoch'; state?: string; epoch: number; elapsed: number; evaluated: number; front: FrontRow[] }
  | { type: 'end'; status: Status; message?: string }

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, init)
  } catch {
    throw new Error('The Lexis server is not answering. Start it again with `lexis ui`.')
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : `The server answered ${response.status}.`)
  }
  return response.json()
}

const post = (body?: unknown): RequestInit =>
  body === undefined
    ? { method: 'POST' }
    : { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) }

export const api = {
  samples: () => call<Sample[]>('/samples'),
  sample: (name: string) => call<Table>(`/samples/${name}`, post()),
  upload: (file: File) => {
    const body = new FormData()
    body.append('file', file)
    return call<Table>('/files', { method: 'POST', body })
  },
  runs: () => call<RunBrief[]>('/runs'),
  run: (id: string) => call<Run>(`/runs/${id}`),
  start: (file: string, experiment: Experiment) =>
    call<{ id: string }>('/runs', post({ file, experiment })),
  cancel: (id: string) => call<{ status: Status }>(`/runs/${id}/cancel`, post()),
}
