<!-- Orb: Jarvis's face, an arc reactor drawn in SVG (D120; an original design in the spirit of the films, not a copy).
     From the outside in: a machined housing with 8 bolts, a slowly turning tick ring, 10 copper coils each with a
     light strip, a segmented light ring turning the other way, and a glowing core with a bright heart and a bloom.
       idle: cyan, the coils glow in a slow wave, the rings turn gently, the core breathes
       listening: mint; the coils light up one by one with your loudness (0–10), a ripple runs outward
       thinking / working: blue; the rings spin fast, a light runs round the coils, a scanner arc sweeps
       speaking: cyan; the core and the bloom swell with Jarvis's voice
       confirm: coral blink; error: red blink; off: dark, still
     It powers up when it appears (coils light in turn, the core grows). Below 40 px only the housing, light ring
     and core are drawn (the rest would be noise). Props: status, level (0..1 loudness), size (px).
     All motion stops under "reduce motion" (theme.css). -->
<script setup>
import { computed } from "vue";

const props = defineProps({
  status: { type: String, default: "idle" },
  level: { type: Number, default: 0 },
  size: { type: Number, default: 28 },
});
// SVG ids must be unique on the page (several reactors can be on screen at once)
const uid = `rx${Math.random().toString(36).slice(2, 8)}`;
const small = computed(() => props.size < 40);
const loud = computed(() => Math.min(Math.max(props.level, 0), 1));
// how many of the 10 coils are lit: your loudness while listening, none when off, else all
const lit = computed(() => props.status === "listening" ? Math.max(1, Math.round(loud.value * 10))
  : props.status === "off" ? 0 : 10);
// the core swells with Jarvis's voice while speaking (the CSS transition smooths it)
const swell = computed(() => (props.status === "speaking" ? 1 + loud.value * 0.18 : 1));
const glow = computed(() => (props.status === "speaking" || props.status === "listening" ? loud.value : 0));

const COILS = Array.from({ length: 10 }, (_, i) => i);
const BOLTS = Array.from({ length: 8 }, (_, i) => {
  const a = ((i * 45 + 22.5) * Math.PI) / 180; // between the coils' directions
  return { x: 50 + 45.6 * Math.cos(a), y: 50 + 45.6 * Math.sin(a) };
});
</script>

<template>
  <span class="orb" :class="[status, { small }]"
        :style="{ width: size + 'px', height: size + 'px', '--swell': swell, '--glow': glow }">
    <svg viewBox="0 0 100 100" aria-hidden="true">
      <defs>
        <linearGradient :id="`${uid}-metal`" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" :style="{ 'stop-color': 'var(--metal-a)' }" />
          <stop offset="50%" :style="{ 'stop-color': 'var(--metal-b)' }" />
          <stop offset="100%" :style="{ 'stop-color': 'var(--metal-a)' }" />
        </linearGradient>
        <linearGradient :id="`${uid}-copper`" x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" :style="{ 'stop-color': 'var(--copper-b)' }" />
          <stop offset="45%" :style="{ 'stop-color': 'var(--copper-a)' }" />
          <stop offset="100%" :style="{ 'stop-color': 'var(--copper-b)' }" />
        </linearGradient>
        <radialGradient :id="`${uid}-core`">
          <stop offset="0%" :style="{ 'stop-color': '#ffffff' }" />
          <stop offset="38%" :style="{ 'stop-color': 'var(--tone)' }" />
          <stop offset="100%" :style="{ 'stop-color': 'var(--tone)', 'stop-opacity': '0' }" />
        </radialGradient>
        <filter :id="`${uid}-blur`" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="4" /></filter>
      </defs>

      <!-- bloom: the light the reactor throws around itself -->
      <circle class="bloom" cx="50" cy="50" r="40" :fill="`url(#${uid}-core)`" :filter="`url(#${uid}-blur)`" />
      <!-- housing, bolts, the dark well -->
      <circle cx="50" cy="50" r="48.5" :fill="`url(#${uid}-metal)`" class="housing" />
      <circle v-for="(b, i) in small ? [] : BOLTS" :key="'b' + i" :cx="b.x" :cy="b.y" r="1.5" class="bolt" />
      <circle cx="50" cy="50" r="43" class="well" />
      <!-- tick ring -->
      <circle v-if="!small" cx="50" cy="50" r="41" class="ticks" />
      <!-- copper coils, each with a light strip -->
      <g v-if="!small" class="coils">
        <!-- turned with CSS, not the transform attribute: the CSS origin below would shift the attribute's turn -->
        <g v-for="i in COILS" :key="'c' + i" class="coil" :class="{ on: i < lit }"
           :style="{ '--n': i, transform: `rotate(${i * 36}deg)` }">
          <rect x="44.5" y="11" width="11" height="13" rx="2.2" :fill="`url(#${uid}-copper)`" class="body" />
          <line v-for="w in 4" :key="w" x1="44.5" x2="55.5" :y1="11 + w * 2.6" :y2="11 + w * 2.6" class="wire" />
          <rect x="48.7" y="12.2" width="2.6" height="10.6" rx="1.3" class="strip" />
        </g>
      </g>
      <!-- segmented light ring and the scanner -->
      <circle cx="50" cy="50" r="26" class="ring" />
      <circle cx="50" cy="50" r="31.5" class="scan" pathLength="100" />
      <!-- the core -->
      <circle cx="50" cy="50" r="20" class="seat" />
      <circle cx="50" cy="50" r="18" :fill="`url(#${uid}-core)`" class="core" />
      <circle cx="50" cy="50" r="6.5" class="heart" />
      <circle v-if="status === 'listening'" cx="50" cy="50" r="46" class="ripple" />
    </svg>
  </span>
