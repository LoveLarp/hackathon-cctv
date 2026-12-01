<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

// Hand-rolled single-series bar chart: one y-axis, recessive grid, thin bars with a rounded
// top anchored to the baseline, a per-bar hover tooltip. No legend: the title names the series.
const props = withDefaults(defineProps<{
  points: { ts: number; value: number }[]
  label: string
  fmt: (v: number) => string
  xLabel: (ts: number) => string
  height?: number
  highlightLast?: boolean
}>(), { height: 220, highlightLast: false })

const chart = ref<HTMLDivElement>()
const width = ref(720)
const pad = { l: 60, r: 20, t: 10, b: 26 }
const hover = ref<number | null>(null)
const resize = new ResizeObserver(([entry]) => {
  if (entry.contentRect.width) width.value = Math.max(180, Math.floor(entry.contentRect.width))
})
onMounted(() => { if (chart.value) resize.observe(chart.value) })
onBeforeUnmount(() => resize.disconnect())
const innerH = computed(() => props.height - pad.t - pad.b)
const max = computed(() => {
  const m = Math.max(1, ...props.points.map((p) => p.value))
  const mag = 10 ** Math.floor(Math.log10(m))
  const step = [1, 2, 2.5, 5, 10].map((s) => s * mag).find((s) => m / s <= 4) ?? mag * 10
  return Math.ceil(m / step) * step
})
const ticks = computed(() => [0, 0.25, 0.5, 0.75, 1].map((f) => f * max.value))
const slot = computed(() => (width.value - pad.l - pad.r) / Math.max(1, props.points.length))
const barW = computed(() => Math.min(28, slot.value * 0.8))
const y = (v: number) => pad.t + innerH.value - (v / max.value) * innerH.value
const labelEvery = computed(() => {
  const labelSlots = Math.floor((width.value - pad.l - pad.r) / 45)
  const labelCount = Math.max(2, Math.min(8, labelSlots))
  return Math.max(1, Math.ceil(props.points.length / labelCount))
})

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
  if (!p) return null
  const x = pad.l + hover.value * slot.value + slot.value / 2
  return { p, left: Math.max(36, Math.min(width.value - 38, x)) / width.value * 100, top: y(p.value) / props.height * 100 }
})
</script>

<template>
  <div ref="chart" class="chart" @mouseleave="hover = null">
    <svg :viewBox="`0 0 ${width} ${height}`" class="svg" role="img" :aria-label="label">
      <g class="grid">
        <g v-for="tk in ticks" :key="tk">
          <line :x1="pad.l" :x2="width - pad.r" :y1="y(tk)" :y2="y(tk)" :class="{ base: tk === 0 }" />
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
          v-show="i === points.length - 1 || (i % labelEvery === 0 && i < points.length - labelEvery)"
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
        @pointerdown="hover = i"
      />
    </svg>
    <div v-if="tip" class="tip" :style="{ left: `${tip.left}%`, top: `${tip.top}%` }">
      <span class="muted mono">{{ xLabel(tip.p.ts) }}</span>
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
  font-size: var(--fs-xs);
  font-family: var(--font-ui);
  font-variant-numeric: tabular-nums;
}
.xl text {
  font-family: var(--font-mono);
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
