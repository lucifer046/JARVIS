<!-- Reader (D214, D216, D217): the answer reader, a page of its own (reader.html) that Jarvis opens as a Chrome app
     window beside the hover bot when Claude writes a full worked answer (an assignment, a concept, maths, code).
     It moves with the bot (drag the bot, the reader follows: D217); the grip in the bottom-right corner resizes it
     (as small as 260 x 180), and the answer scrolls inside. A Wayland page can't size its own window, so the grip
     asks Jarvis (reader_resize), which follows the pointer until the button is let go; Jarvis remembers the size.
     It shows the newest answer, well formatted like a chat app: headings, numbered steps, bold terms, code blocks,
     tables, and real formulas drawn by KaTeX ($…$ inline, $$…$$ on their own line, also \(…\) and \[…\]).
     ‹ › step through the last 20 answers; Copy puts the answer's text (Markdown and LaTeX) on the clipboard;
     X closes the window. A new answer replaces what is shown.

     Safety (D214, the one exception to "never v-html with daemon data"): the HTML is made only by markdown-it with
     raw HTML switched off (anything in the answer that looks like HTML is shown as text) and by KaTeX with trust
     off (no links, no styles from the text). The page's Content-Security-Policy still allows only Jarvis's own
     scripts, so even a mistake here could not run code. -->
<script setup>
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { render } from "./answer.js";
import Icon from "./components/Icon.vue";
import { api, copyText, jarvis, when } from "./jarvis.js";

// ---------- the answers: the newest 20, newest first ----------
const answers = ref([]);
const at = ref(0); // which one is shown (0 = the newest)
const shown = computed(() => answers.value[at.value]);
const html = computed(() => (shown.value ? render(shown.value.text) : ""));
async function load() {
  answers.value = await api("answers", { count: 20 }).catch(() => answers.value);
  at.value = 0;
}
onMounted(load);
watch(() => jarvis.answerAt, load); // a new answer arrived: show it
watch(() => jarvis.live, (live) => live && load()); // Jarvis restarted: read the list again

// ---------- resize (D216): Jarvis follows the pointer while the grip is held ----------
// Moving is the hover bot's job (D217): drag the bot and the reader follows it.
let resizing = false;
function startResize(event) {
  if (event.button !== 0 || resizing) return; // only the main button
  event.preventDefault(); // no text selection while resizing
  event.currentTarget.setPointerCapture(event.pointerId); // the release reaches us even off the window
  resizing = true;
  api("reader_resize", { op: "start" }).catch(() => {}).finally(() => (resizing = false));
}
function endResize() {
  if (resizing) api("reader_resize", { op: "end" }).catch(() => {});
}

// ---------- a Copy button on every code block (F354) ----------
// The answer's HTML comes from markdown-it (D214), so the buttons are added to its <pre> blocks after each render,
// built with DOM calls (never innerHTML); each copies its own block's text.
const article = ref(null);
function addCodeButtons() {
  for (const block of article.value?.querySelectorAll("pre") || []) {
    if (block.querySelector(".codecopy")) continue;
    const button = document.createElement("button");
    button.className = "codecopy";
    button.type = "button";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy this code");
    button.addEventListener("click", async () => {
      const done = await copyText((block.querySelector("code") || block).innerText);
      button.textContent = done ? "Copied" : "Couldn't copy";
      setTimeout(() => (button.textContent = "Copy"), 1500);
    });
    block.appendChild(button);
  }
}
watch(html, () => nextTick(addCodeButtons), { immediate: true });

// ---------- copy, close ----------
const close = () => window.close(); // the app window closes itself (a template can't reach window)
const copied = ref(false);
async function copy() {
  await navigator.clipboard.writeText(shown.value?.text || "").catch(() => {});
  copied.value = true;
  setTimeout(() => (copied.value = false), 1500);
}
</script>

