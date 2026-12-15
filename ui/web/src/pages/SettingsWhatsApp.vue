<!-- Settings → WhatsApp (v1.19, own file since D118 so Settings.vue stays small): which community the assistant
     works in and how to find it and its groups; "Watch my groups" and what was sent today; the groups as tiles with
     their mode (filtered, in pages); the limits for replies sent by themselves; topics that always ask and a rule per person (D314).
     Loads its own data. Emits "saved" with a short text for the page's "Saved" chip. -->
<script setup>
import { computed, onMounted, reactive, ref } from "vue";
import Icon from "../components/Icon.vue";
import PageSlide from "../components/PageSlide.vue";
import Pager from "../components/Pager.vue";
import Dropdown from "../components/Dropdown.vue"; // D275: the deck's own choice list
import Seg from "../components/Seg.vue";
import TimeField from "../components/TimeField.vue"; // D260: the deck's own time picker
import { api, counted, manual, paged } from "../jarvis.js";

const emit = defineEmits(["saved"]);
const whatsapp = ref({});
const sent = ref([]);

async function load() {
  // The assistant's settings and what it sent today (kept in Jarvis's memory only).
  whatsapp.value = await api("whatsapp").catch(() => ({}));
  sent.value = await api("whatsapp_sent").catch(() => []);
  editLimits();
}
onMounted(load);
const merge = (answer) => (whatsapp.value = { ...whatsapp.value, ...answer }); // the daemon answers with what changed
const waNote = ref("");
function note(text) { waNote.value = text; setTimeout(() => (waNote.value = ""), 8000); }

// ---------- community: switch to another (its groups are confirmed again, starting read-only) ----------
const community = ref("");
async function saveCommunity() {
  try {
    merge(await api("whatsapp_community", { name: community.value }));
    community.value = "";
    communityFound.value = false; // a new name must be found in WhatsApp again
    search.value = null;
    found.value = null;
    emit("saved", "Community saved");
  } catch (e) { note(e.message); }
}
// Two steps (the owner's request): 1. find the typed community in WhatsApp (saved with WhatsApp's own
// spelling when exactly one matches), which unlocks 2. find all its groups, tick them, confirm.
const search = ref(null); // the answer of step 1: {matches, communities, scanned}
const communityFound = ref(false);
const found = ref(null); // step 2: null = not looked yet; [] = none found
const scanned = ref(0);
const ticked = reactive({});
const finding = ref(""); // "" | "community" | "groups": which search is running
async function findCommunity() {
  finding.value = "community";
  found.value = null;
  try {
    search.value = await api("whatsapp_find_community");
    communityFound.value = search.value.matches.length === 1;
    if (communityFound.value) merge({ community: search.value.community });
  } catch (e) { note(e.message || "WhatsApp didn't answer in time"); }
  finding.value = "";
}
async function pickCommunity(name) {
  // one of the communities WhatsApp shows: switch to it, then look again (it will match exactly)
  community.value = name;
  await saveCommunity();
  await findCommunity();
}
async function findGroups() {
  finding.value = "groups";
  try {
    const answer = await api("whatsapp_groups");
    found.value = answer.groups;
    scanned.value = answer.scanned;
    for (const g of found.value) ticked[g.name] = true;
  } catch (e) { note(e.message || "WhatsApp didn't answer in time"); }
  finding.value = "";
}
async function confirmGroups() {
  merge(await api("whatsapp_confirm", { groups: found.value.filter((g) => ticked[g.name]) }).catch(() => ({})));
  found.value = null;
  emit("saved", "Groups saved");
}

// ---------- groups: tiles with their mode, a mode filter, 9 per page ----------
// a group's mode (part 6): what Jarvis may do there. Auto never for the announcements group (your answer, D103)
const MODES = [{ value: "off", label: "Off" }, { value: "read", label: "Read only" },
               { value: "draft", label: "Drafts" }, { value: "auto", label: "Auto" }];
