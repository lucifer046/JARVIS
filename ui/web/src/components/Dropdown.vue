<!-- Dropdown: the deck's own choice list (D275; the browser's <select> opened a plain system list that looked
     foreign). A field-shaped button showing the chosen option; clicking it opens a list under it, the chosen one lit.
     Picking an option, Escape, Tab or a click outside closes it.

       <Dropdown v-model="gender" :options="[{ value: '', label: 'Not set' }, { value: 'male', label: 'Male (sir)' }]"
                 label="Gender" @change="save" />

     options: [{ value, label }]; v-model gives the value; "change" fires once with the new value when one is picked.
     Keyboard as a listbox: Enter, Space or Arrow Down opens it; the arrows, Home and End move; Enter or Space picks;
     a letter jumps to the next option starting with it. The list is put on <body> (a card's cut-corner clip would
     cut it off) at the field's place on screen and zoomed like the deck (D257), as TimeField's picker is. -->
<script setup>
import { computed, nextTick, onUnmounted, ref } from "vue";
import Icon from "./Icon.vue";

const props = defineProps({
  modelValue: { type: [String, Number, Boolean], default: "" },
  options: { type: Array, default: () => [] },
  label: { type: String, default: "Choose" }, // what the screen reader says the box is for
  placeholder: { type: String, default: "Choose…" }, // shown when no option has the value
});
const emit = defineEmits(["update:modelValue", "change"]);

const box = ref(null);
const panel = ref(null);
const open = ref(false);
const active = ref(-1); // the option the keyboard is on while the list is open
const place = ref({});
const id = `dd-${Math.random().toString(36).slice(2, 8)}`; // ties the button to its list for screen readers

const chosen = computed(() => props.options.findIndex((o) => o.value === props.modelValue));
const shown = computed(() => (chosen.value >= 0 ? props.options[chosen.value].label : props.placeholder));

function pick(index) {
  // a new value: the model follows and "change" fires once; the same one only closes the list
  const option = props.options[index];
  hide();
  box.value?.querySelector("button")?.focus();
  if (!option || option.value === props.modelValue) return;
  emit("update:modelValue", option.value);
  emit("change", option.value);
}

// ---------- opening and closing ----------
async function show() {
  if (open.value || !props.options.length) return;
  // 1. where the box is on screen, in the zoomed deck's units (the list is zoomed like the deck)
  const r = box.value.getBoundingClientRect();
  const z = Number(getComputedStyle(document.documentElement).getPropertyValue("--z")) || 1;
  const tall = Math.min(props.options.length * 38 + 12, 280) * z;
  const below = innerHeight - r.bottom > tall + 8; // open upward when there is no room under the box
  place.value = { left: `${r.left / z}px`, width: `${r.width / z}px`,
                  ...(below ? { top: `${(r.bottom + 4) / z}px` } : { bottom: `${(innerHeight - r.top + 4) / z}px` }) };
  active.value = Math.max(chosen.value, 0);
  open.value = true;
  document.addEventListener("pointerdown", outside, true);
  // the list is placed once, where the box was: any scroll (the page or a panel) or resize would leave it behind
  document.addEventListener("scroll", scrolled, { capture: true, passive: true });
  window.addEventListener("resize", hide, { passive: true });
  // 2. the chosen option scrolled into view
  await nextTick();
  panel.value?.querySelector(".on")?.scrollIntoView({ block: "nearest" });
}
function hide() {
  open.value = false;
  document.removeEventListener("pointerdown", outside, true);
  document.removeEventListener("scroll", scrolled, { capture: true });
  window.removeEventListener("resize", hide);
}
function scrolled(e) {
  if (!panel.value?.contains(e.target)) hide(); // scrolling the list itself keeps it open
}
function outside(e) {
  if (!panel.value?.contains(e.target) && !box.value?.contains(e.target)) hide();
}
onUnmounted(hide);

