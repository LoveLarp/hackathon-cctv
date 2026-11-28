<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { SessionDTO, Zone } from '../api/types'
import { centroid, pointsAttr } from '../lib/zones'
import { formatClock, formatKzt } from '../lib/format'

// The lot as a plan: each bay is its own polygon from the camera, coloured by state, with what the car
// owes written inside. Any bay can be clicked: it opens the space panel (car photo, stats, earlier sessions).
const props = withDefaults(defineProps<{ zones: Zone[]; sessions: SessionDTO[]; graceMin: number; selected?: number | null }>(), { selected: null })
const emit = defineEmits<{ select: [zoneId: number] }>()
const { t } = useI18n()

const spaces = computed(() => props.zones.filter((z) => z.kind === 'space'))
const box = computed(() => {
  const pts = spaces.value.flatMap((z) => z.polygon)
  if (!pts.length) return { x: 0, y: 0, w: 100, h: 50 }
  const xs = pts.map((p) => p[0])
  const ys = pts.map((p) => p[1])
  const pad = 12
  return { x: Math.min(...xs) - pad, y: Math.min(...ys) - pad, w: Math.max(...xs) - Math.min(...xs) + pad * 2, h: Math.max(...ys) - Math.min(...ys) + pad * 2 }
})
const bySpace = computed(() => new Map(props.sessions.filter((s) => !s.exit_ts && s.space_zone_id).map((s) => [s.space_zone_id!, s])))
function state(z: Zone): string {
  const s = bySpace.value.get(z.id)
  if (!s) return 'free'
  return s.state === 'billable' && s.amount_kzt > 0 ? 'due' : 'taken'
}
/** Bay width, capped so a strip of a few wide bays does not get poster-sized text. */
function size(z: Zone): number {
  const xs = z.polygon.map((p) => p[0])
  return Math.min(Math.max(...xs) - Math.min(...xs), box.value.w / 8)
}
</script>

<template>
  <svg class="lot" :viewBox="`${box.x} ${box.y} ${box.w} ${box.h}`" role="img" :aria-label="t('pk.map')">
    <g
      v-for="z in spaces"
      :key="z.id"
      class="bay"
      :class="[`s-${state(z)}`, `tag-${z.params.tag ?? 'regular'}`, { sel: selected === z.id }]"
      tabindex="0"
      role="button"
      :aria-label="`${t('pk.space')} ${z.label}`"
      @click="emit('select', z.id)"
      @keydown.enter="emit('select', z.id)"
    >
      <title>{{ z.label }}</title>
      <polygon :points="pointsAttr(z.polygon)" />
      <text :x="centroid(z.polygon)[0]" :y="centroid(z.polygon)[1] - size(z) * 0.2" class="lbl" :font-size="size(z) * 0.14" text-anchor="middle">
        {{ z.label }}<tspan v-if="z.params.tag && z.params.tag !== 'regular'" class="tg"> · {{ t(`enum.tag_short.${z.params.tag}`) }}</tspan>
      </text>
      <template v-if="bySpace.get(z.id)">
        <text :x="centroid(z.polygon)[0]" :y="centroid(z.polygon)[1] + size(z) * 0.02" class="pl" :font-size="size(z) * 0.13" text-anchor="middle">
          {{ bySpace.get(z.id)!.plate === 'NA' ? t('plate.na') : bySpace.get(z.id)!.plate }}
        </text>
        <text :x="centroid(z.polygon)[0]" :y="centroid(z.polygon)[1] + size(z) * 0.22" class="amt" :font-size="size(z) * 0.15" text-anchor="middle">
          {{ bySpace.get(z.id)!.state === 'grace' ? formatClock(graceMin * 60 - bySpace.get(z.id)!.duration_s) : formatKzt(bySpace.get(z.id)!.amount_kzt) }}
        </text>
      </template>
      <text v-else :x="centroid(z.polygon)[0]" :y="centroid(z.polygon)[1] + size(z) * 0.1" class="free" :font-size="size(z) * 0.13" text-anchor="middle">
        {{ t('pk.free') }}
      </text>
    </g>
  </svg>
</template>

<style scoped>
.lot {
  display: block;
  width: 100%;
  height: auto;
  max-height: 360px;
  background: var(--frame-bg);
  border-radius: var(--r-m);
}
.bay polygon {
  fill: rgb(var(--on-frame-rgb) / 0.05);
  stroke: rgb(var(--on-frame-rgb) / 0.7);
  stroke-width: 2;
}
.bay.s-taken polygon {
  fill: rgb(var(--frame-ok-rgb) / 0.45);
  stroke: var(--frame-ok);
}
.bay.s-due polygon {
  fill: rgb(var(--frame-due-rgb) / 0.45);
  stroke: var(--frame-due);
}
.bay {
  cursor: pointer;
}
.bay:hover polygon,
.bay:focus-visible polygon,
.bay.sel polygon {
  stroke: var(--frame-accent);
  stroke-width: 4;
}
.bay:focus {
  outline: none;
}
text {
  font-family: var(--font-ui);
  fill: var(--on-frame);
  pointer-events: none;
}
.lbl {
  font-weight: 700;
  opacity: 0.85;
}
.tg {
  font-weight: 500;
}
.pl {
  font-family: var(--font-plate);
  font-weight: 700;
}
.amt {
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.free {
  opacity: 0.55;
}
</style>
