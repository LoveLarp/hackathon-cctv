<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import { LANGS } from '../i18n'
import { useSession } from '../stores/session'

const s = useSession()
const { t } = useI18n()
</script>

<template>
  <div class="seg lang" role="group" :aria-label="t('shell.language')">
    <button
      v-for="l in LANGS"
      :key="l.code"
      type="button"
      :lang="l.code"
      :title="l.name"
      :aria-pressed="s.lang === l.code"
      @click="s.setLang(l.code)"
    >
      {{ l.label }}
    </button>
  </div>
</template>

<style scoped>
.lang {
  flex: none;
  white-space: nowrap;
}
.lang button {
  min-width: 42px;
  white-space: nowrap;
  letter-spacing: var(--tracking-label);
}
</style>
