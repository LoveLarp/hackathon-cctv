<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import Icon from './Icon.vue'

// Loading, error and empty for every data view. Skeletons take the shape of what will load.
withDefaults(defineProps<{
  loading?: boolean
  error?: string | null
  empty?: boolean
  shape?: 'rows' | 'tiles' | 'frame' | 'block'
  rows?: number
  emptyTitle?: string
  emptyText?: string
  /** Icon of the empty state; defaults to a neutral one. */
  icon?: string
}>(), { shape: 'rows', rows: 6, icon: 'search' })
const emit = defineEmits<{ retry: [] }>()
const { t } = useI18n()
</script>

<template>
  <div v-if="loading && !error" class="sb-loading" :class="`sb-${shape}`" role="status" :aria-label="t('state.loading')">
    <template v-if="shape === 'rows'">
      <div v-for="i in rows" :key="i" class="skeleton sb-row" :style="{ width: `${92 - ((i * 13) % 30)}%` }" />
    </template>
    <template v-else-if="shape === 'tiles'">
      <div v-for="i in rows" :key="i" class="skeleton sb-tile" />
    </template>
    <div v-else class="skeleton sb-frame" />
  </div>
  <div v-else-if="error" class="sb-msg sb-error" role="alert">
    <span class="sb-icon" aria-hidden="true"><Icon name="alerts" :size="20" /></span>
    <div class="sb-body">
      <p class="sb-title">{{ t('state.error_title') }}</p>
      <p class="sb-text">{{ error === 'network' ? t('state.network') : error }}</p>
      <div class="sb-actions">
        <button class="btn btn-s" type="button" @click="emit('retry')">
          <Icon name="refresh" :size="14" />{{ t('state.retry') }}
        </button>
      </div>
    </div>
  </div>
  <div v-else-if="empty" class="sb-msg sb-empty">
    <span class="sb-icon" aria-hidden="true"><Icon :name="icon" :size="20" /></span>
    <div class="sb-body">
      <p class="sb-title">{{ emptyTitle ?? t('state.empty_title') }}</p>
      <p v-if="emptyText" class="sb-text">{{ emptyText }}</p>
      <div v-if="$slots['empty-action']" class="sb-actions"><slot name="empty-action" /></div>
    </div>
  </div>
  <slot v-else />
</template>

<style scoped>
.sb-loading {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 6px 0;
}
.sb-row {
  height: 18px;
}
.sb-tiles {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 260px), 1fr));
  gap: 8px;
}
.sb-tile {
  aspect-ratio: 16 / 9;
  border-radius: var(--r-m);
}
.sb-frame {
  aspect-ratio: 16 / 9;
  border-radius: var(--r-m);
}
.sb-block .sb-frame {
  aspect-ratio: auto;
  height: 160px;
}
.sb-msg {
  display: flex;
  align-items: flex-start;
  gap: 14px;
  padding: 22px 20px;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
}
.sb-icon {
  flex: none;
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  border-radius: 50%;
  background: var(--accent-soft);
  color: var(--accent);
}
.sb-body {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}
.sb-title {
  font-weight: 650;
  font-size: var(--fs-l);
}
.sb-text {
  color: var(--muted);
  max-width: 62ch;
  overflow-wrap: anywhere;
}
.sb-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}
.sb-error {
  border-color: transparent;
  background: var(--due-soft);
}
.sb-error .sb-icon {
  background: var(--surface);
  color: var(--due);
}
.sb-error .sb-text {
  color: var(--ink-2);
}
@media (max-width: 440px) {
  .sb-msg { padding: 14px 12px; gap: 10px; }
  .sb-icon { width: 32px; height: 32px; }
}
</style>
