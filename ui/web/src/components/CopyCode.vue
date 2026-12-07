<!-- CopyCode (F354): a command or a path shown to be copied, with its own Copy button. Every command the UI shows
     goes through this, so none is left to select by hand.
       <CopyCode text="python run.py" />            a sunken box on its own line (the default)
       <CopyCode text="ctl level" inline />          inside a sentence: the words and a small copy icon
     The button turns into a tick for a moment once the text is on the clipboard. -->
<script setup>
import { ref } from "vue";
import Icon from "./Icon.vue";
import { copyText } from "../jarvis.js";

const props = defineProps({ text: { type: String, required: true }, inline: Boolean });
const copied = ref(false);
async function copy() {
  copied.value = await copyText(props.text);
  setTimeout(() => (copied.value = false), 1500);
}
</script>

<template>
  <span :class="['copycode', inline ? 'inline' : 'inset']">
    <code class="mono">{{ text }}</code>
    <button class="copy" :title="copied ? 'Copied' : 'Copy'" :aria-label="copied ? 'Copied' : `Copy ${text}`"
            @click="copy"><Icon :name="copied ? 'check' : 'copy'" :size="13" /><span v-if="!inline">{{ copied ? "Copied" : "Copy" }}</span></button>
  </span>
</template>

<style scoped>
.copycode { display: flex; align-items: center; gap: 8px; min-width: 0; }
.copycode.inset { padding: 6px 6px 6px 12px; border-radius: 8px; margin: 4px 0; }
.copycode.inline { display: inline-flex; gap: 3px; vertical-align: baseline; }
/* a long command scrolls sideways inside its box instead of pushing the button out */
.copycode code { flex: 1; min-width: 0; overflow-x: auto; white-space: nowrap; scrollbar-width: none; font-size: 12.5px; }
.copycode.inline code { flex: none; font-size: 0.92em; }
.copy { flex: none; display: inline-flex; align-items: center; gap: 5px; border: 1px solid var(--line); cursor: pointer;
        background: transparent; color: var(--ink-2); font: inherit; font-size: 11.5px;
        padding: 4px 9px; border-radius: 6px; transition: background var(--fast) var(--ease), color var(--fast) var(--ease); }
.copy:hover { background: var(--signal-dim); color: var(--signal-hi); }
.copycode.inline .copy { padding: 2px 4px; border: 0; }
@media (prefers-reduced-motion: reduce) { .copy { transition: none; } }
</style>
