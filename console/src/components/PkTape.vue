<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useLive } from '../stores/live'
import { formatClock, formatKzt, formatTime } from '../lib/format'
import PlateText from './PlateText.vue'

// Parking side rail, laid out like a cashier's tape: one line per car, ₸ counting on the right.
const props = withDefaults(defineProps<{ cameraId?: number; graceMin?: number }>(), { graceMin: 15 })
const emit = defineEmits<{ open: [id: number] }>()
const live = useLive()
const { t } = useI18n()

const open = computed(() => live.openSessions.filter((s) => !props.cameraId || s.camera_id === props.cameraId))
const closed = computed(() => live.recentClosed.filter((s) => !props.cameraId || s.camera_id === props.cameraId))
const running = computed(() => open.value.reduce((a, s) => a + s.amount_kzt, 0))
const billable = computed(() => open.value.filter((s) => s.state === 'billable').length)
</script>

<template>
  <section class="tape">
    <header class="tape-head">
      <div>
        <h3>{{ t('pk.tape') }}</h3>
        <p class="small muted">{{ t('pk.tape_sub', { open: open.length, billable }) }}</p>
      </div>
      <div class="total">
        <span class="small muted">{{ t('pk.running') }}</span>
        <b class="num">{{ formatKzt(running) }}</b>
      </div>
    </header>
    <p v-if="!open.length && !closed.length" class="quiet">{{ t('pk.tape_empty') }}</p>
    <ol class="lines">
      <li v-for="s in open" :key="s.id">
        <button type="button" class="line" @click="emit('open', s.id)">
          <span class="t num">{{ formatTime(s.entry_ts) }}</span>
          <PlateText :plate="s.plate" size="s" />
          <span class="sp">{{ s.space_label }}</span>
          <span class="dots" />
          <span v-if="s.state === 'grace'" class="amt num grace" :title="t('pk.grace_left')">
            {{ t('pk.grace_short') }} {{ formatClock(graceMin * 60 - s.duration_s) }}
          </span>
          <span v-else class="amt num">{{ formatKzt(s.amount_kzt) }}</span>
          <span class="sub small num">
            {{ formatClock(s.duration_s) }}
            <template v-if="s.category"> · {{ t(`enum.category.${s.category}`) }}</template>
          </span>
        </button>
      </li>
    </ol>
    <template v-if="closed.length">
      <p class="cut small muted">{{ t('pk.closed_recent') }}</p>
      <ol class="lines closed">
        <li v-for="s in closed" :key="s.id">
          <button type="button" class="line" @click="emit('open', s.id)">
            <span class="t num">{{ s.exit_ts ? formatTime(s.exit_ts) : '' }}</span>
            <PlateText :plate="s.plate" size="s" />
            <span class="sp">{{ s.space_label }}</span>
            <span class="dots" />
            <span class="amt num">{{ formatKzt(s.amount_kzt) }}</span>
            <span class="sub small num">{{ t('pk.paid_for', { d: formatClock(s.duration_s) }) }}</span>
          </button>
        </li>
      </ol>
    </template>
  </section>
</template>

<style scoped>
.tape-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 8px;
  padding-bottom: 8px;
  border-bottom: 1px dashed var(--line-strong);
}
.total {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
}
.total b {
  font-size: var(--fs-l);
}
.quiet {
  padding: 12px 0;
  color: var(--muted);
  font-size: var(--fs-s);
}
.lines {
  list-style: none;
  margin: 0;
  padding: 0;
}
.line {
  display: grid;
  grid-template-columns: 40px auto auto 1fr auto;
  align-items: center;
  gap: 2px 8px;
  width: 100%;
  padding: 9px 4px;
  border: 0;
  border-bottom: 1px dashed var(--line);
  background: none;
  color: var(--ink);
  font: inherit;
  text-align: left;
  cursor: pointer;
}
.line:hover {
  background: var(--hover);
}
.t {
  color: var(--muted);
  font-size: var(--fs-s);
}
.sp {
  font-size: var(--fs-s);
  font-weight: 600;
  color: var(--ink-2);
}
.dots {
  align-self: end;
  margin-bottom: 5px;
  border-bottom: 1px dotted var(--line-strong);
}
.amt {
  font-weight: 700;
  text-align: right;
}
.grace {
  color: var(--ok);
  font-weight: 600;
  font-size: var(--fs-s);
}
.sub {
  grid-column: 2 / -1;
  color: var(--faint);
}
.cut {
  margin: 14px 0 2px;
  padding-top: 8px;
  border-top: 1px dashed var(--line-strong);
}
.closed .amt {
  color: var(--ink-2);
}
</style>
