<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { api } from './api'
import { useSession, type ModuleView } from './stores/session'
import { useLive } from './stores/live'
import { formatDate, formatTime } from './lib/format'
import Icon from './components/Icon.vue'
import LangPicker from './components/LangPicker.vue'
import ToastHost from './components/ToastHost.vue'

const s = useSession()
const live = useLive()
const route = useRoute()
const router = useRouter()
const { t } = useI18n()
const navOpen = ref(false)
const clock = ref(Date.now() / 1000)
const tick = window.setInterval(() => (clock.value = Date.now() / 1000), 1000)
onBeforeUnmount(() => window.clearInterval(tick))

const bare = computed(() => !!route.meta.bare)
watch(() => s.loggedIn, (v) => (v ? void live.start() : live.stop()), { immediate: true })
watch(() => route.fullPath, () => (navOpen.value = false))

const modules: { key: ModuleView; label: string }[] = [
  { key: 'yellow_line', label: 'module.yellow_line' },
  { key: 'parking', label: 'module.parking' },
  { key: 'both', label: 'module.both' },
]

interface NavItem { to: string; label: string; icon: string; count?: number; exact?: boolean }
const nav = computed<{ title: string; items: NavItem[] }[]>(() => {
  const groups: { title: string; items: NavItem[] }[] = [
    { title: 'nav.g_live', items: [
      { to: '/', label: 'nav.wall', icon: 'wall', exact: true },
      { to: '/cameras', label: 'nav.cameras', icon: 'cameras' },
    ] },
  ]
  if (s.showYellow) groups.push({ title: 'module.yellow_line', items: [
    { to: '/yellow-line', label: 'nav.violations', icon: 'yellow', count: live.pending.length },
  ] })
  if (s.showParking) groups.push({ title: 'module.parking', items: [
    { to: '/parking', label: 'nav.lot', icon: 'parking', exact: true },
    { to: '/parking/sessions', label: 'nav.sessions', icon: 'receipt' },
    { to: '/parking/tariff', label: 'nav.tariff', icon: 'edit' },
    { to: '/parking/revenue', label: 'nav.revenue', icon: 'signal' },
  ] })
  groups.push({ title: 'nav.g_records', items: [
    { to: '/history', label: 'nav.history', icon: 'history' },
    { to: '/plates', label: 'nav.plates', icon: 'plates' },
  ] })
  const sys: NavItem[] = [
    { to: '/testing', label: 'nav.testing', icon: 'testing' },
    { to: '/alerts', label: 'nav.alerts', icon: 'alerts' },
  ]
  if (s.isAdmin) sys.push({ to: '/users', label: 'nav.users', icon: 'users' })
  sys.push({ to: '/settings', label: 'nav.settings', icon: 'settings' }, { to: '/system', label: 'nav.system', icon: 'system' })
  groups.push({ title: 'nav.g_system', items: sys })
  return groups
})

function logout(): void {
  s.logout()
  void router.replace({ name: 'login' })
}
</script>

<template>
  <template v-if="bare">
    <RouterView />
  </template>
  <div v-else class="shell" :class="{ 'nav-open': navOpen }">
    <header class="top">
      <button class="btn btn-quiet btn-icon only-narrow" type="button" :aria-label="t('shell.menu')" :aria-expanded="navOpen" @click="navOpen = !navOpen">
        <Icon name="menu" />
      </button>
      <div class="seg modsw" role="group" :aria-label="t('shell.modules')">
        <button v-for="m in modules" :key="m.key" type="button" :aria-pressed="s.moduleView === m.key" @click="s.moduleView = m.key">
          {{ t(m.label) }}
        </button>
      </div>
      <span v-if="api.mocked" class="chip plain mockchip" :title="t('shell.mock_hint')">{{ t('shell.mock') }}</span>
      <span class="spacer" />
      <span class="clock num wide-only" :title="t('shell.tz')">{{ formatDate(clock) }} <b>{{ formatTime(clock, true) }}</b></span>
      <span class="chip wide-only" :class="live.socketStatus === 'open' ? 'ok' : 'warn'">
        {{ live.socketStatus === 'open' ? t('shell.live') : t('shell.reconnecting') }}
      </span>
      <LangPicker />
      <button class="btn btn-quiet btn-icon" type="button" :aria-label="t('shell.theme')" :title="t('shell.theme')" @click="s.theme = s.theme === 'dark' ? 'light' : 'dark'">
        <Icon :name="s.theme === 'dark' ? 'sun' : 'moon'" />
      </button>
    </header>

    <nav class="nav" :aria-label="t('shell.nav')">
      <div v-for="g in nav" :key="g.title" class="nav-group">
        <p class="nav-title">{{ t(g.title) }}</p>
        <RouterLink
          v-for="it in g.items"
          :key="it.to"
          :to="it.to"
          class="nav-item"
          :class="{ exact: it.exact }"
          :exact-active-class="it.exact ? 'is-active' : ''"
          :active-class="it.exact ? '' : 'is-active'"
        >
          <Icon :name="it.icon" :size="16" />
          <span>{{ t(it.label) }}</span>
          <span v-if="it.count" class="count num">{{ it.count }}</span>
        </RouterLink>
      </div>
      <div class="nav-user">
        <div>
          <p class="uname">{{ s.user?.username }}</p>
          <p class="small muted">{{ t(`enum.role.${s.user?.role ?? 'viewer'}`) }}</p>
        </div>
        <button class="btn btn-quiet btn-icon" type="button" :aria-label="t('shell.logout')" :title="t('shell.logout')" @click="logout">
          <Icon name="logout" />
        </button>
      </div>
    </nav>
    <div class="scrim" @click="navOpen = false" />

    <main class="main">
      <RouterView />
    </main>
  </div>
  <ToastHost />
