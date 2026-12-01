<!-- Settings → Day (v1.35, D183; its own file like SettingsWhatsApp.vue, so Settings.vue stays small): the daily work
     limit, what Jarvis may bring up by itself, and the briefing and wrap-up times. Loads its own data and reloads
     when a setting changes anywhere (voice, the phone). Emits "saved" with a short text for the page's "Saved" chip.
     The no-cheat rule: once today's work time is used up, loosening the limit here asks "are you sure?" first. -->
<script setup>
import { computed, onMounted, ref, watch } from "vue";
import Seg from "../components/Seg.vue";
import { api, jarvis } from "../jarvis.js";

const emit = defineEmits(["saved"]);
const settings = ref({});
const today = ref(null);

async function load() {
  settings.value = (await api("settings").catch(() => ({}))).settings || {};
  today.value = await api("day").catch(() => null);
}
onMounted(load);
watch(() => jarvis.settingAt, load);
watch(() => jarvis.day, (now) => { if (now) today.value = now; }); // the watcher's numbers, every 30 s

const work = computed(() => settings.value.worktime || {});
const speak = computed(() => settings.value.proactive || {});
const routines = computed(() => settings.value.routines || {});

async function set(key, value) {
  // one setting; "saved" for the page's chip, then the page shows what Jarvis kept
  try {
    await api("set", { key, value });
    emit("saved", "Saved");
  } catch (e) { emit("saved", e.message || "Not saved"); }
  await load();
}

// ---------- the work limit ----------
const ON_OFF = [{ value: true, label: "On" }, { value: false, label: "Off" }];
const usedUp = computed(() => today.value && today.value.limit_s > 0 && today.value.work_s >= today.value.limit_s);
function loosens(key, value) {
  // the same rule as actions/day.py loosens(): only once today's limit is used up
  if (!usedUp.value) return false;
  if (key === "worktime.enabled") return work.value.enabled && !value;
  if (key === "worktime.limit_minutes") return Number(value) > Number(work.value.limit_minutes);
  return false;
}
function setWork(key, value) {
  if (loosens(key, value) && !window.confirm("Your work time is already used up today. Loosen the limit anyway?")) {
    load(); // put the field back
    return;
  }
  set(key, value);
}
function setNumber(key, text, low, high) {
  // a number field: whole numbers in range, or nothing is sent
  const value = Math.round(Number(text));
  if (Number.isFinite(value) && value >= low && value <= high) setWork(key, value);
  else load();
}
const setList = (key, text) => setWork(key, text.split(",").map((s) => s.trim()).filter(Boolean));
const hm = (s) => {
  // 7800 -> "2 h 10 m"
  const minutes = Math.floor((s || 0) / 60);
  return minutes >= 60 ? `${Math.floor(minutes / 60)} h ${minutes % 60} m` : `${minutes} m`;
};
const fill = computed(() => (today.value && today.value.limit_s ? Math.min(100, (today.value.work_s / today.value.limit_s) * 100) : 0));

// ---------- speaking up ----------
const KINDS = [{ value: "greeting", label: "Morning greeting", note: "at your first time at the PC, when no briefing time is set" },
               { value: "welcome", label: "Welcome back", note: "what came in while you were away" },
               { value: "break", label: "Breaks", note: "after a long stretch without a pause" },
               { value: "late", label: "Late nights", note: "still at the PC after 1 AM" },
               { value: "failing", label: "Repeated failures", note: "the same action failing three times" },
               { value: "system", label: "Battery, disk, heat", note: "once an hour each" },
               { value: "habit", label: "Habits", note: "an app you usually open about now, once a day each" }];
const kinds = computed(() => speak.value.kinds || []);
function toggleKind(kind) {
  const now = kinds.value.includes(kind) ? kinds.value.filter((k) => k !== kind) : [...kinds.value, kind];
  set("proactive.kinds", now);
}
</script>

