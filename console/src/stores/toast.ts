import { defineStore } from 'pinia'
import { ref } from 'vue'

export interface Toast {
  id: number
  text: string
  tone: 'ok' | 'due' | 'plain'
}

export const useToast = defineStore('toast', () => {
  const items = ref<Toast[]>([])
  let seq = 0
  function push(text: string, tone: Toast['tone'] = 'plain', ms = 3600): void {
    const id = ++seq
    items.value = [...items.value.slice(-3), { id, text, tone }]
    setTimeout(() => (items.value = items.value.filter((x) => x.id !== id)), ms)
  }
  return { items, push }
})