<template>
  <div class="reader">
    <header class="bar choc">
      <div class="title"><b>{{ shown ? shown.request : "Answers" }}</b>
        <small v-if="shown">{{ when(shown.at) }}</small></div>
      <div class="keys">
        <button class="round knob" :disabled="at >= answers.length - 1" title="Earlier answer" aria-label="Earlier answer"
                @click="at++"><Icon name="left" :size="16" /></button>
        <span class="count" v-if="answers.length > 1">{{ at + 1 }} / {{ answers.length }}</span>
        <button class="round knob" :disabled="at === 0" title="Newer answer" aria-label="Newer answer"
                @click="at--"><Icon name="right" :size="16" /></button>
        <button class="round knob" :title="copied ? 'Copied' : 'Copy the answer'" aria-label="Copy the answer"
                @click="copy"><Icon :name="copied ? 'check' : 'copy'" :size="15" /></button>
        <button class="round knob" title="Close" aria-label="Close" @click="close"><Icon name="x" :size="15" /></button>
      </div>
    </header>
    <main class="page sheet">
      <!-- eslint-disable-next-line vue/no-v-html -- the D214 exception: see the safety note at the top -->
      <article v-if="shown" ref="article" class="answer" v-html="html"></article>
      <p v-else-if="!jarvis.live" class="faint empty">{{ $name }} isn't running. This window reconnects by itself.</p>
      <p v-else class="faint empty">Ask {{ $name }} to explain something, and the full answer shows here.</p>
    </main>
    <!-- the resize grip: three short diagonal lines, like a window corner -->
    <div class="grip" title="Drag to resize" aria-hidden="true" @pointerdown="startResize"
         @pointerup="endResize" @lostpointercapture="endResize">
      <svg viewBox="0 0 16 16" width="16" height="16"><path d="M14 6 6 14M14 10l-4 4M14 2 2 14" /></svg>
    </div>
  </div>
</template>

<style scoped>
.reader { height: 100vh; display: grid; grid-template-rows: auto 1fr; gap: 10px; padding: 10px; position: relative; }
.bar { display: flex; align-items: center; gap: 10px; padding: 8px 8px 8px 16px; border-radius: 20px; min-width: 0; }
/* the resize grip, in the bottom-right corner over the page's own padding */
.grip { position: absolute; right: 4px; bottom: 4px; width: 22px; height: 22px; display: grid; place-items: center;
        cursor: nwse-resize; touch-action: none; color: var(--ink-2); opacity: 0.55;
        transition: opacity var(--fast) var(--ease); }
