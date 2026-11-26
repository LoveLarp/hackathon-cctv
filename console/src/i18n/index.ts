import { createI18n } from 'vue-i18n'
import kk from './kk.json'
import ru from './ru.json'
import en from './en.json'
import type { Lang } from '../api/types'

export const LANGS: { code: Lang; label: string; name: string }[] = [
  { code: 'kk', label: 'ҚАЗ', name: 'Қазақша' },
  { code: 'ru', label: 'РУС', name: 'Русский' },
  { code: 'en', label: 'ENG', name: 'English' },
]

const KEY = 'console.lang'

export function storedLang(): Lang {
  try {
    const v = localStorage.getItem(KEY)
    if (v === 'kk' || v === 'ru' || v === 'en') return v
  } catch {
    /* storage blocked */
  }
  return 'kk'
}

export function persistLang(l: Lang): void {
  try {
    localStorage.setItem(KEY, l)
  } catch {
    /* storage blocked */
  }
}

// Russian has three plural forms; Kazakh and English are handled by the default rule.
function ruPlural(choice: number, choicesLength: number): number {
  if (choicesLength < 3) return choice === 1 ? 0 : 1
  const n = Math.abs(choice) % 100
  const n1 = n % 10
  if (n > 10 && n < 20) return 2
  if (n1 > 1 && n1 < 5) return 1
  if (n1 === 1) return 0
  return 2
}

export const i18n = createI18n({
  legacy: false,
  locale: storedLang(),
  fallbackLocale: 'en',
  messages: { kk, ru, en },
  pluralRules: { ru: ruPlural },
  missingWarn: false,
  fallbackWarn: false,
})

export function setLocale(l: Lang): void {
  i18n.global.locale.value = l
  document.documentElement.lang = l
  persistLang(l)
}
