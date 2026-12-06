<!-- Panel: the command deck's one container (D253). A cut-corner frame with a header (title + a small tag) and a
     body (the default slot).
       On mount: fades and rises into place after `delay` ms while its title decrypts out of random glyphs.
       On hover: corner brackets snap in, a light runs along the top and bottom edges, and Overview's leader line
                 for this panel (key `k`) lights up. The panel never moves with the cursor (D258: the lean looked like a
                 wobble). Cards outside panels get the same brackets and lights from motion.js cardHover().
       A click does nothing (D261: the old click-to-lock read LOCKED / unlocked for no purpose).
     Props: title, tag (the small framed word on the right), warn (amber tag), k (leader key), delay (ms). -->
<script setup>
import { onMounted, onUnmounted, ref, watch } from "vue";
import { REDUCE, hover, pop, settle } from "../motion.js";

const props = defineProps({
  title: { type: String, required: true },
  tag: { type: String, default: "" },
  warn: { type: Boolean, default: false },
  k: { type: String, default: "" },
  delay: { type: Number, default: 0 },
});

const tagEl = ref(null);
const shown = ref(props.title.replace(/\S/g, " ")); // the title as it decrypts
const look = ref({ opacity: 0, transform: "translateY(8px)" }); // the entrance, written as it runs
const traces = ref(0); // a new number re-creates the two edge lights, so each hover replays them
const GLYPHS = "ABCDEFGHJKLMNPRSTUVXYZ0123456789/<>_";

// ---------- entrance: rise in while the title decrypts ----------
let timer = 0, stop = null;
onMounted(() => {
  timer = setTimeout(() => {
    stop = settle(900, (p) => {
      const e = 1 - Math.pow(1 - p, 3);
      look.value = p >= 1 ? {} : { opacity: Math.min(1, p * 2.2), transform: `translateY(${(1 - e) * 8}px)` };
      const n = Math.floor(Math.min(1, p * 1.7) * props.title.length);
      shown.value = p >= 1 ? props.title : props.title.slice(0, n)
        + [...props.title.slice(n)].map((c) => (c === " " ? " " : GLYPHS[(Math.random() * GLYPHS.length) | 0])).join("");
    });
  }, REDUCE ? 0 : props.delay);
});
onUnmounted(() => { clearTimeout(timer); stop?.(); if (hover.key === props.k) hover.key = null; });
// a new title (another agent chosen) shows at once; a changed tag pops
watch(() => props.title, (t) => (shown.value = t));
watch(() => props.tag, () => pop(tagEl.value));

// ---------- hover: brackets (CSS), edge lights, leader highlight ----------
function enterPanel() {
  if (!REDUCE) traces.value++;
  if (props.k) hover.key = props.k;
}
function leavePanel() {
  if (hover.key === props.k) hover.key = null;
}
</script>

<template>
  <section class="pn" :style="look" :aria-label="title" @mouseenter="enterPanel" @mouseleave="leavePanel">
    <div class="pn-edge"></div><div class="pn-fill"></div>
    <div class="pn-in">
      <header class="pn-hd">
        <h2 class="pn-t">{{ shown }}</h2>
        <span v-if="tag" ref="tagEl" class="chip" :class="{ warn }">{{ tag }}</span>
      </header>
      <div class="pn-bd"><slot /></div>
    </div>
    <span class="bk tl"></span><span class="bk tr"></span><span class="bk bl"></span><span class="bk br"></span>
    <template v-if="traces"><span :key="'t' + traces" class="trace top"></span><span :key="'b' + traces" class="trace bottom"></span></template>
  </section>
</template>

<style scoped>
/* the frame is two clipped layers: the edge colour, and the fill 1px inside it (a border would be cut away at
   the corners) */
.pn { position: relative; min-width: 0; }
.pn-edge { position: absolute; inset: 0; background: var(--line); transition: background 0.18s;
           clip-path: polygon(0 0, calc(100% - var(--cut)) 0, 100% var(--cut), 100% 100%, var(--cut) 100%, 0 calc(100% - var(--cut))); }
.pn-fill { position: absolute; inset: 1px; background: var(--glass); transition: background 0.35s;
           clip-path: polygon(0 0, calc(100% - 13.6px) 0, 100% 13.6px, 100% 100%, 13.6px 100%, 0 calc(100% - 13.6px)); }
.pn:hover .pn-edge, .pn:focus-within .pn-edge { background: var(--signal-dim); }
.pn-in { position: relative; height: 100%; display: flex; flex-direction: column; }
.pn-hd { display: flex; align-items: center; gap: 10px; padding: 11px 16px 10px; border-bottom: 1px solid var(--line); }
.pn-t { flex: 1; margin: 0; font: 600 12.5px var(--ch); letter-spacing: 0.1em; white-space: pre; overflow: hidden; text-overflow: ellipsis; color: var(--text); }
/* the header's tag (a count, LIVE, FAST) in the signal colour, as before D261 made plain tags quiet */
.pn-hd .chip:not(.warn) { color: var(--signal); }
.pn-bd { flex: 1; min-height: 0; padding: 12px 16px 14px; }
/* corner brackets: hidden just outside the corners; they snap onto them on hover, focus and lock */
.bk { position: absolute; width: 12px; height: 12px; border: 0 solid var(--signal); opacity: 0; pointer-events: none;
      transition: transform 0.24s var(--snap), opacity 0.24s var(--snap); }
.bk.tl { top: -3px; left: -3px; border-width: 1px 0 0 1px; transform: translate(-7px, -7px); }
.bk.tr { top: -3px; right: -3px; border-width: 1px 1px 0 0; transform: translate(7px, -7px); }
.bk.bl { bottom: -3px; left: -3px; border-width: 0 0 1px 1px; transform: translate(-7px, 7px); }
.bk.br { bottom: -3px; right: -3px; border-width: 0 1px 1px 0; transform: translate(7px, 7px); }
.pn:hover .bk, .pn:focus-within .bk { transform: none; opacity: 1; }
/* the two lights that run along the top edge (left to right) and the bottom edge (right to left) */
.trace { position: absolute; width: 56px; height: 1px; z-index: 2; pointer-events: none; opacity: 0;
         background: var(--signal-hi); box-shadow: 0 0 6px var(--signal); }
.trace.top { top: 0; left: 0; animation: run 0.75s var(--arrive) forwards; }
.trace.bottom { bottom: 0; right: 0; animation: run-back 0.75s var(--arrive) forwards; }
@keyframes run { 0% { left: 0; opacity: 0; } 12% { opacity: 1; } 100% { left: calc(100% - 70px); opacity: 0; } }
@keyframes run-back { 0% { right: 0; opacity: 0; } 12% { opacity: 1; } 100% { right: calc(100% - 70px); opacity: 0; } }
@media (prefers-reduced-motion: reduce) { .trace { display: none; } }
</style>
