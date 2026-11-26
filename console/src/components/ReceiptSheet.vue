<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useAsync, errorText } from '../lib/useAsync'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { formatClock, formatDateTime, formatKzt } from '../lib/format'
import { useWords } from '../lib/words'
import { isValidPlate, normalizePlate } from '../lib/plate'
import SideSheet from './SideSheet.vue'
import StateBlock from './StateBlock.vue'
import PlateText from './PlateText.vue'
import Icon from './Icon.vue'

const props = defineProps<{ sessionId: number }>()
const emit = defineEmits<{ close: []; changed: [] }>()
const { t } = useI18n()
const live = useLive()
const s = useSession()
const toast = useToast()
const { describe, en } = useWords()
const q = useAsync(() => api.session(props.sessionId))
const tariff = useAsync(() => api.tariff())
const ses = computed(() => {
  const fresh = live.sessions[props.sessionId]
  return fresh && !q.data.value?.exit_ts ? { ...q.data.value, ...fresh } : q.data.value
})
const cam = computed(() => (ses.value ? live.byId.get(ses.value.camera_id) : undefined))
const editing = ref(false)
const plate = ref('')
const busy = ref(false)
const plateErr = computed(() => (plate.value && !isValidPlate(normalizePlate(plate.value)) ? t('plate.invalid') : null))

async function savePlate(): Promise<void> {
  if (plateErr.value || !plate.value) return
  busy.value = true
  try {
    q.data.value = await api.setSessionPlate(props.sessionId, normalizePlate(plate.value))
    editing.value = false
    toast.push(t('plate.saved'), 'ok')
    emit('changed')
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    busy.value = false
  }
}

async function closeNow(): Promise<void> {
  busy.value = true
  try {
    q.data.value = await api.closeSession(props.sessionId)
    toast.push(t('pk.closed_manually'), 'ok')
    emit('changed')
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <SideSheet :title="`${t('pk.receipt')} #${sessionId}`" @close="emit('close')">
    <StateBlock :loading="q.loading.value && !q.data.value" :error="q.error.value" shape="frame" @retry="q.run()">
      <template v-if="ses">
        <div class="photos">
          <figure>
            <img v-if="ses.entry_snapshot_id" :src="api.photoUrl(ses.entry_snapshot_id, 'frame')" alt="" />
            <div v-else class="nophoto">—</div>
            <figcaption class="small muted">{{ t('pk.entry') }}</figcaption>
          </figure>
          <figure>
            <img v-if="ses.exit_snapshot_id" :src="api.photoUrl(ses.exit_snapshot_id, 'frame')" alt="" />
            <div v-else class="nophoto small">{{ t('pk.still_parked') }}</div>
            <figcaption class="small muted">{{ t('pk.exit') }}</figcaption>
          </figure>
        </div>

        <div class="plate-row">
          <PlateText :plate="ses.plate" size="l" />
          <button v-if="s.canAct && !editing" class="btn btn-s" type="button" @click="editing = true; plate = ses.plate === 'NA' ? '' : ses.plate">
            <Icon name="edit" :size="14" />{{ t('plate.edit') }}
          </button>
        </div>
        <p v-if="ses.plate === 'NA'" class="na-note small">{{ t('plate.na_review') }}</p>
        <form v-if="editing" class="edit" @submit.prevent="savePlate">
          <input v-model="plate" class="input plate-input" :placeholder="t('plate.placeholder')" :aria-invalid="!!plateErr" autofocus />
          <button class="btn btn-primary btn-s" type="submit" :disabled="busy || !!plateErr || !plate">{{ t('common.save') }}</button>
          <button class="btn btn-quiet btn-s" type="button" @click="editing = false">{{ t('common.cancel') }}</button>
          <p v-if="plateErr" class="err-text">{{ plateErr }}</p>
        </form>
        <p class="desc">{{ describe(ses) }}</p>

        <dl class="lines num">
          <div><dt>{{ t('pk.space') }}</dt><dd>{{ ses.space_label }} · {{ cam?.name }}</dd></div>
          <div><dt>{{ t('pk.entry') }}</dt><dd>{{ formatDateTime(ses.entry_ts) }}</dd></div>
          <div><dt>{{ t('pk.exit') }}</dt><dd>{{ ses.exit_ts ? formatDateTime(ses.exit_ts) : '—' }}</dd></div>
          <div><dt>{{ t('pk.duration') }}</dt><dd>{{ formatClock(ses.duration_s) }}</dd></div>
          <div v-if="ses.category"><dt>{{ t('plates.category') }}</dt><dd>{{ en('category', ses.category) }}</dd></div>
          <div><dt>{{ t('common.status') }}</dt><dd>{{ en('session', ses.state) }}</dd></div>
          <div class="total"><dt>{{ ses.exit_ts ? t('pk.amount') : t('pk.amount_so_far') }}</dt><dd>{{ formatKzt(ses.amount_kzt) }}</dd></div>
        </dl>
        <p v-if="tariff.data.value" class="small muted">
          {{ t('pk.tariff_line', { grace: tariff.data.value.grace_min, day: formatKzt(tariff.data.value.day_rate), night: formatKzt(tariff.data.value.night_rate) }) }}
        </p>
      </template>
    </StateBlock>
    <template #foot>
      <a class="btn" :href="api.receiptUrl(sessionId, s.lang)" target="_blank" rel="noopener">
        <Icon name="pdf" :size="16" />{{ t('pk.receipt_pdf') }}
      </a>
      <button v-if="ses && !ses.exit_ts && s.canAct" class="btn" type="button" :disabled="busy" @click="closeNow">
        {{ t('pk.close_manually') }}
      </button>
    </template>
  </SideSheet>
</template>

<style scoped>
.photos {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 14px;
}
figure {
  margin: 0;
}
figure img,
.nophoto {
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  border-radius: var(--r-s);
  background: var(--sunken);
  display: grid;
  place-items: center;
  color: var(--muted);
}
.plate-row {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.na-note {
  margin-top: 6px;
  color: var(--due);
}
.edit {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 8px;
}
.plate-input {
  width: 160px;
  font-family: var(--font-plate);
  text-transform: uppercase;
}
.desc {
  margin: 8px 0 12px;
  color: var(--ink-2);
}
.lines {
  margin: 0 0 10px;
  border-top: 1px dashed var(--line-strong);
}
.lines div {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding: 6px 0;
  border-bottom: 1px dashed var(--line);
}
dt {
  color: var(--muted);
}
dd {
  margin: 0;
  text-align: right;
}
.total {
  font-size: var(--fs-l);
  font-weight: 700;
}
.total dt {
  color: var(--ink);
}
</style>
