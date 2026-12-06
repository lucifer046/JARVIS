<!-- Count: a number that counts up from 0 when it first appears (after its panel has risen in), and counts from
     the old value to a new one with a small pop when it changes. `dec` decimals; `before` / `after` around it
     ("%" or " ms" go outside, so the digits stay aligned). A missing value shows "—". -->
<script setup>
import { onMounted, onUnmounted, ref, watch } from "vue";
import { countUp, pop } from "../motion.js";

const props = defineProps({
  value: { type: Number, default: null },
  dec: { type: Number, default: 0 },
  before: { type: String, default: "" },
  after: { type: String, default: "" },
});
const el = ref(null);
const fmt = (v) => `${props.before}${v.toFixed(props.dec)}${props.after}`;
let timer = 0;

// the text is written here only (never by the template), so the count and Vue never fight over it
onMounted(() => {
  el.value.textContent = props.value == null ? "—" : fmt(0);
  if (props.value == null) return;
  timer = setTimeout(() => countUp(el.value, props.value, fmt), 300);
});
onUnmounted(() => clearTimeout(timer));
watch(() => props.value, (to, from) => {
  if (to == null) { el.value.textContent = "—"; return; }
  countUp(el.value, to, fmt, from ?? 0, 600);
  pop(el.value);
});
</script>

<template><span ref="el" class="tab count"></span></template>

<style scoped>
.count { display: inline-block; }
</style>
