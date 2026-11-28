<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useAsync } from '../lib/useAsync'
import { formatTime } from '../lib/format'
import { useWords } from '../lib/words'
import LiveFrame from '../components/LiveFrame.vue'
import YlLedger from '../components/YlLedger.vue'
import PkTape from '../components/PkTape.vue'
import StateBlock from '../components/StateBlock.vue'
import ReceiptSheet from '../components/ReceiptSheet.vue'
import PlateText from '../components/PlateText.vue'
import ZoneSwatch from '../components/ZoneSwatch.vue'
import Icon from '../components/Icon.vue'

const props = defineProps<{ id: string }>()
const live = useLive()
const s = useSession()
const { t } = useI18n()
const { en, describe, zoneCode } = useWords()
const cid = computed(() => Number(props.id))
const cam = computed(() => live.byId.get(cid.value))
const zones = computed(() => live.zones[cid.value] ?? [])
const receipt = ref<number | null>(null)
const showZones = ref(true)
const recent = useAsync(() => api.history({ camera_id: cid.value, limit: 8 }))
watch(cid, () => void recent.run())
watch(() => live.violationTick, () => void recent.run())

const hasYl = computed(() => !!cam.value?.modules.includes('yellow_line') && s.showYellow)
const hasPk = computed(() => !!cam.value?.modules.includes('parking') && s.showParking)
</script>

