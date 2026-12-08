<!-- Core: Jarvis's core on the command deck (D253), an original drawing of rings round a lit disc.
     From the outside in: a thin ring, a turning ring of words (`ring`), a tick ring, a ring of lit blocks, a dashed
     ring, a segmented ring, and the disc with a bright rim. Each ring powers on in turn when the core appears, and
     each turns at its own slow speed.
       status (jarvis.status): thinking spins the blocks fast and sweeps a scanner; listening pings outward and
       speeds the dashed ring; speaking (and listening) swells the glow with `level` (0..1 loudness).
       The readout in the middle: `label` over a big `value` over a small `sub` line (live words go there).
       Hover: a crosshair and a diamond follow the mouse with the part under it (`parts`, one per slice; the
       middle is the first part). Click: a ping, and the `talk` event (the page starts or stops talking). -->
<script setup>
import { computed, ref } from "vue";

const props = defineProps({
  status: { type: String, default: "idle" },
  level: { type: Number, default: 0 },
  label: { type: String, default: "" },
  value: { type: [String, Number], default: "" },
  sub: { type: String, default: "" },
  ring: { type: String, default: "CORE //" },  // Home gives it the assistant's name (v1.42)
  parts: { type: Array, default: () => [] }, // [{ name, state }] state: ready | working | needs | off
});
const emit = defineEmits(["talk"]);

const uid = `core${Math.random().toString(36).slice(2, 8)}`; // SVG ids must be unique on the page
const loud = computed(() => Math.min(Math.max(props.level, 0), 1));
const swell = computed(() => ({ "--sw": props.status === "speaking" || props.status === "listening" ? 1 + loud.value * 0.25 : 1 }));

// ---------- hover: crosshair, diamond and the part under the mouse ----------
const at = ref(null); // { x, y } in percent, or null when the mouse is outside the circle
const readout = ref({ text: "", needs: false });
function move(e) {
  const box = e.currentTarget.getBoundingClientRect();
  const x = (e.clientX - box.left) / box.width, y = (e.clientY - box.top) / box.height;
  const dx = x * 2 - 1, dy = 1 - y * 2, r = Math.hypot(dx, dy);
  if (r > 1 || !props.parts.length) { at.value = null; return; }
  at.value = { left: `${x * 100}%`, top: `${y * 100}%` };
  // the middle is the first part; the ring is the others, one slice each, clockwise from the top
  const ring = props.parts.slice(1), angle = (Math.atan2(dx, dy) * 180 / Math.PI + 360) % 360;
  const part = r < 0.42 || !ring.length ? props.parts[0] : ring[Math.floor(angle / (360 / ring.length)) % ring.length];
  readout.value = { text: `${part.name}  ${part.word || part.state.toUpperCase()}`, needs: part.state === "needs" };
}

// ---------- click: a ping, then talk ----------
const pings = ref([]);
let next = 0;
function press() {
  const id = next++;
  pings.value.push(id);
  setTimeout(() => (pings.value = pings.value.filter((p) => p !== id)), 1400);
  emit("talk");
}
</script>

