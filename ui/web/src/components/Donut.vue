<!-- Donut: a ring of segments with a total in the middle, and a legend of progress bars underneath.
     segments = [{ label, value, color }]; the ring grows in when shown. -->
<script setup>
import { computed, onMounted, ref } from "vue";

const props = defineProps({
  segments: { type: Array, default: () => [] },
  title: { type: String, default: "" },
  caption: { type: String, default: "" },
});
const grown = ref(false);
onMounted(() => requestAnimationFrame(() => (grown.value = true)));

const total = computed(() => props.segments.reduce((sum, s) => sum + s.value, 0));
const arcs = computed(() => {
  // Each segment is a circle stroke with a dash as long as its share, rotated to start after the last one.
  const C = 2 * Math.PI * 42;
  let start = 0;
  return props.segments.map((s) => {
    const share = total.value ? s.value / total.value : 0;
    const arc = { ...s, share, dash: `${Math.max(0, share * C - 3)} ${C}`, rotate: start * 360 - 90 };
    start += share;
    return arc;
  });
});
</script>

<template>
  <div class="donut">
    <div class="ring">
      <svg viewBox="0 0 100 100">
        <circle cx="50" cy="50" r="42" class="track" />
        <circle v-for="a in arcs" :key="a.label" cx="50" cy="50" r="42" class="seg" :style="{ stroke: a.color }"
                :stroke-dasharray="grown ? a.dash : '0 264'" :transform="`rotate(${a.rotate} 50 50)`" />
      </svg>
      <div class="middle"><div class="faint small">{{ caption }}</div><div class="big">{{ title }}</div></div>
    </div>
    <div class="legend">
      <div v-for="a in arcs" :key="a.label" class="row">
        <i :style="{ background: a.color }"></i><span>{{ a.label }}</span>
        <span class="bar inset"><span :style="{ width: grown ? a.share * 100 + '%' : '0%', background: a.color }"></span></span>
        <b>{{ Math.round(a.share * 100) }}%</b>
      </div>
    </div>
  </div>
</template>

<style scoped>
.donut { display: grid; gap: 18px; }
.ring { position: relative; width: min(210px, 70%); margin: 0 auto; aspect-ratio: 1; }
svg { width: 100%; height: 100%; }
circle { fill: none; stroke-width: 13; }
.track { stroke: var(--cream-3); }
.seg { stroke-linecap: round; transition: stroke-dasharray 1.1s var(--ease); }
.middle { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; }
.small { font-size: 12px; }
.legend { display: grid; gap: 9px; font-size: 13px; }
.row { display: grid; grid-template-columns: 10px 90px 1fr 40px; align-items: center; gap: 10px; }
.row i { width: 10px; height: 10px; border-radius: 3px; }
.row b { text-align: right; font-variant-numeric: tabular-nums; }
.bar { height: 8px; border-radius: 99px; overflow: hidden; }
.bar span { display: block; height: 100%; border-radius: 99px; transition: width 1.1s var(--ease); }
</style>
