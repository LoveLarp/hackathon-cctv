<script setup lang="ts">
import { useToast } from '../stores/toast'
import Icon from './Icon.vue'

const toast = useToast()
</script>

<template>
  <div class="toasts" aria-live="polite">
    <div v-for="x in toast.items" :key="x.id" class="toast" :class="`t-${x.tone}`">
      <Icon :name="x.tone === 'ok' ? 'check' : x.tone === 'due' ? 'alerts' : 'dot'" /><span>{{ x.text }}</span>
    </div>
  </div>
</template>

<style scoped>
.toasts {
  position: fixed;
  right: 16px;
  bottom: 16px;
  z-index: 50;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: min(380px, calc(100vw - 32px));
}
.toast {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 12px 16px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-m);
  background: var(--surface);
  box-shadow: var(--shadow-pop);
  font-size: var(--fs-m);
  line-height: var(--lh-meta);
  animation: rise var(--motion-pop);
  overflow-wrap: anywhere;
}
.t-ok {
  color: var(--ok);
  border-color: var(--ok-soft);
}
.t-due {
  border-color: var(--due-soft);
  color: var(--due);
}
@keyframes rise {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
}
</style>
