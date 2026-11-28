<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { SessionDTO, Zone } from '../api/types'
import { centroid, pointsAttr } from '../lib/zones'
import { formatKzt } from '../lib/format'
import { useWords } from '../lib/words'

// The lot as a plan: each bay is its own polygon from the camera. A bay shows its label and one number:
// the minutes of free time left, or what the car owes. Paid is normal business, so it is warm, not red.
// Clicking a bay opens the space panel (car photo, stats, earlier sessions).
const props = withDefaults(defineProps<{ zones: Zone[]; sessions: SessionDTO[]; graceMin: number; selected?: number | null }>(), { selected: null })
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
function state(z: Zone): string {
  const s = bySpace.value.get(z.id)
  if (!s) return 'free'
  return s.state === 'billable' && s.amount_kzt > 0 ? 'paid' : 'grace'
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
  return [`${t('pk.space')} ${z.label}`, tag !== 'regular' ? t(`enum.tag.${tag}`) : '', st === 'free' ? t('pk.lg_free') : value(z)].filter(Boolean).join(', ')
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
  background: var(--frame-bg);
  border-radius: var(--r-m);
}
.bay polygon {
  fill: rgb(var(--on-frame-rgb) / 0.03);
  stroke: rgb(var(--on-frame-rgb) / 0.35);
  stroke-width: 2;
  stroke-dasharray: 8 6;
}
.bay.s-grace polygon {
  fill: rgb(var(--frame-ok-rgb) / 0.3);
  stroke: var(--frame-ok);
  stroke-dasharray: none;
}
.bay.s-paid polygon {
  fill: rgb(var(--frame-paid-rgb) / 0.32);
  stroke: var(--frame-paid);
  stroke-dasharray: none;
}
.bay {
  cursor: pointer;
}
.bay:hover polygon,
.bay:focus-visible polygon,
.bay.sel polygon {
  stroke: var(--frame-accent);
  stroke-width: 4;
  stroke-dasharray: none;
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
}
.s-free .lbl {
  opacity: 0.6;
  font-weight: 600;
}
.tg {
  font-weight: 400;
}
.amt {
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
</style>
