<!-- PageSlide: shows one page of a paged list and changes to the next smoothly (D119).
     The old page fades out while the new one fades in, and the box eases to the new page's height instead of
     jumping. F162 (2026-11-24): no sideways slide, blur or rows arriving one after another any more.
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
      <Transition name="swap">
        <div :key="`${p.page}|${k}`"><slot /></div>
      </Transition>
    </div>
  </div>
</template>

<style scoped>
/* clip while the two pages overlap, but leave room for the rows' shadows */
.slides { position: relative; overflow: clip; overflow-clip-margin: 10px; transition: height var(--slide); }
.inner { position: relative; }
/* both pages are on screen for a moment: the leaving one lies on top of the arriving one, out of the flow,
   so the height follows the new page only */
.swap-leave-active { position: absolute; top: 0; left: 0; width: 100%; transition: opacity 160ms ease-in; }
.swap-enter-active { transition: opacity var(--glide) var(--glide-ease); } /* F163: the app's shared timing */
.swap-enter-from, .swap-leave-to { opacity: 0; }
</style>