<template>
  <div class="stack">
    <!-- ---------- work limit ---------- -->
    <section class="card">
      <div class="between"><h2>Work limit</h2>
        <Seg :model-value="!!work.enabled" :options="ON_OFF" @update:model-value="(v) => setWork('worktime.enabled', v)" /></div>
      <div v-if="today" class="today inset">
        <div class="row"><b>Work today</b><span class="mono">{{ hm(today.work_s) }} of {{ hm(today.limit_s) }}</span></div>
        <div class="meter" :class="{ over: today.reached }"><i :style="{ width: fill + '%' }"></i></div>
        <div class="row faint small"><span>Study {{ hm(today.study_s) }} · other {{ hm(today.other_s) }}</span>
          <span v-if="today.reached" class="chip warn">Time is up</span>
          <span v-else-if="today.enabled && !today.on" class="chip">Off for today</span></div>
      </div>
      <div class="fields">
        <label>Minutes of work a day<input class="field" type="number" min="15" max="960" :value="work.limit_minutes"
               @change="(e) => setNumber('worktime.limit_minutes', e.target.value, 15, 960)" /></label>
        <label>Remind again every (minutes)<input class="field" type="number" min="1" max="60" :value="work.repeat_minutes"
               @change="(e) => setNumber('worktime.repeat_minutes', e.target.value, 1, 60)" /></label>
        <label>Offer to put work away after (minutes over; 0 = never)<input class="field" type="number" min="0" max="240"
               :value="work.offer_after_minutes" @change="(e) => setNumber('worktime.offer_after_minutes', e.target.value, 0, 240)" /></label>
        <label>Chrome profiles that are work<input class="field" :value="(work.profiles || []).join(', ')"
               @change="(e) => setList('worktime.profiles', e.target.value)" /></label>
        <label>Chrome profiles that are study<input class="field" :value="(work.study_profiles || []).join(', ')"
               @change="(e) => setList('worktime.study_profiles', e.target.value)" /></label>
        <label>Words in a title that make it study (any profile but Work)<input class="field"
               :value="(work.study_words || []).join(', ')" @change="(e) => setList('worktime.study_words', e.target.value)" /></label>
        <label>Sites that never count as work<input class="field" :value="(work.exclude || []).join(', ')"
               @change="(e) => setList('worktime.exclude', e.target.value)" /></label>
      </div>
      <p class="faint small">The limit starts again at midnight. Once it is used up, Jarvis reminds you while work is in
        front. "Give me twenty more minutes" works twice a day; loosening the limit asks first (on the phone: your fingerprint).</p>
    </section>

    <!-- ---------- speaking up ---------- -->
    <section class="card">
      <div class="between"><h2>Speaking up by itself</h2>
        <Seg :model-value="!!routines.proactive" :options="ON_OFF" @update:model-value="(v) => set('routines.proactive', v)" /></div>
      <div class="kinds">
        <button v-for="k in KINDS" :key="k.value" type="button" class="kind card hover" :class="{ on: kinds.includes(k.value) }"
                :aria-pressed="kinds.includes(k.value)" :disabled="!routines.proactive" @click="toggleKind(k.value)">
          <b>{{ k.label }}</b><span class="small">{{ k.note }}</span>
          <i v-if="kinds.includes(k.value)" class="led picked"></i>
        </button>
      </div>
      <div class="fields">
        <label>Suggest a break after (minutes)<input class="field" type="number" min="30" max="240" :value="speak.break_minutes"
               @change="(e) => setNumber('proactive.break_minutes', e.target.value, 30, 240)" /></label>
      </div>
      <p class="faint small">"Not now" right after one quiets that kind for the day; three times in a week turns it off here.</p>
    </section>

    <!-- ---------- briefing and wrap-up ---------- -->
    <section class="card">
      <h2>Briefing and wrap-up</h2>
      <div class="fields">
        <label>Morning briefing at (blank: at your first time at the PC)<input class="field" type="time"
               :value="routines.briefing_at" @change="(e) => set('routines.briefing_at', e.target.value)" /></label>
        <label>Evening wrap-up at (blank: only when asked)<input class="field" type="time"
               :value="routines.wrapup_at" @change="(e) => set('routines.wrapup_at', e.target.value)" /></label>
      </div>
      <div class="ctl"><span class="label">Read Gmail's unread count</span>
        <Seg :model-value="!!routines.briefing_mail" :options="ON_OFF" @update:model-value="(v) => set('routines.briefing_mail', v)" /></div>
      <div class="ctl"><span class="label">Read today's Calendar</span>
        <Seg :model-value="!!routines.briefing_calendar" :options="ON_OFF" @update:model-value="(v) => set('routines.briefing_calendar', v)" /></div>
    </section>
  </div>
</template>

<style scoped>
.stack { display: grid; gap: 18px; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.between h2 { margin: 0; }
.today { padding: 12px 14px; display: grid; gap: 8px; margin-bottom: 14px; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.meter { height: 10px; border-radius: 99px; background: var(--cream-3); box-shadow: var(--shadow-inset); overflow: hidden; }
.meter i { display: block; height: 100%; border-radius: 99px; background: var(--led); transition: width var(--mid) var(--ease); }
.meter.over i { background: var(--coral); }
.fields { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px 18px; margin-bottom: 12px; }
.fields label { display: grid; gap: 6px; font-size: 13px; color: var(--ink-2); }
.kinds { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; margin-bottom: 14px; }
.kind { position: relative; border: 0; cursor: pointer; text-align: left; display: grid; gap: 4px; padding: 14px 36px 14px 16px;
        font: inherit; color: var(--ink); }
.kind .small { color: var(--ink-3); }
.kind.on { background: linear-gradient(180deg, var(--strong-a), var(--strong-b)); color: var(--strong-ink); box-shadow: var(--shadow-choc); }
.kind.on .small { color: var(--strong-ink-2); }
.kind:disabled { cursor: default; opacity: 0.55; }
.picked { position: absolute; top: 14px; right: 14px; }
.ctl { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 10px; flex-wrap: wrap; }
.small { font-size: 12px; }
@media (prefers-reduced-motion: reduce) { .meter i { transition: none; } }
</style>
