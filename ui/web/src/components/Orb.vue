<!-- Orb: Jarvis's face. A glossy sphere (blue -> violet, like a glass marble) that breathes when idle,
     ripples while listening, swirls while thinking, and swells with Jarvis's voice while speaking.
     Props: status (idle/listening/thinking/speaking/confirm/error/off), level (0..1 loudness), size (px). -->
<script setup>
import { computed } from "vue";

const props = defineProps({
  status: { type: String, default: "idle" },
  level: { type: Number, default: 0 },
  size: { type: Number, default: 28 },
});
// Speaking: the voice loudness scales the sphere a little (smoothed by the CSS transition).
const scale = computed(() => (props.status === "speaking" ? 1 + Math.min(props.level, 1) * 0.18 : 1));
</script>

<template>
  <span class="orb" :class="status" :style="{ width: size + 'px', height: size + 'px', '--s': scale }">
    <span class="ring" v-if="status === 'listening'"></span>
    <span class="ring late" v-if="status === 'listening'"></span>
    <span class="ball"><span class="swirl"></span><span class="shine"></span></span>
  </span>
</template>

<style scoped>
.orb { position: relative; display: inline-block; flex: none; }
.ball {
  position: absolute; inset: 0; border-radius: 50%; overflow: hidden;
  background: radial-gradient(circle at 35% 30%, #c9d8ff 0%, #7f9bff 22%, #6a5cf0 52%, #2c1f6e 100%);
  box-shadow: 0 0 0 1px rgba(255, 255, 255, 0.25) inset, 0 6px 16px -4px rgba(90, 80, 220, 0.6),
              0 0 22px rgba(120, 140, 255, 0.35);
  transform: scale(var(--s));
  transition: transform 90ms linear, filter 400ms var(--ease);
  animation: breathe 4.2s ease-in-out infinite;
}
.swirl {
  position: absolute; inset: -30%;
  background: conic-gradient(from 0deg, transparent 0 60%, rgba(140, 240, 255, 0.55) 75%, transparent 90%);
  opacity: 0; transition: opacity 400ms var(--ease);
}
.shine { position: absolute; left: 18%; top: 12%; width: 38%; height: 26%; border-radius: 50%;
         background: radial-gradient(closest-side, rgba(255, 255, 255, 0.85), transparent); }
.ring {
  position: absolute; inset: 0; border-radius: 50%; border: 2px solid rgba(130, 150, 255, 0.7);
  animation: ripple 1.6s var(--ease) infinite;
}
.ring.late { animation-delay: 0.8s; }
.thinking .swirl, .working .swirl { opacity: 1; animation: spin 1.4s linear infinite; }
.speaking .ball { animation: none; }
.confirm .ball { filter: hue-rotate(150deg) saturate(1.3); }  /* warm amber while waiting for yes/no */
.error .ball { filter: hue-rotate(110deg) saturate(1.6); }
.off .ball { filter: grayscale(1) brightness(0.9); animation: none; }
@keyframes breathe { 50% { transform: scale(calc(var(--s) * 1.04)); } }
@keyframes ripple { from { transform: scale(1); opacity: 0.8; } to { transform: scale(1.9); opacity: 0; } }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