.grip:hover { opacity: 1; }
.grip path { fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linecap: round; }
.title { flex: 1; min-width: 0; display: grid; }
.title b { font-size: 14px; font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.title small { font-size: 11px; color: var(--on-choc-2); font-variant-numeric: tabular-nums; }
.keys { display: flex; align-items: center; gap: 6px; flex: none; }
.round { width: 32px; height: 32px; border-radius: 50%; border: 0; cursor: pointer; display: grid; place-items: center;
         transition: transform var(--fast) var(--ease); }
.round:active:not(:disabled) { transform: translateY(1px) scale(0.95); }
.round:disabled { opacity: 0.4; cursor: default; }
.count { font-size: 11px; color: var(--on-choc-2); font-variant-numeric: tabular-nums; }
/* no scrollbar (the owner, 12-03: "my touchpad and mouse are enough to scroll"): the page still scrolls, and the
   text gets the bar's room */
.page { overflow-y: auto; padding: 22px 24px 40px; border-radius: 24px; scrollbar-width: none; }
.empty { text-align: center; margin-top: 30vh; }
/* a small reader (D216): less padding, the count hidden, so the text keeps the room */
@media (max-width: 340px) {
  .reader { padding: 6px; gap: 6px; }
  .page { padding: 14px 14px 30px; border-radius: 18px; }
  .count { display: none; }
  .keys { gap: 3px; }
}

/* ---------- the answer's typography: calm and readable, like a chat app's answer ---------- */
.answer { font-size: 15px; line-height: 1.65; color: var(--ink); overflow-wrap: anywhere; }
.answer :deep(h1), .answer :deep(h2), .answer :deep(h3) { line-height: 1.3; margin: 1.3em 0 0.5em; letter-spacing: -0.01em; }
.answer :deep(h1) { font-size: 21px; }
.answer :deep(h2) { font-size: 18px; }
.answer :deep(h3) { font-size: 16px; }
.answer :deep(> :first-child) { margin-top: 0; }
.answer :deep(p) { margin: 0 0 0.8em; }
.answer :deep(ul), .answer :deep(ol) { margin: 0 0 0.9em; padding-left: 1.4em; }
.answer :deep(li) { margin: 0.25em 0; }
.answer :deep(strong) { font-weight: 650; }
/* no ligatures in code: the font drew <= as one symbol, which is wrong in a program */
.answer :deep(code) { font-variant-ligatures: none; font-size: 0.9em; padding: 1px 5px; border-radius: 6px; background: var(--cream-3); }
.answer :deep(pre) { margin: 0 0 1em; padding: 12px 14px; border-radius: 12px; overflow-x: auto;
                     background: var(--cream-3); box-shadow: var(--shadow-inset); }
/* F354: each code block's Copy button, in its top-right corner */
.answer :deep(pre) { position: relative; }
.answer :deep(.codecopy) { position: absolute; top: 6px; right: 6px; font: inherit; font-size: 11px; cursor: pointer;
                           padding: 3px 8px; border-radius: 6px; border: 1px solid var(--line); color: var(--ink-2);
                           background: var(--cream-3); opacity: 0.75; transition: opacity var(--fast) var(--ease); }
.answer :deep(.codecopy:hover) { opacity: 1; color: var(--ink); }
@media (prefers-reduced-motion: reduce) { .answer :deep(.codecopy) { transition: none; } }
.answer :deep(pre code) { padding: 0; background: none; font-size: 13px; line-height: 1.5; }
.answer :deep(blockquote) { margin: 0 0 1em; padding: 2px 14px; border-left: 3px solid var(--accent); color: var(--ink-2); }
.answer :deep(table) { border-collapse: collapse; margin: 0 0 1em; font-size: 14px; display: block; overflow-x: auto; }
/* F281: a cell breaks between words, never inside one ("Lett/er"); a table too wide for the page scrolls instead */
.answer :deep(th), .answer :deep(td) { padding: 6px 10px; border-bottom: 1px solid var(--line); text-align: left;
                                       vertical-align: top; overflow-wrap: normal; }
.answer :deep(th) { font-weight: 600; }
.answer :deep(td:first-child) { min-width: 2em; }
/* a narrow reader: a table of three columns or more becomes one block per row, each cell under its column's name */
@media (max-width: 620px) {
  .answer :deep(table.many), .answer :deep(table.many tbody), .answer :deep(table.many tr),
  .answer :deep(table.many td) { display: block; }
  .answer :deep(table.many thead) { display: none; }
  .answer :deep(table.many tr) { margin: 0 0 10px; padding: 10px 12px; border-radius: 12px; background: var(--cream-3);
                                 box-shadow: var(--shadow-inset); }
  .answer :deep(table.many td) { padding: 2px 0; border: 0; overflow-wrap: anywhere; }
  .answer :deep(table.many td:empty) { display: none; }
  .answer :deep(table.many td::before) { content: attr(data-label); display: block; font-size: 11.5px;
                                         color: var(--ink-2); line-height: 1.4; }
  .answer :deep(table.many td + td) { margin-top: 6px; }
}
.answer :deep(hr) { border: 0; border-top: 1px solid var(--line); margin: 1.4em 0; }
/* formulas: a little larger than the text; a wide one scrolls sideways instead of breaking the page */
.answer :deep(.katex) { font-size: 1.12em; }
.answer :deep(.katex-display) { margin: 0.9em 0; padding: 4px 0; overflow-x: auto; overflow-y: hidden; }
</style>
