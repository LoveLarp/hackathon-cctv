<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Camera, SessionDTO, TrackDTO, Zone } from '../api/types'
import { formatClock, formatKzt, formatTime } from '../lib/format'
import { gateArrow, labelAnchor, pointsAttr } from '../lib/zones'
import { useWords } from '../lib/words'
import { placeLabels, type LabelIn } from '../lib/overlayLabels'
import Icon from './Icon.vue'

const props = withDefaults(defineProps<{
  camera: Camera
  zones: Zone[]
  tracks?: TrackDTO[]
  sessions?: SessionDTO[]
  showParking?: boolean
  compact?: boolean
  graceMin?: number
}>(), { tracks: () => [], sessions: () => [], showParking: true, compact: false, graceMin: 15 })

const { t } = useI18n()
const { ago } = useWords()
const host = ref<HTMLDivElement | null>(null)
const hostW = ref(0)
const canvas = ref<HTMLCanvasElement | null>(null)
const img = ref<HTMLImageElement | null>(null)
const imgFailed = ref(false)
const frameReady = ref(false)
const state = computed(() => (props.camera.enabled ? props.camera.health.state : 'disabled'))
const live = computed(() => state.value === 'online')

// ----- stream size: a small tile gets a scaled-down, slower stream; the detail view gets the full one -----
const WIDTHS = [480, 960, 1280]
const want = ref<number | undefined>(undefined)
let sized = false
function pickWidth(): void {
  const h = host.value
  if (!props.compact) {
    want.value = undefined
    return
  }
  if (!h?.clientWidth) return
  const px = h.clientWidth * Math.min(window.devicePixelRatio || 1, 1.5)
  const w = WIDTHS.find((x) => x >= px) // undefined: wider than the largest step, take the full frame
  // after the first pick only ever step up: a window resize must not reconnect the stream back and forth
  if (!sized || w === undefined || (want.value !== undefined && w > want.value)) want.value = w
  sized = true
}
watch(() => props.compact, () => {
  sized = false
  pickWidth()
})
/** Zones and boxes are in full-resolution pixels; once the server told us that size we may downscale. */
const fullSize = computed(() => props.camera.frame_size ?? null)
const retry = ref(0)
const source = computed(() => api.frameSource(props.camera.id, {
  maxWidth: fullSize.value ? want.value : undefined,
  fps: props.compact ? 4 : undefined,
  retry: retry.value,
}))
/** Size of the frames actually shown, read from the image only while the camera is online: offline, the
 *  stream carries the server's small "no signal" placeholder, whose size says nothing about the camera. */
const natural = ref<[number, number]>([1280, 720])
const W = computed(() => (source.value.kind === 'canvas' ? source.value.width : (fullSize.value ?? natural.value)[0]))
const H = computed(() => (source.value.kind === 'canvas' ? source.value.height : (fullSize.value ?? natural.value)[1]))
function readNatural(): void {
  const im = img.value
  if (!live.value || !im?.naturalWidth) return
  frameReady.value = true
  if (fullSize.value) return
  if (im.naturalWidth !== natural.value[0] || im.naturalHeight !== natural.value[1]) natural.value = [im.naturalWidth, im.naturalHeight]
}

const visibleZones = computed(() => props.zones.filter((z) =>
  ((z.kind === 'space' || z.kind === 'gate') && props.showParking) ||
  (z.kind === 'boundary' && !props.compact)))

const sessionBySpace = computed(() => {
  const m = new Map<number, SessionDTO>()
  for (const s of props.sessions) if (s.space_zone_id && !s.exit_ts) m.set(s.space_zone_id, s)
  return m
})
function zoneTitle(z: Zone): string {
  return z.label
}

function zoneClass(z: Zone): string[] {
  const c = [`z-${z.kind}`]
  if (z.kind === 'space') {
    const s = sessionBySpace.value.get(z.id)
    if (s) c.push(s.state === 'billable' && s.amount_kzt > 0 ? 'is-paid' : 'is-taken')
  }
  return c
}

