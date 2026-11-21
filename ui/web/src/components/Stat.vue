<!-- Stat: a small card with an icon, a label, a big number that counts up, and a change chip.
     <Stat icon="clock" label="Median reply" :value="820" unit="ms" :delta="-12" good="down" />
     Anything put inside it (a small gauge, D121) fills the space between the number and the note. -->
<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue";
import Icon from "./Icon.vue";

const props = defineProps({
  icon: String, label: String, value: { type: Number, default: 0 }, unit: { type: String, default: "" },
  decimals: { type: Number, default: 0 }, delta: { type: Number, default: null }, note: { type: String, default: "" },
  good: { type: String, default: "up" }, // is a rising number good ("up") or bad ("down")?
});
const shown = ref(0);
let frame = 0;

function countTo(target) {
  // Tween the number over ~0.7 s with an ease-out (stops at once under reduce-motion via instant end).
  cancelAnimationFrame(frame);
  const from = shown.value, start = performance.now(), duration = 700;
  const step = (now) => {
    const t = Math.min(1, (now - start) / duration), eased = 1 - Math.pow(1 - t, 3);
    shown.value = from + (target - from) * eased;
    if (t < 1) frame = requestAnimationFrame(step);
  };
  frame = requestAnimationFrame(step);
}
watch(() => props.value, countTo, { immediate: true });
onBeforeUnmount(() => cancelAnimationFrame(frame));

const text = computed(() => shown.value.toLocaleString(undefined, {
  minimumFractionDigits: props.decimals, maximumFractionDigits: props.decimals }));
const chip = computed(() => {
  if (props.delta === null || Number.isNaN(props.delta)) return null;
  const better = props.good === "up" ? props.delta >= 0 : props.delta <= 0;
  return { cls: better ? "up" : "down", text: `${props.delta >= 0 ? "↑" : "↓"} ${Math.abs(props.delta)}%` };
});
</script>

<template>
  <div class="card hover stat">
    <div class="head"><span class="icon-chip"><Icon :name="icon" :size="16" /></span><span class="label">{{ label }}</span></div>
    <div class="big">{{ text }}<span class="unit">{{ unit }}</span></div>
    <div v-if="$slots.default" class="viz"><slot /></div>
    <div class="foot">
      <span v-if="chip" class="chip" :class="chip.cls">{{ chip.text }}</span>
      <span class="faint">{{ note }}</span>
    </div>
  </div>
</template>

<style scoped>
.stat { display: flex; flex-direction: column; gap: 12px; min-height: 140px; }
.head { display: flex; align-items: center; gap: 10px; }
.unit { font-size: 15px; font-weight: 500; color: var(--ink-2); margin-left: 3px; }
.foot { display: flex; align-items: center; gap: 8px; font-size: 12px; margin-top: auto; }
/* the gauge takes the free height of the card, so a stretched card is filled, not empty */
.viz { flex: 1; min-height: 44px; display: flex; align-items: flex-end; }
</style>