<template>
  <button class="core" :class="[status, { hov: at }]" :style="swell" type="button" :aria-label="`${$name}: ${label}. Click to talk.`"
          @mousemove="move" @mouseleave="at = null" @click="press">
    <svg class="rings" viewBox="0 0 400 400" aria-hidden="true">
      <defs>
        <radialGradient :id="`${uid}g`">
          <stop offset="0" class="s-void" /><stop offset="0.7" class="s-void2" /><stop offset="0.86" class="s-sig" />
          <stop offset="0.96" class="s-hi" /><stop offset="1" class="s-none" />
        </radialGradient>
        <path :id="`${uid}p`" d="M200,6 a194,194 0 1,1 -0.1,0" />
      </defs>
      <g class="boot d560"><circle cx="200" cy="200" r="186" class="thin" /></g>
      <g class="boot d600"><g class="turn t120"><text class="words"><textPath :href="`#${uid}p`">{{ ring }}</textPath></text></g></g>
      <g class="boot d500"><circle cx="200" cy="200" r="174" class="ticks" pathLength="120" /></g>
      <g class="boot d400"><g class="turn t90 blocks"><circle cx="200" cy="200" r="150" class="blk" pathLength="100" />
        <circle cx="200" cy="200" r="150" class="blk-hi" pathLength="100" /></g></g>
      <g class="boot d320"><g class="turn t140 back dash"><circle cx="200" cy="200" r="124" class="dashed" pathLength="100" /></g></g>
      <circle cx="200" cy="200" r="137" class="scan" pathLength="100" />
      <g class="boot d260"><circle cx="200" cy="200" r="110" class="thin" /></g>
      <g class="boot d200"><g class="turn t60 blocks"><circle cx="200" cy="200" r="98" class="segs" pathLength="100" /></g></g>
      <g class="boot"><circle cx="200" cy="200" r="80" class="disc" :fill="`url(#${uid}g)`" /></g>
      <g class="boot d40"><circle cx="200" cy="200" r="80" class="rim" /></g>
      <g class="boot d60"><g class="turn t30 back"><circle cx="200" cy="200" r="66" class="dots" /></g></g>
      <circle cx="200" cy="200" r="82" class="halo" />
    </svg>
    <svg v-for="p in pings" :key="p" class="ping" viewBox="0 0 400 400" aria-hidden="true">
      <circle cx="200" cy="200" r="82" /><circle cx="200" cy="200" r="82" class="late" />
    </svg>
    <span class="cross" aria-hidden="true"><i class="h" :style="at ? { top: at.top } : {}"></i><i class="v" :style="at ? { left: at.left } : {}"></i></span>
    <span class="reticle" :style="at || {}" aria-hidden="true"></span>
    <span class="readout" :class="{ needs: readout.needs }" :style="at || {}" aria-hidden="true">{{ readout.text }}</span>
    <span class="mid">
      <span class="label">{{ label }}</span>
      <span class="value tab">{{ value }}</span>
      <span class="sub">{{ sub }}</span>
    </span>
  </button>
</template>

<style scoped>
.core { position: relative; display: block; width: min(100%, 460px); aspect-ratio: 1; margin: 0 auto; padding: 0; border: 0;
        background: none; cursor: crosshair; container-type: size; color: inherit; }