// ----- labels: calm by design. Only a car that matters gets a chip: its
// what it owes in a paid space. Spaces get a small label where there is room.
function sessionTone(s: SessionDTO): string {
  return s.state === 'billable' && s.amount_kzt > 0 ? 'paid' : 'ok'
}
/** The open session of the space this track stands in (by tracker id first, then by zone). */
function sessionOf(tr: TrackDTO): SessionDTO | undefined {
  for (const s of sessionBySpace.value.values()) if (s.track_id != null && s.track_id === tr.track_id) return s
  for (const id of tr.zone_ids) {
    const s = sessionBySpace.value.get(id)
    if (s && s.track_id == null) return s
  }
  return undefined
}

const relevant = computed(() => {
  const m = new Map<number, SessionDTO>()
  if (!live.value) return m
  for (const tr of props.tracks) {
    const session = props.showParking ? sessionOf(tr) : undefined
    if (session) m.set(tr.track_id, session)
  }
  return m
})

function boxTone(tr: TrackDTO): string {
  const r = relevant.value.get(tr.track_id)
  if (r) return `pk-${sessionTone(r)}`
  return tr.speed > 5 ? 'moving' : 'still'
}

function chipText(s: SessionDTO): string {
  return s.state === 'grace' ? formatClock(graceMin.value * 60 - s.duration_s) : formatKzt(s.amount_kzt)
}
const graceMin = computed(() => props.graceMin)

const labels = computed(() => {
  const w = W.value
  const h = H.value
  const scale = hostW.value / w
  if (!scale) return []
  const chipPx = props.compact ? 10 : 11
  const smallPx = 10
  const px = (n: number) => n / scale // screen px → frame px
  const items: LabelIn[] = []
  // 1) chips of the cars that matter, centred over the box (or just inside its top, or a step higher)
  for (const tr of props.tracks) {
    const r = relevant.value.get(tr.track_id)
    if (!r) continue
    const text = chipText(r)
    const cw = px(Math.ceil(text.length * chipPx * 0.6) + 8)
    const ch = px(Math.ceil(chipPx * 1.45))
    const x = (tr.bbox[0] + tr.bbox[2]) / 2 - cw / 2
    const top = tr.bbox[1]
    const tone = sessionTone(r)
    items.push({
      key: `c${tr.track_id}`, text, cls: `chip-v tone-${tone}`, fontPx: chipPx,
      spots: [[x, top - ch - px(3)], [x, top + px(3)], [x, top - 2 * ch - px(6)]],
      force: !props.compact,
    })
  }
  // 2) zone labels where there is room (not on the small wall tiles)
  if (!props.compact) {
    const order = (z: Zone) => (z.kind === 'gate' ? 1 : 2)
    for (const z of [...visibleZones.value].sort((a, b) => order(a) - order(b))) {
      if (z.kind === 'boundary' || z.polygon.length < 2) continue
      if (z.kind === 'space') {
        const top = [...z.polygon].sort((a, b) => a[1] - b[1]).slice(0, 2)
        const bottom = Math.max(...z.polygon.map((p) => p[1]))
        const x = Math.min(...top.map((p) => p[0])) + px(4)
        const y = Math.max(...top.map((p) => p[1])) + px(3)
        const zc = zoneClass(z)
        const st = zc.includes('is-paid') ? 'paid' : zc.includes('is-taken') ? 'ok' : 'free'
        items.push({ key: `z${z.id}`, text: z.label, cls: `zl zl-${st}`, fontPx: smallPx,
          spots: [[x, y], [x, bottom - px(smallPx * 1.45 + 3)]] })
      } else if (z.kind === 'gate') {
        const [ax, ay] = labelAnchor(z)
        const text = z.label
        const lh = px(smallPx * 1.45)
        items.push({ key: `z${z.id}`, text, cls: 'zl zl-gate', fontPx: smallPx, spots: [[ax, ay - lh - px(2)], [ax, ay + px(2)]] })
      }
    }
  }
  return placeLabels(items, w, h, scale)
})

