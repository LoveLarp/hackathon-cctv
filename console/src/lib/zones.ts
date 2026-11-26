import type { Pt, Zone, ZoneKind } from '../api/types'

export const YELLOW_KINDS: ZoneKind[] = ['yellow_1_4', 'yellow_1_10', 'yellow_1_17']
export const ALL_KINDS: ZoneKind[] = ['yellow_1_4', 'yellow_1_10', 'yellow_1_17', 'space', 'boundary', 'gate']

export function isYellow(k: ZoneKind | string): boolean {
  return k === 'yellow_1_4' || k === 'yellow_1_10' || k === 'yellow_1_17'
}

export function pointsAttr(poly: Pt[]): string {
  return poly.map((p) => `${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ')
}

export function centroid(poly: Pt[]): Pt {
  const n = poly.length || 1
  return [poly.reduce((a, p) => a + p[0], 0) / n, poly.reduce((a, p) => a + p[1], 0) / n]
}

/**
 * The 1.17 zigzag, drawn inside the zone along its kerb edge. For the four-point zones the kerb is
 * the edge from the 4th to the 3rd point; for any other shape, the longest edge.
 */
export function zigzagPath(poly: Pt[], teeth = 10): string {
  if (poly.length < 3) return ''
  let a: Pt
  let b: Pt
  if (poly.length === 4) {
    a = poly[3]
    b = poly[2]
  } else {
    let best = 0
    a = poly[0]
    b = poly[1]
    for (let i = 0; i < poly.length; i++) {
      const p = poly[i]
      const q = poly[(i + 1) % poly.length]
      const d = Math.hypot(q[0] - p[0], q[1] - p[1])
      if (d > best) {
        best = d
        a = p
        b = q
      }
    }
  }
  const c = centroid(poly)
  const mid: Pt = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
  const off: Pt = [(c[0] - mid[0]) * 0.7, (c[1] - mid[1]) * 0.7]
  const len = Math.hypot(b[0] - a[0], b[1] - a[1])
  const n = Math.max(4, Math.round(teeth * Math.min(2, len / 400))) * 2
  let d = ''
  for (let i = 0; i <= n; i++) {
    const t = i / n
    const x = a[0] + (b[0] - a[0]) * t + (i % 2 ? off[0] : 0)
    const y = a[1] + (b[1] - a[1]) * t + (i % 2 ? off[1] : 0)
    d += `${i ? 'L' : 'M'}${x.toFixed(1)},${y.toFixed(1)}`
  }
  return d
}

/** Arrow head for a gate line, pointing to its "in" side. */
export function gateArrow(line: Pt[], inSide: string): string {
  if (line.length < 2) return ''
  const [a, b] = line
  const mx = (a[0] + b[0]) / 2
  const my = (a[1] + b[1]) / 2
  const dx = b[0] - a[0]
  const dy = b[1] - a[1]
  const len = Math.hypot(dx, dy) || 1
  const sgn = inSide === 'right' ? 1 : -1
  const nx = (-dy / len) * sgn
  const ny = (dx / len) * sgn
  const L = Math.min(60, len * 0.35)
  const tip: Pt = [mx + nx * L, my + ny * L]
  const ux = dx / len
  const uy = dy / len
  const w = L * 0.35
  const back: Pt = [tip[0] - nx * w * 1.4, tip[1] - ny * w * 1.4]
  return `M${mx},${my}L${tip[0]},${tip[1]}M${back[0] + ux * w},${back[1] + uy * w}L${tip[0]},${tip[1]}L${back[0] - ux * w},${back[1] - uy * w}`
}

export function labelAnchor(z: Zone): Pt {
  if (z.kind === 'gate') return z.polygon[0] ?? [0, 0]
  let top = z.polygon[0]
  for (const p of z.polygon) if (p[1] + p[0] * 0.05 < top[1] + top[0] * 0.05) top = p
  return top ?? [0, 0]
}

export function pointInPolygon(p: Pt, poly: Pt[]): boolean {
  let inside = false
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i]
    const [xj, yj] = poly[j]
    if (yi > p[1] !== yj > p[1] && p[0] < ((xj - xi) * (p[1] - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}

export function distToSegment(p: Pt, a: Pt, b: Pt): number {
  const dx = b[0] - a[0]
  const dy = b[1] - a[1]
  const l2 = dx * dx + dy * dy || 1
  const t = Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))
}
