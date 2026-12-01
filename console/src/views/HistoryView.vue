<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Snapshot } from '../api/types'
import { useLive } from '../stores/live'
import { useAsync } from '../lib/useAsync'
import { dayStart, formatDate, formatTime, isoDay } from '../lib/format'
import { useWords } from '../lib/words'
import StateBlock from '../components/StateBlock.vue'

const live = useLive()
const route = useRoute()
const { t } = useI18n()
const { describe, en } = useWords()

const cameraFilter = () => Number(route.query.camera_id) || ('' as const)
const dayFilter = () => typeof route.query.day === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(route.query.day)
  ? route.query.day : isoDay(Date.now() / 1000)
const f = ref({
  camera_id: cameraFilter(),
  colour: '', body: '', module: '', reason: '',
  day: dayFilter(),
})
watch(() => route.query, () => {
  f.value.camera_id = cameraFilter()
  f.value.day = dayFilter()
})
const from = computed(() => dayStart(f.value.day))
const to = computed(() => from.value + 86400)
const limit = ref(120)
const params = computed(() => ({
  camera_id: f.value.camera_id || undefined, colour: f.value.colour || undefined,
  body: f.value.body || undefined, module: f.value.module || undefined, reason: f.value.reason || undefined,
  from: from.value, to: to.value, limit: limit.value,
}))
const q = useAsync(() => api.history(params.value))
const tl = useAsync(() => api.timeline({ camera_id: f.value.camera_id || undefined, from: from.value, to: to.value, bucket: 600 }))
let timer: number | undefined
watch(() => ({ ...f.value }), () => {
  window.clearTimeout(timer)
  timer = window.setTimeout(() => {
    if (limit.value === 120) void q.run()
    else limit.value = 120
    void tl.run()
  }, 250)
}, { deep: true })
watch(limit, () => void q.run())
onBeforeUnmount(() => window.clearTimeout(timer))

const items = computed(() => [...(q.data.value?.items ?? [])].sort((a, b) => a.ts - b.ts))
const scrub = ref<number | null>(null)
watch(() => route.query.snapshot, () => { scrub.value = null })
const current = computed<Snapshot | null>(() => {
  const list = items.value
  if (!list.length) return null
  const linked = list.find((item) => item.id === Number(route.query.snapshot))
  if (linked && scrub.value === null) return linked
  const target = scrub.value ?? list[list.length - 1].ts
  return list.reduce((b, x) => (Math.abs(x.ts - target) < Math.abs(b.ts - target) ? x : b), list[0])
})
watch(items, () => (scrub.value = null))

// ----- timeline scrubber -----
const bar = ref<HTMLDivElement | null>(null)
const maxCount = computed(() => Math.max(1, ...(tl.data.value ?? []).map((b) => b.count)))
let dragging = false
function tsAt(e: PointerEvent): number {
  const r = bar.value!.getBoundingClientRect()
  return from.value + Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * 86400
}
function down(e: PointerEvent): void {
  dragging = true
  bar.value?.setPointerCapture(e.pointerId)
  scrub.value = tsAt(e)
}
function move(e: PointerEvent): void {
  if (dragging) scrub.value = tsAt(e)
}
function up(): void {
  dragging = false
}
function step(d: number): void {
  const list = items.value
  const i = current.value ? list.findIndex((x) => x.id === current.value!.id) : -1
  const next = list[Math.max(0, Math.min(list.length - 1, i + d))]
  if (next) scrub.value = next.ts
}
const cursorPct = computed(() => (current.value ? ((current.value.ts - from.value) / 86400) * 100 : null))
const strip = computed(() => {
  const list = items.value
  const i = current.value ? list.findIndex((x) => x.id === current.value!.id) : 0
  return list.slice(Math.max(0, i - 6), i + 7)
})

const colours = ['white', 'black', 'grey', 'silver', 'red', 'blue', 'green', 'yellow', 'brown', 'beige', 'orange']
const bodies = ['sedan', 'hatchback', 'suv', 'crossover', 'minivan', 'pickup', 'van']
const reasons = ['zone_enter', 'zone_exit', 'violation_start', 'violation', 'space_occupied', 'space_freed', 'gate_in', 'gate_out', 'manual']
</script>

