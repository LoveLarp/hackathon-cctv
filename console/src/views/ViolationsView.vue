<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Category, Violation, ViolationStatus } from '../api/types'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { errorText, useAsync } from '../lib/useAsync'
import { dayStart, formatDateTime, formatKzt, formatTime, groupDigits } from '../lib/format'
import { useWords } from '../lib/words'
import StateBlock from '../components/StateBlock.vue'
import ZoneSwatch from '../components/ZoneSwatch.vue'
import Icon from '../components/Icon.vue'

// What a camera cannot know (ПДД: boarding, loading, a forced stop...) is why every case is reviewed.
const rejectReasons = ['passengers', 'loading', 'forced_stop', 'emergency', 'police', 'false_detection', 'other'] as const
const categories: Category[] = ['taxi', 'route', 'municipal', 'emergency', 'subscriber', 'resident', 'disabled', 'staff']

const live = useLive()
const s = useSession()
const toast = useToast()
const route = useRoute()
const router = useRouter()
const { t } = useI18n()
const { describe, zoneCode, duration, en } = useWords()

const status = ref<ViolationStatus | ''>('pending')
const cameraId = ref<number | ''>('')
// Nothing is hidden by default: every flagged violation is listed (newest first), whatever its status;
// the date range only narrows it down. `limit` grows with "show more".
const dayFrom = ref('')
const dayTo = ref('')
const limit = ref(200)
const range = computed(() => ({
  from: dayFrom.value ? dayStart(dayFrom.value) : undefined,
  to: dayTo.value ? dayStart(dayTo.value) + 86400 : undefined,
}))
const q = useAsync(() => api.violations({
  status: status.value || undefined, camera_id: cameraId.value || undefined, ...range.value, limit: limit.value,
}))
const settings = useAsync(() => api.settings())
watch([status, cameraId, dayFrom, dayTo], () => {
  limit.value = 200
  void q.run()
})
watch(limit, () => void q.run())
const total = computed(() => q.data.value?.total ?? 0)
watch(() => live.violationTick, () => void q.run())

const items = computed(() => q.data.value?.items ?? [])
const selectedId = ref<number | null>(route.query.id ? Number(route.query.id) : null)
const current = computed<Violation | null>(() => items.value.find((v) => v.id === selectedId.value) ?? null)
watch(items, (list) => {
  if (!list.length) return
  if (!selectedId.value || !list.some((v) => v.id === selectedId.value)) selectedId.value = list[0].id
})
watch(selectedId, (id) => {
  rejecting.value = false
  if (id && Number(route.query.id) !== id) void router.replace({ query: { ...route.query, id } })
})

function select(delta: number): void {
  const i = items.value.findIndex((v) => v.id === selectedId.value)
  const next = items.value[Math.max(0, Math.min(items.value.length - 1, i + delta))]
  if (next) selectedId.value = next.id
}

// ----- decisions -----
const busy = ref(false)
const rejecting = ref(false)
const reason = ref<string>('')
const reasonText = ref('')

function replace(v: Violation): void {
  if (!q.data.value) return
  const list = q.data.value.items.map((x) => (x.id === v.id ? v : x))
  q.data.value = { ...q.data.value, items: list }
}
function advanceFrom(id: number): void {
  const list = items.value
  const i = list.findIndex((v) => v.id === id)
  const rest = list.filter((v) => v.id !== id)
  if (status.value === 'pending' && q.data.value) q.data.value = { items: rest, total: rest.length }
  const next = rest[Math.min(i, rest.length - 1)]
  selectedId.value = next?.id ?? null
  void live.loadPending()
}

async function confirm(): Promise<void> {
  const v = current.value
  if (!v || v.status !== 'pending' || busy.value) return
  busy.value = true
  try {
    replace(await api.confirmViolation(v.id))
    toast.push(t('yl.confirmed_toast', { what: `${zoneCode(v.zone_kind)} · ${describe(v)}` }), 'ok')
    advanceFrom(v.id)
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    busy.value = false
  }
}
async function reject(): Promise<void> {
  const v = current.value
  if (!v || !reason.value) return
  busy.value = true
  try {
    const r = reason.value === 'other' ? reasonText.value.trim() || 'other' : reason.value
    replace(await api.rejectViolation(v.id, r))
    toast.push(t('yl.rejected_toast'), 'ok')
    rejecting.value = false
    reason.value = ''
    reasonText.value = ''
    advanceFrom(v.id)
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    busy.value = false
  }
}
async function setCategory(ev: Event): Promise<void> {
  const v = current.value
  if (!v) return
  const val = (ev.target as HTMLSelectElement).value as Category | ''
  busy.value = true
  try {
    replace(await api.setViolationCategory(v.id, val || null))
    toast.push(t('cat.saved'), 'ok')
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    busy.value = false
  }
}

