<script setup lang="ts">
import type { ZoneKind } from '../api/types'

// A chip of asphalt with the marking as it is painted on the road:
// 1.4 solid, 1.10 dashed, 1.17 zigzag; spaces as a white bay, gates as a crossing line.
defineProps<{ kind: ZoneKind | string; width?: number }>()
</script>

<template>
  <svg class="swatch" :width="width ?? 34" height="14" viewBox="0 0 34 14" aria-hidden="true">
    <rect x="0" y="0" width="34" height="14" rx="3" class="road" />
    <template v-if="kind === 'yellow_1_4'">
      <line x1="3" y1="10" x2="31" y2="10" class="y" stroke-width="3" />
    </template>
    <template v-else-if="kind === 'yellow_1_10'">
      <line x1="3" y1="10" x2="31" y2="10" class="y" stroke-width="3" stroke-dasharray="5 3" />
    </template>
    <template v-else-if="kind === 'yellow_1_17'">
      <line x1="3" y1="11" x2="31" y2="11" class="y" stroke-width="1.6" />
      <polyline points="3,11 6.5,3.5 10,11 13.5,3.5 17,11 20.5,3.5 24,11 27.5,3.5 31,11" class="y" stroke-width="1.6" fill="none" stroke-linejoin="miter" />
    </template>
    <template v-else-if="kind === 'space'">
      <path d="M9 3 V11 H25 V3" class="w" stroke-width="1.5" fill="none" />
    </template>
    <template v-else-if="kind === 'gate'">
      <line x1="4" y1="11" x2="30" y2="3" class="w" stroke-width="1.8" />
      <path d="M15 4.5 L18.5 8 M18.5 8 L14 9.5" class="w" stroke-width="1.4" fill="none" />
    </template>
    <template v-else>
      <rect x="3" y="3" width="28" height="8" class="w" stroke-width="1.2" stroke-dasharray="3 2" fill="none" />
    </template>
  </svg>
</template>

<style scoped>
.swatch {
  flex: none;
  display: inline-block;
  vertical-align: middle;
}
.road {
  fill: var(--frame-bg);
}
.y {
  stroke: var(--marking);
}
.w {
  stroke: var(--on-frame);
}
</style>
