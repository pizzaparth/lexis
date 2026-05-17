/** A surface that bends to fit points, following the candidates of one recorded search. */
import {
  BufferAttribute,
  BufferGeometry,
  Color,
  CylinderGeometry,
  DirectionalLight,
  DoubleSide,
  HemisphereLight,
  InstancedMesh,
  LineBasicMaterial,
  LineSegments,
  Mesh,
  MeshBasicMaterial,
  MeshPhysicalMaterial,
  Object3D,
  PCFShadowMap,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  Scene,
  ShadowMaterial,
  SphereGeometry,
  WebGLRenderer,
} from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'

const COLUMNS = 61
const ROWS = 31
const WIDTH = 7
const DEPTH = 4.7
const TALL = 0.72
const FLOOR = -2.05
const LIMIT = 2.25
const GRADIENT = ['#2743d8', '#5b78ff', '#a895f7', '#ff9fb4', '#ff8a5e'].map((c) => new Color(c))

export interface SurfaceData {
  points: { x: number[]; t: number[]; y: number[] }
  role: string[]
  steps: { surface: number[] }[]
}

export interface SurfaceScene {
  /** Show candidate `step`. The step after the last candidate drops in the unseen points. */
  show: (step: number) => void
  dispose: () => void
}

const clamp = (v: number, low = 0, high = 1) => Math.min(high, Math.max(low, v))
const settle = (t: number) => (t >= 1 ? 1 : 1 - Math.exp(-5.5 * t) * Math.cos(8 * t))
const bounce = (t: number) => {
  if (t < 0.45) return 1 - (t / 0.45) ** 2
  if (t < 0.8) return 0.13 * (1 - ((t - 0.625) / 0.175) ** 2)
  return t < 1 ? 0.03 * (1 - ((t - 0.9) / 0.1) ** 2) : 0
}

