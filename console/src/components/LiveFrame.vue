<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Camera, SessionDTO, TrackDTO, YlTimer, Zone } from '../api/types'
import { formatClock, formatKzt, formatTime } from '../lib/format'
import { gateArrow, isYellow, labelAnchor, pointsAttr, zigzagPath } from '../lib/zones'
import { useWords } from '../lib/words'
import PlateText from './PlateText.vue'

const props = withDefaults(defineProps<{
  camera: Camera
  zones: Zone[]
  tracks?: TrackDTO[]
  timers?: YlTimer[]
  sessions?: SessionDTO[]
  showYellow?: boolean
  showParking?: boolean
  compact?: boolean
  graceMin?: number
}>(), { tracks: () => [], timers: () => [], sessions: () => [], showYellow: true, showParking: true, compact: false, graceMin: 15 })

const { t } = useI18n()
const { zoneCode, ago } = useWords()
const host = ref<HTMLDivElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)
const imgFailed = ref(false)
const source = computed(() => api.frameSource(props.camera.id))
const W = computed(() => (source.value.kind === 'canvas' ? source.value.width : natural.value[0]))
const H = computed(() => (source.value.kind === 'canvas' ? source.value.height : natural.value[1]))
const natural = ref<[number, number]>([1280, 720])
const state = computed(() => (props.camera.enabled ? props.camera.health.state : 'disabled'))
const live = computed(() => state.value === 'online')

const visibleZones = computed(() => props.zones.filter((z) =>
  (isYellow(z.kind) && props.showYellow) || ((z.kind === 'space' || z.kind === 'gate') && props.showParking) ||
  (z.kind === 'boundary' && !props.compact)))

const sessionBySpace = computed(() => {
  const m = new Map<number, SessionDTO>()
  for (const s of props.sessions) if (s.space_zone_id && !s.exit_ts) m.set(s.space_zone_id, s)
  return m
})
const timerByTrack = computed(() => new Map(props.timers.map((x) => [x.track_id, x])))
const violatingZones = computed(() => new Set(props.timers.filter((x) => x.state === 'violation').map((x) => x.zone_id)))

function zoneClass(z: Zone): string[] {
  const c = [`z-${z.kind}`]
  if (z.kind === 'space') {
    const s = sessionBySpace.value.get(z.id)
    if (s) c.push(s.state === 'billable' && s.amount_kzt > 0 ? 'is-due' : 'is-taken')
  }
  if (violatingZones.value.has(z.id)) c.push('is-due')
  return c
}

type Tag = { key: string; x: number; y: number; track: TrackDTO; kind: 'timer' | 'session' | 'plain'; timer?: YlTimer; session?: SessionDTO }
const tags = computed<Tag[]>(() => {
  if (!live.value) return []
  const out: Tag[] = []
  for (const tr of props.tracks) {
    const x = ((tr.bbox[0] + tr.bbox[2]) / 2 / W.value) * 100
    const y = (tr.bbox[1] / H.value) * 100
    const timer = timerByTrack.value.get(tr.track_id)
    const session = tr.zone_ids.map((id) => sessionBySpace.value.get(id)).find(Boolean)
    if (timer && props.showYellow) out.push({ key: `t${tr.track_id}`, x, y, track: tr, kind: 'timer', timer })
    else if (session && props.showParking) out.push({ key: `s${tr.track_id}`, x, y, track: tr, kind: 'session', session })
    else if (!props.compact && tr.stationary_s > 3) out.push({ key: `p${tr.track_id}`, x, y, track: tr, kind: 'plain' })
  }
  return out
})

function timerTone(x: YlTimer): string {
  if (x.state === 'violation') return 'due'
  if (x.state === 'paused') return 'off'
  return x.elapsed_s / x.limit_s >= 0.75 ? 'warn' : 'ok'
}

function boxTone(tr: TrackDTO): string {
  const tm = timerByTrack.value.get(tr.track_id)
  if (tm) return timerTone(tm)
  return tr.speed > 5 ? 'moving' : 'still'
}

