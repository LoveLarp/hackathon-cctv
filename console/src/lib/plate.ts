// Kazakhstan plate formats.
//   2012 standard: 123ABC02 (3 digits, 3 letters, region 01–20); legal entities: 123AB02.
//   1993 standard: A123BCD (region letter, 3 digits, 2–3 letters).
// "NA" means the camera could not read the plate.

export const NA = 'NA'

const CYR: Record<string, string> = {
  А: 'A', В: 'B', Е: 'E', К: 'K', М: 'M', Н: 'H', О: 'O', Р: 'P', С: 'C', Т: 'T', Х: 'X', У: 'Y',
}

const MODERN = /^(\d{3})([A-Z]{2,3})(0[1-9]|1\d|20)$/
const OLD = /^[A-Z]\d{3}[A-Z]{2,3}$/

export function normalizePlate(raw: string): string {
  const up = raw.trim().toUpperCase().replace(/[\s\-_.]/g, '')
  return [...up].map((ch) => CYR[ch] ?? ch).join('')
}

export function isValidPlate(p: string): boolean {
  return MODERN.test(p) || OLD.test(p)
}

export interface PlateParts {
  main: string
  region: string | null
  valid: boolean
}

export function plateParts(p: string): PlateParts {
  const m = MODERN.exec(p)
  if (m) return { main: `${m[1]} ${m[2]}`, region: m[3], valid: true }
  return { main: p, region: null, valid: OLD.test(p) }
}
