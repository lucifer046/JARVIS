<!-- Seg: segmented control (like "This week | This month | This year") with a thumb that slides.
     v-model = the chosen value; options = [{value, label}]. -->
<script setup>
import { nextTick, onMounted, ref, watch } from "vue";

const props = defineProps({ modelValue: { type: [String, Number], required: true }, options: Array });
const emit = defineEmits(["update:modelValue"]);
const root = ref(null);
const thumb = ref({ left: "4px", width: "0px" });

async function place() {
  // Move the thumb under the chosen button (measured, so labels of any width work).
  await nextTick();
  const on = root.value?.querySelector("button.on");
  if (on) thumb.value = { left: on.offsetLeft + "px", width: on.offsetWidth + "px" };
}
onMounted(place);
watch(() => props.modelValue, place);
</script>

<template>
  <div class="seg" ref="root" role="radiogroup">
    <span class="thumb" :style="thumb"></span>
    <button v-for="o in options" :key="o.value" type="button" role="radio" :aria-checked="o.value === modelValue"
            :class="{ on: o.value === modelValue }" @click="emit('update:modelValue', o.value)">{{ o.label }}</button>
  </div>
</template>
