<script setup lang="ts">
import Icon from './Icon.vue'
</script>

<template>
  <span class="brand-mark" aria-hidden="true"><Icon name="city" :size="23" /></span>
</template>

<style scoped>
.brand-mark {
  display: grid;
  width: 40px;
  height: 40px;
  flex: none;
  place-items: center;
  border-radius: 11px;
  background: var(--brand-mint);
  color: var(--brand);
}
</style>
