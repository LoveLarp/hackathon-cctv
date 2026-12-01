<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

const props = defineProps<{ total: number; occupied: number; free: number; compact?: boolean }>()
const { t } = useI18n()
const rate = computed(() => props.total ? Math.round(props.occupied / props.total * 100) : null)
</script>

<template>
  <div class="occupancy-chart" :class="{ compact }">
    <div class="ring" :class="{ empty: rate === null }" :style="{ '--fill': `${total ? occupied / total * 100 : 0}%` }">
      <div class="ring-label">
        <b class="num">{{ rate === null ? '—' : t('dashboard.percent', { n: rate }) }}</b>
        <span>{{ t('dashboard.occupancy') }}</span>
      </div>
    </div>
    <dl class="balance">
      <div><dt><i class="swatch available" />{{ t('dashboard.available') }}</dt><dd class="num">{{ free }}</dd></div>
      <div><dt><i class="swatch occupied" />{{ t('dashboard.occupied') }}</dt><dd class="num">{{ occupied }}</dd></div>
      <div><dt>{{ t('dashboard.total_spaces') }}</dt><dd class="num">{{ total }}</dd></div>
    </dl>
  </div>
</template>

<style scoped>
.occupancy-chart { display: grid; grid-template-columns: minmax(136px, 1fr) minmax(0, 1fr); gap: 24px; align-items: center; }
.ring {
  display: grid;
  width: min(184px, 100%);
  aspect-ratio: 1;
  margin-inline: auto;
  padding: 14px;
  place-items: stretch;
  border-radius: 50%;
  background: conic-gradient(var(--occupied-color) var(--fill), var(--available-color) 0);
}
.ring.empty { background: var(--sunken); }
.ring-label { display: grid; align-content: center; justify-items: center; border-radius: 50%; background: var(--surface); text-align: center; }
.ring-label b { font-size: clamp(27px, 3vw, 38px); line-height: 1.1; letter-spacing: -.045em; }
.ring-label span { color: var(--muted); font-size: var(--fs-xs); }
.balance { margin: 0; min-width: 0; }
.balance div, .balance dt { display: flex; align-items: center; gap: 8px; }
.balance div { justify-content: space-between; padding: 9px 0; }
.balance div + div { border-top: 1px solid var(--line); }
.balance dt { color: var(--muted); font-size: var(--fs-s); }
.balance dd { margin: 0; font-weight: 730; }
.swatch { width: 9px; height: 9px; flex: none; border-radius: 3px; }
.available { background: var(--available-color); }
.occupied { background: var(--occupied-color); }
.compact { grid-template-columns: 1fr; gap: 12px; }
.compact .ring { width: 132px; padding: 11px; }
.compact .ring-label b { font-size: 29px; }
@media (max-width: 430px) {
  .occupancy-chart { grid-template-columns: 1fr; gap: 12px; }
  .ring { width: 140px; padding: 11px; }
}
</style>