const zoneLabels = computed(() => (props.compact ? [] : visibleZones.value.map((z) => {
  const [x, y] = labelAnchor(z)
  return { id: z.id, x: (x / W.value) * 100, y: (y / H.value) * 100, text: z.kind === 'space' ? z.label : `${zoneCode(z.kind)} ${z.label.replace(/^1\.\d+\s*·\s*/, '')}`.trim() }
})))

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
  timer = window.setInterval(() => live.value && paint(), 250)
})
onBeforeUnmount(() => {
  window.clearInterval(timer)
  ro?.disconnect()
})
watch(() => props.tracks, paint)

function onImg(e: Event): void {
  const im = e.target as HTMLImageElement
  if (im.naturalWidth) natural.value = [im.naturalWidth, im.naturalHeight]
  imgFailed.value = false
}
</script>

<template>
  <div ref="host" class="frame" :class="[`st-${state}`, { compact }]">
    <canvas v-if="source.kind === 'canvas'" ref="canvas" class="layer" />
    <img
      v-else-if="state !== 'disabled'"
      class="layer"
      :src="source.url"
      alt=""
      @load="onImg"
      @error="imgFailed = true"
    />
    <svg class="layer overlay" :viewBox="`0 0 ${W} ${H}`" preserveAspectRatio="none" aria-hidden="true">
      <g v-for="z in visibleZones" :key="z.id" :class="zoneClass(z)">
        <template v-if="z.kind === 'gate'">
          <polyline :points="pointsAttr(z.polygon)" class="gate-line" vector-effect="non-scaling-stroke" />
          <path :d="gateArrow(z.polygon, String(z.params.in_side ?? 'left'))" class="gate-arrow" vector-effect="non-scaling-stroke" />
        </template>
        <template v-else>
          <polygon :points="pointsAttr(z.polygon)" class="fill" vector-effect="non-scaling-stroke" />
          <path v-if="z.kind === 'yellow_1_17'" :d="zigzagPath(z.polygon)" class="zig" vector-effect="non-scaling-stroke" />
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

    <div v-for="zl in zoneLabels" :key="zl.id" class="zlabel" :style="{ left: `${zl.x}%`, top: `${zl.y}%` }">{{ zl.text }}</div>

    <div
      v-for="tg in tags"
      :key="tg.key"
      class="tag"
      :class="tg.timer ? `tone-${timerTone(tg.timer)}` : tg.session ? `tone-${tg.session.state === 'billable' && tg.session.amount_kzt > 0 ? 'due' : 'ok'}` : ''"
      :style="{ left: `${tg.x}%`, top: `${tg.y}%` }"
    >
      <PlateText v-if="!(compact && tg.kind === 'session')" :plate="tg.track.plate" size="s" />
      <span v-if="tg.timer" class="val num">
        <template v-if="tg.timer.state === 'paused'">{{ t('live.paused') }} </template>
        {{ formatClock(tg.timer.elapsed_s) }}<span v-if="!compact" class="lim">/{{ formatClock(tg.timer.limit_s) }}</span>
      </span>
      <span v-else-if="tg.session" class="val num">
        <template v-if="tg.session.state === 'grace'">{{ formatClock(graceMin * 60 - tg.session.duration_s) }}</template>
        <template v-else>{{ formatKzt(tg.session.amount_kzt) }}</template>
      </span>
      <span v-if="tg.timer" class="bar"><span :style="{ width: `${Math.min(100, (tg.timer.elapsed_s / tg.timer.limit_s) * 100)}%` }" /></span>
    </div>

    <div v-if="state !== 'online' || imgFailed" class="cover">
      <template v-if="state === 'connecting'">
        <span class="chip warn">{{ t('health.connecting') }}</span>
        <span v-if="!compact && camera.health.error" class="small">{{ camera.health.error }}</span>
      </template>
      <template v-else-if="state === 'disabled'">
        <span class="chip off">{{ t('health.disabled') }}</span>
      </template>
      <template v-else>
        <span class="chip due">{{ t('health.offline') }}</span>
        <span class="small">
          <template v-if="camera.health.last_frame_ts">{{ t('health.last_frame') }} {{ formatTime(camera.health.last_frame_ts) }} · {{ ago(camera.health.last_frame_ts) }}</template>
          <template v-else-if="!compact">{{ camera.health.error ?? t('health.no_frames') }}</template>
        </span>
      </template>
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

