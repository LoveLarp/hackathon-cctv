<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { plateParts, NA } from '../lib/plate'

// A Kazakhstan plate drawn in its own style: white field, black rim, "KZ" mark,
// a divider before the two-digit region. An unread plate is just the muted text "NA": no frame, no flag.
// For tables, stats and side panels only; the video overlay never shows plates.
const props = withDefaults(defineProps<{ plate: string; size?: 's' | 'm' | 'l' }>(), { size: 'm' })
const { t } = useI18n()
const parts = computed(() => plateParts(props.plate))
const isNa = computed(() => !props.plate || props.plate === NA)
</script>

<template>
  <span v-if="isNa" class="na" :class="`na-${props.size}`" :title="t('plate.na_hint')">{{ t('plate.na') }}</span>
  <span v-else class="plate" :class="`plate-${props.size}`" :title="props.plate">
    <span class="kz">KZ</span>
    <span class="main">{{ parts.main }}</span>
    <span v-if="parts.region" class="region">{{ parts.region }}</span>
  </span>
</template>

<style scoped>
.plate {
  display: inline-flex;
  align-items: stretch;
  height: 22px;
  border: 1.5px solid var(--plate-ink);
  border-radius: var(--r-s);
  background: var(--plate-bg);
  color: var(--plate-ink);
  font-family: var(--font-plate);
  font-weight: 700;
  font-size: 13px;
  line-height: 19px;
  letter-spacing: 0.04em;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
  vertical-align: middle;
}
.kz {
  padding: 0 3px;
  font-family: var(--font-ui);
  font-size: 8px;
  font-weight: 800;
  letter-spacing: 0;
  line-height: 19px;
  border-right: 1px solid var(--plate-ink);
  color: var(--plate-ink-2);
}
.main {
  padding: 0 5px;
}
.region {
  padding: 0 4px;
  border-left: 1.5px solid var(--plate-ink);
}
.plate-s {
  height: 18px;
  font-size: 11px;
  line-height: 15px;
}
.plate-s .kz {
  font-size: 7px;
  line-height: 15px;
}
.plate-l {
  height: 34px;
  font-size: 21px;
  line-height: 31px;
  border-width: 2px;
}
.plate-l .kz {
  font-size: 10px;
  line-height: 31px;
  padding: 0 5px;
}
.plate-l .main {
  padding: 0 8px;
}
.plate-l .region {
  padding: 0 7px;
  border-left-width: 2px;
}
.na {
  color: var(--muted);
  font-weight: 600;
  letter-spacing: 0.04em;
  white-space: nowrap;
  vertical-align: middle;
}
.na-s {
  font-size: var(--fs-s);
}
.na-l {
  font-size: var(--fs-l);
}
</style>
