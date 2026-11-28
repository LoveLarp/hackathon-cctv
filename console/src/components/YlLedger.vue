<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { formatTime } from '../lib/format'
import { useWords } from '../lib/words'
import StateBlock from './StateBlock.vue'

// The one list beside the video: violations waiting for an operator's decision. Who is standing in a
// zone right now is already on the video, so it is not repeated here.
const props = defineProps<{ cameraId?: number }>()
const live = useLive()
const { t } = useI18n()
const { zoneCode, duration, describe } = useWords()
const now = ref(Date.now() / 1000)
const tick = window.setInterval(() => (now.value = Date.now() / 1000), 1000)
// ended_ts of a still-standing car arrives with the next reload: keep the list fresh without waiting for an event
const refresh = window.setInterval(() => {
  if (live.pending.some((v) => !v.ended_ts)) void live.loadPending()
}, 20000)
onBeforeUnmount(() => {
  window.clearInterval(tick)
  window.clearInterval(refresh)
})

const queue = computed(() => live.pending.filter((v) => !props.cameraId || v.camera_id === props.cameraId))
const stood = (v: { started_ts: number; ended_ts: number | null; duration_s: number }) =>
  v.ended_ts ? v.duration_s : now.value - v.started_ts
</script>

<template>
  <section class="yl">
    <header class="sec-head">
      <h3>{{ t('yl.queue') }} <span v-if="queue.length" class="num n">{{ live.pendingTotal || queue.length }}</span></h3>
      <RouterLink v-if="queue.length" to="/yellow-line" class="small" :title="t('yl.open_queue')">{{ t('yl.see_all') }}</RouterLink>
    </header>
    <StateBlock
      :loading="live.pendingLoading && !queue.length"
      :error="live.pendingError"
      :empty="!queue.length"
      :empty-title="t('yl.queue_empty')" icon="check"
      :empty-text="t('yl.queue_empty_text')"
      :rows="4"
      @retry="live.loadPending()"
    >
      <ul class="queue">
        <li v-for="v in queue" :key="v.id">
          <RouterLink :to="{ path: '/yellow-line', query: { id: v.id } }" class="qrow">
            <img :src="api.photoUrl(v.snapshot_ids[1] ?? v.snapshot_ids[0], 'car')" alt="" class="thumb" loading="lazy" />
            <span class="qmain">
              <span class="big num">{{ duration(stood(v)) }}</span>
              <span class="small"><b class="num">{{ zoneCode(v.zone_kind) }}</b> · {{ live.byId.get(v.camera_id)?.name }}</span>
              <span class="small muted">{{ describe(v) }} · <span class="num">{{ formatTime(v.flagged_ts) }}</span><template v-if="!v.ended_ts"> · {{ t('yl.still_there') }}</template><template v-else> · {{ t('yl.left_at', { t: formatTime(v.ended_ts) }) }}</template></span>
            </span>
          </RouterLink>
        </li>
      </ul>
    </StateBlock>
  </section>
</template>

<style scoped>
.sec-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin: 2px 0 6px;
}
.n {
  color: var(--warn);
  margin-left: 4px;
}
.queue {
  list-style: none;
  margin: 0;
  padding: 0;
}
.qrow {
  display: flex;
  gap: 12px;
  padding: 8px 4px;
  border-bottom: 1px solid var(--line);
  text-decoration: none;
  color: inherit;
}
.qrow:hover {
  background: var(--hover);
}
.thumb {
  width: 96px;
  height: 72px;
  object-fit: cover;
  border-radius: var(--r-s);
  background: var(--sunken);
  flex: none;
}
.qmain {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.big {
  font-size: var(--fs-xl);
  font-weight: 700;
  line-height: 1.15;
  color: var(--ink);
}
</style>
