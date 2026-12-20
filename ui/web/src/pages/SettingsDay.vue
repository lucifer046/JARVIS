<!-- Settings → Day (v1.35, D183; its own file like SettingsWhatsApp.vue, so Settings.vue stays small): the daily work
     limit, the proactive mind (D325: one switch, the brain, what it may read, and your own words about what matters), the briefing and wrap-up (v1.41: whose mail it reads) and the calendars
     with their reminders (v1.41, D273: each calendar's Chrome profile and secret iCal address). Loads its own data and reloads
     when a setting changes anywhere (voice, the phone). Emits "saved" with a short text for the page's "Saved" chip.
     The no-cheat rule: once today's work time is used up, loosening the limit here asks "are you sure?" first. -->
<script setup>
import { computed, onMounted, ref, watch } from "vue";
import Dropdown from "../components/Dropdown.vue"; // D275: never the browser's <select>
import Seg from "../components/Seg.vue";
import { confirm } from "../components/Confirm.vue"; // D262: ask before removing
import TimeField from "../components/TimeField.vue"; // D260: the deck's own time picker
import { api, jarvis, manual } from "../jarvis.js";

const emit = defineEmits(["saved"]);
const settings = ref({});
const secrets = ref({}); // which keys are set (never their values): the calendars' addresses among them
const today = ref(null);
const chrome = ref([]); // your Chrome profiles, for the mail and calendar choices (v1.41)

async function load() {
  const all = await api("settings").catch(() => ({}));
  settings.value = all.settings || {};
  secrets.value = all.secrets || {};
  today.value = await api("day").catch(() => null);
}
async function loadProfiles() {
  // the Browser page's list; a profile is kept by its own name ("Work"), as Jarvis says it
  const info = await api("browser").catch(() => ({ profiles: [] }));
  chrome.value = (info.profiles || []).filter((p) => p.browser === "Chrome");
}
onMounted(() => { load(); loadProfiles(); });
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
async function setWork(key, value) {
  // the deck's own box (D262; it was the browser's confirm)
  if (loosens(key, value) && !(await confirm({ title: "Loosen the limit?", yes: "Loosen it", danger: false,
                                               text: "Your work time is already used up today." }))) {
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

// ---------- briefing mail and calendars (v1.41, D273) ----------
const cal = computed(() => settings.value.calendar || {});
const mailProfiles = computed(() => routines.value.mail_profiles || []);
// a saved value may be a profile's folder ("Default") from before v1.41: it counts as that profile
const sameProfile = (saved, p) => saved === p.name || saved === p.directory;
const mailOn = (p) => mailProfiles.value.some((saved) => sameProfile(saved, p));
function toggleMail(p) {
  const kept = mailProfiles.value.filter((saved) => !sameProfile(saved, p));
  set("routines.mail_profiles", mailOn(p) ? kept : [...kept, p.name]);
}
const SLOTS = 4; // calendars at most; slot 1's address is CALENDAR_ICS, slot n's CALENDAR_ICS_n
const keyOf = (slot) => (slot === 1 ? "CALENDAR_ICS" : `CALENDAR_ICS_${slot}`);
const calProfiles = computed(() => cal.value.profiles || []);
const extraRow = ref(0); // a slot shown by "Add a calendar" before anything is saved in it
// the slots in use (a profile or an address), plus the one being added
const slots = computed(() => Array.from({ length: SLOTS }, (_, n) => n + 1)
  .filter((slot) => calProfiles.value[slot - 1] || secrets.value[keyOf(slot)] || slot === extraRow.value));
const freeSlot = computed(() => Array.from({ length: SLOTS }, (_, n) => n + 1)
  .find((slot) => !slots.value.includes(slot)));
const address = ref({}); // slot -> the address being typed (sent once, never shown back)
// each calendar's profile, in the deck's own dropdown (D275)
const profileChoices = computed(() => [{ value: "", label: "Profile: the default" },
                                       ...chrome.value.map((p) => ({ value: p.name, label: p.name }))]);
const profileName = (saved) => (chrome.value.find((p) => sameProfile(saved, p)) || {}).name || saved || "";
function setCalProfile(slot, name) {
  const list = Array.from({ length: Math.max(slot, calProfiles.value.length) }, (_, n) => calProfiles.value[n] || "");
  list[slot - 1] = name;
  while (list.length && !list[list.length - 1]) list.pop(); // no empty slots at the end
  set("calendar.profiles", list);
}
async function saveAddress(slot) {
  const value = (address.value[slot] || "").trim();
  if (!value) return;
  try {
    await api("set_secret", { name: keyOf(slot), value });
    emit("saved", "Saved");
  } catch (e) { emit("saved", e.message || "Not saved"); }
  address.value[slot] = "";
  await load();
}
async function removeCalendar(slot) {
  if (!(await confirm({ title: "Remove this calendar?", yes: "Remove",
                        text: "Its address and profile are forgotten; its events are no longer said or reminded." }))) return;
  if (secrets.value[keyOf(slot)]) await api("set_secret", { name: keyOf(slot), value: "" }).catch(() => {});
  if (extraRow.value === slot) extraRow.value = 0;
  setCalProfile(slot, "");
}
const setMuted = (text) => set("calendar.muted", text.split(",").map((t) => t.trim()).filter(Boolean));

// ---------- looking after you (D325: the mind decides; you say what matters in your own words) ----------
const BRAINS = [{ value: "sonnet", label: "Sonnet (judges best)" }, { value: "haiku", label: "Haiku (costs less)" }];
const setSpeak = (key, value) => set(`proactive.${key}`, value);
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
        <label>Put work away after (min, 0 = never)<input class="field" type="number" min="0" max="240"
               :value="work.offer_after_minutes" @change="(e) => setNumber('worktime.offer_after_minutes', e.target.value, 0, 240)" /></label>
        <label>Chrome profiles that are work<input class="field" :value="(work.profiles || []).join(', ')"
               @change="(e) => setList('worktime.profiles', e.target.value)" /></label>
        <label>Chrome profiles that are study<input class="field" :value="(work.study_profiles || []).join(', ')"
               @change="(e) => setList('worktime.study_profiles', e.target.value)" /></label>
        <label>Study words (in a title or video channel)<input class="field"
               :value="(work.study_words || []).join(', ')" @change="(e) => setList('worktime.study_words', e.target.value)" /></label>
        <label>Study sites<input class="field"
               :value="(work.study_sites || []).join(', ')" @change="(e) => setList('worktime.study_sites', e.target.value)" /></label>
        <label class="as-field">Let Claude judge other windows by title (sends the title)
          <Seg :model-value="work.study_judge !== false" :options="ON_OFF" @update:model-value="(v) => setWork('worktime.study_judge', v)" /></label>
        <label>Sites that never count as work<input class="field" :value="(work.exclude || []).join(', ')"
               @change="(e) => setList('worktime.exclude', e.target.value)" /></label>
        <label>Study goal (minutes a day; 0 = none)<input class="field" type="number" min="0" max="960"
               :value="work.study_goal_minutes" @change="(e) => setNumber('worktime.study_goal_minutes', e.target.value, 0, 960)" /></label>
        <label>Study goal done by<TimeField :model-value="work.study_by" label="Study goal done by"
               @change="(v) => set('worktime.study_by', v)" /></label>
      </div>
      <p class="faint small">Resets at midnight. "Twenty more minutes" works twice a day. Study words and sites don't count
        in Work. <a class="more" :href="manual('work-limit')" target="_blank" rel="noopener noreferrer">More</a></p>
    </section>

    <!-- ---------- looking after you ---------- -->
    <section class="card">
      <div class="between"><h2>Looking after you by itself</h2>
        <Seg :model-value="!!routines.proactive" :options="ON_OFF" @update:model-value="(v) => set('routines.proactive', v)" /></div>
      <div class="fields three">
        <label>The brain that decides<Dropdown :model-value="speak.model || 'sonnet'" :options="BRAINS"
               label="The brain that decides" @change="(v) => setSpeak('model', v)" /></label>
        <label class="as-field">Read the start of new messages
          <Seg :model-value="speak.read_messages !== false" :options="ON_OFF" @update:model-value="(v) => setSpeak('read_messages', v)" /></label>
        <label class="as-field">Read errors in my terminal or editor
          <Seg :model-value="!!speak.watch_screen" :options="ON_OFF" @update:model-value="(v) => setSpeak('watch_screen', v)" /></label>
        <label class="as-field">Lock the PC when I leave with my phone
          <Seg :model-value="speak.lock_on_leave !== false" :options="ON_OFF" @update:model-value="(v) => setSpeak('lock_on_leave', v)" /></label>
        <label>Focus mode lasts (minutes, when you don't say)<input class="field" type="number" min="5" max="240"
               :value="speak.focus_minutes" @change="(e) => setNumber('proactive.focus_minutes', e.target.value, 5, 240)" /></label>
        <label>Most looks a day<input class="field" type="number" min="20" max="2000"
               :value="speak.max_looks" @change="(e) => setNumber('proactive.max_looks', e.target.value, 20, 2000)" /></label>
      </div>
      <label class="guide">What matters to me, in my own words
        <textarea class="field" rows="3" maxlength="2000" :value="speak.guide"
                  placeholder="e.g. Tell me at once when Rahul messages. Don't mention breaks before 6 PM."
                  @change="(e) => setSpeak('guide', e.target.value.trim())"></textarea></label>
      <p class="faint small">It decides what is worth saying, and learns from "not now". It waits during calls, films and focus.
        <a class="more" :href="manual('speaking-up-by-itself')" target="_blank" rel="noopener noreferrer">More</a></p>
    </section>

    <!-- ---------- briefing and wrap-up ---------- -->
    <section class="card">
      <h2>Briefing and wrap-up</h2>
      <div class="fields three">
        <!-- D201: a time (HH:MM) or a word; blank means the default (09:00, 22:30), so the words switch them off -->
        <label>Morning briefing at (HH:MM, or "first" for your first time at the computer)<input class="field"
               placeholder="09:00" :value="routines.briefing_at" @change="(e) => set('routines.briefing_at', e.target.value.trim())" /></label>
        <label>Evening wrap-up at (HH:MM, or "off" for only when you ask)<input class="field"
               placeholder="22:30" :value="routines.wrapup_at" @change="(e) => set('routines.wrapup_at', e.target.value.trim())" /></label>
        <label class="as-field">The briefing says today's calendar events
          <Seg :model-value="!!routines.briefing_calendar" :options="ON_OFF" @update:model-value="(v) => set('routines.briefing_calendar', v)" /></label>
      </div>
      <!-- v1.41 (D273): one or more profiles; important mail only (Meet updates, recordings, newsletters are skipped) -->
      <div class="pick">
        <span class="small muted">The briefing reads important unread mail from</span>
        <button v-for="p in chrome" :key="p.directory" type="button" class="chip pickable" :class="{ up: mailOn(p) }"
                :aria-pressed="mailOn(p)" @click="toggleMail(p)">{{ p.name }}</button>
        <span v-if="!chrome.length" class="faint small">no Chrome profiles found</span>
      </div>
      <p class="faint small">Say "brief me" or "wrap up my day" any time. Only mail that matters is mentioned.</p>
    </section>

    <!-- ---------- calendars and reminders (v1.41, D273) ---------- -->
    <section class="card">
      <h2>Calendars and reminders</h2>
      <div class="fields">
        <label>Remind me before an event (minutes)<input class="field" type="number" min="1" max="60"
               :value="cal.lead_minutes" @change="(e) => setNumber('calendar.lead_minutes', e.target.value, 1, 60)" /></label>
        <label class="as-field">Again when a meeting starts, if I haven't joined
          <Seg :model-value="!!cal.at_start" :options="ON_OFF" @update:model-value="(v) => set('calendar.at_start', v)" /></label>
        <label class="as-field">Mic and camera off when {{ $name }} joins
          <Seg :model-value="!!cal.join_muted" :options="ON_OFF" @update:model-value="(v) => set('calendar.join_muted', v)" /></label>
        <label>Never remind me about (event names, comma separated)<input class="field" :value="(cal.muted || []).join(', ')"
               @change="(e) => setMuted(e.target.value)" /></label>
      </div>
      <div class="cals">
        <div v-for="slot in slots" :key="slot" class="calrow inset">
          <Dropdown :model-value="profileName(calProfiles[slot - 1])" :options="profileChoices"
                    :label="`Calendar ${slot}: its Chrome profile`" @change="(v) => setCalProfile(slot, v)" />
          <form class="addr" @submit.prevent="saveAddress(slot)">
            <input class="field" type="password" autocomplete="off" v-model="address[slot]"
                   :aria-label="`Calendar ${slot}: its secret address in iCal format`"
                   :placeholder="secrets[keyOf(slot)] ? 'Address saved: paste to replace' : 'Secret address in iCal format'" />
            <button class="btn small" type="submit" :disabled="!address[slot]">Save</button>
          </form>
          <span class="chip" :class="secrets[keyOf(slot)] ? 'up' : 'warn'">{{ secrets[keyOf(slot)] ? "reminders on" : "briefing only" }}</span>
          <button class="btn small no" type="button" @click="removeCalendar(slot)">Remove</button>
        </div>
        <button v-if="freeSlot" class="btn small" type="button" @click="extraRow = freeSlot">Add a calendar</button>
      </div>
      <p class="faint small">Google Calendar → Settings → your calendar → Integrate calendar → "Secret address in iCal
        format". Keep it private. <a class="more" :href="manual('calendars-and-meeting-reminders')" target="_blank" rel="noopener noreferrer">More</a></p>
    </section>
  </div>
</template>

<style scoped>
.stack { display: grid; gap: 18px; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }
.between h2 { margin: 0; }
.today { padding: 12px 14px; display: grid; gap: 8px; margin-bottom: 14px; }
.row { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
.meter { height: 6px; background: var(--grid); overflow: hidden; }
.meter i { display: block; height: 100%; background: var(--signal); box-shadow: 0 0 8px var(--signal); transition: width var(--mid) var(--ease); }
.meter.over i { background: var(--coral); }
/* four fields a row on a laptop and up, so every row is full and the boxes of a row line up (theme.css) */
.fields { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px 18px; margin-bottom: 12px; }
@media (max-width: 1100px) { .fields { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 640px) { .fields { grid-template-columns: minmax(0, 1fr); } }
.as-field .seg { justify-self: start; }
.fields.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
@media (max-width: 1100px) { .fields.three { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 640px) { .fields.three { grid-template-columns: minmax(0, 1fr); } }
/* v1.41: the profiles the briefing reads mail from, as tags you switch on and off */
.pick { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-bottom: 12px; }
.pickable { cursor: pointer; background: none; font: 500 12px var(--mono); padding: 6px 10px; }
.pickable:hover { color: var(--text); }
.cals { display: grid; gap: 10px; margin-bottom: 12px; justify-items: start; }
.calrow { display: grid; grid-template-columns: 200px minmax(0, 1fr) auto auto; gap: 10px; align-items: center;
          padding: 10px 12px; width: 100%; }
.addr { display: flex; gap: 8px; min-width: 0; }
.addr .field { flex: 1; }
@media (max-width: 900px) { .calrow { grid-template-columns: minmax(0, 1fr); } }
.fields label { display: grid; gap: 6px; font-size: 13px; color: var(--ink-2); }
/* the guide: your own words, the width of the card */
.guide { display: grid; gap: 6px; font-size: 13px; color: var(--ink-2); margin-bottom: 12px; }
.guide textarea { resize: vertical; min-height: 64px; }
.ctl { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-top: 10px; flex-wrap: wrap; }
.small { font-size: 12px; }
@media (prefers-reduced-motion: reduce) { .meter i { transition: none; } }
</style>
