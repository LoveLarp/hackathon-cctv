<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { LiveSocket } from '../api'
import type { ModuleName, TestEvent, TestJob, Zone, ZoneKind } from '../api/types'
import { errorText } from '../lib/useAsync'
import { formatClock, formatKzt } from '../lib/format'
import { useWords } from '../lib/words'
import { ALL_KINDS } from '../lib/zones'
import GeometryEditor from '../components/GeometryEditor.vue'
import PlateText from '../components/PlateText.vue'
import Icon from '../components/Icon.vue'

const { t } = useI18n()
const { en, describe } = useWords()

type Stage = 'upload' | 'zones' | 'processing' | 'done'
const stage = ref<Stage>('upload')
const file = ref<File | null>(null)
const modules = ref<ModuleName[]>(['yellow_line', 'parking'])
const speedup = ref(10)
const jobId = ref<string | null>(null)
const zones = ref<Zone[]>([])
const job = ref<TestJob | null>(null)
const events = ref<TestEvent[]>([])
const busy = ref(false)
const error = ref<string | null>(null)
const dragOver = ref(false)
let socket: LiveSocket | null = null
let poll: number | undefined

const kinds = computed<ZoneKind[]>(() => ALL_KINDS.filter((k) =>
  k.startsWith('yellow') ? modules.value.includes('yellow_line') : k === 'space' || k === 'gate' ? modules.value.includes('parking') : true))

function pick(f: File | null | undefined): void {
  error.value = null
  if (!f) return
  if (!f.type.startsWith('video/') && !/\.(mp4|mkv|avi|mov|webm)$/i.test(f.name)) {
    error.value = t('testing.bad_type')
    return
  }
  file.value = f
}