function reasonLabel(r: string | null): string {
  if (!r) return ''
  return (rejectReasons as readonly string[]).includes(r) ? t(`yl.reason.${r}`) : r
}

function onKey(e: KeyboardEvent): void {
  const el = e.target as HTMLElement | null
  if (el && (el.tagName === 'INPUT' || el.tagName === 'SELECT' || el.tagName === 'TEXTAREA')) return
  if (e.ctrlKey || e.metaKey || e.altKey) return
  const k = e.key.toLowerCase()
  if (k === 'j' || k === 'arrowdown') { e.preventDefault(); select(1) }
  else if (k === 'k' || k === 'arrowup') { e.preventDefault(); select(-1) }
  else if (!s.canAct || current.value?.status !== 'pending') return
  else if (k === 'c') void confirm()
  else if (k === 'r') rejecting.value = true
}
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

const mrp = computed(() => settings.data.value?.mrp_kzt ?? 4325)
function limitOf(v: Violation): number {
  const own = live.zoneById(v.zone_id)?.params.grace_s
  if (typeof own === 'number') return own
  const yl = settings.data.value?.yl
  if (!yl) return v.flagged_ts - v.started_ts
  return v.zone_kind === 'yellow_1_4' ? yl.grace_1_4 : v.zone_kind === 'yellow_1_10' ? yl.limit_1_10 : yl.grace_1_17
}
const tabs: { key: ViolationStatus | ''; label: string }[] = [
  { key: 'pending', label: 'enum.vstatus.pending' },
  { key: 'confirmed', label: 'enum.vstatus.confirmed' },
  { key: 'rejected', label: 'enum.vstatus.rejected' },
  { key: '', label: 'yl.history_tab' },
]
const shot = (v: Violation) => v.snapshot_ids[1] ?? v.snapshot_ids[0]
</script>