// ----- canvas painting (mock frames) -----
let timer: number | undefined
let ro: ResizeObserver | null = null
function paint(): void {
  const src = source.value
  const c = canvas.value
  if (src.kind !== 'canvas' || !c) return
  const g = c.getContext('2d')
  if (g) src.paint(g, Date.now() / 1000)
}
function resize(): void {
  pickWidth()
  hostW.value = host.value?.clientWidth ?? 0
  const c = canvas.value
  const h = host.value
  if (!c || !h) return
  const scale = Math.min(window.devicePixelRatio || 1, props.compact ? 1 : 1.5)
  const w = Math.min(1280, Math.round(h.clientWidth * scale))
  if (w && c.width !== w) {
    c.width = w
    c.height = Math.round((w * 9) / 16)
    paint()
  }
}
onMounted(() => {
  resize()
  ro = new ResizeObserver(resize)
  if (host.value) ro.observe(host.value)
  timer = window.setInterval(() => {
    if (!live.value) return
    if (source.value.kind === 'canvas') paint()
    else readNatural() // MJPEG parts do not all fire `load`; the size may change after the first one
  }, source.value.kind === 'canvas' ? 250 : 1000)
})
onBeforeUnmount(() => {
  window.clearInterval(timer)
  window.clearTimeout(retryTimer)
  ro?.disconnect()
})
watch(() => props.tracks, paint)

// ----- a broken stream is re-requested with backoff (2 s → 30 s), and at once when the camera comes back -----
let failures = 0
let retryTimer: number | undefined
function onImg(): void {
  readNatural()
  imgFailed.value = false
  failures = 0
}
function onImgError(): void {
  imgFailed.value = true
  frameReady.value = false
  window.clearTimeout(retryTimer)
  const delay = Math.min(30000, 2000 * 2 ** failures++)
  retryTimer = window.setTimeout(() => retry.value++, delay)
}
watch(live, (on, was) => {
  if (on && !was && imgFailed.value) {
    window.clearTimeout(retryTimer)
    failures = 0
    retry.value++
  }
  if (on) readNatural()
})
</script>

<template>
  <div ref="host" class="frame" :class="[`st-${state}`, { compact }]">
    <canvas v-if="source.kind === 'canvas'" ref="canvas" class="layer" />
    <img
      v-else-if="state !== 'disabled'"
      ref="img"
      class="layer"
      :src="source.url"
      alt=""
      @load="onImg"
      @error="onImgError"
    />
    <svg class="layer overlay" :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" aria-hidden="true">
      <g v-for="z in visibleZones" :key="z.id" :class="zoneClass(z)">
        <title>{{ zoneTitle(z) }}</title>
        <template v-if="z.kind === 'gate'">
          <polyline :points="pointsAttr(z.polygon)" class="gate-line" vector-effect="non-scaling-stroke" />
          <path :d="gateArrow(z.polygon, String(z.params.in_side ?? 'left'))" class="gate-arrow" vector-effect="non-scaling-stroke" />
        </template>
        <template v-else>
          <polygon :points="pointsAttr(z.polygon)" class="fill" vector-effect="non-scaling-stroke" />
        </template>
      </g>
      <rect
        v-for="tr in live ? tracks : []"
        :key="tr.track_id"
        :x="tr.bbox[0]"
        :y="tr.bbox[1]"
        :width="tr.bbox[2] - tr.bbox[0]"
        :height="tr.bbox[3] - tr.bbox[1]"
        class="box"
        :class="`box-${boxTone(tr)}`"
        vector-effect="non-scaling-stroke"
      />
    </svg>

    <div v-for="l in labels" :key="l.key" class="lbl" :class="l.cls" :style="{ left: `${l.left}%`, top: `${l.top}%` }">{{ l.text }}</div>

    <div v-if="state !== 'online' || imgFailed || (source.kind === 'img' && !frameReady)" class="cover">
      <template v-if="state === 'connecting'">
        <Icon name="refresh" :size="22" />
        <span class="chip warn">{{ t('health.connecting') }}</span>
      </template>
      <template v-else-if="state === 'disabled'">
        <Icon name="camera" :size="22" />
        <span class="chip off">{{ t('health.disabled') }}</span>
      </template>
      <template v-else-if="state === 'offline' || imgFailed">
        <Icon name="unplug" :size="22" />
        <span class="chip due">{{ t(imgFailed && live ? 'wall.feed_error' : 'health.offline') }}</span>
        <span class="small">
          <template v-if="camera.health.last_frame_ts">{{ t('health.last_frame') }} <span class="mono">{{ formatTime(camera.health.last_frame_ts) }}</span> · {{ ago(camera.health.last_frame_ts) }}</template>
          <template v-else-if="!compact">{{ t('health.no_frames') }}</template>
        </span>
      </template>
      <span v-else class="chip off">{{ t('state.loading') }}</span>
    </div>
    <slot />
  </div>