<template>
  <div class="page">
    <header class="page-head"><div><h1>{{ t('nav.history') }}</h1><p class="page-subtitle">{{ t('workspace.history') }}</p></div></header>
    <div class="toolbar">
      <label class="field"><span>{{ t('common.day') }}</span><input v-model="f.day" class="input" type="date" /></label>
      <label class="field"><span>{{ t('common.camera') }}</span>
        <select v-model="f.camera_id" class="select">
          <option value="">{{ t('common.all_cameras') }}</option>
          <option v-for="c in live.cameras" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t('history.colour') }}</span>
        <select v-model="f.colour" class="select"><option value="">{{ t('common.any') }}</option><option v-for="c in colours" :key="c" :value="c">{{ en('colour', c) }}</option></select>
      </label>
      <label class="field"><span>{{ t('history.body') }}</span>
        <select v-model="f.body" class="select"><option value="">{{ t('common.any') }}</option><option v-for="b in bodies" :key="b" :value="b">{{ en('body', b) }}</option></select>
      </label>
      <label class="field"><span>{{ t('history.module') }}</span>
        <select v-model="f.module" class="select">
          <option value="">{{ t('common.any') }}</option>
          <option value="yellow_line">{{ t('module.yellow_line') }}</option>
          <option value="parking">{{ t('module.parking') }}</option>
        </select>
      </label>
      <label class="field"><span>{{ t('history.reason') }}</span>
        <select v-model="f.reason" class="select"><option value="">{{ t('common.any') }}</option><option v-for="r in reasons" :key="r" :value="r">{{ en('reason', r) }}</option></select>
      </label>
    </div>

    <section class="timeline surface-card" :aria-label="t('history.timeline')">
      <h2>{{ t('history.timeline') }}</h2>
      <div class="tl-head small">
        <span class="muted mono">{{ formatDate(from) }}</span>
        <span class="muted">{{ t('history.scrub_hint') }}</span>
      </div>
      <div
        ref="bar"
        class="tl-bar"
        tabindex="0"
        role="slider"
        :aria-valuemin="from"
        :aria-valuemax="to"
        :aria-valuenow="current?.ts ?? from"
        :aria-valuetext="current ? formatTime(current.ts, true) : ''"
        :aria-label="t('history.timeline')"
        @pointerdown="down"
        @pointermove="move"
        @pointerup="up"
        @pointercancel="up"
        @keydown.left.prevent="step(-1)"
        @keydown.right.prevent="step(1)"
      >
        <div v-if="tl.loading.value && !tl.data.value" class="skeleton tl-skel" />
        <span
          v-for="b in tl.data.value ?? []"
          :key="b.ts"
          class="tick"
          :style="{ height: `${b.count ? 12 + (b.count / maxCount) * 88 : 0}%` }"
        />
        <span v-if="cursorPct !== null" class="cursor" :style="{ left: `${cursorPct}%` }">
          <span class="ctime mono">{{ current ? formatTime(current.ts) : '' }}</span>
        </span>
      </div>
      <div class="tl-axis small mono muted">
        <span v-for="h in [0, 3, 6, 9, 12, 15, 18, 21, 24]" :key="h" :style="{ left: `${(h / 24) * 100}%` }">{{ String(h).padStart(2, '0') }}:00</span>
      </div>
      <p v-if="tl.error.value" class="err-text small">{{ tl.error.value }}</p>
    </section>

    <StateBlock
      :loading="q.loading.value && !q.data.value"
      :error="q.error.value"
      :empty="!!q.data.value && !items.length"
      :empty-title="t('history.empty')" icon="history"
      :empty-text="t('history.empty_text')"
      shape="frame"
      @retry="q.run()"
    >
      <div v-if="current" class="viewer">
        <figure class="big">
          <img :src="api.photoUrl(current.id, 'frame')" alt="" />
        </figure>
        <aside class="meta surface-card">
          <p class="when mono"><b>{{ formatTime(current.ts, true) }}</b> <span class="small muted">{{ formatDate(current.ts) }}</span></p>
          <p class="chip plain">{{ en('reason', current.reason) }}</p>
          <div class="crops">
            <img :src="api.photoUrl(current.id, 'car')" alt="" class="car" />
          </div>
          <p class="desc">{{ describe(current) }}</p>
          <dl class="small">
            <div><dt>{{ t('common.camera') }}</dt><dd :class="{ mono: !live.byId.has(current.camera_id) }">{{ live.byId.get(current.camera_id)?.name ?? current.camera_id }}</dd></div>
            <div><dt>{{ t('history.zone') }}</dt><dd>{{ live.zoneById(current.zone_id)?.label ?? '—' }}</dd></div>
            <div><dt>{{ t('history.module') }}</dt><dd>{{ current.module === 'core' ? '—' : t(`module.${current.module}`) }}</dd></div>
            <div><dt>{{ t('history.track') }}</dt><dd class="mono">{{ current.track_id ?? '—' }}</dd></div>
          </dl>
          <div class="actions">
            <button class="btn btn-s" type="button" @click="step(-1)">{{ t('common.prev') }}</button>
            <button class="btn btn-s" type="button" @click="step(1)">{{ t('common.next') }}</button>
          </div>
        </aside>
      </div>
      <div class="strip">
        <button
          v-for="x in strip"
          :key="x.id"
          type="button"
          class="th"
          :class="{ on: x.id === current?.id }"
          @click="scrub = x.ts"
        >
          <img :src="api.photoUrl(x.id, 'frame')" alt="" loading="lazy" />
          <span class="small mono">{{ formatTime(x.ts) }}</span>
        </button>
      </div>
      <p class="small muted">
        {{ t('history.count', { n: items.length, total: q.data.value?.total ?? 0 }) }}
        <button v-if="(q.data.value?.total ?? 0) > items.length" class="btn btn-s" type="button" @click="limit += 120">{{ t('history.more') }}</button>
      </p>
    </StateBlock>
  </div>