export function createSurface(options: {
  canvas: HTMLCanvasElement
  data: SurfaceData
  still: boolean
  onReady: () => void
}): SurfaceScene {
  const { canvas, data, still, onReady } = options
  const box = canvas.parentElement as HTMLElement
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' })
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = PCFShadowMap
  const scene = new Scene()
  const studio = new PMREMGenerator(renderer)
  const room = studio.fromScene(new RoomEnvironment(), 0.05)
  scene.environment = room.texture
  scene.environmentIntensity = 0.35
  scene.add(new HemisphereLight('#ffffff', '#93a5ff', 1.3))
  const lamp = new DirectionalLight('#fff1dc', 2.3)
  lamp.position.set(-5, 10, 5)
  lamp.castShadow = true
  lamp.shadow.mapSize.set(2048, 2048)
  Object.assign(lamp.shadow.camera, { left: -7, right: 7, top: 7, bottom: -7, near: 1, far: 26 })
  lamp.shadow.radius = 8
  lamp.shadow.bias = -0.0008
  lamp.shadow.normalBias = 0.03
  scene.add(lamp)
  const table = new Mesh(new PlaneGeometry(40, 40), new ShadowMaterial({ color: '#3a4fb0', opacity: 0.22 }))
  table.rotation.x = -Math.PI / 2
  table.position.y = FLOOR
  table.receiveShadow = true
  scene.add(table)

  const lines = (points: number[], colour: string, opacity: number) => {
    const geometry = new BufferGeometry()
    geometry.setAttribute('position', new BufferAttribute(new Float32Array(points), 3))
    const out = new LineSegments(geometry, new LineBasicMaterial({ color: colour, transparent: true, opacity }))
    out.frustumCulled = false
    scene.add(out)
    return out
  }
  const floor: number[] = []
  for (let i = 0; i <= 12; i++) {
    const x = (i / 12 - 0.5) * WIDTH
    floor.push(x, FLOOR + 0.01, -DEPTH / 2, x, FLOOR + 0.01, DEPTH / 2)
  }
  for (let i = 0; i <= 8; i++) {
    const z = (i / 8 - 0.5) * DEPTH
    floor.push(-WIDTH / 2, FLOOR + 0.01, z, WIDTH / 2, FLOOR + 0.01, z)
  }
  lines(floor, '#ffffff', 0.75)

  // The surface
  const count = COLUMNS * ROWS
  const place = new Float32Array(count * 3)
  const paint = new Float32Array(count * 3)
  const index: number[] = []
  for (let r = 0; r < ROWS; r++)
    for (let c = 0; c < COLUMNS; c++) {
      const i = r * COLUMNS + c
      place[i * 3] = (c / (COLUMNS - 1) - 0.5) * WIDTH
      place[i * 3 + 2] = (r / (ROWS - 1) - 0.5) * DEPTH
      if (r < ROWS - 1 && c < COLUMNS - 1) index.push(i, i + COLUMNS, i + 1, i + 1, i + COLUMNS, i + COLUMNS + 1)
    }
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(place, 3))
  geometry.setAttribute('color', new BufferAttribute(paint, 3))
  geometry.setIndex(index)
  const sheet = new Mesh(
    geometry,
    new MeshPhysicalMaterial({
      vertexColors: true,
      side: DoubleSide,
      roughness: 0.42,
      clearcoat: 0.5,
      clearcoatRoughness: 0.35,
      transparent: true,
      opacity: 0.93,
    }),
  )
  sheet.castShadow = true
  sheet.receiveShadow = true
  sheet.frustumCulled = false
  scene.add(sheet)
  const meshLines: [number, number][] = []
  for (let r = 0; r < ROWS; r += 3) for (let c = 0; c < COLUMNS - 1; c++) meshLines.push([r * COLUMNS + c, r * COLUMNS + c + 1])
  for (let c = 0; c < COLUMNS; c += 4) for (let r = 0; r < ROWS - 1; r++) meshLines.push([r * COLUMNS + c, (r + 1) * COLUMNS + c])
  const net = lines(new Array(meshLines.length * 6).fill(0), '#ffffff', 0.42)
  const netPlace = net.geometry.getAttribute('position') as BufferAttribute

  // The points, and a stick from each one to the surface that shows its error
  const n = data.role.length
  const ball = new SphereGeometry(1, 24, 18)
  const seen = data.role.map((r, i) => ({ r, i })).filter(({ r }) => r !== 'test').map(({ i }) => i)
  const unseen = data.role.map((r, i) => ({ r, i })).filter(({ r }) => r === 'test').map(({ i }) => i)
  const clay = (colour: string) => new MeshPhysicalMaterial({ color: colour, roughness: 0.4, clearcoat: 0.5, clearcoatRoughness: 0.3 })
  const known = new InstancedMesh(ball, clay('#ff6a48'), seen.length)
  const fresh = new InstancedMesh(ball, clay('#ffb70f'), unseen.length)
  const sticks = new InstancedMesh(new CylinderGeometry(0.014, 0.014, 1, 6), new MeshBasicMaterial({ color: '#1b2350' }), n)
  for (const m of [known, fresh, sticks]) {
    m.frustumCulled = false
    m.castShadow = m !== sticks
    scene.add(m)
  }
  const spot = data.points.x.map((x, i) => ({
    x: (x / 6 - 0.5) * WIDTH,
    y: (data.points.y[i] ?? 0) * TALL,
    z: ((data.points.t[i] ?? 0) / 4 - 0.5) * DEPTH,
    order: ((i * 7919) % 101) / 101,
  }))

  const fields = data.steps.map((s) => s.surface.map((v) => clamp(v, -LIMIT, LIMIT) * TALL))
  const last = fields.length - 1
  const heights = Float32Array.from(fields[still ? last : 0] ?? [])
  let before = Float32Array.from(heights)
  let goal = fields[still ? last : 0] ?? []
  let bend = 1
  let testing = still
  let drop = still ? 1 : 0
  const colour = new Color()

  const shape = (t: number) => {
    const normals = bend < 1 || t < 0
    for (let i = 0; i < count; i++) {
      const c = i % COLUMNS
      const r = Math.floor(i / COLUMNS)
      // The change runs across the surface like a ripple.
      const local = clamp((bend * 1.7 - (c / COLUMNS) * 0.45 - (r / ROWS) * 0.25))
      const h = (before[i] ?? 0) + ((goal[i] ?? 0) - (before[i] ?? 0)) * settle(local)
      heights[i] = h
      place[i * 3 + 1] = h
      const level = clamp((h / TALL + 2) / 4) * (GRADIENT.length - 1)
      const k = Math.min(GRADIENT.length - 2, Math.floor(level))
      colour.copy(GRADIENT[k] as Color).lerp(GRADIENT[k + 1] as Color, level - k)
      paint.set([colour.r, colour.g, colour.b], i * 3)
    }
    if (!normals) return
    geometry.getAttribute('position').needsUpdate = true
    geometry.getAttribute('color').needsUpdate = true
    geometry.computeVertexNormals()
    meshLines.forEach(([a, b], i) => {
      netPlace.setXYZ(i * 2, place[a * 3] ?? 0, (place[a * 3 + 1] ?? 0) + 0.012, place[a * 3 + 2] ?? 0)
      netPlace.setXYZ(i * 2 + 1, place[b * 3] ?? 0, (place[b * 3 + 1] ?? 0) + 0.012, place[b * 3 + 2] ?? 0)
    })
    netPlace.needsUpdate = true
  }
  const under = (x: number, z: number) => {
    const c = clamp(x / WIDTH + 0.5, 0, 0.9999) * (COLUMNS - 1)
    const r = clamp(z / DEPTH + 0.5, 0, 0.9999) * (ROWS - 1)
    const [i, j] = [Math.floor(c), Math.floor(r)]
    const at = (a: number, b: number) => heights[b * COLUMNS + a] ?? 0
    const [u, v] = [c - i, r - j]
    return (at(i, j) * (1 - u) + at(i + 1, j) * u) * (1 - v) + (at(i, j + 1) * (1 - u) + at(i + 1, j + 1) * u) * v
  }
  const dummy = new Object3D()
  const setPoints = () => {
    const put = (mesh: InstancedMesh, slot: number, i: number, y: number, size: number) => {
      const p = spot[i]
      if (!p) return
      dummy.position.set(p.x, y, p.z)
      dummy.scale.setScalar(Math.max(size, 0.0001))
      dummy.updateMatrix()
      mesh.setMatrixAt(slot, dummy.matrix)
      const gap = y - under(p.x, p.z)
      dummy.position.y = y - gap / 2
      const drawn = size > 0.01 && (mesh === known || drop >= 1) && Math.abs(gap) > 0.05
      dummy.scale.set(drawn ? 1 : 0.0001, drawn ? Math.abs(gap) : 0.0001, drawn ? 1 : 0.0001)
      dummy.updateMatrix()
      sticks.setMatrixAt(i, dummy.matrix)
    }
    seen.forEach((i, slot) => put(known, slot, i, spot[i]?.y ?? 0, 0.082))
    unseen.forEach((i, slot) => {
      const p = spot[i]
      if (!p) return
      const t = clamp(drop * 1.7 - p.order * 0.7)
      put(fresh, slot, i, p.y + bounce(t) * 3.4, t > 0 ? 0.115 * clamp(t * 8) : 0)
    })
    for (const m of [known, fresh, sticks]) m.instanceMatrix.needsUpdate = true
  }

  const camera = new PerspectiveCamera(28, 1, 0.1, 100)
  let turn = 0
  let wanted = 0
  let clock = 0
  let leave = 0
  const aim = () => {
    const away = still || box.clientWidth <= 900 ? 0 : clamp(window.scrollY / Math.max(1, box.clientHeight))
    leave += (away - leave) * 0.16
    const angle = 0.42 + leave * 0.95 + turn + (still ? 0 : Math.sin(clock * 0.25) * 0.13)
    const wide = box.clientWidth > 900
    const range = Math.max(wide ? 14.8 : 14, (wide ? 14.6 : 9.6) / camera.aspect + (wide ? 6.6 : 3.5))
    camera.position.set(Math.sin(angle) * range * 0.86, range * (0.5 + leave * 0.42), Math.cos(angle) * range * 0.86)
    camera.lookAt(0, -0.35, 0)
  }
  const resize = () => {
    const [w, h] = [box.clientWidth, box.clientHeight]
    if (!w) return
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    // On wide screens the text is on the left, so the scene sits to the right.
    if (w > 900) camera.setViewOffset(w, h, -w * 0.235, h * 0.045, w, h)
    else camera.clearViewOffset()
    camera.updateProjectionMatrix()
    if (still && ready) draw(0)
  }

  let frame = 0
  let stamp = 0
  let visible = true
  let ready = false
  let gone = false
  function draw(delta: number) {
    clock += delta
    turn += (wanted - turn) * Math.min(1, delta * 6 + (still ? 1 : 0))
    if (bend < 1) {
      bend = clamp(bend + delta / 1.7)
      shape(0)
      setPoints()
    }
    const to = testing ? 1 : 0
    if (drop !== to) {
      drop = testing ? clamp(drop + delta / 2.1) : clamp(drop - delta * 4)
      setPoints()
    }
    aim()
    renderer.render(scene, camera)
  }
  const loop = (time: number) => {
    frame = 0
    const delta = Math.min(0.05, (time - (stamp || time)) / 1000)
    stamp = time
    draw(delta)
    if (visible && !still) frame = requestAnimationFrame(loop)
  }
  const wake = () => {
    if (frame || !ready) return
    stamp = 0
    frame = requestAnimationFrame(loop)
  }
  shape(-1)
  setPoints()

  let held: { x: number; turn: number } | null = null
  const down = (e: PointerEvent) => {
    held = { x: e.clientX, turn: wanted }
    box.classList.add('held')
  }
  const move = (e: PointerEvent) => {
    if (!held) return
    wanted = held.turn - (e.clientX - held.x) * 0.006
    if (still) wake()
  }
  const up = () => {
    held = null
    box.classList.remove('held')
  }
  box.addEventListener('pointerdown', down)
  window.addEventListener('pointermove', move)
  window.addEventListener('pointerup', up)
  window.addEventListener('pointercancel', up)
  const sizes = new ResizeObserver(resize)
  sizes.observe(box)
  const sight = new IntersectionObserver(([entry]) => {
    visible = entry?.isIntersecting ?? true
    if (visible) wake()
  })
  sight.observe(box)
  resize()
  aim()
  void renderer.compileAsync(scene, camera).then(() => {
    if (gone) return
    ready = true
    onReady()
    wake()
  })

  return {
    show: (step) => {
      testing = step > last
      const next = fields[Math.min(step, last)] ?? []
      if (next !== goal) {
        before = Float32Array.from(heights)
        goal = next
        bend = still ? 1 : 0
      }
      if (still) {
        drop = testing ? 1 : 0
        shape(-1)
        setPoints()
        wake()
      }
    },
    dispose: () => {
      gone = true
      cancelAnimationFrame(frame)
      sizes.disconnect()
      sight.disconnect()
      box.removeEventListener('pointerdown', down)
      window.removeEventListener('pointermove', move)
      window.removeEventListener('pointerup', up)
      window.removeEventListener('pointercancel', up)
      scene.traverse((o) => {
        if (o instanceof Mesh || o instanceof LineSegments) {
          o.geometry.dispose()
          o.material.dispose()
        }
      })
      room.dispose()
      studio.dispose()
      renderer.dispose()
    },
  }
}
