import { defineStore } from 'pinia'
import { computed, ref, watch } from 'vue'
import { api } from '../api'
import { getToken, setSession, storedUser } from '../api/auth'
import type { Lang, ModuleName, User } from '../api/types'
import { setLocale, storedLang } from '../i18n'

export type ModuleView = ModuleName | 'both'
type Theme = 'light' | 'dark'

function readPref<T extends string>(key: string, allowed: T[], fallback: T): T {
  try {
    const v = localStorage.getItem(key) as T | null
    if (v && allowed.includes(v)) return v
  } catch {
    /* storage blocked */
  }
  return fallback
}
function writePref(key: string, v: string): void {
  try {
    localStorage.setItem(key, v)
  } catch {
    /* storage blocked */
  }
}

export const useSession = defineStore('session', () => {
  const user = ref<User | null>(getToken() ? storedUser() : null)
  const lang = ref<Lang>(storedLang())
  const systemDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false
  const theme = ref<Theme>(readPref<Theme>('console.theme', ['light', 'dark'], systemDark ? 'dark' : 'light'))
  const moduleView = ref<ModuleView>(readPref<ModuleView>('console.modules', ['yellow_line', 'parking', 'both'], 'both'))
  const setupChecked = ref(false)
  const needsSetup = ref(false)

  const loggedIn = computed(() => !!user.value)
  const isAdmin = computed(() => user.value?.role === 'admin')
  const canAct = computed(() => user.value?.role === 'admin' || user.value?.role === 'operator')
  const showYellow = computed(() => moduleView.value !== 'parking')
  const showParking = computed(() => moduleView.value !== 'yellow_line')

  watch(theme, (v) => {
    document.documentElement.dataset.theme = v
    writePref('console.theme', v)
  }, { immediate: true })
  watch(moduleView, (v) => writePref('console.modules', v))
  setLocale(lang.value)

  async function checkSetup(): Promise<boolean> {
    if (!setupChecked.value) {
      try {
        needsSetup.value = (await api.setupStatus()).needs_setup
        setupChecked.value = true
      } catch {
        // Server unreachable: let the login page show the error.
        needsSetup.value = false
      }
    }
    return needsSetup.value
  }

  async function login(username: string, password: string): Promise<void> {
    const r = await api.login(username, password)
    setSession(r.token, r.user)
    user.value = r.user
    if (r.user.language && r.user.language !== lang.value) setLang(r.user.language, false)
  }

  function logout(): void {
    setSession(null, null)
    user.value = null
  }

  function setLang(l: Lang, remember = true): void {
    lang.value = l
    setLocale(l)
    if (user.value) {
      user.value = { ...user.value, language: l }
      setSession(getToken(), user.value)
      if (remember) api.updateMe({ language: l }).catch(() => undefined)
    }
  }

  function setupDone(): void {
    needsSetup.value = false
    setupChecked.value = true
  }

  return {
    user, lang, theme, moduleView, needsSetup, loggedIn, isAdmin, canAct, showYellow, showParking,
    checkSetup, login, logout, setLang, setupDone,
  }
})
