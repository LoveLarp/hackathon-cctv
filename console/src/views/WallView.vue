<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { formatKzt } from '../lib/format'
import LiveFrame from '../components/LiveFrame.vue'
import HealthStrip from '../components/HealthStrip.vue'
import YlLedger from '../components/YlLedger.vue'
import PkTape from '../components/PkTape.vue'
import StateBlock from '../components/StateBlock.vue'
import ReceiptSheet from '../components/ReceiptSheet.vue'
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
const rail = ref<'yl' | 'pk'>(s.showYellow ? 'yl' : 'pk')
const receipt = ref<number | null>(null)
watch([size, group], ([a, b]) => {
  page.value = 0
  try {
    localStorage.setItem('console.wall.size', String(a))
    localStorage.setItem('console.wall.group', b)
  } catch {
    /* storage blocked */
  }
})
watch(() => s.moduleView, () => {
  if (!s.showYellow) rail.value = 'pk'
  if (!s.showParking) rail.value = 'yl'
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

function camSummary(id: number): string[] {
  const out: string[] = []
  const timers = live.camTimers(id)
  const v = timers.filter((x) => x.state === 'violation').length
  if (s.showYellow && timers.length) out.push(t('wall.sum_timers', { n: timers.length }) + (v ? ` · ${t('wall.sum_viol', { n: v })}` : ''))
  const ss = live.camSessions(id)
  if (s.showParking && ss.length) out.push(`${t('wall.sum_parked', { n: ss.length })} · ${formatKzt(ss.reduce((a, x) => a + x.amount_kzt, 0))}`)
  return out
}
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
    <HealthStrip v-if="live.cameras.length" :cameras="visible" class="health" />

    <div class="body">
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
                <span v-for="line in camSummary(c.id)" :key="line" class="tsum small num">{{ line }}</span>
              </footer>
            </article>
          </div>
        </StateBlock>
      </section>

      <aside class="rail" :aria-label="t('wall.ledger')">
        <div v-if="s.showYellow && s.showParking" class="tabs" role="tablist">
          <button type="button" role="tab" :aria-selected="rail === 'yl'" @click="rail = 'yl'">
            {{ t('module.yellow_line') }} <span class="num muted">{{ live.pending.length }}</span>
          </button>
          <button type="button" role="tab" :aria-selected="rail === 'pk'" @click="rail = 'pk'">
            {{ t('module.parking') }} <span class="num muted">{{ live.openSessions.length }}</span>
          </button>
        </div>
        <div class="rail-body">
          <YlLedger v-if="rail === 'yl' && s.showYellow" />
          <PkTape v-else @open="receipt = $event" />
        </div>
      </aside>
    </div>
    <ReceiptSheet v-if="receipt" :session-id="receipt" @close="receipt = null" />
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
.rail .tabs {
  padding: 0 8px;
}
.rail .tabs button {
  flex: 1;
}
.rail-body {
  overflow-y: auto;
  padding: 12px 14px;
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