<template>
  <div class="page detail">
    <StateBlock
      :loading="live.loading && !live.loaded"
      :error="live.error"
      :empty="live.loaded && !cam"
      :empty-title="t('cameras.not_found')" icon="camera"
      shape="frame"
      @retry="live.loadCameras()"
    >
      <template #empty-action>
        <RouterLink to="/cameras" class="btn">{{ t('nav.cameras') }}</RouterLink>
      </template>
      <template v-if="cam">
        <div class="page-head">
          <div class="title">
            <RouterLink to="/" class="small muted back"><Icon name="left" :size="14" />{{ t('nav.wall') }}</RouterLink>
            <h1>{{ cam.name }}</h1>
            <p class="small muted">{{ cam.location }} · {{ cam.group }}</p>
          </div>
          <label class="check small"><input v-model="showZones" type="checkbox" />{{ t('cameras.show_zones') }}</label>
          <RouterLink :to="`/cameras/${cam.id}/geometry`" class="btn"><Icon name="polygon" :size="16" />{{ t('cameras.draw') }}</RouterLink>
          <RouterLink v-if="s.isAdmin" :to="`/cameras/${cam.id}/edit`" class="btn btn-quiet"><Icon name="edit" :size="16" />{{ t('common.edit') }}</RouterLink>
        </div>

        <div class="cols">
          <div class="left">
            <LiveFrame
              :camera="cam"
              :zones="showZones ? zones : []"
              :tracks="live.camTracks(cam.id)"
              :timers="live.camTimers(cam.id)"
              :sessions="live.camSessions(cam.id)"
              :show-yellow="s.showYellow"
              :show-parking="s.showParking"
            />
            <dl class="facts num">
              <div><dt>{{ t('common.status') }}</dt><dd>{{ t(`health.${cam.enabled ? cam.health.state : 'disabled'}`) }}</dd></div>
              <div><dt>{{ t('health.fps') }}</dt><dd>{{ cam.health.fps.toFixed(1) }} / {{ cam.fps_cap }}</dd></div>
              <div><dt>{{ t('health.latency') }}</dt><dd>{{ cam.health.latency_ms }} {{ t('health.ms') }}</dd></div>
              <div><dt>{{ t('health.last_frame') }}</dt><dd>{{ cam.health.last_frame_ts ? formatTime(cam.health.last_frame_ts, true) : '—' }}</dd></div>
              <div><dt>{{ t('cameras.infer_size') }}</dt><dd>{{ cam.infer_size }} px</dd></div>
              <div><dt>{{ t('cameras.source') }}</dt><dd>{{ en('source', cam.source_type) }}{{ cam.preset ? ` · ${cam.preset}` : '' }}</dd></div>
            </dl>
            <p v-if="cam.health.error" class="err-text">{{ cam.health.error }}</p>

            <section class="section">
              <h2>{{ t('cameras.zones') }}</h2>
              <p v-if="!zones.length" class="muted">
                {{ t('cameras.no_zones_long') }}
                <RouterLink :to="`/cameras/${cam.id}/geometry`">{{ t('cameras.draw') }}</RouterLink>
              </p>
              <ul v-else class="zlist">
                <li v-for="z in zones" :key="z.id">
                  <ZoneSwatch :kind="z.kind" />
                  <b class="num">{{ zoneCode(z.kind) || en('zone', z.kind) }}</b>
                  <span>{{ z.label }}</span>
                  <span v-if="typeof z.params.grace_s === 'number'" class="small muted num">{{ t('geom.limit_s', { n: z.params.grace_s }) }}</span>
                  <span v-if="z.params.tag && z.params.tag !== 'regular'" class="small muted">{{ en('tag', String(z.params.tag)) }}</span>
                </li>
              </ul>
            </section>

            <section class="section">
              <div class="sec-row">
                <h2>{{ t('cameras.recent_photos') }}</h2>
                <RouterLink :to="{ path: '/history', query: { camera_id: cam.id } }" class="small">{{ t('history.open') }}</RouterLink>
              </div>
              <StateBlock
                :loading="recent.loading.value && !recent.data.value"
                :error="recent.error.value"
                :empty="!!recent.data.value && !recent.data.value.items.length"
                :empty-title="t('history.empty')" icon="history"
                shape="tiles"
                :rows="4"
                @retry="recent.run()"
              >
                <div class="photos">
                  <figure v-for="p in recent.data.value?.items ?? []" :key="p.id">
                    <img :src="api.photoUrl(p.id, 'frame')" alt="" loading="lazy" />
                    <figcaption class="small">
                      <PlateText :plate="p.plate" size="s" />
                      <span class="muted">{{ en('reason', p.reason) }} · <span class="num">{{ formatTime(p.ts) }}</span></span>
                      <span class="muted">{{ describe(p) }}</span>
                    </figcaption>
                  </figure>
                </div>
              </StateBlock>
            </section>
          </div>
          <aside class="rail">
            <YlLedger v-if="hasYl" :camera-id="cam.id" />
            <PkTape v-if="hasPk" :camera-id="cam.id" :class="{ sep: hasYl }" @open="receipt = $event" />
            <p v-if="!hasYl && !hasPk" class="muted small">{{ t('cameras.no_module_here') }}</p>
          </aside>
        </div>
      </template>
    </StateBlock>
    <ReceiptSheet v-if="receipt" :session-id="receipt" @close="receipt = null" />
  </div>
</template>

<style scoped>
.title {
  margin-right: auto;
}
.back {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  text-decoration: none;
  margin-bottom: 2px;
}
.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 16px;
  align-items: start;
}
.facts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 24px;
  margin: 10px 0 0;
}
.facts dt {
  font-size: var(--fs-s);
  color: var(--muted);
}
.facts dd {
  margin: 0;
  font-weight: 600;
}
.zlist {
  list-style: none;
  margin: 0;
  padding: 0;
}
.zlist li {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid var(--line);
  flex-wrap: wrap;
}
.sec-row {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  margin-bottom: 10px;
}
.photos {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: 10px;
}
figure {
  margin: 0;
}
figure img {
  width: 100%;
  aspect-ratio: 16 / 9;
  object-fit: cover;
  border-radius: var(--r-s);
  background: var(--sunken);
}
figcaption {
  display: flex;
  flex-direction: column;
  gap: 2px;
  align-items: flex-start;
  margin-top: 4px;
}
.rail {
  position: sticky;
  top: 60px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
  max-height: calc(100vh - 72px);
  overflow-y: auto;
}
.sep {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
}
@media (max-width: 1000px) {
  .cols {
    grid-template-columns: minmax(0, 1fr);
  }
  .rail {
    position: static;
    max-height: none;
  }
}
</style>