.rings, .ping { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }
.rings * { transform-box: view-box; transform-origin: 200px 200px; }
/* gradient stops of the disc: dark in the middle, a lit band near the rim */
.s-void { stop-color: var(--void); stop-opacity: 0.9; } .s-void2 { stop-color: var(--void); stop-opacity: 0.85; }
.s-sig { stop-color: var(--signal); stop-opacity: 0.35; } .s-hi { stop-color: var(--signal-hi); stop-opacity: 0.7; }
.s-none { stop-color: var(--signal-hi); stop-opacity: 0; }
/* ---------- the rings ---------- */
.thin { fill: none; stroke: var(--line); stroke-width: 1; }
.words { fill: var(--muted); font: 500 8px var(--mono); letter-spacing: 0.16em; }  /* F340: 7px was hard to read */
.ticks { fill: none; stroke: var(--signal-dim); stroke-width: 8; stroke-dasharray: 0.12 0.88; }
.blk { fill: none; stroke: var(--signal-dim); stroke-width: 22; stroke-dasharray: 8 2; }
.blk-hi { fill: none; stroke: var(--signal-hi); stroke-width: 22; stroke-dasharray: 8 42; filter: var(--glow); }
.dashed { fill: none; stroke: var(--signal); stroke-width: 2; stroke-dasharray: 30 20; }
.segs { fill: none; stroke: var(--signal); stroke-width: 5; stroke-dasharray: 4 1; }
.disc { transform: scale(var(--sw)); transition: transform 90ms linear; }
.rim { fill: none; stroke: var(--signal-hi); stroke-width: 1.5; filter: var(--glow); }
.dots { fill: none; stroke: var(--signal-dim); stroke-width: 1; stroke-dasharray: 2 3; }
.halo { fill: none; stroke: var(--signal-hi); stroke-width: 2; opacity: 0; }
.scan { fill: none; stroke: var(--signal-hi); stroke-width: 3; stroke-dasharray: 9 91; stroke-linecap: round; opacity: 0; transition: opacity 0.3s; }
/* ---------- power on, then turn ---------- */
.boot { animation: power 0.9s var(--arrive) both; }
.d40 { animation-delay: 40ms; } .d60 { animation-delay: 60ms; } .d200 { animation-delay: 200ms; } .d260 { animation-delay: 260ms; }
.d320 { animation-delay: 320ms; } .d400 { animation-delay: 400ms; } .d500 { animation-delay: 500ms; } .d560 { animation-delay: 560ms; }
.d600 { animation-delay: 600ms; }
.turn { animation: spin var(--t) linear infinite; }
.t30 { --t: 30s; } .t60 { --t: 60s; } .t90 { --t: 90s; } .t120 { --t: 120s; } .t140 { --t: 140s; }
.back { animation-direction: reverse; }
/* states */
.thinking .blocks, .working .blocks { --t: 5s; }
.thinking .scan, .working .scan { opacity: 1; animation: spin 1.1s linear infinite; }
.listening .dash { --t: 10s; }
.listening .halo { animation: ping 1.5s var(--arrive) infinite; }
.off .rings { opacity: 0.35; }
@keyframes power { from { opacity: 0; transform: scale(0.84) rotate(-24deg); } to { opacity: 1; transform: none; } }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes ping { from { transform: scale(1); opacity: 0.9; } to { transform: scale(2.35); opacity: 0; } }
/* a click: two rings ping out */
.ping circle { fill: none; stroke: var(--signal-hi); stroke-width: 2; transform-origin: 200px 200px; opacity: 0; animation: ping 1.1s var(--arrive) forwards; }
.ping .late { stroke-width: 1; animation-delay: 180ms; }
/* ---------- hover readout ---------- */
.cross { position: absolute; inset: 0; border-radius: 50%; overflow: hidden; pointer-events: none; opacity: 0; transition: opacity 0.25s; }
.cross i { position: absolute; background: color-mix(in srgb, var(--signal) 40%, transparent); }
.cross .h { left: 0; right: 0; height: 1px; } .cross .v { top: 0; bottom: 0; width: 1px; }
.reticle { position: absolute; width: 20px; height: 20px; transform: translate(-50%, -50%) rotate(45deg); border: 1px solid var(--signal-hi);
           opacity: 0; pointer-events: none; transition: opacity 0.25s; }
.readout { position: absolute; transform: translate(16px, -26px); padding: 2px 4px; white-space: nowrap; pointer-events: none; opacity: 0;
           font: 500 11.5px var(--mono); color: var(--signal-hi); background: color-mix(in srgb, var(--void) 85%, transparent); transition: opacity 0.25s; }
.readout.needs { color: var(--warn); }
.hov .cross, .hov .reticle, .hov .readout { opacity: 1; }
/* ---------- the middle ---------- */
.mid { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 0.8cqw;
       pointer-events: none; text-align: center; }
.label { font: 600 2.7cqw var(--ch); letter-spacing: 0.16em; color: var(--signal); text-transform: uppercase; }
.value { font: 500 8.6cqw/1 var(--mono); color: var(--signal-hi); letter-spacing: -0.02em; }
/* F340: the line under the number stays inside the dark disc (its dotted ring is 33cqw across), at most two lines,
   in the palette's text colour with a dark halo: the second colour and a wider line ran onto the lit rim */
.sub { max-width: 28cqw; min-height: 2.6em; font: 500 2.4cqw/1.3 var(--mono); letter-spacing: 0.04em; color: var(--text);
       text-transform: uppercase; text-shadow: 0 0 4px var(--void), 0 0 8px var(--void);
       display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; line-clamp: 2; overflow: hidden; }
</style>
