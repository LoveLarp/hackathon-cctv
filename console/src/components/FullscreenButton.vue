<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { useToast } from '../stores/toast'
import Icon from './Icon.vue'

const props = defineProps<{ target?: HTMLElement | null }>()
const { t } = useI18n()
const toast = useToast()
const supported = document.fullscreenEnabled

async function expand(): Promise<void> {
  if (!props.target) return
  try {
    await props.target.requestFullscreen()
  } catch {
    toast.push(t('wall.fullscreen_error'), 'due')
  }
}
</script>

<template>
  <button v-if="supported" type="button" class="btn btn-s btn-quiet btn-icon" :aria-label="t('wall.fullscreen')" :title="t('wall.fullscreen')" @click="expand">
    <Icon name="expand" :size="17" />
  </button>
</template>
