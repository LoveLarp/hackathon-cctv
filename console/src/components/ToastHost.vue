<script setup lang="ts">
import { useToast } from '../stores/toast'

const toast = useToast()
</script>

<template>
  <div class="toasts" aria-live="polite">
    <div v-for="x in toast.items" :key="x.id" class="toast" :class="`t-${x.tone}`">{{ x.text }}</div>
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
  padding: 9px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--r-s);
  background: var(--surface);
  box-shadow: var(--shadow-pop);
  font-size: var(--fs-m);
  animation: rise 180ms cubic-bezier(0.23, 1, 0.32, 1);
}
.t-ok {
  border-color: var(--ok);
}
.t-due {
  border-color: var(--due);
  color: var(--due);
}
@keyframes rise {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
}
</style>