// ---------- the keyboard ----------
async function move(to) {
  // the keyboard's place, kept inside the list and in view
  active.value = Math.min(Math.max(to, 0), props.options.length - 1);
  await nextTick();
  panel.value?.querySelector(".kb")?.scrollIntoView({ block: "nearest" });
}
function key(e) {
  const k = e.key;
  if (!open.value) {
    if (["Enter", " ", "ArrowDown", "ArrowUp"].includes(k)) { e.preventDefault(); show(); }
    return;
  }
  if (k === "Escape" || k === "Tab") { hide(); return; }
  if (k === "ArrowDown") { e.preventDefault(); move(active.value + 1); }
  else if (k === "ArrowUp") { e.preventDefault(); move(active.value - 1); }
  else if (k === "Home") { e.preventDefault(); move(0); }
  else if (k === "End") { e.preventDefault(); move(props.options.length - 1); }
  else if (k === "Enter" || k === " ") { e.preventDefault(); pick(active.value); }
  else if (k.length === 1) {
    // a letter: the next option whose label starts with it, after the current one
    const n = props.options.length;
    for (let step = 1; step <= n; step++) {
      const i = (active.value + step) % n;
      if (String(props.options[i].label).toLowerCase().startsWith(k.toLowerCase())) { move(i); break; }
    }
  }
}
</script>

<template>
  <div ref="box" class="dd" :class="{ open }">
    <button class="field dd-btn" type="button" role="combobox" aria-haspopup="listbox" :aria-expanded="open"
            :aria-controls="id" :aria-label="`${label}: ${shown}`"
            :aria-activedescendant="open && active >= 0 ? `${id}-${active}` : undefined"
            @click="open ? hide() : show()" @keydown="key">
      <span class="ell" :class="{ faint: chosen < 0 }">{{ shown }}</span>
      <Icon name="down" :size="14" class="caret" />
    </button>
    <Teleport to="body">
      <Transition name="pop">
        <div v-if="open" :id="id" ref="panel" class="dd-list" :style="place" role="listbox" :aria-label="label">
          <button v-for="(o, i) in options" :id="`${id}-${i}`" :key="String(o.value)" type="button" role="option"
                  class="dd-opt" :class="{ on: i === chosen, kb: i === active }" :aria-selected="i === chosen"
                  tabindex="-1" @click="pick(i)" @pointerenter="active = i">
            <span class="ell">{{ o.label }}</span><Icon v-if="i === chosen" name="check" :size="13" />
          </button>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.dd { position: relative; display: flex; min-width: 0; }
.dd-btn { flex: 1; width: 100%; display: flex; align-items: center; justify-content: space-between; gap: 10px;
          text-align: left; cursor: pointer; color: var(--text); }
.dd-btn:hover, .dd.open .dd-btn { border-color: var(--signal-dim); }
.caret { flex: none; color: var(--muted); transition: transform var(--fast), color var(--fast); }
.dd.open .caret { transform: rotate(180deg); color: var(--signal); }
</style>

<!-- the list lives on <body>, outside this component's scope: plain class names under .dd-list -->
<style>
.dd-list { position: fixed; z-index: 60; zoom: var(--z, 1); display: grid; gap: 2px; padding: 6px; max-height: 280px;
           overflow-y: auto; scrollbar-width: thin; scrollbar-color: var(--line) transparent;
           background: linear-gradient(var(--glass), var(--glass)), var(--void); /* glass on a solid base: nothing shows through */
           border: 1px solid var(--signal-dim); box-shadow: 0 20px 50px rgb(0 0 0 / 60%);
           clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 10px, 100% 100%, 10px 100%, 0 calc(100% - 10px)); }
.dd-opt { display: flex; align-items: center; justify-content: space-between; gap: 10px; min-height: 36px; padding: 0 12px;
          border: 0; background: none; color: var(--ink-2); text-align: left; font: 400 15px var(--sa); cursor: pointer;
          transition: background var(--fast), color var(--fast); }
.dd-opt.kb { background: color-mix(in srgb, var(--signal) 12%, transparent); color: var(--text); }
.dd-opt.on { color: var(--signal-hi); }
.dd-opt.on.kb { background: color-mix(in srgb, var(--signal) 18%, transparent); }
</style>