const groups = computed(() => whatsapp.value.groups || []);
const mode = ref("all");
const MODE_FILTER = computed(() => counted([{ value: "all", label: "All" }, ...MODES], groups.value, (g) => g.mode));
const shownGroups = computed(() => mode.value === "all" ? groups.value : groups.value.filter((g) => g.mode === mode.value));
const groupPages = paged(shownGroups, 9);
async function setMode(group, value) {
  try {
    merge(await api("whatsapp_mode", { group: group.name, mode: value }));
    emit("saved", "Saved");
  } catch (e) { note(e.message || "Couldn't change that"); }
}

// ---------- "Watch my groups" (D114, F77): on = periodic AND real-time checks with auto replies; off = none ----------
const PERIODIC = [{ value: "off", label: "Off" }, { value: "on", label: "On" }];
const periodic = computed(() => ((whatsapp.value.periodic || {}).enabled ? "on" : "off"));
async function setPeriodic(value) {
  try {
    merge(await api("whatsapp_periodic", { enabled: value === "on", minutes: 5 }));
    emit("saved", "Saved");
  } catch (e) { note(e.message || "Couldn't change that"); }
}
const sentPages = paged(sent, 4);
// the community at a glance (D257): what the card would otherwise leave empty beside the longer Watch card
const glance = computed(() => {
  const by = (m) => groups.value.filter((g) => g.mode === m).length;
  const l = whatsapp.value.limits || {};
  return [["Groups", groups.value.length], ["Auto", by("auto")], ["Drafts", by("draft")], ["Read only", by("read")],
          ["Sent today", sent.value.length], ["Per hour, at most", l.per_hour ?? "—"],
          ["Quiet hours", l.quiet_from ? `${l.quiet_from}–${l.quiet_to}` : "—"], ["Watching", periodic.value === "on" ? "on" : "off"]];
});

// ---------- limits (part 6): a working copy you edit, saved in one go (the daemon checks every value) ----------
const limits = reactive({ topics: [] });
const newTopic = ref("");
const newPerson = ref("");
const RULES = [{ value: "ask", label: "Always ask me" }, { value: "draft", label: "Draft, never send" },
               { value: "skip", label: "Leave out of summaries" }];
function editLimits() {
  // Fill the working copy from what Jarvis has saved.
  const l = whatsapp.value.limits || {};
  Object.assign(limits, { max_chars: l.max_chars, max_age_hours: l.max_age_hours, per_check: l.per_check,
                          per_hour: l.per_hour, quiet_from: l.quiet_from, quiet_to: l.quiet_to, undo_minutes: l.undo_minutes,
                          context_messages: whatsapp.value.context_messages,
                          topics: [...(l.always_ask_topics || [])] });
}
function addTopic() {
  // Add a topic once (any capitals).
  const name = newTopic.value.trim();
  if (name && !limits.topics.some((x) => x.toLowerCase() === name.toLowerCase())) limits.topics.push(name);
  newTopic.value = "";
}
async function savePeople(people) {
  // D314: each change to the list of people is saved at once (the daemon checks it); a refusal shows its reason.
  try { merge(await api("whatsapp_people", { people })); emit("saved", "Saved"); }
  catch (e) { note(e.message || "Couldn't save the people"); }
}
function addPerson() {
  // A new person starts with "Always ask me", the safest rule; the same name twice is ignored (any capitals).
  const name = newPerson.value.trim();
  const people = whatsapp.value.people || [];
  newPerson.value = "";
  if (name && !people.some((p) => p.name.toLowerCase() === name.toLowerCase())) savePeople([...people, { name, rule: "ask" }]);
}
const setRule = (index, rule) => savePeople((whatsapp.value.people || []).map((p, i) => (i === index ? { ...p, rule } : p)));
const removePerson = (index) => savePeople((whatsapp.value.people || []).filter((_, i) => i !== index));
async function saveLimits() {
  try {
    merge(await api("whatsapp_limits", { limits: {
      max_chars: Number(limits.max_chars), max_age_hours: Number(limits.max_age_hours), per_check: Number(limits.per_check),
      per_hour: Number(limits.per_hour), quiet_from: limits.quiet_from, quiet_to: limits.quiet_to,
      undo_minutes: Number(limits.undo_minutes),
      context_messages: Number(limits.context_messages), always_ask_topics: limits.topics } }));
    editLimits();
    emit("saved", "Saved");
  } catch (e) { note(e.message || "Couldn't save the limits"); }
}
</script>

