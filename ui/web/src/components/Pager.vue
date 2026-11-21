<!-- Pager: the footer of a long list, like an instrument's page selector: ‹ 01 02 03 › and "9–16 of 23".
     Takes the object from paged() in jarvis.js and changes its page. Hidden when everything fits on one page.
     Motion (D119): a lit thumb glides to the chosen number (measured, like Seg) and the count rolls over. -->
<script setup>
import { computed, nextTick, onUnmounted, ref, watch } from "vue";

const props = defineProps({ p: { type: Object, required: true } });

const numbers = computed(() => {
  // Every page when there are up to 7; else the first, the last and the ones around the current ("…" between).
  const { page, pages } = props.p;
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1);
  const near = [1, page - 1, page, page + 1, pages].filter((n) => n >= 1 && n <= pages);
  const out = [];
  for (const n of [...new Set(near)].sort((a, b) => a - b)) {
    if (out.length && n - out[out.length - 1] > 1) out.push("…");
    out.push(n);
  }
  return out;
});
const first = computed(() => (props.p.page - 1) * props.p.size + 1);
const last = computed(() => Math.min(props.p.page * props.p.size, props.p.total));
// p is the shared reactive object from paged(): changing its page here is how the list learns of it
const go = (n) => (props.p.page = Math.min(Math.max(1, n), props.p.pages));

// ---------- the gliding thumb ----------
const keys = ref(null);
const thumb = ref({ opacity: 0 });
async function place() {
  // put the thumb under the current number (measured, so any width works)
  await nextTick();
  const on = keys.value?.querySelector("button.on");
  if (on) thumb.value = { left: on.offsetLeft + "px", width: on.offsetWidth + "px", opacity: 1 };
}
let watcher = null;
watch(keys, (box) => {
  // the keys appear only when there is more than one page: measure then, and on every size change
  watcher?.disconnect();
  if (!box) return;
  watcher = new ResizeObserver(place);
  watcher.observe(box);
  place();
});
watch(() => [props.p.page, props.p.pages], place);
onUnmounted(() => watcher?.disconnect());
</script>

<template>
  <div v-if="p.pages > 1" class="pager">
    <Transition name="roll" mode="out-in">
      <span class="range mono" :key="`${first}-${last}-${p.total}`">{{ first }}–{{ last }} <span class="faint">of {{ p.total }}</span></span>
    </Transition>
    <div class="keys inset" ref="keys">
      <span class="thumb" :style="thumb"></span>
      <button type="button" :disabled="p.page === 1" aria-label="Previous page" @click="go(p.page - 1)">‹</button>
      <template v-for="(n, i) in numbers" :key="i">
        <span v-if="n === '…'" class="gap faint">…</span>
        <button v-else type="button" class="mono" :class="{ on: n === p.page }" :aria-current="n === p.page ? 'page' : undefined"
                @click="go(n)">{{ String(n).padStart(2, "0") }}</button>
      </template>
      <button type="button" :disabled="p.page === p.pages" aria-label="Next page" @click="go(p.page + 1)">›</button>
    </div>
  </div>
</template>

<style scoped>
/* margin-top: auto pins the pager to the card's bottom, so paired cards line up */
.pager { margin-top: auto; padding-top: 14px; display: flex; align-items: center; justify-content: space-between;
         gap: 12px; flex-wrap: wrap; }
.range { font-size: 12px; color: var(--ink-2); }
.keys { position: relative; display: inline-flex; align-items: center; gap: 2px; padding: 3px; border-radius: var(--r-pill); }
.keys button { position: relative; z-index: 1; min-width: 30px; height: 26px; padding: 0 6px; border: 0; border-radius: var(--r-pill);
               cursor: pointer; background: none; color: var(--ink-2); font-size: 12px;
               transition: color var(--mid) var(--ease), transform var(--fast) var(--ease); }
.keys button:hover:not(:disabled):not(.on) { color: var(--ink); transform: translateY(-1px); }
.keys button:active:not(:disabled) { transform: scale(0.9); }
.keys button.on { color: var(--strong-ink); }
.keys button:disabled { opacity: 0.35; cursor: default; }
/* the lit thumb under the current number: it glides with a little spring, with an LED glow underneath */
.thumb { position: absolute; top: 3px; bottom: 3px; border-radius: var(--r-pill);
         background: linear-gradient(180deg, var(--strong-a), var(--strong-b));
         box-shadow: var(--shadow-choc), 0 0 0 1px var(--led-glow);
         transition: left 420ms var(--spring), width 420ms var(--spring), opacity var(--mid); }
/* the count rolls up when it changes */
.roll-enter-active { transition: opacity 260ms var(--ease), transform 320ms var(--ease); }
.roll-leave-active { transition: opacity 140ms ease-out, transform 140ms ease-in; }
.roll-enter-from { opacity: 0; transform: translateY(8px); }
.roll-leave-to { opacity: 0; transform: translateY(-6px); }
.gap { padding: 0 4px; font-size: 12px; }
</style>
