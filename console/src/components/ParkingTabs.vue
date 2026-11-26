<script setup lang="ts">
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>

<template>
  <nav class="tabs ptabs" :aria-label="t('module.parking')">
    <RouterLink to="/parking">{{ t('nav.lot') }}</RouterLink>
    <RouterLink to="/parking/sessions">{{ t('nav.sessions') }}</RouterLink>
    <RouterLink to="/parking/tariff">{{ t('nav.tariff') }}</RouterLink>
    <RouterLink to="/parking/revenue">{{ t('nav.revenue') }}</RouterLink>
  </nav>
</template>

<style scoped>
.ptabs {
  margin-bottom: 14px;
}
</style>
