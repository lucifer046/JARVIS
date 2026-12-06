<!-- Confirm: the deck's "are you sure?" box (D262). Anything that removes, deletes, cancels or overwrites asks here first
     (a single click used to remove a phone at once). One box for the whole app, drawn by App.vue; a page calls
       if (await confirm({ title: "Remove Rekha's phone?", text: "It is shut out at once.", yes: "Remove" })) …
     and gets true for the yes button, false for Cancel, Escape or a click outside. Cancel has the focus, so Enter
     never removes anything by accident. -->
<script>
import { nextTick, reactive } from "vue";

const state = reactive({ open: false, title: "", text: "", yes: "Yes", no: "Cancel", danger: true, done: null });

export function confirm({ title, text = "", yes = "Yes", no = "Cancel", danger = true }) {
  // open the box; resolves true (yes) or false (anything else). A box already open answers "no" first.
  state.done?.(false);
  Object.assign(state, { open: true, title, text, yes, no, danger });
  nextTick(() => document.querySelector(".cf-box .cf-no")?.focus());
  return new Promise((resolve) => (state.done = resolve));
}
</script>

<script setup>
import { onMounted, onUnmounted } from "vue";

function answer(yes) {
  // close the box and give the page its answer
  const done = state.done;
  Object.assign(state, { open: false, done: null });
  done?.(yes);
}
const key = (e) => { if (state.open && e.key === "Escape") answer(false); };
onMounted(() => window.addEventListener("keydown", key));
onUnmounted(() => window.removeEventListener("keydown", key));
</script>

<template>
  <Transition name="pop">
    <div v-if="state.open" class="cf-veil" @click.self="answer(false)">
      <div class="cf-box" role="alertdialog" aria-modal="true" :aria-label="state.title">
        <h2 class="cf-t">{{ state.title }}</h2>
        <p v-if="state.text" class="cf-x">{{ state.text }}</p>
        <div class="cf-acts">
          <button class="btn cf-no" type="button" @click="answer(false)">{{ state.no }}</button>
          <button class="btn" :class="state.danger ? 'cf-danger' : 'dark'" type="button" @click="answer(true)">{{ state.yes }}</button>
        </div>
      </div>
    </div>
  </Transition>
</template>

<style scoped>
.cf-veil { position: fixed; inset: 0; z-index: 70; display: grid; place-items: center; padding: 16px; background: rgb(0 0 0 / 55%); }
.cf-box { position: relative; width: min(440px, 100%); padding: 20px 22px 18px; background: var(--glass); border: 1px solid var(--signal-dim);
          box-shadow: 0 24px 70px rgb(0 0 0 / 65%);
          clip-path: polygon(0 0, calc(100% - var(--cut)) 0, 100% var(--cut), 100% 100%, var(--cut) 100%, 0 calc(100% - var(--cut))); }
.cf-t { margin: 0 0 8px; font: 600 13px var(--ch); letter-spacing: 0.1em; text-transform: uppercase; color: var(--text); }
.cf-x { margin: 0; font: 400 14.5px/1.5 var(--sa); color: var(--muted); }
.cf-acts { display: flex; justify-content: flex-end; gap: 8px; margin-top: 18px; }
/* the yes of a removal: red, so it never looks like an ordinary button */
.cf-danger { background: color-mix(in srgb, var(--alert) 22%, var(--glass)); color: var(--alert); }
.cf-danger:hover { background: var(--alert); color: var(--void); }
</style>