.fill {
  stroke-width: 2;
}
.z-yellow_1_4 .fill {
  fill: rgb(242 194 0 / 0.2);
  stroke: var(--accent);
}
.z-yellow_1_10 .fill {
  fill: rgb(242 194 0 / 0.16);
  stroke: var(--accent);
  stroke-dasharray: 10 6;
}
.z-yellow_1_17 .fill {
  fill: rgb(242 194 0 / 0.14);
  stroke: var(--accent);
  stroke-width: 1;
  stroke-dasharray: 3 4;
}
.zig {
  fill: none;
  stroke: var(--accent);
  stroke-width: 2;
  stroke-linejoin: miter;
}
.z-space .fill {
  fill: rgb(245 243 238 / 0.08);
  stroke: rgb(245 243 238 / 0.75);
  stroke-width: 1.5;
}
.z-space.is-taken .fill {
  fill: rgb(46 122 71 / 0.28);
  stroke: var(--frame-ok);
}
.z-space.is-due .fill {
  fill: rgb(181 53 42 / 0.3);
  stroke: var(--frame-due);
}
.z-yellow_1_4.is-due .fill,
.z-yellow_1_10.is-due .fill,
.z-yellow_1_17.is-due .fill {
  fill: rgb(181 53 42 / 0.3);
}
.z-boundary .fill {
  fill: none;
  stroke: rgb(245 243 238 / 0.4);
  stroke-width: 1;
  stroke-dasharray: 14 8;
}
.gate-line {
  fill: none;
  stroke: var(--on-frame);
  stroke-width: 2.5;
}
.gate-arrow {
  fill: none;
  stroke: var(--on-frame);
  stroke-width: 2;
}
.compact .fill {
  stroke-width: 1.5;
}

.box {
  fill: none;
  stroke-width: 1.2;
}
.box-moving {
  stroke: rgb(245 243 238 / 0.45);
}
.box-still {
  stroke: rgb(245 243 238 / 0.8);
}
.box-ok {
  stroke: var(--frame-ok);
}
.box-warn {
  stroke: var(--frame-warn);
  stroke-width: 1.6;
}
.box-due {
  stroke: var(--frame-due);
  stroke-width: 2;
}
.box-off {
  stroke: var(--frame-off);
}

.zlabel {
  position: absolute;
  transform: translate(0, -115%);
  padding: 0 5px;
  border-radius: var(--r-s);
  background: rgb(13 12 11 / 0.72);
  color: var(--on-frame);
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
  pointer-events: none;
}
.tag {
  position: absolute;
  transform: translate(-50%, calc(-100% - 4px));
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  padding: 2px 4px 3px;
  border-radius: var(--r-s);
  background: rgb(13 12 11 / 0.82);
  color: var(--on-frame);
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
  pointer-events: none;
  border-bottom: 2px solid transparent;
}
.compact .tag {
  font-size: 11px;
  gap: 3px;
  padding: 1px 3px 2px;
}
.tag .lim {
  opacity: 0.6;
  font-weight: 500;
}
.tag .bar {
  flex-basis: 100%;
  height: 2px;
  background: rgb(245 243 238 / 0.2);
}
.tag .bar span {
  display: block;
  height: 100%;
  background: currentColor;
}
.tone-ok {
  color: var(--frame-ok-ink);
}
.tone-warn {
  color: var(--frame-warn-ink);
}
.tone-due {
  color: var(--frame-due-ink);
  border-bottom-color: var(--frame-due);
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
  background: rgb(13 12 11 / 0.7);
}
@container (max-width: 260px) {
  .tag .lim {
    display: none;
  }
}
</style>
