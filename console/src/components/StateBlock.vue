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
}>(), { shape: 'rows', rows: 6 })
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
    <p class="sb-title">{{ t('state.error_title') }}</p>
    <p class="sb-text">{{ error === 'network' ? t('state.network') : error }}</p>
    <button class="btn btn-s" type="button" @click="emit('retry')">
      <Icon name="refresh" :size="14" />{{ t('state.retry') }}
    </button>
  </div>
  <div v-else-if="empty" class="sb-msg">
    <p class="sb-title">{{ emptyTitle ?? t('state.empty_title') }}</p>
    <p v-if="emptyText" class="sb-text">{{ emptyText }}</p>
    <slot name="empty-action" />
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
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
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
  flex-direction: column;
  align-items: flex-start;
  gap: 6px;
  padding: 20px 16px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--r-m);
}
.sb-title {
  font-weight: 650;
}
.sb-text {
  color: var(--muted);
  max-width: 60ch;
}
.sb-error {
  border-style: solid;
  border-color: var(--due);
}
.sb-error .sb-title {
  color: var(--due);
}
</style>
