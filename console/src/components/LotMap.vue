<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Occupancy, SessionDTO, Zone } from '../api/types'
import { centroid, pointsAttr } from '../lib/zones'
import { formatKzt } from '../lib/format'
import { useWords } from '../lib/words'

const props = withDefaults(defineProps<{
  zones: Zone[]
  sessions: SessionDTO[]
  spaces?: Occupancy['by_camera'][number]['spaces']
  graceMin: number
  selected?: number | null
}>(), { selected: null })
const emit = defineEmits<{ select: [zoneId: number] }>()
const { t } = useI18n()
const { about } = useWords()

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
const occupied = computed(() => new Set(props.spaces?.filter((space) => space.state === 'occupied').map((space) => space.zone_id)))
function state(z: Zone): string {
  const s = bySpace.value.get(z.id)
  if (!s) return occupied.value.has(z.id) ? 'occupied' : 'free'
  if (s.state === 'grace') return 'grace'
  return s.amount_kzt > 0 ? 'paid' : 'occupied'
}
function value(z: Zone): string {
  const s = bySpace.value.get(z.id)
  if (!s) return ''
  return s.state === 'grace' ? about(props.graceMin * 60 - s.duration_s) : formatKzt(s.amount_kzt)
}
const GLYPH: Record<string, string> = { disabled: '♿', ev: '⚡' }
/** Bay width, capped so a strip of a few wide bays does not get poster-sized text. */
function size(z: Zone): number {
  const xs = z.polygon.map((p) => p[0])
  return Math.min(Math.max(...xs) - Math.min(...xs), box.value.w / 8)
}
function label(z: Zone): string {
  const tag = String(z.params.tag ?? 'regular')
  const st = state(z)
  const labels: Record<string, string> = { free: 'dashboard.available', occupied: 'dashboard.occupied', grace: 'parking_ui.in_grace', paid: 'parking_ui.billable' }
  return [`${t('pk.space')} ${z.label}`, tag !== 'regular' ? t(`enum.tag.${tag}`) : '', t(labels[st]), value(z)].filter(Boolean).join(', ')
}
</script>

<template>
  <svg class="lot" :viewBox="`${box.x} ${box.y} ${box.w} ${box.h}`" role="group" :aria-label="t('pk.map')">
    <g
      v-for="z in spaces"
      :key="z.id"
      class="bay"
      :class="[`s-${state(z)}`, { sel: selected === z.id }]"
      tabindex="0"
      role="button"
      :aria-label="label(z)"
      :aria-pressed="selected === z.id"
      @click="emit('select', z.id)"
      @keydown.enter="emit('select', z.id)"
      @keydown.space.prevent="emit('select', z.id)"
    >
      <title>{{ label(z) }}</title>
      <polygon :points="pointsAttr(z.polygon)" />
      <text :x="centroid(z.polygon)[0]" :y="centroid(z.polygon)[1] - size(z) * 0.06" class="lbl" :font-size="size(z) * 0.16" text-anchor="middle">
        {{ z.label }}<tspan v-if="GLYPH[String(z.params.tag)]" class="tg" :font-size="size(z) * 0.13"> {{ GLYPH[String(z.params.tag)] }}</tspan>
      </text>
      <text v-if="bySpace.get(z.id)" :x="centroid(z.polygon)[0]" :y="centroid(z.polygon)[1] + size(z) * 0.18" class="amt" :font-size="size(z) * 0.15" text-anchor="middle">
        {{ value(z) }}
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
  background: var(--ground);
  border-radius: var(--r-m);
}
.bay polygon {
  fill: var(--ok-soft);
  stroke: var(--available-color);
  stroke-width: 2;
}
.bay.s-grace polygon {
  fill: var(--warn-soft);
  stroke: var(--warning-color);
}
.bay.s-paid polygon {
  fill: var(--due-soft);
  stroke: var(--occupied-color);
}
.bay.s-occupied polygon {
  fill: var(--due-soft);
  stroke: var(--occupied-color);
  stroke-dasharray: 6 4;
}
.bay {
  cursor: pointer;
}
.bay:hover polygon,
.bay:focus-visible polygon,
.bay.sel polygon {
  stroke: var(--accent-line);
  stroke-width: 4;
  stroke-dasharray: none;
}
.bay:focus {
  outline: none;
}
text {
  font-family: var(--font-ui);
  fill: var(--ink);
  pointer-events: none;
}
.lbl {
  font-weight: var(--weight-semibold);
}
.tg {
  font-weight: var(--weight-regular);
}
.amt {
  font-weight: var(--weight-semibold);
  font-variant-numeric: tabular-nums;
}
</style>
