import { ref, shallowRef, type Ref } from 'vue'
import { ApiError } from '../api'

export interface AsyncState<T> {
  data: Ref<T | null>
  loading: Ref<boolean>
  error: Ref<string | null>
  run: () => Promise<void>
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) return e.status === 0 ? 'network' : `${e.status}: ${e.message}`
  return e instanceof Error ? e.message : String(e)
}

/** Loading / error / data triple for one request, with `run` doubling as retry. */
export function useAsync<T>(fn: () => Promise<T>, immediate = true): AsyncState<T> {
  const data = shallowRef<T | null>(null) as Ref<T | null>
  const loading = ref(false)
  const error = ref<string | null>(null)
  let seq = 0
  const run = async () => {
    const mine = ++seq
    loading.value = true
    error.value = null
    try {
      const v = await fn()
      if (mine === seq) data.value = v
    } catch (e) {
      if (mine === seq) error.value = errorText(e)
    } finally {
      if (mine === seq) loading.value = false
    }
  }
  if (immediate) void run()
  return { data, loading, error, run }
}
