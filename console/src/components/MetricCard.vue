<script setup lang="ts">
import Icon from './Icon.vue'

withDefaults(defineProps<{
  label: string
  value: string | number | null
  icon: string
  detail?: string
  compact?: boolean
  tone?: 'neutral' | 'ok' | 'due' | 'warn'
  loading?: boolean
}>(), { tone: 'neutral' })
</script>

<template>
  <article class="metric" :class="[`metric-${tone}`, { 'metric-compact': compact }]" :aria-busy="loading || undefined">
    <span class="metric-icon"><Icon :name="icon" :size="20" /></span>
    <div class="metric-copy">
      <h2>{{ label }}</h2>
      <span v-if="loading" class="skeleton metric-skeleton" />
      <strong v-else class="type-stat">{{ value ?? '—' }}</strong>
      <p v-if="detail || $slots.detail"><slot name="detail">{{ detail }}</slot></p>
    </div>
  </article>
</template>

<style scoped>
.metric {
  display: flex;
  align-items: flex-start;
  gap: 13px;
  min-width: 0;
  padding: clamp(13px, 1.6vw, 20px);
  border: 1px solid var(--line);
  border-radius: var(--r-l);
  background: var(--surface);
  box-shadow: var(--shadow-card);
}
.metric-icon {
  display: grid;
  width: 40px;
  height: 40px;
  flex: none;
  place-items: center;
  border-radius: 10px;
  background: var(--accent-soft);
  color: var(--accent);
}
.metric-ok .metric-icon { background: var(--ok-soft); color: var(--ok); }
.metric-due .metric-icon { background: var(--due-soft); color: var(--due); }
.metric-warn .metric-icon { background: var(--warn-soft); color: var(--warn); }
.metric-copy { display: grid; gap: 4px; min-width: 0; }
.metric h2 { color: var(--muted); font: var(--weight-medium) var(--fs-s) / var(--lh-meta) var(--font-ui); letter-spacing: normal; overflow-wrap: anywhere; }
.metric .type-stat { overflow-wrap: anywhere; }
.metric-compact .type-stat { font-size: var(--fs-l); font-weight: var(--weight-heading); }
.metric p { color: var(--muted); font-size: var(--fs-xs); line-height: var(--lh-meta); }
.metric-skeleton { width: 56px; max-width: 100%; height: var(--fs-stat); margin-block: 3px; }
@media (max-width: 540px) {
  .metric { flex-direction: column; gap: 8px; }
  .metric-icon { width: 32px; height: 32px; border-radius: 8px; }
  .metric-icon .icon { width: 17px; height: 17px; }
}
</style>