</template>

<style scoped>
.shell {
  display: grid;
  grid-template-columns: 232px minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr);
  min-height: 100vh;
}
.top {
  grid-column: 1 / -1;
  position: sticky;
  top: 0;
  z-index: 20;
  min-height: 52px;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 0 16px 0 20px;
  background: var(--surface);
  border-bottom: 1px solid var(--line);
}
.modsw button {
  min-height: 32px;
  padding: 0 14px;
  font-size: var(--fs-m);
}
.mockchip {
  color: var(--muted);
  font-weight: 500;
}
.clock {
  color: var(--muted);
  font-size: var(--fs-s);
}
.clock b {
  color: var(--ink);
  font-weight: 650;
  font-size: var(--fs-m);
}
.nav {
  position: sticky;
  top: 52px;
  height: calc(100vh - 52px);
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  padding: 14px 10px 10px;
  border-right: 1px solid var(--line);
  background: var(--ground);
}
.nav-group + .nav-group {
  margin-top: 18px;
}
.nav-title {
  padding: 0 10px 6px;
  font-size: var(--fs-xs);
  font-weight: 600;
  color: var(--faint);
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 38px;
  padding: 0 10px;
  border-radius: var(--r-s);
  color: var(--ink-2);
  text-decoration: none;
  font-weight: 550;
}
.nav-item .icon {
  color: var(--muted);
}
.nav-item:hover {
  background: var(--hover);
  color: var(--ink);
}
.nav-item.is-active {
  background: var(--accent-soft);
  color: var(--ink);
  font-weight: 600;
}
.nav-item.is-active .icon {
  color: var(--accent);
}
.count {
  margin-left: auto;
  min-width: 22px;
  padding: 0 7px;
  border-radius: var(--r-pill);
  background: var(--warn-soft);
  color: var(--warn);
  font-size: var(--fs-xs);
  font-weight: 700;
  text-align: center;
  line-height: 20px;
}
.nav-user {
  margin-top: auto;
  padding: 12px 10px 2px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  border-top: 1px solid var(--line);
}
.uname {
  font-weight: 600;
  overflow-wrap: anywhere;
}
.main {
  min-width: 0;
}
.scrim,
.only-narrow {
  display: none;
}

@media (max-width: 900px) {
  .shell {
    grid-template-columns: minmax(0, 1fr);
  }
  .only-narrow {
    display: inline-flex;
  }
  .wide-only {
    display: none;
  }
  .top {
    padding: 0 8px;
    gap: 6px;
  }
  .nav {
    position: fixed;
    top: 52px;
    left: 0;
    bottom: 0;
    z-index: 30;
    width: 240px;
    height: auto;
    transform: translateX(-100%);
    transition: transform 200ms cubic-bezier(0.23, 1, 0.32, 1);
  }
  .nav-open .nav {
    transform: none;
    box-shadow: var(--shadow-pop);
  }
  .nav-open .scrim {
    display: block;
    position: fixed;
    inset: 52px 0 0 0;
    z-index: 25;
    background: var(--scrim);
  }
}
@media (max-width: 560px) {
  .top {
    flex-wrap: wrap;
    padding: 8px;
    row-gap: 8px;
  }
  .modsw {
    order: 10;
    width: 100%;
  }
  .modsw button {
    flex: 1;
    padding: 0 6px;
  }
  .mockchip {
    display: none;
  }
  .nav,
  .nav-open .scrim {
    top: 100px;
  }
}
</style>
