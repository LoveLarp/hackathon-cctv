<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { useLive } from '../stores/live'
import { api } from '../api'
import { formatTime } from '../lib/format'
import Icon from './Icon.vue'
const props = withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })
const live = useLive()
const { t } = useI18n()
const query = ref('')
const rows = computed(() => live.plateReads.filter(r => r.plate.includes(query.value.toUpperCase().replace(/\s/g, ''))))
const shown = computed(() => props.compact ? rows.value.slice(0, 6) : rows.value)
function download() {
  const lines = [['plate', 'confidence', 'camera', 'last_seen'], ...rows.value.map(r => [r.plate, r.confidence.toFixed(3), String(r.camera_id), new Date(r.ts * 1000).toISOString()])]
  const url = URL.createObjectURL(new Blob([lines.map(r => r.map(v => `"${v.replace(/"/g, '""')}"`).join(',')).join('\n')], { type: 'text/csv' }))
  const link = document.createElement('a'); link.href = url; link.download = 'plate-reads.csv'; link.click(); URL.revokeObjectURL(url)
}
</script>
<template>
  <section class="plate-panel">
    <header class="panel-heading"><div><p class="eyebrow">{{ t('dash.recognition') }}</p><h2>{{ t('dash.plates') }} <span class="read-count num">{{ live.plateReads.length }}</span></h2></div><Icon name="plate" :size="24" /></header>
    <p v-if="api.mocked" class="demo-note">{{ t('dash.demo_plates') }}</p>
    <label class="plate-search"><Icon name="search" :size="16" /><input v-model="query" :placeholder="t('dash.search_plate')" :aria-label="t('dash.search_plate')" /></label>
    <div class="reads">
      <RouterLink v-for="r in shown" :key="`${r.camera_id}:${r.track_id}`" :to="`/cameras/${r.camera_id}`" class="read">
        <span class="license">{{ r.plate }}</span>
        <span class="read-meta"><span class="camera-name">{{ live.byId.get(r.camera_id)?.name ?? `CAM ${r.camera_id}` }}</span><span class="small muted num">{{ formatTime(r.ts) }} · {{ Math.round(r.confidence * 100) }}% {{ t('dash.confidence') }}</span></span>
        <Icon name="chevron" :size="14" />
      </RouterLink>
      <div v-if="!shown.length" class="plate-empty"><Icon name="plate" :size="28" /><p>{{ query ? t('dash.no_match') : t('dash.waiting_plate') }}</p><span class="small muted">{{ t('dash.plate_hint') }}</span></div>
    </div>
    <footer class="plate-foot"><span class="small muted">{{ t('dash.session_reads') }}</span><RouterLink v-if="compact" to="/plates" class="small">{{ t('dash.view_all') }}</RouterLink><button v-else class="btn btn-s" :disabled="!rows.length" @click="download"><Icon name="download" :size="14" />CSV</button></footer>
  </section>
</template>
<style scoped>
.plate-panel {
  background:var(--surface);
  border:1px solid var(--line);
  border-radius:var(--r-m);
  overflow:hidden;
}
.panel-heading {
  padding:20px;
  display:flex;
  align-items:center;
  justify-content:space-between;
}
.panel-heading>.icon {
  color:var(--muted);
}
.eyebrow {
  font-size:11px;
  letter-spacing:.13em;
  text-transform:uppercase;
  color:var(--muted);
  font-weight:700;
  margin-bottom:5px;
}
.read-count {
  font-size:12px;
  background:var(--sunken);
  padding:3px 7px;
  border-radius:4px;
  margin-left:6px;
  vertical-align:middle;
}
.demo-note {
  margin:0 20px 12px;
  color:var(--warn);
  font-size:12px;
}
.plate-search {
  display:flex;
  align-items:center;
  gap:8px;
  border:1px solid var(--line-strong);
  border-radius:6px;
  margin:0 20px 12px;
  padding:8px 10px;
  color:var(--muted);
}
.plate-search input {
  min-width:0;
  width:100%;
  border:0;
  outline:none;
  background:transparent;
  color:var(--ink);
  font:inherit;
  font-size:13px;
}
.read {
  display:flex;
  align-items:center;
  gap:12px;
  padding:15px 20px;
  border-top:1px solid var(--line);
  text-decoration:none;
}
.read:hover {
  background:var(--hover);
}
.license {
  flex:none;
  font:700 15px var(--font-plate);
  letter-spacing:.04em;
  border:1px solid #c7cdd2;
  border-radius:4px;
  background:#f5f6f3;
  color:#20292e;
  padding:6px 8px;
  box-shadow:inset 4px 0 #39a4bc;
}
.read-meta {
  display:flex;
  flex-direction:column;
  gap:4px;
  min-width:0;
  flex:1;
}
.camera-name {
  font-size:12px;
  overflow:hidden;
  text-overflow:ellipsis;
  white-space:nowrap;
}
.plate-empty {
  padding:32px 20px;
  display:flex;
  flex-direction:column;
  align-items:center;
  gap:10px;
  text-align:center;
}
.plate-empty>.icon {
  color:var(--muted);
}
.plate-foot {
  display:flex;
  align-items:center;
  justify-content:space-between;
  gap:10px;
  padding:14px 20px;
  border-top:1px solid var(--line);
}
</style>
