<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Violation, ViolationStatus } from '../api/types'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { errorText, useAsync } from '../lib/useAsync'
import { formatClock, formatDateTime, formatKzt, formatTime, groupDigits } from '../lib/format'
import { useWords } from '../lib/words'
import { isValidPlate, normalizePlate } from '../lib/plate'
import StateBlock from '../components/StateBlock.vue'
import PlateText from '../components/PlateText.vue'
import ZoneSwatch from '../components/ZoneSwatch.vue'
import Icon from '../components/Icon.vue'

// What a camera cannot know (ПДД: boarding, loading, a forced stop...) is why every case is reviewed.
const rejectReasons = ['passengers', 'loading', 'forced_stop', 'emergency', 'police', 'false_detection', 'other'] as const

const live = useLive()
const s = useSession()
const toast = useToast()
const route = useRoute()
const router = useRouter()
const { t } = useI18n()
const { describe, zoneCode, duration, en } = useWords()

const status = ref<ViolationStatus | ''>('pending')
const cameraId = ref<number | ''>('')
const plateQ = ref('')
const q = useAsync(() => api.violations({ status: status.value || undefined, camera_id: cameraId.value || undefined, plate: plateQ.value || undefined }))
const settings = useAsync(() => api.settings())
let debounce: number | undefined
watch([status, cameraId], () => void q.run())
watch(plateQ, () => {
  window.clearTimeout(debounce)
  debounce = window.setTimeout(() => void q.run(), 300)
})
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
  editingPlate.value = false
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
const editingPlate = ref(false)
const plateDraft = ref('')
const plateErr = computed(() => (plateDraft.value && !isValidPlate(normalizePlate(plateDraft.value)) ? t('plate.invalid') : null))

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
  if (!v || v.status !== 'pending' || v.plate === 'NA') return
  busy.value = true
  try {
    replace(await api.confirmViolation(v.id))
    toast.push(t('yl.confirmed_toast', { plate: v.plate }), 'ok')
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
async function savePlate(): Promise<void> {
  const v = current.value
  if (!v || plateErr.value || !plateDraft.value) return
  busy.value = true
  try {
    replace(await api.setViolationPlate(v.id, normalizePlate(plateDraft.value)))
    editingPlate.value = false
    toast.push(t('plate.saved'), 'ok')
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    busy.value = false
  }
}
function startPlateEdit(): void {
  plateDraft.value = current.value?.plate === 'NA' ? '' : current.value?.plate ?? ''
  editingPlate.value = true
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
  else if (k === 'p') startPlateEdit()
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
  { key: '', label: 'common.all' },
]
</script>

<template>
  <div class="page vq">
    <div class="page-head">
      <h1>{{ t('yl.title') }}</h1>
      <a class="btn" :href="api.violationsExportUrl({ status: status || undefined }, s.lang)" target="_blank" rel="noopener">
        <Icon name="download" :size="16" />{{ t('common.export_csv') }}
      </a>
    </div>

    <div class="cols">
      <section class="listcol">
        <div class="tabs" role="tablist">
          <button v-for="tb in tabs" :key="tb.key" type="button" role="tab" :aria-selected="status === tb.key" @click="status = tb.key">
            {{ t(tb.label) }}<span v-if="tb.key === 'pending'" class="num muted cnt">{{ live.pending.length }}</span>
          </button>
        </div>
        <div class="filters">
          <select v-model="cameraId" class="select" :aria-label="t('common.camera')">
            <option value="">{{ t('common.all_cameras') }}</option>
            <option v-for="c in live.cameras.filter((x) => x.modules.includes('yellow_line'))" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
          <input v-model="plateQ" class="input" type="search" :placeholder="t('common.plate_search')" />
        </div>
        <StateBlock
          :loading="q.loading.value && !q.data.value"
          :error="q.error.value"
          :empty="!!q.data.value && !items.length"
          :empty-title="status === 'pending' ? t('yl.queue_empty') : t('yl.none_found')"
          :empty-text="status === 'pending' ? t('yl.queue_empty_text') : undefined"
          @retry="q.run()"
        >
          <ul class="vlist" role="listbox" :aria-label="t('yl.title')">
            <li v-for="v in items" :key="v.id" role="option" :aria-selected="v.id === selectedId">
              <button type="button" class="vrow" :class="{ sel: v.id === selectedId }" @click="selectedId = v.id">
                <img :src="api.photoUrl(v.snapshot_ids[1] ?? v.snapshot_ids[0], 'car')" alt="" class="thumb" loading="lazy" />
                <span class="vmain">
                  <span class="line1">
                    <PlateText :plate="v.plate" size="s" />
                    <span v-if="v.repeat" class="chip due plain">{{ t('yl.repeat') }}</span>
                    <span v-if="v.status !== 'pending'" class="chip" :class="v.status === 'confirmed' ? 'ok' : 'off'">{{ en('vstatus', v.status) }}</span>
                  </span>
                  <span class="line2 small">
                    <ZoneSwatch :kind="v.zone_kind" :width="24" />
                    <b class="num">{{ zoneCode(v.zone_kind) }}</b>
                    <span class="muted ell">{{ live.byId.get(v.camera_id)?.name }}</span>
                  </span>
                  <span class="line3 small muted num">{{ formatDateTime(v.flagged_ts) }} · {{ duration(v.duration_s) }}</span>
                </span>
              </button>
            </li>
          </ul>
        </StateBlock>
        <p class="small muted keyhint"><kbd>J</kbd> <kbd>K</kbd> {{ t('yl.k_move') }} · <kbd>C</kbd> {{ t('yl.confirm') }} · <kbd>R</kbd> {{ t('yl.reject') }} · <kbd>P</kbd> {{ t('plate.edit') }}</p>
      </section>

      <section class="review" :aria-label="t('yl.review')">
        <div v-if="!current" class="nosel muted">{{ items.length ? t('yl.pick') : '' }}</div>
        <template v-else>
          <header class="rhead">
            <div>
              <p class="small muted">#{{ current.id }} · {{ live.byId.get(current.camera_id)?.name }} · {{ live.byId.get(current.camera_id)?.location }}</p>
              <h2 class="zone-title">
                <ZoneSwatch :kind="current.zone_kind" :width="40" />
                <span class="num">{{ zoneCode(current.zone_kind) }}</span>
                <span>{{ t(`yl.rule_${current.zone_kind}`) }}</span>
              </h2>
              <p class="small muted">{{ current.zone_label }}</p>
            </div>
            <a class="btn btn-s" :href="api.evidenceUrl(current.id, s.lang)" target="_blank" rel="noopener"><Icon name="pdf" :size="14" />{{ t('yl.evidence_pdf') }}</a>
          </header>

          <div class="shots">
            <figure>
              <img :src="api.photoUrl(current.snapshot_ids[0], 'frame')" alt="" />
              <figcaption class="small"><b>{{ t('yl.before') }}</b> <span class="num muted">{{ formatTime(current.started_ts, true) }}</span></figcaption>
            </figure>
            <figure>
              <img :src="api.photoUrl(current.snapshot_ids[1] ?? current.snapshot_ids[0], 'frame')" alt="" />
              <figcaption class="small"><b>{{ t('yl.after') }}</b> <span class="num muted">{{ formatTime(current.flagged_ts, true) }}</span></figcaption>
            </figure>
          </div>

          <div class="facts">
            <div class="who">
              <div class="crops">
                <img :src="api.photoUrl(current.snapshot_ids[1] ?? current.snapshot_ids[0], 'car')" alt="" class="carcrop" />
                <img :src="api.photoUrl(current.snapshot_ids[1] ?? current.snapshot_ids[0], 'plate')" alt="" class="platecrop" />
              </div>
              <div class="plate-line">
                <PlateText :plate="current.plate" size="l" />
                <span v-if="current.plate !== 'NA'" class="small muted num">{{ t('plate.conf', { n: Math.round(current.plate_conf * 100) }) }}</span>
                <button v-if="s.canAct && !editingPlate" type="button" class="btn btn-s" @click="startPlateEdit"><Icon name="edit" :size="14" />{{ t('plate.edit') }}</button>
              </div>
              <p v-if="current.plate === 'NA' && !editingPlate" class="na-note">{{ t('plate.na_review') }}</p>
              <form v-if="editingPlate" class="pedit" @submit.prevent="savePlate">
                <input v-model="plateDraft" class="input plate-input" :placeholder="t('plate.placeholder')" :aria-invalid="!!plateErr" autofocus />
                <button class="btn btn-primary btn-s" type="submit" :disabled="busy || !plateDraft || !!plateErr">{{ t('common.save') }}</button>
                <button class="btn btn-quiet btn-s" type="button" @click="editingPlate = false">{{ t('common.cancel') }}</button>
                <span v-if="plateErr" class="err-text">{{ plateErr }}</span>
              </form>
              <p class="desc">{{ describe(current) }}</p>
            </div>

            <dl class="kv num">
              <div><dt>{{ t('yl.started') }}</dt><dd>{{ formatDateTime(current.started_ts, true) }}</dd></div>
              <div><dt>{{ t('yl.flagged') }}</dt><dd>{{ formatDateTime(current.flagged_ts, true) }}</dd></div>
              <div><dt>{{ t('yl.ended') }}</dt><dd>{{ current.ended_ts ? formatDateTime(current.ended_ts, true) : t('yl.still_there') }}</dd></div>
              <div><dt>{{ t('yl.limit') }}</dt><dd>{{ formatClock(limitOf(current)) }}</dd></div>
              <div class="big"><dt>{{ t('yl.duration') }}</dt><dd>{{ formatClock(current.duration_s) }}</dd></div>
              <div class="fine">
                <dt>{{ t('yl.fine_ref') }}</dt>
                <dd>
                  <b>{{ formatKzt(current.fine_kzt) }}</b>
                  <span class="small muted">{{ current.fine_mrp }} {{ t('yl.mrp') }} × {{ groupDigits(mrp) }} ₸<template v-if="current.repeat"> · {{ t('yl.repeat_year') }}</template></span>
                </dd>
              </div>
            </dl>
          </div>
          <p class="small muted legal">{{ t('yl.legal_note') }}</p>

          <footer v-if="current.status === 'pending' && s.canAct" class="decide">
            <template v-if="!rejecting">
              <button class="btn btn-primary big-btn" type="button" :disabled="busy || current.plate === 'NA'" @click="confirm">
                <Icon name="check" :size="16" />{{ t('yl.confirm') }} <kbd>C</kbd>
              </button>
              <button class="btn big-btn" type="button" :disabled="busy" @click="rejecting = true">
                <Icon name="x" :size="16" />{{ t('yl.reject') }} <kbd>R</kbd>
              </button>
              <span v-if="current.plate === 'NA'" class="small due-text">{{ t('yl.need_plate') }}</span>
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
            <span class="chip" :class="current.status === 'confirmed' ? 'ok' : 'off'">{{ en('vstatus', current.status) }}</span>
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
.filters {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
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
.line1,
.line2 {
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
.keyhint {
  margin-top: 2px;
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
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
  margin-top: 14px;
}
.crops {
  display: flex;
  gap: 8px;
  align-items: flex-end;
  margin-bottom: 10px;
}
.carcrop {
  width: 140px;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  border-radius: var(--r-s);
}
.platecrop {
  width: 160px;
  border-radius: var(--r-s);
}
.plate-line {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.na-note {
  margin-top: 6px;
  color: var(--due);
  font-weight: 600;
}
.pedit {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
  align-items: center;
}
.plate-input {
  width: 170px;
  font-family: var(--font-plate);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.desc {
  margin-top: 8px;
  font-size: var(--fs-l);
  color: var(--ink-2);
}
.kv {
  margin: 0;
}
.kv div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 5px 0;
  border-bottom: 1px solid var(--line);
}
.kv dt {
  color: var(--muted);
}
.kv dd {
  margin: 0;
  text-align: right;
}
.kv .big dd {
  font-size: var(--fs-xl);
  font-weight: 700;
}
.fine dd {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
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
.due-text {
  color: var(--due);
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
    grid-template-columns: minmax(0, 1fr);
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
