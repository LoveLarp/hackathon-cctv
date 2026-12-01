<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import type { Camera } from '../api/types'

const props = defineProps<{ camera: Camera }>()
const { t } = useI18n()
const state = computed(() => props.camera.enabled ? props.camera.health.state : 'disabled')
const tones = { online: 'ok', connecting: 'warn', offline: 'due', disabled: 'off' }
</script>

<template>
  <span class="chip" :class="tones[state]">{{ t(`health.${state}`) }}</span>
</template>