</template>

<style scoped>
.toolbar .field {
  min-width: 130px;
}
.timeline {
  margin-bottom: 24px;
  padding-bottom: 24px;
}
.timeline h2 { margin-bottom: 10px; }
.tl-head {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 4px 12px;
  margin-bottom: 23px;
}
.tl-bar {
  position: relative;
  display: flex;
  align-items: flex-end;
  gap: 1px;
  height: 56px;
  cursor: ew-resize;
  touch-action: none;
  border-bottom: 1px solid var(--line-strong);
}
.tl-skel {
  position: absolute;
  inset: 0;
}
.tick {
  flex: 1;
  background: var(--ink-2);
  opacity: 0.5;
}
.cursor {
  position: absolute;
  top: -4px;
  bottom: -4px;
  width: 2px;
  margin-left: -1px;
  background: var(--accent-line);
  pointer-events: none;
}
.ctime {
  position: absolute;
  top: -18px;
  left: 50%;
  transform: translateX(-50%);
  padding: 0 4px;
  border-radius: var(--r-s);
  background: var(--accent);
  color: var(--accent-ink);
  font-size: var(--fs-xs);
  font-weight: var(--weight-semibold);
}
.tl-axis {
  position: relative;
  height: 14px;
  margin-top: 4px;
}
.tl-axis span {
  position: absolute;
  transform: translateX(-50%);
}
.tl-axis span:first-child {
  transform: none;
}
.tl-axis span:last-child {
  transform: translateX(-100%);
}
.viewer {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: 16px;
  align-items: start;
}
.big {
  margin: 0;
}
.big img {
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  border-radius: var(--r-m);
  display: block;
  background: var(--sunken);
}
.meta {
  display: flex;
  flex-direction: column;
  gap: 10px;
  align-items: flex-start;
}
.when b {
  font-size: var(--fs-l);
}
.crops {
  display: flex;
  gap: 8px;
  align-items: flex-end;
}
.crops .car {
  width: 120px;
  border-radius: var(--r-s);
}
.desc {
  font-size: var(--fs-l);
  font-weight: var(--weight-semibold);
}
dl {
  margin: 0;
  width: 100%;
}
dl div {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  padding: 4px 0;
  border-bottom: 1px solid var(--line);
}
dt {
  color: var(--muted);
}
dd {
  margin: 0;
  text-align: right;
}
.strip {
  display: flex;
  gap: 6px;
  margin: 12px 0 8px;
  overflow-x: auto;
  padding-bottom: 4px;
}
.th {
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 3px;
  border: 1px solid transparent;
  border-radius: var(--r-s);
  background: none;
  color: var(--ink-2);
  cursor: pointer;
  font: inherit;
}
.th img {
  width: 120px;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  border-radius: var(--r-s);
}
.th.on {
  border-color: var(--accent-line);
  background: var(--accent-soft);
}
@media (max-width: 900px) {
  .viewer {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 500px) {
  .toolbar { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); padding: 12px; }
  .toolbar .field { min-width: 0; }
  .tl-axis span:nth-child(even) { display: none; }
}
</style>
