<!-- Settings → Shortcuts (D218; its own file like SettingsDay.vue): Jarvis's keyboard shortcuts, each changeable.
     Click Change, then press the new keys (Escape cancels), or type them ("Super + Shift + R"). Jarvis checks the keys
     (a modifier and one key, not used by another Jarvis shortcut or by Omarchy) and gives them to Hyprland at once,
     so the new key works straight away. Off turns one shortcut off; Reset puts its first key back.
     A key Hyprland already uses never reaches this page (Hyprland takes it first), which is fine: it isn't free. -->
<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { api, jarvis } from "../jarvis.js";

const emit = defineEmits(["saved"]);
const rows = ref([]);
const installed = ref(true);
const recording = ref(""); // the shortcut waiting for its new keys
const typed = ref({}); // name -> what was typed in its box
const problem = ref({}); // name -> why the last change was refused

async function load() {
  const found = await api("shortcuts").catch(() => null);
  if (found) { rows.value = found.keys; installed.value = found.installed; }
}
onMounted(load);
watch(() => jarvis.settingAt, load);

async function save(name, keys) {
  // Jarvis checks and applies it; a refusal ("already used: Launch apps") is shown under that row
  problem.value = { ...problem.value, [name]: "" };
  try {
    await api("set", { key: `keys.${name}`, value: keys });
    emit("saved", keys === "off" ? "Turned off" : "Saved");
    typed.value = { ...typed.value, [name]: "" };
  } catch (e) { problem.value = { ...problem.value, [name]: e.message || "Not saved" }; }
  recording.value = "";
  await load();
}

// ---------- recording the keys you press ----------
// KeyboardEvent.code -> Hyprland's key name (the physical key, so Shift + 1 is still "1")
const NAMED = { Space: "SPACE", Enter: "RETURN", Tab: "TAB", Backspace: "BACKSPACE", Delete: "DELETE", Home: "HOME",
                End: "END", Insert: "INSERT", PrintScreen: "PRINT", ArrowUp: "UP", ArrowDown: "DOWN", ArrowLeft: "LEFT",
                ArrowRight: "RIGHT", PageUp: "PAGE_UP", PageDown: "PAGE_DOWN", Comma: "COMMA", Period: "PERIOD",
                Slash: "SLASH", Semicolon: "SEMICOLON", Quote: "APOSTROPHE", Backquote: "GRAVE", Minus: "MINUS",
                Equal: "EQUAL", BracketLeft: "BRACKETLEFT", BracketRight: "BRACKETRIGHT", Backslash: "BACKSLASH" };
function keyName(code) {
  if (/^Key[A-Z]$/.test(code)) return code.slice(3);
  if (/^Digit[0-9]$/.test(code)) return code.slice(5);
  if (/^F([1-9]|1[0-9]|2[0-4])$/.test(code)) return code;
  return NAMED[code] || "";
}
function onKey(event) {
  if (!recording.value) return;
  event.preventDefault();
  if (event.code === "Escape" && !event.metaKey && !event.ctrlKey && !event.altKey) { recording.value = ""; return; }
  const key = keyName(event.code);
  if (!key) return; // a modifier on its own: wait for the real key
  const mods = [event.metaKey && "SUPER", event.ctrlKey && "CTRL", event.altKey && "ALT", event.shiftKey && "SHIFT"];
  save(recording.value, [...mods.filter(Boolean), key].join(" + "));
}
onMounted(() => window.addEventListener("keydown", onKey, true));
onBeforeUnmount(() => window.removeEventListener("keydown", onKey, true));

// "SUPER + SHIFT + R" -> ["Super", "Shift", "R"] for the key caps
const caps = (keys) => (keys ? keys.split(" + ").map((k) => (k.length === 1 ? k : k[0] + k.slice(1).toLowerCase())) : []);
</script>

<template>
  <section class="card panel">
    <h2>Keyboard shortcuts</h2>
    <p class="faint small">Click Change and press the new keys (Escape cancels), or type them. A shortcut needs Super,
      Ctrl or Alt, and can't be one Omarchy already uses. It works as soon as it's saved.</p>
    <p v-if="!installed" class="note small">Run <span class="mono">python setup.py --desktop</span> once so Hyprland
      uses these shortcuts; until then your old fixed keys stay as they are.</p>
    <div v-for="row in rows" :key="row.name" class="row">
      <div class="what"><b>{{ row.does[0].toUpperCase() + row.does.slice(1) }}</b>
        <span v-if="problem[row.name]" class="bad small">{{ problem[row.name] }}</span></div>
      <div class="keys">
        <span v-if="recording === row.name" class="listening small">Press the new keys…</span>
        <template v-else-if="row.keys"><kbd v-for="k in caps(row.keys)" :key="k">{{ k }}</kbd></template>
        <span v-else class="faint small">Off</span>
      </div>
      <div class="tools">
        <button class="btn small" @click="recording = recording === row.name ? '' : row.name">
          {{ recording === row.name ? "Cancel" : "Change" }}</button>
        <form class="type" @submit.prevent="typed[row.name] && save(row.name, typed[row.name])">
          <input class="field" v-model="typed[row.name]" :placeholder="caps(row.default).join(' + ')" :aria-label="`Type the keys for: ${row.does}`" />
        </form>
        <button class="btn small" :disabled="row.keys === row.default" @click="save(row.name, row.default)">Reset</button>
        <button class="btn small" :disabled="!row.keys" @click="save(row.name, 'off')">Off</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.row { display: grid; grid-template-columns: 1.2fr 1fr auto; gap: 12px; align-items: center; padding: 12px 0;
       border-bottom: 1px solid var(--line); font-size: 14px; }
.what { display: grid; gap: 2px; }
.keys { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
kbd { font: inherit; font-size: 12px; font-weight: 600; padding: 3px 9px; border-radius: 8px; color: var(--ink);
      background: linear-gradient(180deg, var(--btn-a), var(--btn-b)); box-shadow: var(--shadow-card); }
.listening { color: var(--accent); font-weight: 600; }
.tools { display: flex; gap: 6px; align-items: center; }
.type .field { width: 150px; }
.bad { color: var(--red); }
.note { padding: 8px 12px; border-radius: 12px; background: var(--cream-2); box-shadow: var(--shadow-inset); }
.small { font-size: 12px; }
@media (max-width: 900px) { .row { grid-template-columns: 1fr; } .tools { flex-wrap: wrap; } }
</style>