async function upload(): Promise<void> {
  if (!file.value || !modules.value.length) return
  busy.value = true
  error.value = null
  try {
    const r = await api.createJob(file.value, modules.value, speedup.value)
    jobId.value = r.job_id
    zones.value = []
    stage.value = 'zones'
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

async function start(): Promise<void> {
  if (!jobId.value) return
  busy.value = true
  error.value = null
  try {
    await api.putJobZones(jobId.value, zones.value.map((z) => ({ ...z, id: z.id > 0 ? z.id : 0 })))
    await api.startJob(jobId.value)
    stage.value = 'processing'
    job.value = { state: 'processing', progress: 0, fps: 0, events_count: 0, error: null }
    socket = api.socket()
    const id = jobId.value
    socket.on('test_progress', (m) => {
      if (m.job_id !== id || !job.value) return
      job.value = { ...job.value, progress: m.progress, state: m.state }
      if (m.state === 'done') void finish()
    })
    poll = window.setInterval(async () => {
      try {
        job.value = await api.job(id)
        if (job.value.state === 'done') void finish()
        if (job.value.state === 'error') {
          window.clearInterval(poll)
          error.value = job.value.error ?? t('testing.failed')
        }
      } catch {
        /* the socket keeps the bar moving */
      }
    }, 1500)
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}

let finishing = false
async function finish(): Promise<void> {
  if (finishing || !jobId.value) return
  finishing = true
  window.clearInterval(poll)
  socket?.close()
  socket = null
  try {
    events.value = await api.jobEvents(jobId.value)
    stage.value = 'done'
  } catch (e) {
    error.value = errorText(e)
    finishing = false
  }
}
onBeforeUnmount(() => {
  window.clearInterval(poll)
  socket?.close()
})

// ----- synced playback -----
const video = ref<HTMLVideoElement | null>(null)
const now = ref(0)
const list = ref<HTMLOListElement | null>(null)
const activeIndex = computed(() => {
  let idx = -1
  events.value.forEach((e, i) => {
    if (e.video_t <= now.value + 0.05) idx = i
  })
  return idx
})
function onTime(): void {
  now.value = video.value?.currentTime ?? 0
  const el = list.value?.children[activeIndex.value] as HTMLElement | undefined
  el?.scrollIntoView({ block: 'nearest' })
}
function seek(tSec: number): void {
  if (video.value) {
    video.value.currentTime = Math.max(0, tSec - 0.5)
    void video.value.play().catch(() => undefined)
  }
}
const violations = computed(() => events.value.filter((e) => e.type === 'violation_candidate').length)
const closed = computed(() => events.value.filter((e) => e.type === 'session_close'))
const revenue = computed(() => closed.value.reduce((a, e) => a + Number(e.data.amount_kzt ?? 0), 0))
const zoneLabel = (id: number | null) => zones.value.find((z) => z.id === id)?.label ?? (id ? `#${id}` : '')
function eventTone(e: TestEvent): string {
  return e.type === 'violation_candidate' ? 'due' : e.type === 'session_close' ? 'ok' : ''
}
function reset(): void {
  stage.value = 'upload'
  jobId.value = null
  job.value = null
  events.value = []
  finishing = false
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <h1>{{ t('testing.title') }}</h1>
      <button v-if="stage !== 'upload'" class="btn" type="button" @click="reset">{{ t('testing.new') }}</button>
    </div>
    <ol class="crumbs small">
      <li v-for="(st, i) in ['upload', 'zones', 'processing', 'done']" :key="st" :class="{ on: stage === st }">{{ i + 1 }} · {{ t(`testing.s_${st}`) }}</li>
    </ol>

    <section v-if="stage === 'upload'" class="pane">
      <p class="muted">{{ t('testing.intro') }}</p>
      <label class="drop" :class="{ over: dragOver, has: file }" @dragover.prevent="dragOver = true" @dragleave="dragOver = false" @drop.prevent="dragOver = false; pick($event.dataTransfer?.files[0])">
        <Icon name="upload" :size="28" />
        <b v-if="file">{{ file.name }}</b>
        <b v-else>{{ t('testing.drop') }}</b>
        <span class="small muted">{{ file ? `${(file.size / 1048576).toFixed(1)} MB` : t('testing.formats') }}</span>
        <input type="file" accept="video/*" class="sr-only" @change="pick(($event.target as HTMLInputElement).files?.[0])" />
      </label>
      <div class="opts">
        <div class="field">
          <span>{{ t('cameras.modules') }}</span>
          <label class="check"><input v-model="modules" type="checkbox" value="yellow_line" />{{ t('module.yellow_line') }}</label>
          <label class="check"><input v-model="modules" type="checkbox" value="parking" />{{ t('module.parking') }}</label>
        </div>
        <label class="field speed">
          <span>{{ t('testing.speedup') }}: <b class="num">×{{ speedup }}</b></span>
          <input v-model.number="speedup" type="range" min="1" max="60" step="1" />
          <span class="hint num">{{ t('testing.speedup_hint', { s: Math.round(300 / speedup), g: Math.round((15 * 60) / speedup) }) }}</span>
        </label>
      </div>
      <p v-if="error" class="err-text" role="alert">{{ error }}</p>
      <div class="actions">
        <button class="btn btn-primary" type="button" :disabled="!file || !modules.length || busy" @click="upload">
          {{ busy ? t('testing.uploading') : t('testing.upload') }}
        </button>
      </div>
    </section>

    <section v-else-if="stage === 'zones' && jobId" class="pane">
      <p class="muted">{{ t('testing.zones_hint') }}</p>
      <GeometryEditor v-model:zones="zones" :image-url="api.firstFrameUrl(jobId)" :camera-id="0" :kinds="kinds" />
      <p v-if="error" class="err-text" role="alert">{{ error }}</p>
      <div class="actions">
        <span class="small muted">{{ t('testing.zones_n', { n: zones.length }) }} · ×{{ speedup }}</span>
        <button class="btn btn-primary" type="button" :disabled="!zones.length || busy" @click="start">{{ t('testing.process') }}</button>
      </div>
    </section>

    <section v-else-if="stage === 'processing'" class="pane" aria-live="polite">
      <h2>{{ t('testing.processing') }}</h2>
      <div class="progress" role="progressbar" :aria-valuenow="Math.round((job?.progress ?? 0) * 100)" aria-valuemin="0" aria-valuemax="100">
        <span :style="{ width: `${(job?.progress ?? 0) * 100}%` }" />
      </div>
      <p class="num">
        <b>{{ Math.round((job?.progress ?? 0) * 100) }}%</b>
        <span class="muted"> · {{ t('testing.fps', { n: (job?.fps ?? 0).toFixed(1) }) }} · {{ t('testing.events_so_far', { n: job?.events_count ?? 0 }) }}</span>
      </p>
      <p class="small muted">{{ t('testing.processing_hint') }}</p>
      <p v-if="error" class="err-text" role="alert">{{ error }}</p>
    </section>

    <section v-else-if="stage === 'done' && jobId" class="done">
      <div class="player">
        <video ref="video" :src="api.annotatedUrl(jobId)" controls playsinline @timeupdate="onTime" @seeked="onTime" />
        <p class="summary num">
          {{ t('testing.result', { n: events.length }) }} ·
          <template v-if="modules.includes('yellow_line')">{{ t('testing.result_viol', { n: violations }) }} · </template>
          <template v-if="modules.includes('parking')">{{ t('testing.result_pk', { n: closed.length, kzt: formatKzt(revenue) }) }}</template>
        </p>
        <div class="actions">
          <a class="btn" :href="api.annotatedUrl(jobId)" download><Icon name="download" :size="16" />{{ t('testing.dl_mp4') }}</a>
          <a class="btn" :href="api.jobEventsCsvUrl(jobId)" download="events.csv"><Icon name="download" :size="16" />{{ t('testing.dl_csv') }}</a>
        </div>
        <p v-if="api.mocked" class="small muted">{{ t('testing.mock_note') }}</p>
      </div>
      <aside class="events">
        <h3>{{ t('testing.events') }} <span class="muted num">{{ events.length }}</span></h3>
        <p v-if="!events.length" class="muted small">{{ t('testing.no_events') }}</p>
        <ol ref="list" class="elist">
          <li v-for="(e, i) in events" :key="i">
            <button type="button" class="erow" :class="[{ on: i === activeIndex, past: i < activeIndex }, eventTone(e)]" @click="seek(e.video_t)">
              <span class="vt num">{{ formatClock(e.video_t) }}</span>
              <span class="emain">
                <span class="etype">{{ en('event', e.type) }}</span>
                <span class="small muted">{{ zoneLabel(e.zone_id) }}<template v-if="e.data.amount_kzt !== undefined"> · {{ formatKzt(Number(e.data.amount_kzt)) }}</template></span>
                <span class="small muted">{{ describe(e) }}</span>
              </span>
              <PlateText :plate="e.plate" size="s" />
            </button>
          </li>
        </ol>
      </aside>
    </section>
  </div>
</template>

<style scoped>
.crumbs {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  color: var(--muted);
  font-weight: 600;
}
.crumbs .on {
  color: var(--ink);
  text-decoration: underline;
  text-decoration-color: var(--accent);
  text-decoration-thickness: 3px;
  text-underline-offset: 6px;
}
.pane {
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-width: 1200px;
}
.drop {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 36px 16px;
  border: 1.5px dashed var(--line-strong);
  border-radius: var(--r-m);
  background: var(--surface);
  cursor: pointer;
  text-align: center;
  overflow-wrap: anywhere;
}
.drop.over,
.drop:focus-within,
.drop.has {
  border-color: var(--accent-line);
}
.drop.over {
  background: var(--accent-soft);
}
.opts {
  display: flex;
  flex-wrap: wrap;
  gap: 16px 40px;
}
.opts .field {
  gap: 6px;
}
.speed {
  min-width: 260px;
}
.actions {
  justify-content: flex-start;
}
.progress {
  height: 10px;
  max-width: 640px;
  background: var(--sunken);
  border-radius: var(--r-s);
  overflow: hidden;
}
.progress span {
  display: block;
  height: 100%;
  background: var(--accent);
  transition: width 400ms linear;
}
.done {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 380px;
  gap: 16px;
  align-items: start;
}
.player {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
video {
  width: 100%;
  border-radius: var(--r-m);
  background: var(--frame-bg);
  aspect-ratio: 16 / 9;
}
.events {
  position: sticky;
  top: 60px;
  max-height: calc(100vh - 80px);
  display: flex;
  flex-direction: column;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
}
.elist {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
  overflow-y: auto;
}
.erow {
  display: grid;
  grid-template-columns: 48px 1fr auto;
  gap: 8px;
  align-items: start;
  width: 100%;
  padding: 7px 4px;
  border: 0;
  border-bottom: 1px solid var(--line);
  background: none;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.erow:hover {
  background: var(--sunken);
}
.erow.past {
  opacity: 0.6;
}
.erow.on {
  background: var(--accent-soft);
  opacity: 1;
}
.vt {
  font-weight: 700;
  color: var(--muted);
}
.emain {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.etype {
  font-weight: 600;
}
.erow.due .etype {
  color: var(--due);
}
.erow.ok .etype {
  color: var(--ok);
}
@media (max-width: 1000px) {
  .done {
    grid-template-columns: minmax(0, 1fr);
  }
  .events {
    position: static;
    max-height: 420px;
  }
}
</style>
