<script setup lang="ts">
import { useI18n } from 'vue-i18n'
import BrandMark from './BrandMark.vue'
import Icon from './Icon.vue'
import LangPicker from './LangPicker.vue'

const { t } = useI18n()
</script>

<template>
  <main class="auth-layout">
    <div class="auth-brand">
      <div class="auth-brand-name"><BrandMark /><div><strong>Smart City AI</strong><span>{{ t('shell.product') }}</span></div></div>
      <p>{{ t('dashboard.intro') }}</p>
      <div class="auth-art" aria-hidden="true"><Icon name="city" :size="124" /></div>
    </div>
    <div class="auth-content">
      <header class="auth-controls">
        <div class="auth-brand-name mobile"><BrandMark /><strong>Smart City AI</strong></div>
        <LangPicker />
      </header>
      <slot />
    </div>
  </main>
</template>

<style scoped>
.auth-layout { display: grid; grid-template-columns: minmax(280px, 38%) minmax(0, 1fr); min-height: 100dvh; }
.auth-brand {
  position: sticky;
  top: 0;
  display: flex;
  flex-direction: column;
  min-height: 100dvh;
  max-height: 100dvh;
  padding: clamp(28px, 5vw, 80px);
  overflow: hidden;
  background: var(--brand);
  color: var(--on-brand);
}
.auth-brand-name { display: flex; align-items: center; gap: 12px; }
.auth-brand-name strong { display: block; font-size: 21px; line-height: 1.15; letter-spacing: -.03em; }
.auth-brand-name span { font-size: var(--fs-s); color: var(--sidebar-muted); }
.auth-brand p { max-width: 32ch; margin-top: 28px; color: var(--on-brand); font-size: clamp(19px, 2vw, 29px); font-weight: 620; }
.auth-art {
  display: grid;
  flex: 1;
  width: 100%;
  min-height: 180px;
  margin-top: 20px;
  place-items: center;
  color: var(--brand-mint);
  background-image: linear-gradient(var(--sidebar-line) 1px, transparent 1px), linear-gradient(90deg, var(--sidebar-line) 1px, transparent 1px);
  background-size: 26px 26px;
  mask-image: radial-gradient(ellipse, black 25%, transparent 73%);
}
.auth-content { display: grid; align-content: center; justify-items: center; gap: 24px; padding: 28px var(--page-gutter); }
.auth-controls { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 12px; width: min(100%, 560px); }
.mobile { display: none; }
@media (max-width: 760px) {
  .auth-layout { grid-template-columns: minmax(0, 1fr); }
  .auth-brand { display: none; }
  .auth-controls { justify-content: space-between; }
  .mobile { display: flex; }
}
</style>
