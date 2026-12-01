<script setup lang="ts">
import Icon from './Icon.vue'

withDefaults(defineProps<{
  label: string
  value: string | number | null
  icon: string
  detail?: string
  tone?: 'neutral' | 'ok' | 'due' | 'warn'
  loading?: boolean
}>(), { tone: 'neutral' })
</script>

<template>
  <article class="metric" :class="`metric-${tone}`" :aria-busy="loading || undefined">
    <span class="metric-icon"><Icon :name="icon" :size="20" /></span>
    <div class="metric-copy">
      <h2>{{ label }}</h2>
      <span v-if="loading" class="skeleton metric-skeleton" />
      <strong v-else class="num">{{ value ?? '—' }}</strong>
      <p v-if="detail">{{ detail }}</p>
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
.metric-copy { display: grid; gap: 3px; min-width: 0; }
.metric h2 { color: var(--muted); font-size: var(--fs-s); font-weight: 650; letter-spacing: 0; overflow-wrap: anywhere; }
.metric strong { font-size: clamp(23px, 2.5vw, 34px); line-height: 1.12; letter-spacing: -.045em; overflow-wrap: anywhere; }
.metric p { color: var(--muted); font-size: var(--fs-xs); }
.metric-skeleton { width: 56px; max-width: 100%; height: 30px; margin-block: 3px; }
@media (max-width: 540px) {
  .metric { flex-direction: column; gap: 8px; }
  .metric-icon { width: 32px; height: 32px; border-radius: 8px; }
  .metric-icon .icon { width: 17px; height: 17px; }
}
</style>
