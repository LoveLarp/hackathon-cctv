// Label placement for the video overlay: a few small labels, never on top of each other.
//
// Every label offers one or more candidate spots (in frame pixels, top-left corner). Labels are placed in
// priority order; each takes its first spot that does not collide with an already placed label. A label that
// finds no free spot is dropped, unless it is `force`d (the chips of cars that matter), then it takes its
// first spot anyway. Sizes are estimated from the text length: good enough for 10–11 px tabular text and
// much cheaper than measuring the DOM on every tracks message.

export interface LabelIn {
  key: string
  text: string
  cls: string
  /** Candidate top-left corners, in frame pixels. */
  spots: [number, number][]
  force?: boolean
  /** Font size in screen px; used for the size estimate. */
  fontPx: number
}

export interface LabelOut {
  key: string
  text: string
  cls: string
  /** Top-left corner as a percentage of the frame. */
  left: number
  top: number
}

type Rect = [number, number, number, number]

/** Approximate on-screen size of a label in screen px. */
export function labelSize(text: string, fontPx: number): [number, number] {
  return [Math.ceil(text.length * fontPx * 0.6) + 8, Math.ceil(fontPx * 1.45)]
}

/**
 * @param scale screen px per frame px (host width / frame width)
 */
export function placeLabels(items: LabelIn[], frameW: number, frameH: number, scale: number): LabelOut[] {
  if (!scale || !frameW || !frameH) return []
  const placed: Rect[] = []
  const out: LabelOut[] = []
  const pad = 2 / scale
  for (const it of items) {
    const [sw, sh] = labelSize(it.text, it.fontPx)
    const w = sw / scale
    const h = sh / scale
    const rectAt = ([x, y]: [number, number]): Rect => {
      const cx = Math.max(0, Math.min(frameW - w, x))
      const cy = Math.max(0, Math.min(frameH - h, y))
      return [cx, cy, cx + w, cy + h]
    }
    const free = (r: Rect) => !placed.some((p) => r[0] < p[2] + pad && p[0] < r[2] + pad && r[1] < p[3] + pad && p[1] < r[3] + pad)
    const spots = it.spots.map(rectAt)
    let r = spots.find(free)
    if (!r) {
      if (!it.force || !spots.length) continue
      r = spots[0]
    }
    placed.push(r)
    out.push({ key: it.key, text: it.text, cls: it.cls, left: (r[0] / frameW) * 100, top: (r[1] / frameH) * 100 })
  }
  return out
}
