<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import LiveFrame from '../components/LiveFrame.vue'
import HealthStrip from '../components/HealthStrip.vue'
import YlLedger from '../components/YlLedger.vue'
import StateBlock from '../components/StateBlock.vue'
import Icon from '../components/Icon.vue'

const live = useLive()
const s = useSession()
const router = useRouter()
const { t } = useI18n()

function pref(key: string, fallback: string): string {
  try {
    return localStorage.getItem(key) ?? fallback
  } catch {
    return fallback
  }
}
const size = ref(Number(pref('console.wall.size', '4')))
const group = ref(pref('console.wall.group', ''))
const page = ref(0)
watch([size, group], ([a, b]) => {
  page.value = 0
  try {
    localStorage.setItem('console.wall.size', String(a))
    localStorage.setItem('console.wall.group', b)
  } catch {
    /* storage blocked */
  }
})

const visible = computed(() => {
  const g = live.groups.find((x) => x.name === group.value)
  return live.cameras.filter((c) => (!g || g.camera_ids.includes(c.id)) && (
    s.moduleView === 'both' || c.modules.includes(s.moduleView)))
})
const pages = computed(() => Math.max(1, Math.ceil(visible.value.length / size.value)))
const shown = computed(() => visible.value.slice(page.value * size.value, (page.value + 1) * size.value))
const cols = computed(() => Math.sqrt(size.value))
// cameras can disappear (deleted, filtered out): never sit on a page past the end
watch(pages, (n) => {
  if (page.value > n - 1) page.value = n - 1
})

/** One quiet line under a tile, only when something is there: "2 машины в зоне", "5 из 8 мест занято". */
function camSummary(id: number): string {
  const out: string[] = []
  const n = live.camTimers(id).length
  if (s.showYellow && n) out.push(t('wall.in_zone', n))
  const ss = live.camSessions(id).length
  if (s.showParking && ss) out.push(t('wall.parked', ss))
  return out.join(' · ')
}
const problems = computed(() => visible.value.filter((c) => c.enabled && c.health.state !== 'online'))
</script>

<template>
  <div class="wall">
    <div class="bar">
      <h1 class="sr-only">{{ t('nav.wall') }}</h1>
      <div class="seg" role="group" :aria-label="t('wall.grid')">
        <button v-for="n in [1, 4, 9, 16]" :key="n" type="button" :aria-pressed="size === n" :title="t('wall.grid_n', { n })" @click="size = n">
          {{ n }}
        </button>
      </div>
      <label class="grp">
        <span class="sr-only">{{ t('wall.group') }}</span>
        <select v-model="group" class="select">
          <option value="">{{ t('wall.all_groups') }}</option>
          <option v-for="g in live.groups" :key="g.name" :value="g.name">{{ g.name }} ({{ g.camera_ids.length }})</option>
        </select>
      </label>
      <div v-if="pages > 1" class="pager">
        <button class="btn btn-s btn-icon" type="button" :disabled="page === 0" :aria-label="t('common.prev')" @click="page--"><Icon name="left" :size="14" /></button>
        <span class="num small">{{ page + 1 }} / {{ pages }}</span>
        <button class="btn btn-s btn-icon" type="button" :disabled="page >= pages - 1" :aria-label="t('common.next')" @click="page++"><Icon name="chevron" :size="14" /></button>
      </div>
      <span class="spacer" />
      <RouterLink v-if="s.isAdmin" to="/cameras/new" class="btn btn-s"><Icon name="plus" :size="14" />{{ t('cameras.add') }}</RouterLink>
    </div>
    <HealthStrip v-if="problems.length" :cameras="problems" class="health" />

    <div class="body" :class="{ solo: !s.showYellow }">
      <section class="tiles-wrap" :aria-label="t('nav.wall')">
        <StateBlock
          :loading="live.loading && !live.loaded"
          :error="live.error"
          :empty="live.loaded && !live.cameras.length"
          shape="tiles"
          :rows="4"
          :empty-title="t('wall.no_cameras')" icon="camera"
          :empty-text="t('wall.no_cameras_text')"
          @retry="live.loadCameras()"
        >
          <template #empty-action>
            <RouterLink to="/cameras/new" class="btn btn-primary">{{ t('cameras.add_first') }}</RouterLink>
          </template>
          <p v-if="!visible.length" class="muted">{{ t('wall.none_in_filter') }}</p>
          <div class="tiles" :style="{ '--cols': cols }">
            <article
              v-for="c in shown"
              :key="c.id"
              class="tile"
              tabindex="0"
              role="link"
              :aria-label="c.name"
              @click="router.push(`/cameras/${c.id}`)"
              @keydown.enter="router.push(`/cameras/${c.id}`)"
            >
              <LiveFrame
                :camera="c"
                :zones="live.camZones(c.id)"
                :tracks="live.camTracks(c.id)"
                :timers="live.camTimers(c.id)"
                :sessions="live.camSessions(c.id)"
                :show-yellow="s.showYellow"
                :show-parking="s.showParking"
                :compact="size > 1"
              />
              <footer class="tile-foot">
                <span class="tname">{{ c.name }}</span>
                <span v-if="camSummary(c.id)" class="tsum small">{{ camSummary(c.id) }}</span>
              </footer>
            </article>
          </div>
        </StateBlock>
      </section>

      <aside v-if="s.showYellow" class="rail" :aria-label="t('yl.queue')">
        <YlLedger />
      </aside>
    </div>
  </div>
</template>

<style scoped>
.wall {
  padding: 14px 20px 28px;
}
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  margin-bottom: 12px;
}
.bar .seg button {
  min-width: 34px;
}
.grp .select {
  min-height: var(--control-h-s);
  padding-top: 4px;
  padding-bottom: 4px;
  width: auto;
  max-width: 240px;
}
.pager {
  display: flex;
  align-items: center;
  gap: 6px;
}
.health {
  margin-bottom: 14px;
}
.body {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 360px;
  gap: 14px;
  align-items: start;
}
.tiles {
  display: grid;
  grid-template-columns: repeat(var(--cols), minmax(0, 1fr));
  gap: 12px;
}
.tile {
  cursor: pointer;
  border-radius: var(--r-m);
  outline-offset: 2px;
}
.tile:hover .tname {
  text-decoration: underline;
  text-underline-offset: 3px;
}
.tile-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 2px 10px;
  padding: 6px 2px 0;
}
.tname {
  font-weight: 650;
  margin-right: auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tsum {
  color: var(--muted);
}
.rail {
  position: sticky;
  top: 66px;
  max-height: calc(100vh - 80px);
  display: flex;
  flex-direction: column;
  border: 1px solid var(--line);
  border-radius: var(--r-m);
  background: var(--surface);
  box-shadow: var(--shadow-card);
}
.rail {
  overflow-y: auto;
  padding: 12px 14px;
}
.body.solo {
  grid-template-columns: minmax(0, 1fr);
}
@media (max-width: 1180px) {
  .body {
    grid-template-columns: minmax(0, 1fr) 300px;
  }
}
@media (max-width: 900px) {
  .body {
    grid-template-columns: minmax(0, 1fr);
  }
  .rail {
    position: static;
    max-height: none;
  }
  .tiles {
    grid-template-columns: repeat(min(var(--cols), 2), minmax(0, 1fr));
  }
}
@media (max-width: 560px) {
  .wall {
    padding: 8px 16px 24px;
  }
  .tiles {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
