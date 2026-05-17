import {
  CanvasTexture,
  Color,
  DirectionalLight,
  Group,
  HemisphereLight,
  Mesh,
  MeshPhysicalMaterial,
  PCFShadowMap,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  RingGeometry,
  Scene,
  ShadowMaterial,
  SphereGeometry,
  SRGBColorSpace,
  TorusGeometry,
  Vector2,
  Vector3,
  WebGLRenderer,
} from 'three'
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js'

export interface Body {
  name: string
  /** Mean distance from the Sun, in Earth distances. */
  distance: number
  /** True if the search never saw this body. */
  unseen: boolean
}

interface Look {
  size: number
  colour: string
  paint?: (c: CanvasRenderingContext2D, w: number, h: number) => void
  ring?: [number, number, string]
  start: number
}

const bands = (colours: string[]) => (c: CanvasRenderingContext2D, w: number, h: number) => {
  let y = 0
  const total = colours.length
  colours.forEach((colour, i) => {
    const deep = (h / total) * (i % 2 ? 0.75 : 1.25)
    c.fillStyle = colour
    c.beginPath()
    c.moveTo(0, y)
    for (let x = 0; x <= w; x += 8) c.lineTo(x, y + Math.sin((x / w) * Math.PI * 6 + i) * 3)
    c.lineTo(w, h)
    c.lineTo(0, h)
    c.fill()
    y += deep
  })
}

const blobs = (colour: string, places: [number, number, number, number][]) =>
  (c: CanvasRenderingContext2D, w: number, h: number) => {
    c.fillStyle = colour
    for (const [x, y, rx, ry] of places) {
      c.beginPath()
      c.ellipse(x * w, y * h, rx * w, ry * h, 0.4, 0, Math.PI * 2)
      c.fill()
    }
  }

const SUN = '#ffb70f'
// Sizes are not to scale. Real planets would be too small to see.
const LOOKS: Record<string, Look> = {
  Mercury: { size: 0.085, colour: '#b7b3d9', start: 0.6 },
  Venus: { size: 0.125, colour: '#ffb8a3', start: 3.4, paint: bands(['#ff9fb0', '#ff8aa0', '#ffb1bf', '#ff8299']) },
  Earth: {
    size: 0.135,
    colour: '#2f7bff',
    start: 5.3,
    paint: blobs('#4fd08a', [[0.2, 0.36, 0.09, 0.13], [0.27, 0.64, 0.05, 0.15], [0.55, 0.42, 0.08, 0.2], [0.72, 0.32, 0.13, 0.12], [0.85, 0.68, 0.05, 0.07], [0.5, 0.98, 0.5, 0.06]]),
  },
  Mars: { size: 0.105, colour: '#ff6b4a', start: 1.9, paint: blobs('#f2543a', [[0.3, 0.5, 0.1, 0.1], [0.7, 0.6, 0.14, 0.08]]) },
  Jupiter: {
    size: 0.36,
    colour: '#ffb27a',
    start: 0.35,
    paint: bands(['#ffc799', '#f58449', '#ffdcbc', '#e86f3c', '#ffc08c', '#f28a50', '#ffd6b2', '#ee7f49']),
  },
  Saturn: {
    size: 0.29,
    colour: '#c9b8ff',
    start: 2.02,
    paint: bands(['#c9b8ff', '#ab94fb', '#d8ccff', '#9d84f5', '#c3b1ff']),
    ring: [1.38, 2.1, '#8f79f0'],
  },
  Vesta: { size: 0.06, colour: SUN, start: 4.5 },
  Ceres: { size: 0.075, colour: SUN, start: 2.6 },
  Uranus: { size: 0.27, colour: SUN, start: 0.95, ring: [1.35, 1.5, '#fff0bd'] },
  Neptune: { size: 0.29, colour: SUN, start: 2.18, paint: bands(['#ffc83a', '#ffb000', '#ffd35e', '#ffb70f', '#ffc640']) },
  Pluto: { size: 0.15, colour: SUN, start: 4.2 },
  Makemake: { size: 0.14, colour: SUN, start: 3.55 },
  Eris: { size: 0.17, colour: SUN, start: 1.35 },
}

/** Orbits are drawn on a square-root scale, so that Mercury and Eris both fit. */
const place = (distance: number) => Math.sqrt(distance) * 1.06
const YEAR = 16

function texture(look: Look): CanvasTexture | null {
  if (!look.paint) return null
  const canvas = document.createElement('canvas')
  canvas.width = 512
  canvas.height = 256
  const c = canvas.getContext('2d')
  if (!c) return null
  c.fillStyle = look.colour
  c.fillRect(0, 0, 512, 256)
  look.paint(c, 512, 256)
  const out = new CanvasTexture(canvas)
  out.colorSpace = SRGBColorSpace
  return out
}

const clay = (colour: string, map: CanvasTexture | null = null) =>
  new MeshPhysicalMaterial({
    color: map ? '#ffffff' : colour,
    map,
    roughness: 0.5,
    clearcoat: 0.35,
    clearcoatRoughness: 0.45,
  })

