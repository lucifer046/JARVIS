<!-- Seg: segmented control (like "This week | This month | This year"): cut-corner cells, the chosen one lit
     (D253; theme.css styles .seg). v-model = the chosen value; options = [{value, label}]. -->
<script setup>
defineProps({ modelValue: { type: [String, Number, Boolean], required: true }, options: Array });
const emit = defineEmits(["update:modelValue"]);
</script>

<template>
  <div class="seg" role="radiogroup">
    <button v-for="o in options" :key="String(o.value)" type="button" role="radio" :aria-checked="o.value === modelValue"
            :class="{ on: o.value === modelValue }" @click="emit('update:modelValue', o.value)">{{ o.label }}</button>
  </div>
</template>
