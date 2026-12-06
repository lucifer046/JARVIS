<!-- TimeField: the deck's own time box (D260; the browser's time picker looked foreign). A 24-hour "HH:MM" field you
     can type into, with a clock button; clicking either opens a picker under it: hours 00-23 and minutes every 5 (and
     the current minute when it isn't one of those), the chosen ones lit. Picking a minute, Enter or a click outside
     closes it. v-model gives "HH:MM"; "change" fires once with the new value when it is picked or typed.
     The picker is put on <body> (a card's cut-corner clip would cut it off) at the field's place on screen, and
     zoomed like the deck (D257). -->
<script setup>
import { computed, nextTick, onUnmounted, ref } from "vue";
import Icon from "./Icon.vue";

const props = defineProps({ modelValue: { type: String, default: "" }, label: { type: String, default: "Time" } });
const emit = defineEmits(["update:modelValue", "change"]);

const box = ref(null);
const panel = ref(null);
const open = ref(false);
const typed = ref(null); // what is being typed, until it is finished
const place = ref({});
const pad = (n) => String(n).padStart(2, "0");
// "7:5" or "0705" -> "07:05"; anything else -> null
function tidy(text) {
  const m = String(text || "").trim().match(/^(\d{1,2}):?(\d{2})$/);
  if (!m || Number(m[1]) > 23 || Number(m[2]) > 59) return null;
  return `${pad(Number(m[1]))}:${m[2]}`;
}
const value = computed(() => tidy(props.modelValue) || "");
const hour = computed(() => (value.value ? Number(value.value.slice(0, 2)) : null));
const minute = computed(() => (value.value ? Number(value.value.slice(3)) : null));
const HOURS = Array.from({ length: 24 }, (_, h) => h);
const minutes = computed(() => {
  const list = Array.from({ length: 12 }, (_, i) => i * 5);
  if (minute.value !== null && !list.includes(minute.value)) list.push(minute.value);
  return list.sort((a, b) => a - b);
});

function commit(next) {
  // a new value: the model follows and "change" fires once
  if (!next || next === value.value) return;
  emit("update:modelValue", next);
  emit("change", next);
}
function pick(h, m) { commit(`${pad(h)}:${pad(m)}`); }

// ---------- opening and closing ----------
async function show() {
  if (open.value) return;
  // 1. where the field is on screen, in the zoomed deck's units (the picker is zoomed like the deck)
  const r = box.value.getBoundingClientRect();
  const z = Number(getComputedStyle(document.documentElement).getPropertyValue("--z")) || 1;
  const below = innerHeight - r.bottom > 260 * z; // open upward when there is no room under the field
  place.value = { left: `${r.left / z}px`, width: `${r.width / z}px`,
                  ...(below ? { top: `${(r.bottom + 4) / z}px` } : { bottom: `${(innerHeight - r.top + 4) / z}px` }) };
  open.value = true;
  document.addEventListener("pointerdown", outside, true);
  window.addEventListener("scroll", hide, { passive: true, once: true });
  // 2. the chosen hour and minute scrolled into view
  await nextTick();
  panel.value?.querySelectorAll(".on").forEach((el) => el.scrollIntoView({ block: "center" }));
}
function hide() {
  open.value = false;
  document.removeEventListener("pointerdown", outside, true);
}
function outside(e) {
  if (!panel.value?.contains(e.target) && !box.value?.contains(e.target)) hide();
}
onUnmounted(hide);

// ---------- typing ----------
function finishTyping() {
  if (typed.value === null) return;
  const next = tidy(typed.value);
  typed.value = null;
  commit(next); // a time that isn't one is dropped and the old one shows again
}
function key(e) {
  if (e.key === "Enter") { e.preventDefault(); finishTyping(); hide(); }
  if (e.key === "Escape") { typed.value = null; hide(); }
}
</script>

<template>
  <div ref="box" class="tf" :class="{ open }">
    <input class="field" :value="typed ?? value" placeholder="HH:MM" inputmode="numeric" maxlength="5" :aria-label="label"
           autocomplete="off" @input="typed = $event.target.value" @focus="show" @blur="finishTyping" @keydown="key" />
    <button class="clock" type="button" :aria-label="`Pick the ${label.toLowerCase()}`" tabindex="-1" @click="open ? hide() : show()">
      <Icon name="clock" :size="15" /></button>
    <Teleport to="body">
      <Transition name="pop">
        <div v-if="open" ref="panel" class="tf-pick" :style="place" role="dialog" :aria-label="label">
          <div class="col"><span class="lbl">Hour</span>
            <div class="list"><button v-for="h in HOURS" :key="h" type="button" class="cell tab" :class="{ on: h === hour }"
                                      @click="pick(h, minute ?? 0)">{{ pad(h) }}</button></div></div>
          <div class="col"><span class="lbl">Min</span>
            <div class="list"><button v-for="m in minutes" :key="m" type="button" class="cell tab" :class="{ on: m === minute }"
                                      @click="pick(hour ?? 0, m); hide()">{{ pad(m) }}</button></div></div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.tf { position: relative; display: flex; min-width: 0; }
.tf .field { flex: 1; width: 100%; padding-right: 40px; font-family: var(--mono); letter-spacing: 0.04em; }
.clock { position: absolute; right: 1px; top: 1px; bottom: 1px; width: 36px; display: grid; place-items: center; border: 0;
         background: none; color: var(--muted); transition: color var(--fast); }
.clock:hover, .tf.open .clock { color: var(--signal); }
.tf.open .field { border-color: var(--signal-dim); }
</style>

<!-- the picker lives on <body>, outside this component's scope: plain class names under .tf-pick -->
<style>
.tf-pick { position: fixed; z-index: 60; zoom: var(--z, 1); min-width: 180px; display: grid; grid-template-columns: 1fr 1fr; gap: 8px;
           padding: 10px; background: var(--glass); border: 1px solid var(--signal-dim); box-shadow: 0 20px 50px rgb(0 0 0 / 60%);
           clip-path: polygon(0 0, calc(100% - 10px) 0, 100% 10px, 100% 100%, 10px 100%, 0 calc(100% - 10px)); }
.tf-pick .col { display: grid; gap: 6px; min-width: 0; }
.tf-pick .lbl { padding-left: 4px; }
.tf-pick .list { display: grid; gap: 2px; max-height: 216px; overflow-y: auto; scrollbar-width: thin; scrollbar-color: var(--line) transparent; }
.tf-pick .cell { min-height: 32px; border: 0; background: none; color: var(--muted); font: 500 14px var(--mono);
                 transition: background var(--fast), color var(--fast); }
.tf-pick .cell:hover { background: color-mix(in srgb, var(--signal) 10%, transparent); color: var(--text); }
.tf-pick .cell.on { background: var(--signal-hi); color: var(--void); }
</style>
