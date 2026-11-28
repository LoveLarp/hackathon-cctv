<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import PlatePanel from '../components/PlatePanel.vue'
const { t } = useI18n()
</script>
<template><div class="page"><div class="page-head"><div><h1>{{ t('dash.plates') }}</h1><p class="muted">{{ t('dash.plates_description') }}</p></div></div><PlatePanel /></div></template>
