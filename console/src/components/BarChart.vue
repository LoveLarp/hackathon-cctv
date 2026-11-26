<script setup lang="ts">
import { computed, ref } from 'vue'

// Hand-rolled single-series bar chart: one y-axis, recessive grid, thin bars with a rounded
// top anchored to the baseline, a per-bar hover tooltip. No legend: the title names the series.
const props = withDefaults(defineProps<{
  points: { ts: number; value: number }[]
  fmt: (v: number) => string
  xLabel: (ts: number) => string
  height?: number
  highlightLast?: boolean
}>(), { height: 220, highlightLast: false })

const W = 720
const pad = { l: 64, r: 8, t: 10, b: 26 }
const hover = ref<number | null>(null)
const innerH = computed(() => props.height - pad.t - pad.b)
const max = computed(() => {
  const m = Math.max(1, ...props.points.map((p) => p.value))
  const mag = 10 ** Math.floor(Math.log10(m))
  const step = [1, 2, 2.5, 5, 10].map((s) => s * mag).find((s) => m / s <= 4) ?? mag * 10
  return Math.ceil(m / step) * step
})
const ticks = computed(() => [0, 0.25, 0.5, 0.75, 1].map((f) => f * max.value))
const slot = computed(() => (W - pad.l - pad.r) / Math.max(1, props.points.length))
const barW = computed(() => Math.max(2, Math.min(28, slot.value - 2)))
const y = (v: number) => pad.t + innerH.value - (v / max.value) * innerH.value
const labelEvery = computed(() => Math.ceil(props.points.length / 8))

function barPath(i: number, v: number): string {
  const x = pad.l + i * slot.value + (slot.value - barW.value) / 2
  const top = y(v)
  const base = pad.t + innerH.value
  const r = Math.min(4, barW.value / 2, base - top)
  if (base - top < 0.5) return ''
  return `M${x},${base}V${top + r}Q${x},${top} ${x + r},${top}H${x + barW.value - r}Q${x + barW.value},${top} ${x + barW.value},${top + r}V${base}Z`
}
const tip = computed(() => {
  if (hover.value === null) return null
  const p = props.points[hover.value]
  const x = pad.l + hover.value * slot.value + slot.value / 2
  return { p, left: (x / W) * 100, top: (y(p.value) / props.height) * 100 }
})
</script>

<template>
  <div class="chart" @mouseleave="hover = null">
    <svg :viewBox="`0 0 ${W} ${height}`" class="svg" role="img">
      <g class="grid">
        <g v-for="tk in ticks" :key="tk">
          <line :x1="pad.l" :x2="W - pad.r" :y1="y(tk)" :y2="y(tk)" :class="{ base: tk === 0 }" />
          <text :x="pad.l - 6" :y="y(tk)" text-anchor="end" dominant-baseline="middle">{{ fmt(tk) }}</text>
        </g>
      </g>
      <g>
        <path
          v-for="(p, i) in points"
          :key="p.ts"
          :d="barPath(i, p.value)"
          class="bar"
          :class="{ on: hover === i, last: highlightLast && i === points.length - 1 }"
        />
      </g>
      <g class="xl">
        <text
          v-for="(p, i) in points"
          v-show="i % labelEvery === 0 || i === points.length - 1"
          :key="p.ts"
          :x="pad.l + i * slot + slot / 2"
          :y="height - 8"
          text-anchor="middle"
        >{{ xLabel(p.ts) }}</text>
      </g>
      <rect
        v-for="(p, i) in points"
        :key="`h${p.ts}`"
        :x="pad.l + i * slot"
        :y="pad.t"
        :width="slot"
        :height="innerH"
        class="hit"
        @mouseenter="hover = i"
        @focus="hover = i"
      />
    </svg>
    <div v-if="tip" class="tip" :style="{ left: `${tip.left}%`, top: `${tip.top}%` }">
      <span class="muted">{{ xLabel(tip.p.ts) }}</span>
      <b class="num">{{ fmt(tip.p.value) }}</b>
    </div>
  </div>
</template>

<style scoped>
.chart {
  position: relative;
}
.svg {
  display: block;
  width: 100%;
  height: auto;
}
.grid line {
  stroke: var(--line);
  stroke-width: 1;
}
.grid line.base {
  stroke: var(--line-strong);
}
text {
  fill: var(--muted);
  font-size: 11px;
  font-family: var(--font-ui);
  font-variant-numeric: tabular-nums;
}
.bar {
  fill: var(--ink-2);
  opacity: 0.78;
}
.bar.last {
  opacity: 0.45;
}
.bar.on {
  fill: var(--accent-line);
  opacity: 1;
}
.hit {
  fill: transparent;
}
.tip {
  position: absolute;
  transform: translate(-50%, calc(-100% - 8px));
  display: flex;
  flex-direction: column;
  padding: 4px 8px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-s);
  background: var(--surface);
  box-shadow: var(--shadow-pop);
  font-size: var(--fs-s);
  white-space: nowrap;
  pointer-events: none;
}
</style>