<template>
  <div class="page vq">
    <div class="page-head">
      <h1>{{ t('yl.title') }}</h1>
      <a class="btn btn-s" :href="api.violationsExportUrl({ status: status || undefined, camera_id: cameraId || undefined, ...range }, s.lang)" target="_blank" rel="noopener">
        <Icon name="download" :size="14" />{{ t('common.export_csv') }}
      </a>
    </div>

    <div class="cols">
      <section class="listcol">
        <div class="tabs" role="tablist">
          <button v-for="tb in tabs" :key="tb.key" type="button" role="tab" :aria-selected="status === tb.key" @click="status = tb.key">
            {{ t(tb.label) }}<span v-if="tb.key === 'pending'" class="num muted cnt">{{ live.pendingTotal || live.pending.length }}</span>
          </button>
        </div>
        <select v-model="cameraId" class="select" :aria-label="t('common.camera')">
          <option value="">{{ t('common.all_cameras') }}</option>
          <option v-for="c in live.cameras.filter((x) => x.modules.includes('yellow_line'))" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
        <div class="range">
          <label class="small"><span class="muted">{{ t('yl.date_from') }}</span> <input v-model="dayFrom" class="input" type="date" :max="dayTo || undefined" /></label>
          <label class="small"><span class="muted">{{ t('yl.date_to') }}</span> <input v-model="dayTo" class="input" type="date" :min="dayFrom || undefined" /></label>
        </div>
        <StateBlock
          :loading="q.loading.value && !q.data.value"
          :error="q.error.value"
          :empty="!!q.data.value && !items.length"
          :empty-title="status === 'pending' ? t('yl.queue_empty') : t('yl.none_found')"
          :empty-text="status === 'pending' ? t('yl.queue_empty_text') : undefined"
          @retry="q.run()"
        >
          <ul class="vlist" role="listbox" :aria-label="t('yl.title')" :title="t('yl.k_list')">
            <li v-for="v in items" :key="v.id" role="option" :aria-selected="v.id === selectedId">
              <button type="button" class="vrow" :class="{ sel: v.id === selectedId }" @click="selectedId = v.id">
                <img :src="api.photoUrl(shot(v), 'car')" alt="" class="thumb" loading="lazy" />
                <span class="vmain">
                  <span class="line1"><b class="num">{{ zoneCode(v.zone_kind) }}</b> <span class="ell">{{ live.byId.get(v.camera_id)?.name }}</span></span>
                  <span class="small">{{ describe(v) }} · {{ duration(v.duration_s) }}</span>
                  <span class="small muted num">{{ formatDateTime(v.flagged_ts) }}<template v-if="v.status !== 'pending'"> · {{ en('vstatus', v.status) }}</template></span>
                </span>
              </button>
            </li>
          </ul>
          <div v-if="total" class="more small muted">
            <span class="num">{{ t('yl.shown_of', { n: items.length, total }) }}</span>
            <button v-if="items.length < total" type="button" class="btn btn-s" @click="limit += 200">{{ t('yl.show_more') }}</button>
          </div>
        </StateBlock>
      </section>

      <section class="review" :aria-label="t('yl.review')">
        <div v-if="!current" class="nosel muted">{{ items.length ? t('yl.pick') : '' }}</div>
        <template v-else>
          <header class="rhead">
            <div>
              <h2 class="zone-title">
                <ZoneSwatch :kind="current.zone_kind" :width="40" />
                <span class="num">{{ zoneCode(current.zone_kind) }}</span>
                <span>{{ t(`yl.rule_${current.zone_kind}`) }}</span>
              </h2>
              <p class="small muted">{{ live.byId.get(current.camera_id)?.name }} · {{ live.byId.get(current.camera_id)?.location }}</p>
            </div>
            <a class="btn btn-s btn-quiet" :href="api.evidenceUrl(current.id, s.lang)" target="_blank" rel="noopener"><Icon name="pdf" :size="14" />{{ t('yl.evidence_pdf') }}</a>
          </header>

          <div class="shots">
            <figure>
              <img :src="api.photoUrl(current.snapshot_ids[0], 'frame')" alt="" />
              <figcaption class="small">{{ t('yl.before') }} <b class="num">{{ formatTime(current.started_ts, true) }}</b></figcaption>
            </figure>
            <figure>
              <img :src="api.photoUrl(shot(current), 'frame')" alt="" />
              <figcaption class="small">{{ t('yl.after') }} <b class="num">{{ formatTime(current.flagged_ts, true) }}</b></figcaption>
            </figure>
          </div>

          <div class="facts">
            <img :src="api.photoUrl(shot(current), 'car')" alt="" class="carcrop" />
            <div class="fact-text">
              <p class="stood">{{ t('yl.stood_of', { d: duration(current.duration_s), l: duration(limitOf(current)) }) }}</p>
              <p class="desc">{{ describe(current) }}</p>
              <p class="small muted">{{ current.ended_ts ? t('yl.left_at', { t: formatTime(current.ended_ts) }) : t('yl.left_still') }}</p>
              <label v-if="s.canAct" class="cat small">
                <span class="muted">{{ t('cat.label') }}</span>
                <select class="select" :value="current.category ?? ''" :disabled="busy" @change="setCategory">
                  <option value="">{{ t('cat.none') }}</option>
                  <option v-for="c in categories" :key="c" :value="c">{{ t(`enum.category.${c}`) }}</option>
                </select>
              </label>
            </div>
            <div class="fine">
              <span class="small muted">{{ t('yl.fine_ref') }}</span>
              <b class="num">{{ formatKzt(current.fine_kzt) }}</b>
              <span class="small muted num">{{ current.fine_mrp }} {{ t('yl.mrp') }} × {{ groupDigits(mrp) }} ₸</span>
            </div>
          </div>
          <p class="small muted legal">{{ t('yl.legal_note') }}</p>

          <footer v-if="current.status === 'pending' && s.canAct" class="decide">
            <template v-if="!rejecting">
              <button class="btn btn-primary big-btn" type="button" :disabled="busy" :title="t('yl.k_key', { k: 'C' })" @click="confirm">
                <Icon name="check" :size="16" />{{ t('yl.confirm') }}
              </button>
              <button class="btn big-btn" type="button" :disabled="busy" :title="t('yl.k_key', { k: 'R' })" @click="rejecting = true">
                <Icon name="x" :size="16" />{{ t('yl.reject') }}
              </button>
            </template>
            <form v-else class="reject" @submit.prevent="reject">
              <p class="label">{{ t('yl.reject_why') }}</p>
              <div class="reasons">
                <label v-for="r in rejectReasons" :key="r" class="reason" :class="{ on: reason === r }">
                  <input v-model="reason" type="radio" name="reason" :value="r" class="sr-only" />{{ t(`yl.reason.${r}`) }}
                </label>
              </div>
              <input v-if="reason === 'other'" v-model="reasonText" class="input" :placeholder="t('yl.reason_text')" />
              <div class="actions">
                <button class="btn btn-primary" type="submit" :disabled="!reason || busy">{{ t('yl.reject_confirm') }}</button>
                <button class="btn btn-quiet" type="button" @click="rejecting = false">{{ t('common.cancel') }}</button>
              </div>
            </form>
          </footer>
          <footer v-else-if="current.status !== 'pending'" class="decided">
            <b :class="current.status === 'confirmed' ? 'ok-text' : 'muted'">{{ en('vstatus', current.status) }}</b>
            <span v-if="current.reject_reason" class="muted">{{ reasonLabel(current.reject_reason) }}</span>
          </footer>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.cols {
  display: grid;
  grid-template-columns: 380px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
.listcol {
  position: sticky;
  top: 60px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-height: calc(100vh - 72px);
}
.listcol .tabs button {
  padding: 8px 8px;
  font-size: var(--fs-s);
}
.cnt {
  margin-left: 5px;
}
.range {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.range label {
  display: flex;
  align-items: center;
  gap: 6px;
}
.range .input {
  width: auto;
}
.more {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 8px 2px 0;
}
.vlist {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
}
.vrow {
  display: flex;
  gap: 12px;
  width: 100%;
  padding: 10px 12px;
  border: 0;
  border-bottom: 1px solid var(--line);
  background: none;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.vrow:hover {
  background: var(--hover);
}
.vrow.sel {
  background: var(--accent-soft);
}
.thumb {
  width: 72px;
  height: 54px;
  object-fit: cover;
  border-radius: var(--r-s);
  flex: none;
  background: var(--sunken);
}
.vmain {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.line1 {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
.ell {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
  flex: 1;
}
.review {
  min-width: 0;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
}
.nosel {
  padding: 40px 0;
  text-align: center;
}
.rhead {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 12px;
}
.zone-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 2px 0;
  flex-wrap: wrap;
}
.shots {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
}
figure {
  margin: 0;
}
.shots img {
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  border-radius: var(--r-s);
  background: var(--sunken);
  display: block;
}
figcaption {
  margin-top: 4px;
}
.facts {
  display: grid;
  grid-template-columns: 140px minmax(0, 1fr) auto;
  gap: 16px;
  align-items: start;
  margin-top: 14px;
}
.carcrop {
  width: 140px;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border-radius: var(--r-s);
  background: var(--sunken);
}
.fact-text {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.stood {
  font-size: var(--fs-xl);
  font-weight: 700;
  line-height: 1.25;
}
.desc {
  font-size: var(--fs-l);
  color: var(--ink-2);
}
.cat {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
}
.cat .select {
  width: auto;
}
.fine {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 2px;
  padding: 10px 14px;
  border-radius: var(--r-s);
  background: var(--sunken);
}
.fine b {
  font-size: var(--fs-xl);
}
.ok-text {
  color: var(--ok);
}
.legal {
  margin-top: 10px;
}
.decide,
.decided {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
/* The decision is the one thing to do on this screen: keep it in reach on a 768 px monitor. */
.decide {
  position: sticky;
  bottom: 0;
  z-index: 2;
  margin: 16px -16px -16px;
  padding: 12px 16px;
  border-radius: 0 0 var(--r-m) var(--r-m);
  background: var(--surface);
}
.big-btn {
  min-height: 40px;
  padding: 0 18px;
}
.reject {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
}
.reasons {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.reason {
  display: inline-flex;
  align-items: center;
  min-height: var(--control-h-s);
  padding: 0 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-s);
  cursor: pointer;
  font-size: var(--fs-s);
  font-weight: 600;
}
.reason.on {
  border-color: var(--accent-line);
  background: var(--accent-soft);
}
.reason:focus-within {
  outline: 2px solid var(--focus);
}
@media (max-width: 1100px) {
  .facts {
    grid-template-columns: 120px minmax(0, 1fr);
  }
  .carcrop {
    width: 120px;
  }
  .fine {
    grid-column: 1 / -1;
    align-items: flex-start;
  }
}
@media (max-width: 860px) {
  .cols {
    grid-template-columns: minmax(0, 1fr);
  }
  .listcol {
    position: static;
    max-height: 420px;
  }
}
@media (max-width: 480px) {
  .shots {
    grid-template-columns: 1fr;
  }
}
</style>
