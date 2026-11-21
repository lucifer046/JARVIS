<!-- Seg: segmented control (like "This week | This month | This year") with a thumb that slides.
     v-model = the chosen value; options = [{value, label}]. -->
<script setup>
import { nextTick, onMounted, onUnmounted, ref, watch } from "vue";

const props = defineProps({ modelValue: { type: [String, Number, Boolean], required: true }, options: Array });
const emit = defineEmits(["update:modelValue"]);
const root = ref(null);
const thumb = ref({ left: "4px", width: "0px" });

async function place() {
  // Move the thumb under the chosen button (measured, so labels of any width work).
  await nextTick();
  const on = root.value?.querySelector("button.on");
  if (on) thumb.value = { left: on.offsetLeft + "px", width: on.offsetWidth + "px" };
}
// Measure again whenever the control changes size: the font finishing loading, a window resize,
// or the page appearing. Measuring only once left the thumb the wrong width.
let watcher = null;
onMounted(() => {
  place();
  watcher = new ResizeObserver(place);
  watcher.observe(root.value);
});
onUnmounted(() => watcher?.disconnect());
watch(() => props.modelValue, place);
</script>

<template>
  <div class="seg" ref="root" role="radiogroup">
    <span class="thumb" :style="thumb"></span>
    <button v-for="o in options" :key="String(o.value)" type="button" role="radio" :aria-checked="o.value === modelValue"
            :class="{ on: o.value === modelValue }" @click="emit('update:modelValue', o.value)">{{ o.label }}</button>
  </div>
</template>
