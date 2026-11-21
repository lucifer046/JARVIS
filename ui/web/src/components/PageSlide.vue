<!-- PageSlide: shows one page of a paged list and moves smoothly to the next (D119).
     The old page slides out and fades while the new one slides in from the side you are going (‹ or ›), its rows
     arriving one after another (theme.css .pageset), and the box eases to the new page's height instead of jumping.
     Use: <PageSlide :p="pages" :k="filter"><div class="rows"> rows of pages.shown </div></PageSlide>
       p: the object from paged(); k: anything else that changes the list (a filter), so a new filter slides too.
     The slot should be one wrapper element (it keeps the list's own grid or row style). -->
<script setup>
import { onMounted, onUnmounted, ref } from "vue";

defineProps({ p: { type: Object, required: true }, k: { type: [String, Number, Boolean], default: "" } });
const inner = ref(null);
const height = ref("auto");
let watcher = null;
onMounted(() => {
  // follow the content's height; the CSS transition turns each change into a glide
  watcher = new ResizeObserver(() => { if (inner.value) height.value = inner.value.offsetHeight + "px"; });
  watcher.observe(inner.value);
});
onUnmounted(() => watcher?.disconnect());
</script>

<template>
  <div class="slides" :style="{ height }">
    <div ref="inner" class="inner">
      <Transition :name="p.dir < 0 ? 'flip-back' : 'flip-on'">
        <div :key="`${p.page}|${k}`" class="pageset"><slot /></div>
      </Transition>
    </div>
  </div>
</template>

<style scoped>
/* clip the sideways slide, but leave room for the rows' shadows */
.slides { position: relative; overflow: clip; overflow-clip-margin: 10px; transition: height 420ms var(--ease); }
.inner { position: relative; }
/* both pages are on screen at once: the leaving one lies on top of the arriving one, out of the flow,
   so the height follows the new page only */
.flip-on-leave-active, .flip-back-leave-active { position: absolute; top: 0; left: 0; width: 100%;
  transition: opacity 220ms ease-out, transform 320ms var(--ease), filter 220ms ease-out; }
.flip-on-enter-active, .flip-back-enter-active { transition: opacity 420ms var(--ease), transform 520ms var(--ease); }
.flip-on-enter-from { opacity: 0; transform: translateX(36px); }
.flip-on-leave-to { opacity: 0; transform: translateX(-28px) scale(0.985); filter: blur(2px); }
.flip-back-enter-from { opacity: 0; transform: translateX(-36px); }
.flip-back-leave-to { opacity: 0; transform: translateX(28px) scale(0.985); filter: blur(2px); }
</style>
