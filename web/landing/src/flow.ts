/** Particles that move by the three equations Lexis recovered from the Lorenz data. */
import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  DynamicDrawUsage,
  LineBasicMaterial,
  LineSegments,
  PerspectiveCamera,
  Scene,
  WebGLRenderer,
} from 'three'

// The coefficients in the recorded run, as shown next to the picture.
const step = (x: number, y: number, z: number): [number, number, number] => [
  9.9801 * y - 9.984 * x,
  27.92 * x - 0.98398 * y - 0.99791 * x * z,
  1.0007 * x * y - 2.6666 * z,
]

const COUNT = 1500
const TRAIL = 22
const STOPS = [
  [0.2, 0.42, 1],
  [0.5, 0.4, 1],
  [1, 0.42, 0.55],
  [1, 0.5, 0.26],
] as const

export function createFlow(canvas: HTMLCanvasElement, still: boolean): () => void {
  const box = canvas.parentElement as HTMLElement
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true })
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio))
  const scene = new Scene()
  const camera = new PerspectiveCamera(32, 1, 1, 500)

  const heads = new Float32Array(COUNT * 3)
  const history = new Float32Array(COUNT * TRAIL * 3)
  const points = new Float32Array(COUNT * (TRAIL - 1) * 6)
  const colours = new Float32Array(points.length)
  const advance = (i: number, dt: number) => {
    const k = i * 3
    let [x = 0, y = 0, z = 0] = [heads[k], heads[k + 1], heads[k + 2]]
    const [a, b, c] = step(x, y, z)
    const [d, e, f] = step(x + (a * dt) / 2, y + (b * dt) / 2, z + (c * dt) / 2)
    x += d * dt
    y += e * dt
    z += f * dt
    heads[k] = x
    heads[k + 1] = y
    heads[k + 2] = z
  }
  for (let i = 0; i < COUNT; i++) {
    heads.set([Math.random() * 24 - 12, Math.random() * 24 - 12, 14 + Math.random() * 24], i * 3)
    for (let s = 0; s < 500 + (i % 90); s++) advance(i, 0.006)
  }

  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(points, 3).setUsage(DynamicDrawUsage))
  geometry.setAttribute('color', new BufferAttribute(colours, 3).setUsage(DynamicDrawUsage))
  const material = new LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.85, blending: AdditiveBlending, depthWrite: false })
  const lines = new LineSegments(geometry, material)
  lines.frustumCulled = false
  scene.add(lines)

  const move = (dt: number) => {
    for (let i = 0; i < COUNT; i++) {
      const row = i * TRAIL * 3
      history.copyWithin(row + 3, row, row + (TRAIL - 1) * 3)
      advance(i, dt)
      history.set([heads[i * 3] ?? 0, (heads[i * 3 + 2] ?? 0) - 25, heads[i * 3 + 1] ?? 0], row)
      const place = Math.min(2.999, Math.max(0, ((heads[i * 3] ?? 0) + 17) / 11.5))
      const low = STOPS[Math.floor(place)] ?? STOPS[0]
      const high = STOPS[Math.floor(place) + 1] ?? low
      const part = place % 1
      for (let s = 0; s < TRAIL - 1; s++) {
        const at = (i * (TRAIL - 1) + s) * 6
        for (let c = 0; c < 6; c++) points[at + c] = history[row + s * 3 + c] ?? 0
        const colour = [0, 1, 2].map((c) => (low[c] ?? 0) + ((high[c] ?? 0) - (low[c] ?? 0)) * part)
        for (let c = 0; c < 6; c++) {
          const fade = (1 - (s + (c > 2 ? 1 : 0)) / (TRAIL - 1)) ** 1.6
          colours[at + c] = (colour[c % 3] ?? 0) * fade * 0.75
        }
      }
    }
    for (const name of ['position', 'color']) (geometry.getAttribute(name) as BufferAttribute).needsUpdate = true
  }
  for (let s = 0; s < TRAIL; s++) move(0.008)

  let angle = 0
  let time = 0
  let pull = 0
  let frame = 0
  let last = 0
  let seen = false
  let passed = 0
  // The view turns a little as the section moves through the screen.
  const sway = () => {
    const area = box.getBoundingClientRect()
    const place = (area.top + area.height / 2) / window.innerHeight - 0.5
    passed += (Math.max(-1, Math.min(1, place)) - passed) * 0.1
    return -0.72 + passed * 0.75 + Math.sin(time * 0.22) * 0.3
  }
  const draw = () => {
    const view = angle + sway()
    camera.position.set(Math.sin(view) * 98, 4 + passed * 34, Math.cos(view) * 98)
    camera.lookAt(0, 0, 0)
    renderer.render(scene, camera)
  }
  const loop = (stamp: number) => {
    const delta = Math.min(0.04, (stamp - (last || stamp)) / 1000)
    last = stamp
    time += delta
    move(delta * 0.42)
    angle += pull
    pull *= 0.92
    draw()
    frame = seen ? requestAnimationFrame(loop) : 0
  }
  const sizes = new ResizeObserver(() => {
    renderer.setSize(box.clientWidth, box.clientHeight, false)
    camera.aspect = box.clientWidth / box.clientHeight
    camera.fov = camera.aspect < 1 ? 42 : 32
    camera.updateProjectionMatrix()
    draw()
  })
  sizes.observe(box)
  const sight = new IntersectionObserver(([entry]) => {
    seen = entry?.isIntersecting ?? false
    if (seen && !frame && !still) {
      last = 0
      frame = requestAnimationFrame(loop)
    }
  })
  sight.observe(box)
  const drag = (event: PointerEvent) => {
    if (event.buttons !== 1) return
    if (still) {
      angle -= event.movementX * 0.006
      draw()
    } else pull = -event.movementX * 0.0016
  }
  box.addEventListener('pointermove', drag)
  return () => {
    cancelAnimationFrame(frame)
    sizes.disconnect()
    sight.disconnect()
    box.removeEventListener('pointermove', drag)
    geometry.dispose()
    material.dispose()
    renderer.dispose()
  }
}
