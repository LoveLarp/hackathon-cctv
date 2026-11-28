<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { formatClock, formatTime } from '../lib/format'
import { useWords } from '../lib/words'
import PlateText from './PlateText.vue'
import ZoneSwatch from './ZoneSwatch.vue'
import StateBlock from './StateBlock.vue'

// Yellow Line side rail: who is standing in a yellow zone right now, and the review queue.
const props = defineProps<{ cameraId?: number }>()
const live = useLive()
const { t } = useI18n()
const { zoneCode, duration } = useWords()

const timers = computed(() =>
  live.allTimers
    .filter((x) => !props.cameraId || x.camera_id === props.cameraId)
    .map((x) => ({ ...x, zone: live.zoneById(x.zone_id), left: x.limit_s - x.elapsed_s }))
    .sort((a, b) => (a.state === 'violation' ? -1 : 0) - (b.state === 'violation' ? -1 : 0) || a.left - b.left))
const queue = computed(() => live.pending.filter((v) => !props.cameraId || v.camera_id === props.cameraId))

function tone(x: { state: string; elapsed_s: number; limit_s: number }): string {
  if (x.state === 'violation') return 'due'
  if (x.state === 'paused') return 'off'
  return x.elapsed_s / x.limit_s >= 0.75 ? 'warn' : 'ok'
}
</script>

<template>
  <section class="yl">
    <header class="sec-head">
      <h3>{{ t('yl.live_timers') }}</h3>
      <span class="num muted small">{{ timers.length }}</span>
    </header>
    <p v-if="!timers.length" class="quiet">{{ t('yl.no_timers') }}</p>
    <ul v-else class="timers">
      <li v-for="x in timers" :key="`${x.camera_id}-${x.track_id}`" :class="`tone-${tone(x)}`">
        <PlateText :plate="x.plate" size="s" />
        <span class="where">
          <ZoneSwatch :kind="x.zone?.kind ?? 'yellow_1_4'" :width="26" />
          <span class="num code">{{ zoneCode(x.zone?.kind ?? '') }}</span>
          <span class="cam">{{ live.byId.get(x.camera_id)?.name }}</span>
        </span>
        <span class="clock num">{{ formatClock(x.elapsed_s) }}<span class="lim">/{{ formatClock(x.limit_s) }}</span></span>
        <span class="bar"><span :style="{ width: `${Math.min(100, (x.elapsed_s / x.limit_s) * 100)}%` }" /></span>
        <span class="state small">{{ t(`enum.timer.${x.state}`) }}</span>
      </li>
    </ul>

    <header class="sec-head">
      <h3>{{ t('yl.queue') }}</h3>
      <RouterLink to="/yellow-line" class="small">{{ t('yl.open_queue') }}</RouterLink>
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
        <li v-for="v in queue.slice(0, 12)" :key="v.id">
          <RouterLink :to="{ path: '/yellow-line', query: { id: v.id } }" class="qrow">
            <img :src="api.photoUrl(v.snapshot_ids[1] ?? v.snapshot_ids[0], 'car')" alt="" class="thumb" loading="lazy" />
            <span class="qmain">
              <span class="qline">
                <PlateText :plate="v.plate" size="s" />
                <span v-if="v.repeat" class="chip due plain small">{{ t('yl.repeat') }}</span>
              </span>
              <span class="qline small muted">
                <ZoneSwatch :kind="v.zone_kind" :width="22" />
                <span class="num">{{ zoneCode(v.zone_kind) }}</span> · {{ duration(v.duration_s) }} · <span class="num">{{ formatTime(v.flagged_ts) }}</span>
              </span>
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
  margin: 4px 0 8px;
}
.sec-head + .quiet,
.timers {
  margin-bottom: 18px;
}
.quiet {
  color: var(--muted);
  font-size: var(--fs-s);
}
.timers,
.queue {
  list-style: none;
  margin: 0;
  padding: 0;
}
.timers li {
  display: grid;
  grid-template-columns: auto 1fr auto;
  align-items: center;
  gap: 4px 8px;
  padding: 7px 0;
  border-bottom: 1px solid var(--line);
}
.where {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  font-size: var(--fs-s);
}
.code {
  font-weight: 700;
}
.cam {
  color: var(--muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.clock {
  font-weight: 700;
  font-size: var(--fs-m);
}
.lim {
  color: var(--faint);
  font-weight: 500;
  font-size: var(--fs-s);
}
.bar {
  grid-column: 1 / 3;
  height: 3px;
  background: var(--sunken);
}
.bar span {
  display: block;
  height: 100%;
  background: currentColor;
}
.state {
  text-align: right;
  font-weight: 600;
}
.tone-ok {
  color: var(--ok);
}
.tone-warn {
  color: var(--warn);
}
.tone-due {
  color: var(--due);
}
.tone-off {
  color: var(--offline);
}
.tone-ok .clock,
.tone-warn .clock {
  color: var(--ink);
}
.qrow {
  display: flex;
  gap: 10px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
  text-decoration: none;
}
.qrow:hover {
  background: var(--hover);
}
.thumb {
  width: 64px;
  height: 48px;
  object-fit: cover;
  border-radius: var(--r-s);
  background: var(--sunken);
  flex: none;
}
.qmain {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.qline {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}
</style>
