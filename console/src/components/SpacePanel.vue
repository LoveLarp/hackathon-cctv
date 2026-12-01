<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Category, SessionDTO } from '../api/types'
import { useLive } from '../stores/live'
import { errorText, useAsync } from '../lib/useAsync'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { formatDateTime, formatKzt, formatTime } from '../lib/format'
import { useWords } from '../lib/words'
import CarPhoto from './CarPhoto.vue'
import Icon from './Icon.vue'

// One space, opened from the spaces table or the lot map: the car standing there now (its cropped photo
// and what it owes so far), then the last few sessions of the same space.
const props = withDefaults(defineProps<{ cameraId: number; zoneId: number; graceMin?: number }>(), { graceMin: 15 })
const emit = defineEmits<{ close: []; receipt: [id: number] }>()
const live = useLive()
const { t } = useI18n()
const { describe, duration, about } = useWords()
const session = useSession()
const toast = useToast()
const categories: Category[] = ['taxi', 'route', 'municipal', 'emergency', 'subscriber', 'resident', 'disabled', 'staff']
const saving = ref(false)

const zone = computed(() => live.camZones(props.cameraId).find((z) => z.id === props.zoneId))
const cur = computed<SessionDTO | undefined>(() => live.camSessions(props.cameraId).find((s) => s.space_zone_id === props.zoneId))
const tone = computed(() => (!cur.value ? 'off' : cur.value.state === 'billable' && cur.value.amount_kzt > 0 ? 'paid' : 'ok'))

const prev = useAsync(() => api.sessions({ camera_id: props.cameraId, space_zone_id: props.zoneId, limit: 6 }))
watch(() => [props.zoneId, cur.value?.id], () => void prev.run())
async function setCategory(ev: Event): Promise<void> {
  const c = cur.value
  if (!c) return
  const v = (ev.target as HTMLSelectElement).value as Category | ''
  saving.value = true
  try {
    await api.setSessionCategory(c.id, v || null)
    toast.push(t('cat.saved'), 'ok')
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    saving.value = false
  }
}
const earlier = computed(() => (prev.data.value ?? []).filter((s) => s.exit_ts && s.id !== cur.value?.id).slice(0, 5))
</script>

<template>
  <section class="panel" :aria-label="`${t('pk.space')} ${zone?.label ?? ''}`">
    <header class="head">
      <h3>{{ t('pk.space') }} {{ zone?.label ?? '' }}</h3>
      <span class="chip" :class="tone">{{ cur ? t('pk.occupied') : t('pk.lg_free') }}</span>
      <button class="btn btn-quiet btn-icon close" type="button" :aria-label="t('common.close')" @click="emit('close')">
        <Icon name="x" :size="16" />
      </button>
    </header>

    <template v-if="cur">
      <CarPhoto :snapshot-id="cur.space_snapshot_id ?? cur.entry_snapshot_id" class="photo" />
      <dl class="stats num">
        <div><dt>{{ t('common.vehicle') }}</dt><dd>{{ describe(cur) }}</dd></div>
        <div><dt>{{ t('pk.since') }}</dt><dd class="mono">{{ formatDateTime(cur.entry_ts) }}</dd></div>
        <div><dt>{{ t('pk.duration') }}</dt><dd>{{ duration(cur.duration_s) }}</dd></div>
        <div v-if="cur.state === 'grace'"><dt>{{ t('pk.grace_left') }}</dt><dd>{{ about(graceMin * 60 - cur.duration_s) }}</dd></div>
        <div>
          <dt>{{ t('cat.label') }}</dt>
          <dd>
            <select v-if="session.canAct" class="select cat" :value="cur.category ?? ''" :disabled="saving" :aria-label="t('cat.label')" @change="setCategory">
              <option value="">{{ t('cat.none') }}</option>
              <option v-for="c in categories" :key="c" :value="c">{{ t(`enum.category.${c}`) }}</option>
            </select>
            <template v-else>{{ cur.category ? t(`enum.category.${cur.category}`) : t('cat.none') }}</template>
          </dd>
        </div>
        <div class="total"><dt>{{ t('pk.amount_so_far') }}</dt><dd>{{ formatKzt(cur.amount_kzt) }}</dd></div>
      </dl>
      <button class="btn btn-s" type="button" @click="emit('receipt', cur.id)"><Icon name="receipt" :size="14" />{{ t('pk.receipt') }}</button>
    </template>
    <p v-else class="muted small">{{ t('pk.free_now') }}</p>

    <h4 class="small muted sub">{{ t('pk.earlier') }}</h4>
    <p v-if="prev.error.value" class="small err-text">{{ prev.error.value }}</p>
    <p v-else-if="prev.data.value && !earlier.length" class="small faint">{{ t('pk.no_earlier') }}</p>
    <ul v-else class="earlier">
      <li v-for="s in earlier" :key="s.id">
        <button type="button" class="row" @click="emit('receipt', s.id)">
          <CarPhoto :snapshot-id="s.space_snapshot_id ?? s.entry_snapshot_id" class="thumb" />
          <span class="when small num"><span class="mono">{{ formatTime(s.entry_ts) }}–{{ s.exit_ts ? formatTime(s.exit_ts) : '' }}</span><br /><span class="muted">{{ duration(s.duration_s) }}</span></span>
          <span class="small ell">{{ describe(s) }}</span>
          <b class="amt num small">{{ formatKzt(s.amount_kzt) }}</b>
        </button>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
}
.head h3 {
  margin: 0;
}
.close {
  margin-left: auto;
}
.photo {
  margin-bottom: 10px;
}
.stats {
  margin: 0 0 10px;
  font-size: var(--fs-s);
}
.stats div {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 5px 0;
  border-bottom: 1px solid var(--line);
}
dt {
  color: var(--muted);
}
dd {
  margin: 0;
  text-align: right;
}
.total {
  font-size: var(--fs-m);
  font-weight: var(--weight-semibold);
}
.total dt {
  color: var(--ink);
}
.sub {
  margin: 16px 0 6px;
  font-weight: var(--weight-semibold);
}
.earlier {
  list-style: none;
  margin: 0;
  padding: 0;
}
.row {
  display: grid;
  grid-template-columns: 56px auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 8px;
  width: 100%;
  padding: 5px 2px;
  border: 0;
  border-bottom: 1px solid var(--line);
  background: none;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.row:hover {
  background: var(--hover);
}
.thumb {
  width: 56px;
}
.when {
  line-height: var(--lh-control);
}
.ell {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cat {
  width: auto;
  min-height: var(--control-h-s);
  padding-top: 2px;
  padding-bottom: 2px;
}
.chip.paid {
  color: var(--paid);
  background: var(--paid-soft);
}
</style>
