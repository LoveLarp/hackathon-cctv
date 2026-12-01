<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Camera } from '../api/types'
import { useLive } from '../stores/live'
import CameraStatus from './CameraStatus.vue'
import FullscreenButton from './FullscreenButton.vue'
import Icon from './Icon.vue'
import LiveFrame from './LiveFrame.vue'

const props = defineProps<{ camera: Camera; compact?: boolean }>()
const { t } = useI18n()
const live = useLive()
const stage = ref<HTMLElement>()
const sessions = computed(() => live.camSessions(props.camera.id))
</script>

<template>
  <article class="feed-card">
    <header class="feed-head">
      <div class="feed-identity">
        <RouterLink :to="`/cameras/${camera.id}`" class="feed-name">{{ camera.name }}</RouterLink>
        <p v-if="camera.location" class="muted small">{{ camera.location }}</p>
      </div>
      <CameraStatus :camera="camera" />
    </header>
    <div ref="stage" class="fullscreen-stage">
      <LiveFrame :camera="camera" :zones="live.camZones(camera.id)" :tracks="live.camTracks(camera.id)"
        :sessions="sessions" :compact="compact" />
    </div>
    <footer class="feed-foot">
      <span class="source small"><Icon :name="camera.source_type === 'file' ? 'file' : 'camera'" :size="16" />{{ t(camera.source_type === 'file' ? 'wall.recorded' : 'shell.live') }}</span>
      <span v-if="sessions.length" class="small muted summary">{{ t('wall.parked', sessions.length) }}</span>
      <FullscreenButton :target="stage" />
    </footer>
  </article>
</template>

<style scoped>
.feed-card {
  min-width: 0;
  overflow: hidden;
  border: 1px solid var(--line);
  border-radius: var(--r-l);
  background: var(--surface);
  box-shadow: var(--shadow-card);
}
.feed-head, .feed-foot { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 12px; }
.feed-identity { flex: 1; min-width: min(110px, 100%); }
.feed-identity p, .feed-name { overflow-wrap: anywhere; }
.feed-name { font-family: var(--font-heading); font-weight: var(--weight-heading); text-decoration: none; }
.feed-name:hover { text-decoration: underline; }
.feed-card :deep(.frame) { border-radius: 0; }
.feed-foot { min-height: 44px; padding-block: 5px; }
.source { display: flex; align-items: center; gap: 6px; margin-right: auto; color: var(--ink-2); font-weight: var(--weight-medium); }
.summary { overflow-wrap: anywhere; }
</style>
