<script setup lang="ts">
import { onMounted, ref, useId } from 'vue'
import { useI18n } from 'vue-i18n'
import Icon from './Icon.vue'

// A side sheet on the native <dialog>: Esc, focus trapping and the backdrop come with it.
defineProps<{ title: string }>()
const emit = defineEmits<{ close: [] }>()
const dlg = ref<HTMLDialogElement | null>(null)
const heading = useId()
const { t } = useI18n()
onMounted(() => dlg.value?.showModal())
function onClick(e: MouseEvent): void {
  if (e.target === dlg.value) emit('close')
}
</script>

<template>
  <dialog ref="dlg" class="sheet" :aria-labelledby="heading" @close="emit('close')" @click="onClick">
    <div class="inner">
      <header class="sheet-head">
        <h2 :id="heading">{{ title }}</h2>
        <button class="btn btn-quiet btn-icon" type="button" :aria-label="t('common.close')" @click="emit('close')">
          <Icon name="x" />
        </button>
      </header>
      <div class="body">
        <slot />
      </div>
      <footer v-if="$slots.foot" class="foot">
        <slot name="foot" />
      </footer>
    </div>
  </dialog>
</template>

<style scoped>
.sheet {
  margin: 0 0 0 auto;
  height: 100dvh;
  max-height: 100dvh;
  width: min(460px, 100vw);
  padding: 0;
  border: 0;
  border-left: 1px solid var(--line-strong);
  border-radius: var(--r-l) 0 0 var(--r-l);
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-pop);
}
.sheet::backdrop {
  background: var(--scrim);
}
.sheet[open] {
  animation: slide var(--motion-pop);
}
@keyframes slide {
  from {
    transform: translateX(24px);
    opacity: 0;
  }
}
.inner {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.sheet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 16px 20px;
  border-bottom: 1px solid var(--line);
}
.body {
  flex: 1;
  overflow-y: auto;
  padding: 20px;
}
.foot {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 16px 20px;
  border-top: 1px solid var(--line);
}
</style>
