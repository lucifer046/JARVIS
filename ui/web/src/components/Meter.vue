<!-- Meter: a segmented bar (D253): `cells` small blocks lit up to `pct` percent; blocks from `warnAt` on turn
     amber, and the block at `warnAt` shows faintly as a marker while it is still empty. It fills from 0 when it
     first appears, and glides to a new value when `pct` changes. `thin` makes it 3px high (list rows). -->
<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { expo, settle } from "../motion.js";

const props = defineProps({
  pct: { type: Number, default: 0 },
  warnAt: { type: Number, default: null },
  cells: { type: Number, default: 34 },
  thin: { type: Boolean, default: false },
});
const shown = ref(0); // the percent drawn now (it moves toward pct)
let stop = null, timer = 0;

function glide(from, to, ms) {
  stop?.();
  stop = settle(ms, (p) => (shown.value = from + (to - from) * expo(p)));
}
onMounted(() => { timer = setTimeout(() => glide(0, props.pct, 1000), 350); }); // after the panel has risen in
onUnmounted(() => { clearTimeout(timer); stop?.(); });
watch(() => props.pct, (to) => glide(shown.value, to, 700));

const lit = computed(() => Math.round((props.cells * Math.max(0, Math.min(100, shown.value))) / 100));
const kind = (i) => i < lit.value ? (props.warnAt != null && i >= props.warnAt ? "warn" : "on") : i === props.warnAt ? "mark" : "";
</script>

<template>
  <div class="meter" :class="{ thin }" role="meter" :aria-valuenow="Math.round(pct)" aria-valuemin="0" aria-valuemax="100">
    <span v-for="i in cells" :key="i" :class="kind(i - 1)"></span>
  </div>
</template>

<style scoped>
.meter { display: flex; gap: 2px; height: 7px; }
.meter.thin { height: 3px; }
.meter span { flex: 1; background: var(--grid); }
.meter span.on { background: var(--signal); }
.meter span.warn { background: var(--warn); }
.meter span.mark { background: color-mix(in srgb, var(--warn) 35%, transparent); }
</style>
