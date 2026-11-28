<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import Icon from './Icon.vue'

// The cropped photo of a car from a snapshot. Falls back to the whole frame when the snapshot has no car
// crop, and to a quiet placeholder when there is no photo at all.
const props = defineProps<{ snapshotId?: number | null }>()
const { t } = useI18n()
const kind = ref<'car' | 'frame' | 'none'>('car')
watch(() => props.snapshotId, () => (kind.value = 'car'))
const src = computed(() => (props.snapshotId && kind.value !== 'none' ? api.photoUrl(props.snapshotId, kind.value) : null))
function onError(): void {
  kind.value = kind.value === 'car' ? 'frame' : 'none'
}
</script>

<template>
  <div class="car">
    <img v-if="src" :src="src" alt="" loading="lazy" :class="{ whole: kind === 'frame' }" @error="onError" />
    <span v-else class="none" :title="t('pk.no_photo')"><Icon name="camera" :size="18" /></span>
  </div>
</template>

<style scoped>
.car {
  aspect-ratio: 4 / 3;
  border-radius: var(--r-s);
  overflow: hidden;
  background: var(--sunken);
}
img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.none {
  display: grid;
  place-items: center;
  height: 100%;
  color: var(--faint);
}
</style>