</template>

<style scoped>
/* ---------- one colour per state, used by every lit part ---------- */
.orb { --tone: var(--reactor); --tone-glow: var(--reactor-glow);
       position: relative; display: inline-block; flex: none; }
.listening { --tone: var(--mint); --tone-glow: rgba(111, 194, 171, 0.6); }
.thinking, .working { --tone: var(--blue); --tone-glow: rgba(79, 127, 224, 0.6); }
.confirm { --tone: var(--coral); --tone-glow: rgba(224, 116, 94, 0.6); }
.error { --tone: var(--red); --tone-glow: rgba(207, 90, 73, 0.6); }
.off { --tone: var(--taupe); --tone-glow: transparent; }
svg { width: 100%; height: 100%; display: block; overflow: visible; }
/* every turning or swelling part turns round the reactor's centre */
svg * { transform-box: view-box; transform-origin: 50px 50px; }

/* ---------- housing ---------- */
.housing { filter: drop-shadow(0 2px 3px rgba(0, 0, 0, 0.45)); }
.bolt { fill: var(--metal-b); stroke: rgba(0, 0, 0, 0.45); stroke-width: 0.6; }
.well { fill: var(--well-dark); stroke: rgba(0, 0, 0, 0.6); stroke-width: 1; }
.ticks { fill: none; stroke: var(--tone); stroke-width: 1.4; stroke-dasharray: 0.5 3.8; opacity: 0.55;
         animation: turn 48s linear infinite; }

/* ---------- coils ---------- */
.body { stroke: rgba(0, 0, 0, 0.45); stroke-width: 0.5; }
.wire { stroke: rgba(40, 18, 6, 0.55); stroke-width: 0.6; }
.strip { fill: var(--tone); opacity: 0.12; transition: opacity 180ms ease-out; }
.coil.on .strip { opacity: 1; filter: drop-shadow(0 0 1.6px var(--tone)); }
/* idle: a slow wave runs round the coils; thinking: a fast one */
.idle .coil.on .strip, .speaking .coil.on .strip { animation: wave 3.2s ease-in-out infinite; animation-delay: calc(var(--n) * 0.32s); }
.thinking .coil.on .strip, .working .coil.on .strip { animation: wave 1s linear infinite; animation-delay: calc(var(--n) * 0.1s); }
.confirm .coil.on .strip, .error .coil.on .strip { animation: blink 1.1s ease-in-out infinite; }
/* power-up when it appears: the coils come on in turn */
.coil { animation: boot 520ms var(--ease) backwards; animation-delay: calc(var(--n) * 55ms); }

/* ---------- light ring, scanner ---------- */
.ring { fill: none; stroke: var(--tone); stroke-width: 2.4; stroke-dasharray: 6.2 2.4; opacity: 0.9;
        filter: drop-shadow(0 0 2px var(--tone)); animation: turn 14s linear infinite reverse; }
.small .ring { stroke-width: 4; r: 30; }
.thinking .ring, .working .ring { animation-duration: 1.4s; }
.thinking .ticks, .working .ticks { animation-duration: 5s; }
.scan { fill: none; stroke: var(--tone); stroke-width: 1.6; stroke-dasharray: 18 82; stroke-linecap: round; opacity: 0;
        transition: opacity 300ms; }
.thinking .scan, .working .scan { opacity: 0.95; animation: turn 1s linear infinite; filter: drop-shadow(0 0 2px var(--tone)); }

/* ---------- core ---------- */
.seat { fill: var(--well-dark); stroke: var(--metal-a); stroke-width: 1.2; }
.small .seat { r: 22; }
.core { transform: scale(var(--swell)); transition: transform 90ms linear;
        animation: breathe 4s ease-in-out infinite, boot-core 700ms var(--ease) backwards; }
.small .core { r: 21; }
.heart { fill: #ffffff; opacity: 0.92; transform: scale(var(--swell)); transition: transform 90ms linear;
         filter: drop-shadow(0 0 3px var(--tone)); }
.speaking .core { animation: none; }
.confirm .core, .error .core { animation: blink 1.1s ease-in-out infinite; }
.off .core, .off .heart { opacity: 0.18; animation: none; }
.bloom { opacity: calc(0.35 + var(--glow) * 0.65); transform: scale(calc(1 + var(--glow) * 0.22));
         transition: opacity 120ms linear, transform 120ms linear; }
.idle .bloom { animation: breathe-bloom 4s ease-in-out infinite; }
.off .bloom { opacity: 0; }

/* listening: a ripple runs outward from the housing */
.ripple { fill: none; stroke: var(--tone); stroke-width: 1.2; animation: ripple 1.6s var(--ease) infinite; }

@keyframes turn { to { transform: rotate(360deg); } }
@keyframes wave { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
@keyframes blink { 50% { opacity: 0.3; } }
@keyframes breathe { 50% { transform: scale(calc(var(--swell) * 0.9)); } }
@keyframes breathe-bloom { 50% { opacity: 0.2; } }
@keyframes boot { from { opacity: 0; } }
@keyframes boot-core { from { transform: scale(0.2); opacity: 0; } }
@keyframes ripple { from { transform: scale(1); opacity: 0.8; } to { transform: scale(1.35); opacity: 0; } }
</style>
