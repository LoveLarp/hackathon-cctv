<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useLive } from '../stores/live'
import { formatKzt, formatTime } from '../lib/format'
import { useWords } from '../lib/words'

// The paid spaces of one camera as a plain table: P-01, P-02, … with what stands there now.
// A row opens the space panel (current car, its photo and earlier sessions).
const props = withDefaults(defineProps<{ cameraId: number; selected?: number | null; title?: boolean }>(), { selected: null, title: true })
const emit = defineEmits<{ select: [zoneId: number] }>()
const live = useLive()
const { t } = useI18n()
const { describe, duration } = useWords()

const rows = computed(() => {
  const open = new Map(live.camSessions(props.cameraId).filter((s) => s.space_zone_id).map((s) => [s.space_zone_id!, s]))
  return live.camZones(props.cameraId)
    .filter((z) => z.kind === 'space')
    .sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }))
    .map((z) => ({ zone: z, s: open.get(z.id) }))
})
const occupied = computed(() => rows.value.filter((r) => r.s).length)
function tone(r: { s?: { state: string; amount_kzt: number } }): string {
  if (!r.s) return 'free'
  return r.s.state === 'billable' && r.s.amount_kzt > 0 ? 'paid' : 'ok'
}
</script>

<template>
  <section class="spaces">
    <header v-if="title" class="head">
      <h3>{{ t('pk.spaces') }}</h3>
      <span class="small muted num">{{ t('pk.spaces_sub', { occ: occupied, n: rows.length }) }}</span>
    </header>
    <p v-if="!rows.length" class="small muted">{{ t('pk.no_spaces') }}</p>
    <table v-else class="table num tight">
      <colgroup>
        <col style="width: 11%" /><col style="width: 15%" /><col style="width: 12%" />
        <col style="width: 15%" /><col style="width: 15%" /><col />
      </colgroup>
      <thead>
        <tr>
          <th>{{ t('pk.space') }}</th>
          <th>{{ t('common.status') }}</th>
          <th>{{ t('pk.since') }}</th>
          <th class="r">{{ t('pk.duration') }}</th>
          <th class="r">{{ t('pk.amount') }}</th>
          <th>{{ t('common.vehicle') }}</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="r in rows"
          :key="r.zone.id"
          :class="{ 'is-selected': selected === r.zone.id }"
          tabindex="0"
          :aria-label="`${t('pk.space')} ${r.zone.label}`"
          @click="emit('select', r.zone.id)"
          @keydown.enter="emit('select', r.zone.id)"
        >
          <td><b>{{ r.zone.label }}</b></td>
          <td><span class="dot" :class="`d-${tone(r)}`" />{{ r.s ? t('pk.occupied') : t('pk.lg_free') }}</td>
          <template v-if="r.s">
            <td class="mono">{{ formatTime(r.s.entry_ts) }}</td>
            <td class="r">{{ duration(r.s.duration_s) }}</td>
            <td class="r">
              <span v-if="r.s.state === 'grace'" class="muted">{{ t('enum.session.grace') }}</span>
              <b v-else>{{ formatKzt(r.s.amount_kzt) }}</b>
            </td>
            <td class="car">{{ describe(r.s) }}</td>
          </template>
          <template v-else>
            <td class="faint">—</td>
            <td class="r faint">—</td>
            <td class="r faint">—</td>
            <td class="faint">—</td>
          </template>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 8px;
  margin-bottom: 6px;
}
.tight {
  font-size: var(--fs-s);
}
.tight th {
  padding: 6px 6px;
  position: static;
}
.tight td {
  padding: 6px 6px;
  white-space: nowrap;
}
.tight {
  width: 100%;
  table-layout: fixed;
}
.tight th:last-child,
.tight td:last-child {
  padding-left: 28px;
  overflow: hidden;
  text-overflow: ellipsis;
}
.tight th:first-child,
.tight td:first-child {
  padding-left: 2px;
}
tbody tr {
  cursor: pointer;
}
tbody tr:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: -2px;
}
.dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 6px;
  border-radius: 50%;
  vertical-align: 1px;
  background: var(--line-strong);
}
.d-ok {
  background: var(--ok);
}
.d-paid {
  background: var(--paid);
}
.car {
  color: var(--ink-2);
}
.faint {
  color: var(--faint);
}
</style>