const ease = (t: number) => (t < 0.5 ? 4 * t ** 3 : 1 - (-2 * t + 2) ** 3 / 2)
const spring = (t: number) => (t <= 0 ? 0 : t >= 1 ? 1 : 1 + 2 ** (-9 * t) * Math.sin((t * 9 - 0.75) * 2.1) * -1)
const clamp = (v: number) => Math.min(1, Math.max(0, v))

export interface Orrery {
  /** From 0, the six known planets, to 1, all bodies. */
  zoom: (out: number) => void
  dispose: () => void
}

export function createOrrery(options: {
  canvas: HTMLCanvasElement
  bodies: Body[]
  still: boolean
  /** Screen position of each body on every frame. */
  onFrame: (name: string, x: number, y: number, radius: number, shown: number) => void
  onHover: (name: string | null) => void
  /** Called once, just before the first frame. */
  onReady: () => void
}): Orrery {
  const { canvas, bodies, still, onFrame, onHover, onReady } = options
  const renderer = new WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' })
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio))
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = PCFShadowMap

  const scene = new Scene()
  const studio = new PMREMGenerator(renderer)
  const room = studio.fromScene(new RoomEnvironment(), 0.05)
  scene.environment = room.texture
  scene.environmentIntensity = 0.32
  scene.add(new HemisphereLight('#ffffff', '#8fa2ff', 1.35))
  const lamp = new DirectionalLight('#fff1dc', 2.5)
  lamp.position.set(-7, 12, 5)
  lamp.castShadow = true
  lamp.shadow.mapSize.set(2048, 2048)
  Object.assign(lamp.shadow.camera, { left: -11, right: 11, top: 11, bottom: -11, near: 1, far: 34 })
  lamp.shadow.radius = 7
  lamp.shadow.bias = -0.0006
  scene.add(lamp)

  const table = new Mesh(new PlaneGeometry(60, 60), new ShadowMaterial({ color: '#3a4fb0', opacity: 0.26 }))
  table.rotation.x = -Math.PI / 2
  table.position.y = -0.5
  table.receiveShadow = true
  scene.add(table)

  const sun = new Mesh(new SphereGeometry(0.34, 64, 48), clay('#ff7a4d'))
  sun.material.emissive = new Color('#ff5a2b')
  sun.material.emissiveIntensity = 0.35
  sun.castShadow = true
  scene.add(sun)

  const ball = new SphereGeometry(1, 56, 40)
  const items = bodies.flatMap((body) => {
    const look = LOOKS[body.name]
    if (!look) return []
    const group = new Group()
    const mesh = new Mesh(ball, clay(look.colour, texture(look)))
    mesh.scale.setScalar(look.size)
    mesh.castShadow = true
    mesh.receiveShadow = true
    group.add(mesh)
    if (look.ring) {
      const [inner, outer, colour] = look.ring
      const ring = new Mesh(new RingGeometry(inner * look.size, outer * look.size, 96), clay(colour))
      ring.material.side = 2
      ring.rotation.set(-Math.PI / 2 + 0.42, 0.18, 0)
      ring.castShadow = true
      group.add(ring)
      mesh.rotation.set(0.42, 0, -0.18)
    } else mesh.rotation.z = -0.3
    const radius = place(body.distance)
    const wire = new Mesh(
      new TorusGeometry(radius, body.unseen ? 0.022 : 0.017, 8, 220),
      new MeshPhysicalMaterial({
        color: body.unseen ? '#ffb70f' : '#ffffff',
        roughness: 0.6,
        transparent: true,
        emissive: new Color(body.unseen ? '#e9a800' : '#ffffff'),
        emissiveIntensity: body.unseen ? 0.12 : 0.25,
      }),
    )
    wire.rotation.x = -Math.PI / 2
    scene.add(group, wire)
    return [{ body, look, group, mesh, wire, radius, lift: 1 }]
  })

  const camera = new PerspectiveCamera(26, 1, 0.1, 200)
  let width = 0
  let height = 0
  let out = still ? 1 : 0
  let goal = out
  let turn = -0.35
  let wanted = turn
  let tiltBy = 0
  let clock = 0
  let last = 0
  let frame = 0
  let visible = true
  let ready = false
  let gone = false
  let hovered: string | null = null
  const pointer = new Vector2(9, 9)
  const spot = new Vector3()

  const resize = () => {
    const box = canvas.parentElement?.getBoundingClientRect()
    if (!box || !box.width) return
    width = box.width
    height = box.height
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    // On narrow screens the controls cover the bottom, so the scene moves up.
    if (width < 640) camera.setViewOffset(width, height, 0, height * 0.13, width, height)
    else camera.clearViewOffset()
    camera.updateProjectionMatrix()
    if (still && ready) draw(0)
  }

  const aim = () => {
    const e = ease(out)
    const reach = 3.1 * (8.7 / 3.1) ** e
    const share = 0.94
    const across = Math.tan(((camera.fov / 2) * Math.PI) / 180) * camera.aspect
    const fromWidth = reach / (across * share)
    const fromHeight = (reach * 0.6) / (Math.tan(((camera.fov / 2) * Math.PI) / 180) * 0.86)
    const range = Math.max(fromWidth, fromHeight)
    const height_ = 0.52 + 0.06 * e + tiltBy
    camera.position.set(
      Math.sin(turn) * Math.cos(height_) * range,
      Math.sin(height_) * range,
      Math.cos(turn) * Math.cos(height_) * range,
    )
    camera.lookAt(0, 0, 0)
  }

  function draw(delta: number) {
    clock += delta
    out = Math.abs(goal - out) < 0.0005 ? goal : out + (goal - out) * Math.min(1, delta * 7)
    turn += (wanted - turn) * Math.min(1, delta * 6)
    aim()
    let near: string | null = null
    let best = 26
    items.forEach((item, i) => {
      const { body, look, group, mesh, wire, radius } = item
      const order = items.length - i
      const shown = body.unseen ? spring(clamp((out - 0.34) * 2.6 - (6 - Math.min(6, order)) * 0.1)) : 1
      const angle = look.start + (clock / YEAR) * Math.PI * 2 * body.distance ** -1.5
      item.lift += ((hovered === body.name ? 1.25 : 1) - item.lift) * Math.min(1, delta * 10 + (still ? 1 : 0))
      // Bodies grow as the camera leaves, so they keep a readable size.
      const grow = 1.18 + ease(out) * (body.unseen ? 1.05 : 0.55)
      group.position.set(Math.cos(angle) * radius, 0, -Math.sin(angle) * radius)
      group.scale.setScalar(Math.max(0.0001, shown * item.lift * grow))
      group.visible = shown > 0.001
      mesh.rotation.y = clock * 0.5
      wire.visible = group.visible
      wire.material.opacity = clamp(shown)
      wire.scale.setScalar(body.unseen ? 0.9 + 0.1 * clamp(shown) : 1)
      spot.copy(group.position).project(camera)
      const x = ((spot.x + 1) / 2) * width
      const y = ((1 - spot.y) / 2) * height
      const size = (look.size * grow * height) / (2 * Math.tan((camera.fov * Math.PI) / 360) * camera.position.distanceTo(group.position))
      onFrame(body.name, x, y, size, shown)
      const gap = Math.hypot(pointer.x - x, pointer.y - y) - size
      if (shown > 0.5 && gap < best) {
        best = gap
        near = body.name
      }
    })
    if (near !== hovered) {
      hovered = near
      onHover(near)
    }
    sun.scale.setScalar(1.1 + ease(out) * 0.5)
    renderer.render(scene, camera)
  }

  const loop = (time: number) => {
    frame = 0
    const delta = Math.min(0.05, (time - (last || time)) / 1000)
    last = time
    draw(delta)
    if (visible && !still) frame = requestAnimationFrame(loop)
  }
  const wake = () => {
    if (!frame && ready) {
      last = 0
      frame = requestAnimationFrame(loop)
    }
  }

  const surface = canvas.parentElement as HTMLElement
  let held: { x: number; turn: number } | null = null
  const onMove = (event: PointerEvent) => {
    const box = surface.getBoundingClientRect()
    pointer.set(event.clientX - box.left, event.clientY - box.top)
    if (held) wanted = held.turn - (event.clientX - held.x) * 0.005
    else if (event.pointerType === 'mouse') tiltBy = (0.5 - pointer.y / box.height) * -0.05
    if (still) wake()
  }
  const onDown = (event: PointerEvent) => {
    held = { x: event.clientX, turn: wanted }
    surface.classList.add('held')
  }
  const onUp = () => {
    held = null
    surface.classList.remove('held')
  }
  const onLeave = () => {
    pointer.set(-999, -999)
    if (still) wake()
  }
  surface.addEventListener('pointermove', onMove)
  surface.addEventListener('pointerdown', onDown)
  window.addEventListener('pointerup', onUp)
  window.addEventListener('pointercancel', onUp)
  surface.addEventListener('pointerleave', onLeave)
  const sizes = new ResizeObserver(resize)
  sizes.observe(surface)
  const sight = new IntersectionObserver(([entry]) => {
    visible = entry?.isIntersecting ?? true
    if (visible) wake()
  })
  sight.observe(surface)
  resize()
  // Prepare the materials without blocking the page, then start.
  aim()
  void renderer.compileAsync(scene, camera).then(() => {
    if (gone) return
    ready = true
    onReady()
    wake()
  })

  return {
    zoom: (to) => {
      goal = to
      if (still) {
        out = goal
        wake()
      }
    },
    dispose: () => {
      gone = true
      cancelAnimationFrame(frame)
      sizes.disconnect()
      sight.disconnect()
      surface.removeEventListener('pointermove', onMove)
      surface.removeEventListener('pointerdown', onDown)
      window.removeEventListener('pointerup', onUp)
      window.removeEventListener('pointercancel', onUp)
      surface.removeEventListener('pointerleave', onLeave)
      scene.traverse((o) => {
        if (o instanceof Mesh) {
          o.geometry.dispose()
          const m = o.material as MeshPhysicalMaterial
          m.map?.dispose()
          m.dispose()
        }
      })
      room.dispose()
      studio.dispose()
      renderer.dispose()
    },
  }
}
