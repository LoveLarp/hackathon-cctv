import type { Api } from './contract'
import { httpApi } from './http'

/** The active client. VITE_MOCK=1 swaps in the in-browser mock; otherwise it talks to the server. */
export let api: Api = httpApi

export async function initApi(): Promise<void> {
  if (import.meta.env.VITE_MOCK === '1') {
    const { mockApi } = await import('./mock')
    api = mockApi
  }
}

export { ApiError } from './contract'
export type { Api, LiveSocket } from './contract'