<template>
  <div class="wa">
    <Transition name="pop"><p v-if="waNote" class="card note">{{ waNote }}</p></Transition>

    <div class="row2">
      <!-- community and the two finding steps -->
      <section class="card panel">
        <div class="between"><h2>Community</h2>
          <span class="chip" :class="whatsapp.connected ? 'up' : ''">{{ whatsapp.connected ? "WhatsApp connected" : "WhatsApp not connected" }}</span></div>
        <b class="community">{{ whatsapp.community || "Not chosen yet" }}</b>
        <form class="add" @submit.prevent="saveCommunity">
          <input class="field grow" v-model="community" autocomplete="off" placeholder="Another community (fancy fonts are fine)" />
          <button class="btn small dark" type="submit" :disabled="!community.trim()">Switch</button></form>
        <p class="faint small">Kept only on this {{ $pc }}. Switching clears the groups.</p>
        <div class="steps">
          <button class="btn small" :disabled="!whatsapp.connected || !whatsapp.community || !!finding" @click="findCommunity">
            {{ finding === "community" ? "Looking through your chats…" : "1. Find my community" }}</button>
          <button class="btn small" :class="{ dark: communityFound }" :disabled="!communityFound || !!finding" @click="findGroups">
            {{ finding === "groups" ? "Looking through your chats…" : "2. Find all its groups" }}</button>
        </div>
        <div v-if="search" class="found">
          <p v-if="communityFound" class="small"><span class="chip up">found</span> in WhatsApp
            (looked through {{ search.scanned }} chats). Now find its groups.</p>
          <template v-else>
            <p class="small">{{ search.matches.length ? "Several communities match. Pick yours:" :
              `Not found among ${search.scanned} chats. The communities WhatsApp shows (pick yours):` }}</p>
            <button v-for="name in (search.matches.length ? search.matches : search.communities)" :key="name"
                    class="btn small pick" @click="pickCommunity(name)">{{ name }}</button>
            <p v-if="!search.matches.length && !search.communities.length" class="faint small">WhatsApp shows no communities in your chat list.</p>
          </template>
        </div>
        <div v-if="found" class="found">
          <p class="faint small">{{ found.length ? `Found ${found.length} groups among ${scanned} chats. Tick the ones ${$name} may read; each starts read-only.`
                                                   : `No groups of this community among ${scanned} chats.` }}</p>
          <label v-for="g in found" :key="g.name" class="tick">
            <input type="checkbox" v-model="ticked[g.name]" /> {{ g.name }}
            <span v-if="g.announcements" class="faint small">announcements: posts only with your yes</span></label>
          <button v-if="found.length" class="btn small dark" @click="confirmGroups">Confirm these groups</button>
        </div>
        <div v-if="!found" class="glance">
          <div v-for="[label, value] in glance" :key="label" class="kv"><span class="lbl">{{ label }}</span><span class="m11">{{ value }}</span></div>
        </div>
      </section>

      <!-- watching, and what was sent today -->
      <section class="card panel">
        <div class="between"><h2>Watch my groups</h2><Seg :model-value="periodic" :options="PERIODIC" @update:model-value="setPeriodic" /></div>
        <p class="faint small">On: checks every 5 min and replies in Auto groups (not in quiet hours). Off: only when you ask.</p>
        <div class="between gap"><h2>Sent today</h2><button class="btn small" @click="load">Refresh</button></div>
        <PageSlide :p="sentPages"><div>
          <div v-for="(s, i) in sentPages.shown" :key="i" class="sent">
            <span class="faint small mono">{{ s.time }}</span>
            <span class="chip" :class="s.deleted ? 'down' : s.status === 'sent' ? 'up' : ''">
              {{ s.deleted ? "deleted" : s.status === "sent" ? "sent" : "no tick yet" }}</span>
            <span><b>{{ s.group }}</b><br />{{ s.text }}</span>
          </div>
        </div></PageSlide>
        <p v-if="!sent.length" class="faint small">Nothing sent today.</p>
        <p class="faint small">Sent only after your yes. "Undo that" within {{ whatsapp.limits?.undo_minutes ?? 10 }} min deletes it.</p>
        <Pager :p="sentPages" />
      </section>
    </div>

    <!-- the groups, as tiles -->
    <section class="card panel">
      <div class="between"><h2>Groups</h2><Seg v-if="groups.length" v-model="mode" :options="MODE_FILTER" /></div>
      <p v-if="!groups.length" class="faint small">None confirmed yet. Use the two steps above.</p>
      <PageSlide :p="groupPages" :k="mode"><div class="tiles">
        <div v-for="g in groupPages.shown" :key="g.name" class="tile inset" :class="{ auto: g.mode === 'auto' }">
          <div class="gname" :title="g.name"><i v-if="g.mode === 'auto'" class="led"></i>{{ g.name }}</div>
          <span v-if="g.announcements" class="faint small">announcements: posts only with your yes</span>
          <Seg :model-value="g.mode" :options="g.announcements ? MODES.slice(0, 3) : MODES" @update:model-value="(m) => setMode(g, m)" />
        </div>
      </div></PageSlide>
      <p v-if="groups.length" class="faint small legend">
        <b>Read only</b>: tells you what needs you. <b>Drafts</b>: writes replies, you send. <b>Auto</b>: sends everyday replies;
        anything sensitive comes to you. <a class="more" :href="manual('7-whatsapp')" target="_blank" rel="noopener noreferrer">More</a></p>
      <Pager :p="groupPages" />
    </section>

    <div class="row2">
      <section class="card panel">
        <h2>Limits for replies sent by themselves</h2>
        <div class="limits">
          <label>Longest reply (characters)<input class="field" type="number" min="20" max="1000" v-model="limits.max_chars" /></label>
          <label>Only to messages from the last (hours)<input class="field" type="number" min="1" max="48" v-model="limits.max_age_hours" /></label>
          <label>At most per check<input class="field" type="number" min="1" max="10" v-model="limits.per_check" /></label>
          <label>At most per hour<input class="field" type="number" min="1" max="50" v-model="limits.per_hour" /></label>
          <label>Quiet from<TimeField v-model="limits.quiet_from" label="Quiet from" /></label>
          <label>Quiet until<TimeField v-model="limits.quiet_to" label="Quiet until" /></label>
          <label>Messages read per group<input class="field" type="number" min="50" max="100" v-model="limits.context_messages" /></label>
          <label>Delete my sent message within (minutes)<input class="field" type="number" min="1" max="60" v-model="limits.undo_minutes" /></label>
        </div>
        <div class="steps end"><button class="btn small dark" @click="saveLimits">Save limits</button>
          <button class="btn small" @click="editLimits">Undo changes</button></div>
      </section>

      <section class="card panel">
        <h2>Always ask me about</h2>
        <p class="faint small lead">These never get an automatic reply, even in Auto groups.</p>
        <span class="label">These topics</span>
        <form class="add" @submit.prevent="addTopic">
          <input class="field grow" v-model="newTopic" placeholder="Add a topic (e.g. budget)" />
          <button class="btn small" type="submit"><Icon name="plus" :size="14" />Add</button></form>
        <div class="names"><span v-for="(t, i) in limits.topics" :key="t" class="name chip">{{ t }}
          <button type="button" :aria-label="`Remove ${t}`" @click="limits.topics.splice(i, 1)"><Icon name="x" :size="12" /></button></span></div>
        <p v-if="!limits.topics.length" class="faint small">No topics yet.</p>
        <span class="label later">A rule for each person</span>
        <form class="add" @submit.prevent="addPerson">
          <input class="field grow" v-model="newPerson" placeholder="Add a name as WhatsApp shows it" />
          <button class="btn small" type="submit"><Icon name="plus" :size="14" />Add</button></form>
        <div v-for="(p, i) in whatsapp.people || []" :key="p.name" class="person">
          <span class="pname">{{ p.name }}</span>
          <Dropdown :modelValue="p.rule" :options="RULES" :label="`Rule for ${p.name}`" @change="(rule) => setRule(i, rule)" />
          <button type="button" class="drop" :aria-label="`Remove ${p.name}`" @click="removePerson(i)"><Icon name="x" :size="12" /></button></div>
        <p v-if="!(whatsapp.people || []).length" class="faint small">Nobody yet.</p>
        <p class="faint small end">Topics are saved with "Save limits"; people at once.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.wa { display: grid; gap: 18px; }
