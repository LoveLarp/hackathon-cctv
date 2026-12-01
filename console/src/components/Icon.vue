<script setup lang="ts">
// One stroke icon set for the whole console: 20×20 grid, 1.6 stroke, round caps.
const props = withDefaults(defineProps<{ name: string; size?: number }>(), { size: 18 })

const paths: Record<string, string> = {
  city: 'M2 17h16M3.5 17V9l4-2v10M7.5 17V4.5L12 2v15M12 17V8l4.5 2v7M9.7 7v.5m0 2.5v.5m0 2.5v.5',
  sidebar: 'M3 4h14v12H3zM7.5 4v12',
  globe: 'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0ZM3 10h14M10 3c-3.2 3.5-3.2 10.5 0 14m0-14c3.2 3.5 3.2 10.5 0 14',
  calendar: 'M3.5 5h13v12h-13zM6.5 3v4m7-4v4M3.5 9h13',
  arrow: 'M3.5 10h13m-5-5 5 5-5 5',
  car: 'M4 14v2m12-2v2M3 10l2-5h10l2 5v4H3zm0 0h14M6 12h.5m7 0h.5',
  unplug: 'M5 3l3 3m4 2 3 3m-7 2-3 3m10-8 2-2M6 8l6 6-1.5 1.5a3 3 0 0 1-4 0l-2-2a3 3 0 0 1 0-4zM3 3l14 14',
  plate: 'M2 5h16v10H2zM5 8v4M8 8h3M8 10h3M14 8v4',
  wall: 'M3 3h6v6H3zM11 3h6v6h-6zM3 11h6v6H3zM11 11h6v6h-6z',
  camera: 'M2.5 6.5h11v8h-11zM13.5 9l4-2.5v8l-4-2.5',
  yellow: 'M2 15.5h16M2 11.5l3-3 3 3 3-3 3 3 3-3',
  parking: 'M5 17V3h5.5a4 4 0 0 1 0 8H5',
  history: 'M10 5v5l3 2M3.5 10a6.5 6.5 0 1 0 2-4.7M3 3v3.5h3.5',
  testing: 'M6 4l10 6-10 6z',
  alerts: 'M10 3a4.5 4.5 0 0 0-4.5 4.5c0 4-1.5 5.5-1.5 5.5h12s-1.5-1.5-1.5-5.5A4.5 4.5 0 0 0 10 3zM8.5 16a1.6 1.6 0 0 0 3 0',
  users: 'M7.5 9.5a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM2.5 17a5 5 0 0 1 10 0M13 4a3 3 0 0 1 0 5.5M15 12.5a5 5 0 0 1 2.5 4.5',
  settings: 'M10 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5zM10 2v2.5M10 15.5V18M2 10h2.5M15.5 10H18M4.3 4.3l1.8 1.8M13.9 13.9l1.8 1.8M4.3 15.7l1.8-1.8M13.9 6.1l1.8-1.8',
  system: 'M2 10h3l2-5 3 10 2-7 1.5 2H18',
  cameras: 'M3 4h14v12H3zM3 8h14M7 4v4',
  plus: 'M10 4v12M4 10h12',
  edit: 'M13.5 3.5l3 3L7 16H4v-3z',
  trash: 'M4 6h12M8 6V4h4v2M5.5 6l1 10.5h7l1-10.5',
  check: 'M4 10.5l4 4 8-9',
  x: 'M5 5l10 10M15 5L5 15',
  chevron: 'M8 5l5 5-5 5',
  left: 'M12 5l-5 5 5 5',
  down: 'M5 8l5 5 5-5',
  sun: 'M10 13.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM10 2v1.5M10 16.5V18M2 10h1.5M16.5 10H18M4.3 4.3l1.1 1.1M14.6 14.6l1.1 1.1M4.3 15.7l1.1-1.1M14.6 5.4l1.1-1.1',
  moon: 'M16 12.5A6.5 6.5 0 0 1 7.5 4a6.5 6.5 0 1 0 8.5 8.5z',
  menu: 'M3 5.5h14M3 10h14M3 14.5h14',
  logout: 'M8 4H4v12h4M12 6.5L15.5 10 12 13.5M15.5 10H8',
  download: 'M10 3v10M6 9.5l4 4 4-4M4 17h12',
  upload: 'M10 14V4M6 7.5l4-4 4 4M4 17h12',
  undo: 'M7 5L3.5 8.5 7 12M3.5 8.5H12a4.5 4.5 0 0 1 0 9H9',
  redo: 'M13 5l3.5 3.5L13 12M16.5 8.5H8a4.5 4.5 0 0 0 0 9h3',
  search: 'M9 15a6 6 0 1 0 0-12 6 6 0 0 0 0 12zM13.5 13.5L17 17',
  copy: 'M7 7h9v9H7zM4 13V4h9',
  pointer: 'M5 3l10 6-4.5 1.5L8.5 15z',
  polygon: 'M4 6l6-3 6 4-2 9H6z',
  gate: 'M3 15L17 5M12 4.5l5 .5-.5 5',
  magnet: 'M5 3v7a5 5 0 0 0 10 0V3M5 6.5h3M12 6.5h3M8 3v7a2 2 0 0 0 4 0V3',
  play: 'M6 4l10 6-10 6z',
  pause: 'M6 4h3v12H6zM11 4h3v12h-3z',
  refresh: 'M16 4v4h-4M4 16v-4h4M15.5 8A6 6 0 0 0 5 6.5M4.5 12A6 6 0 0 0 15 13.5',
  pdf: 'M5 2.5h7l3.5 3.5v11.5H5zM12 2.5V6h3.5M7.5 11h5M7.5 14h5',
  receipt: 'M5 2.5h10v15l-2-1.3-1.5 1.3-1.5-1.3-1.5 1.3L7 16.2l-2 1.3zM7.5 6.5h5M7.5 9.5h5M7.5 12.5h3',
  grid: 'M3 3h14v14H3zM3 10h14M10 3v14',
  expand: 'M3 8V3h5M17 8V3h-5M3 12v5h5M17 12v5h-5',
  dot: 'M10 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4z',
  signal: 'M3 16h2v-3H3zM8 16h2V9H8zM13 16h2V4h-2z',
  file: 'M5 2.5h7l3.5 3.5v11.5H5zM12 2.5V6h3.5',
  key: 'M7 13a4 4 0 1 1 3.5-6L18 7v3h-2v2h-2.5l-1-1.5A4 4 0 0 1 7 13z',
}
</script>

<template>
  <svg
    class="icon"
    :width="props.size"
    :height="props.size"
    viewBox="0 0 20 20"
    fill="none"
    stroke="currentColor"
    stroke-width="1.6"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <path :d="paths[props.name] ?? paths.dot" />
  </svg>
</template>

<style scoped>
.icon {
  flex: none;
  display: block;
}
</style>
