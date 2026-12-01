<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useAsync, errorText } from '../lib/useAsync'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { formatDateTime, formatKzt } from '../lib/format'
import { useWords } from '../lib/words'
import type { Category } from '../api/types'
import SideSheet from './SideSheet.vue'
import StateBlock from './StateBlock.vue'
import CarPhoto from './CarPhoto.vue'
import Icon from './Icon.vue'

const props = defineProps<{ sessionId: number }>()
const emit = defineEmits<{ close: []; changed: [] }>()
const { t } = useI18n()
const live = useLive()
const s = useSession()
const toast = useToast()
const { describe, duration, en } = useWords()
const categories: Category[] = ['taxi', 'route', 'municipal', 'emergency', 'subscriber', 'resident', 'disabled', 'staff']
const q = useAsync(() => api.session(props.sessionId))
const tariff = useAsync(() => api.tariff())
const ses = computed(() => {
  const fresh = live.sessions[props.sessionId]
  return fresh && !q.data.value?.exit_ts ? { ...q.data.value, ...fresh } : q.data.value
})
const cam = computed(() => (ses.value ? live.byId.get(ses.value.camera_id) : undefined))
const busy = ref(false)

async function setCategory(ev: Event): Promise<void> {
  const v = (ev.target as HTMLSelectElement).value as Category | ''
  busy.value = true
  try {
    q.data.value = await api.setSessionCategory(props.sessionId, v || null)
    toast.push(t('cat.saved'), 'ok')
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

        <div class="who">
          <CarPhoto :snapshot-id="ses.space_snapshot_id ?? ses.entry_snapshot_id" class="crop" />
          <div>
            <p class="desc">{{ describe(ses) }}</p>
            <p class="small muted">{{ t('pk.space') }} <b>{{ ses.space_label }}</b> · {{ cam?.name }}</p>
          </div>
        </div>

        <dl class="lines num">
          <div><dt>{{ t('pk.entry') }}</dt><dd class="mono">{{ formatDateTime(ses.entry_ts) }}</dd></div>
          <div><dt>{{ t('pk.exit') }}</dt><dd :class="{ mono: ses.exit_ts }">{{ ses.exit_ts ? formatDateTime(ses.exit_ts) : t('pk.still_parked') }}</dd></div>
          <div><dt>{{ t('pk.duration') }}</dt><dd>{{ duration(ses.duration_s) }}</dd></div>
          <div>
            <dt>{{ t('cat.label') }}</dt>
            <dd>
              <select v-if="s.canAct" class="select cat" :value="ses.category ?? ''" :disabled="busy" :aria-label="t('cat.label')" @change="setCategory">
                <option value="">{{ t('cat.none') }}</option>
                <option v-for="c in categories" :key="c" :value="c">{{ t(`enum.category.${c}`) }}</option>
              </select>
              <template v-else>{{ ses.category ? en('category', ses.category) : t('cat.none') }}</template>
            </dd>
          </div>
          <div><dt>{{ t('common.status') }}</dt><dd>{{ en('session', ses.state) }}</dd></div>
          <div class="total"><dt>{{ ses.exit_ts ? t('pk.amount') : t('pk.amount_so_far') }}</dt><dd class="type-stat">{{ formatKzt(ses.amount_kzt) }}</dd></div>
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
.who {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 12px;
}
.crop {
  width: 110px;
  flex: none;
}
.cat {
  width: auto;
  min-height: var(--control-h-s);
  padding-top: 2px;
  padding-bottom: 2px;
}
.desc {
  font-size: var(--fs-l);
  font-weight: var(--weight-semibold);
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
  align-items: baseline;
}
.total dt {
  color: var(--ink);
}
</style>