.note { padding: 12px 16px; margin: 0; }
.row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; align-items: stretch; } /* paired cards end level */
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
.between h2 { margin: 0; }
.small { font-size: 12px; }
.gap { margin-top: 18px; }
.later { display: block; margin-top: 16px; }
.lead { margin: 0 0 14px; }
.end { margin-top: auto; padding-top: 10px; } /* sits at the card's bottom, level with its partner */
.community { font-size: 16px; overflow-wrap: anywhere; }
.add { display: flex; gap: 8px; margin: 10px 0 8px; }
.grow { flex: 1; }
.steps { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 4px; }
.found { display: grid; gap: 8px; margin: 12px 0 0; justify-items: start; }
.pick { overflow-wrap: anywhere; text-align: left; }
.tick { display: flex; gap: 10px; align-items: center; font-size: 14px; overflow-wrap: anywhere; }
.sent { display: grid; grid-template-columns: auto auto 1fr; gap: 10px; align-items: start; padding: 8px 0; font-size: 14px;
        overflow-wrap: anywhere; border-bottom: 1px solid var(--line); }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 10px; }
/* the mode switch at the tile's bottom, so tiles of a row line up even when one has a note (D257) */
.tile { padding: 12px 14px; display: grid; gap: 8px; justify-items: start; align-content: space-between; min-width: 0; }
.glance { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px 12px; margin-top: auto; padding-top: 18px; }
.tile.auto { box-shadow: var(--shadow-inset), 0 0 0 1px var(--led-glow); } /* auto groups send by themselves: lit */
.gname { display: flex; align-items: center; gap: 8px; max-width: 100%; font-weight: 600; font-size: 14px;
         overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.legend { margin: 14px 0 0; line-height: 1.5; }
.limits { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 10px 16px; margin: 4px 0 6px; }
.limits label { display: grid; gap: 6px; font-size: 13px; }
.names { display: flex; flex-wrap: wrap; gap: 8px; }
.name { height: 28px; padding: 0 6px 0 12px; font-weight: 500; color: var(--text); background: var(--grid); }
.name button { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.name button:hover { color: var(--red); }
.person { display: grid; grid-template-columns: 1fr minmax(150px, 190px) auto; gap: 10px; align-items: center; padding: 6px 0;
          border-bottom: 1px solid var(--line); }
.pname { font-size: 14px; overflow-wrap: anywhere; }
.drop { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.drop:hover { color: var(--red); }
@media (max-width: 900px) { .row2 { grid-template-columns: 1fr; } }
</style>
