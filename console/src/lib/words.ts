import { useI18n } from 'vue-i18n'
import type { ZoneKind } from '../api/types'

/** Translators for enum values (`enum.<type>.<value>`) and the "Car · sedan · blue" description. */
export function useWords() {
  const { t, te } = useI18n()
  const en = (type: string, value: string | null | undefined): string => {
    if (!value) return '—'
    const key = `enum.${type}.${value}`
    return te(key) ? t(key) : value
  }
  const describe = (x: { cls?: string | null; body?: string | null; colour?: string | null }): string =>
    [
      x.cls ? en('cls', x.cls) : '',
      x.body && x.body !== 'unknown' ? en('body', x.body) : '',
      x.colour && x.colour !== 'unknown' ? en('colour', x.colour) : '',
    ].filter(Boolean).join(' · ')
  const zoneCode = (k: ZoneKind | string): string =>
    k === 'yellow_1_4' ? '1.4' : k === 'yellow_1_10' ? '1.10' : k === 'yellow_1_17' ? '1.17' : ''
  const duration = (s: number): string => {
    const total = Math.max(0, Math.floor(s))
    const h = Math.floor(total / 3600)
    const m = Math.floor((total % 3600) / 60)
    if (h) return t('time.h_m', { h, m })
    if (m) return t('time.m_s', { m, s: total % 60 })
    return t('time.s', { s: total })
  }
  const ago = (ts: number): string => {
    const d = Date.now() / 1000 - ts
    if (d < 60) return t('time.just_now')
    if (d < 3600) return t('time.min_ago', { n: Math.floor(d / 60) })
    if (d < 86400) return t('time.h_ago', { n: Math.floor(d / 3600) })
    return t('time.d_ago', { n: Math.floor(d / 86400) })
  }
  return { en, describe, zoneCode, duration, ago }
}