</template>

<style scoped>
.frame {
  position: relative;
  aspect-ratio: 16 / 9;
  background: var(--frame-bg);
  border-radius: var(--r-m);
  overflow: hidden;
  container-type: inline-size;
}
.layer {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  display: block;
}
img.layer {
  object-fit: fill;
}
.st-connecting .layer:not(.overlay),
.st-offline .layer:not(.overlay),
.st-disabled .layer:not(.overlay) {
  filter: grayscale(1) brightness(0.45);
}

/* Zones and boxes: thin and translucent, so the picture stays the main thing. */
.fill {
  stroke-width: 1.5;
}

.z-space .fill {
  fill: none;
  stroke: rgb(var(--on-frame-rgb) / 0.32);
  stroke-width: 1;
}
.z-space.is-taken .fill {
  fill: rgb(var(--frame-ok-rgb) / 0.08);
  stroke: rgb(var(--frame-ok-rgb) / 0.7);
}
.z-space.is-paid .fill {
  fill: rgb(var(--frame-paid-rgb) / 0.08);
  stroke: rgb(var(--frame-paid-rgb) / 0.75);
}
.z-boundary .fill {
  fill: none;
  stroke: rgb(var(--on-frame-rgb) / 0.25);
  stroke-width: 1;
  stroke-dasharray: 14 8;
}
.gate-line {
  fill: none;
  stroke: rgb(var(--on-frame-rgb) / 0.6);
  stroke-width: 1.5;
}
.gate-arrow {
  fill: none;
  stroke: rgb(var(--on-frame-rgb) / 0.6);
  stroke-width: 1.5;
}
.compact .z-space .fill,
.compact .z-boundary .fill {
  stroke-width: 1;
}

.box {
  fill: none;
  stroke-width: 1;
}
.box-moving {
  stroke: rgb(var(--on-frame-rgb) / 0.2);
}
.box-still {
  stroke: rgb(var(--on-frame-rgb) / 0.35);
}
.box-pk-ok {
  stroke: rgb(var(--frame-ok-rgb) / 0.5);
}
.box-pk-paid {
  stroke: rgb(var(--frame-paid-rgb) / 0.6);
}
.box-ok {
  stroke: var(--frame-ok);
  stroke-width: 1.5;
}
.box-warn {
  stroke: var(--frame-warn);
  stroke-width: 1.5;
}
.box-due {
  stroke: var(--frame-due);
  stroke-width: 1.5;
}
.box-off {
  stroke: var(--frame-off);
}

/* Labels: positioned by lib/overlayLabels.ts, which keeps them from overlapping. */
.lbl {
  position: absolute;
  padding: 0 4px;
  border-radius: 3px;
  white-space: nowrap;
  pointer-events: none;
  font-variant-numeric: tabular-nums;
  line-height: var(--lh-overlay);
}
.chip-v {
  background: rgb(var(--shade-rgb) / 0.72);
  font-family: var(--font-mono);
  font-size: var(--fs-overlay-lg);
  font-weight: var(--weight-semibold);
  color: var(--on-frame);
}
.compact .chip-v {
  font-size: var(--fs-overlay);
}
.zl {
  font-size: var(--fs-overlay);
  font-weight: var(--weight-semibold);
  background: rgb(var(--shade-rgb) / 0.45);
  color: rgb(var(--on-frame-rgb) / 0.8);
}
.zl-free {
  color: rgb(var(--on-frame-rgb) / 0.6);
  background: rgb(var(--shade-rgb) / 0.3);
}
.zl-ok {
  color: var(--frame-ok-ink);
}
.zl-paid,
.tone-paid {
  color: var(--frame-paid);
}
.tone-ok {
  color: var(--frame-ok-ink);
}
.tone-warn {
  color: var(--frame-warn-ink);
}
.tone-due {
  color: var(--frame-due-ink);
  box-shadow: inset 0 -1.5px 0 var(--frame-due);
}
.tone-off {
  color: var(--on-frame);
}
.cover {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: var(--on-frame);
  text-align: center;
  padding: 12px;
}
.cover .chip {
  background: rgb(var(--shade-rgb) / 0.86);
  color: var(--on-frame);
}
.cover .chip.warn::before { color: var(--warning-color); }
.cover .chip.due::before { color: var(--occupied-color); }
</style>
