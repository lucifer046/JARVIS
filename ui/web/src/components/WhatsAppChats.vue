<!-- WhatsAppChats: which chats the WhatsApp assistant works in (v1.46 part 3, D312): any number of communities, and
     "Other groups" (groups that are in no community). Used by SettingsWhatsApp.vue, which gives it the daemon's answer
     to `whatsapp` and merges what changed back.

       <WhatsAppChats :whatsapp="whatsapp" @changed="merge" @saved="(text) => emit('saved', text)" />

     Two views in one card, like the deck's other list cards:
       - the list: one row per community (its name, how many groups are confirmed, Check name, Find groups, remove)
         and one row for Other groups, 5 rows a page;
       - the chooser: what a search found, opened from a row; tick the groups and confirm, or pick the community's
         spelling; Back returns to the list.
     The confirmed groups themselves are the tiles in the Groups card below (removed there), so no name shows twice.
     Each change goes to the daemon at once, which checks it (a name used twice is refused with its reason, shown in
     the note). Removing asks first (D262). -->
<script setup>
import { computed, reactive, ref } from "vue";
import Icon from "./Icon.vue";
import PageSlide from "./PageSlide.vue";
import Pager from "./Pager.vue";
import { confirm } from "./Confirm.vue";
import { api, manual, paged } from "../jarvis.js";

const props = defineProps({ whatsapp: { type: Object, default: () => ({}) } });
const emit = defineEmits(["changed", "saved"]);

const OTHER = ""; // the key of "Other groups" (groups in no community), as the daemon names their community
const connected = computed(() => !!props.whatsapp.connected);
const countOf = (community) => (props.whatsapp.groups || []).filter((g) => g.community === community).length;
// the list's rows: each community, then Other groups (always last, it can't be removed)
const rows = computed(() => [...(props.whatsapp.communities || []).map((name) => ({ key: name, name })),
                             { key: OTHER, name: "Other groups" }]);
const rowPages = paged(rows, 5);

const note = ref("");
const busy = ref(""); // "" or what is being looked up: "groups:<key>" or "name:<key>" (the prefix: Other groups' key is "")
const typed = ref("");
// the chooser: null (the list shows) or { key, kind: "groups" | "name", answer } for the row it was opened from
const open = ref(null);
const ticked = reactive({});
const found = computed(() => (open.value && open.value.kind === "groups" ? open.value.answer.groups : []));
const foundPages = paged(found, 8);
const tickedCount = computed(() => found.value.filter((g) => ticked[g.name]).length);

function say(text) { note.value = text; setTimeout(() => (note.value = ""), 8000); }
async function call(cmd, args, saved) {
  // Run one command; on success merge the new lists and say `saved`; a refusal's reason is shown.
  try {
    const answer = await api(cmd, args);
    emit("changed", { communities: answer.communities, groups: answer.groups });
    if (saved) emit("saved", saved);
    return answer;
  } catch (e) { say(e.message || "Couldn't do that"); return null; }
}

// ---------- the list ----------
async function add() {
  const name = typed.value.trim();
  if (name && await call("whatsapp_add_community", { name }, "Community added")) typed.value = "";
}
async function remove(name) {
  if (!(await confirm({ title: "Remove this community?", text: "Its groups are taken out too: the assistant stops reading and sending there.",
                        yes: "Remove" }))) return;
  await call("whatsapp_remove_community", { name }, "Community removed");
}

async function checkName(name) {
  // Look for the typed name in WhatsApp. Exactly one match is saved with WhatsApp's own spelling and said in the note;
  // none or several open the chooser to pick the right one.
  busy.value = `name:${name}`;
  try {
    const answer = await api("whatsapp_find_community", { name });
    if (answer.community !== name) emit("changed", await api("whatsapp")); // respelled: the saved name changed
    if (answer.matches.length === 1) say(`Found "${answer.community}" in WhatsApp.`);
    else open.value = { key: answer.community, kind: "name", answer };
  } catch (e) { say(e.message || "WhatsApp didn't answer in time"); }
  busy.value = "";
}
async function findGroups(key) {
  // List a community's groups, or the groups in no community (nothing is saved yet). Every group starts ticked.
  busy.value = `groups:${key}`;
  try {
    let answer;
    if (key === OTHER) {
      const chats = await api("whatsapp_chats");
      answer = { groups: chats.chats, scanned: chats.scanned };
    } else {
      answer = await api("whatsapp_groups", { community: key });
    }
    for (const name of Object.keys(ticked)) delete ticked[name];
    for (const g of answer.groups) ticked[g.name] = true;
    foundPages.page = 1; // a new search starts on its first page
    open.value = { key, kind: "groups", answer };
  } catch (e) { say(e.message || "WhatsApp didn't answer in time"); }
  busy.value = "";
}

// ---------- the chooser ----------
const title = computed(() => {
  // The chooser's heading: whose groups, or which name is being checked.
  if (!open.value) return "";
  if (open.value.kind === "name") return `Which community is "${open.value.key}"?`;
  return open.value.key === OTHER ? "Groups in no community" : `Groups in ${open.value.key}`;
});
const intro = computed(() => {
  // One line under the heading: what the search found.
  const o = open.value;
  if (!o) return "";
  if (o.kind === "name") return o.answer.matches.length ? "Several communities match. Pick yours:"
                                                        : `Not found among ${o.answer.scanned} chats. The communities WhatsApp shows:`;
  if (!o.answer.groups.length) return o.key === OTHER ? "No other groups to add." : `No groups of this community among ${o.answer.scanned} chats.`;
  // the template adds what to do with them; no Archived entry: nothing archived could be listed
  return `Found ${o.answer.groups.length} among ${o.answer.scanned} chats.${o.answer.archived_missing ? " No Archived folder was shown." : ""}${o.answer.archived_left_closed ? " Your Archived view couldn't be reopened." : ""}`;
});
const choices = computed(() => (open.value && open.value.kind === "name"
  ? (open.value.answer.matches.length ? open.value.answer.matches : open.value.answer.communities) : []));

function tickAll(on) { for (const g of found.value) ticked[g.name] = on; }
async function pick(chosen) {
  // Swap the typed name for the community WhatsApp shows, then back to the list.
  const name = open.value.key;
  if (await call("whatsapp_add_community", { name: chosen }, "Community saved")) {
    if (chosen !== name) await call("whatsapp_remove_community", { name });
    open.value = null;
  }
}
async function save() {
  // Confirm a community's ticked groups (the daemon keeps exactly these), or add the ticked groups in no community.
  const { key } = open.value;
  const groups = found.value.filter((g) => ticked[g.name]);
  const before = new Set((props.whatsapp.groups || []).map((g) => g.name));
  const done = key === OTHER
    ? await call("whatsapp_add_groups", { groups: groups.map((g) => ({ name: g.name })) }, "Groups saved")
    : await call("whatsapp_confirm", { community: key, groups }, "Groups saved");
  if (done) {
    open.value = null;
    await offerAuto(done.groups.filter((g) => !before.has(g.name)));
  }
}
async function offerAuto(added) {
  // F488 (the owner, 12-19: "why do I have to say go ahead if it already has a reply ready?"): a new group starts
  // read only, so Jarvis neither sends nor offers its replies there. Asked once, right after adding: yes puts the new
  // groups in Auto (replies go by themselves, within the limits); no keeps them read only. An announcements group
  // never sends by itself, so it isn't asked about.
  const asked = added.filter((g) => !g.announcements && g.mode !== "auto");
  if (!asked.length) return;
  const one = asked.length === 1;
  const yes = await confirm({ title: one ? "Reply in this new group by yourself?" : `Reply in these ${asked.length} new groups by yourself?`,
    text: `${one ? "It starts" : "They start"} read only: Jarvis reads and summarises, but sends nothing. Auto: ready replies go by themselves, within your limits; what needs you still comes to you.`,
    yes: "Auto", no: "Keep read only", danger: false });
  if (!yes) return;
  try {
    let answer = null;
    for (const g of asked) answer = await api("whatsapp_mode", { group: g.name, mode: "auto" });
    emit("changed", { groups: answer.groups }); // the mode command answers with the groups only
    emit("saved", one ? "Set to Auto" : `${asked.length} groups set to Auto`);
  } catch (e) { say(e.message || "Couldn't set Auto"); }
}
</script>

<template>
  <section class="card panel chats">
    <div class="between"><h2>Chats</h2>
      <span class="chip" :class="connected ? 'up' : ''">{{ connected ? "WhatsApp connected" : "WhatsApp not connected" }}</span></div>
    <Transition name="pop"><p v-if="note" class="note small" role="status">{{ note }}</p></Transition>

    <!-- the list: a row per community, then Other groups -->
    <template v-if="!open">
      <form class="add" @submit.prevent="add">
        <input class="field grow" v-model="typed" autocomplete="off" placeholder="Add a community (fancy fonts are fine)"
               aria-label="Community name" />
        <button class="btn small" type="submit" :disabled="!typed.trim()"><Icon name="plus" :size="14" />Add</button></form>
      <PageSlide :p="rowPages"><div class="rows">
        <div v-for="r in rowPages.shown" :key="r.key || 'other'" class="row">
          <Icon :name="r.key === OTHER ? 'chat' : 'group'" :size="16" class="faint" />
          <div class="what"><b class="ell" :title="r.name">{{ r.name }}</b>
            <span class="faint small">{{ countOf(r.key) ? `${countOf(r.key)} group${countOf(r.key) === 1 ? "" : "s"}` : "No groups yet" }}</span></div>
          <span class="acts">
            <button v-if="r.key !== OTHER" class="btn small" :disabled="!connected || !!busy" @click="checkName(r.key)">
              {{ busy === `name:${r.key}` ? "Checking…" : "Check name" }}</button>
            <button class="btn small dark" :disabled="!connected || !!busy" @click="findGroups(r.key)">
              {{ busy === `groups:${r.key}` ? "Looking…" : "Find groups" }}</button>
            <button v-if="r.key !== OTHER" type="button" class="drop" :aria-label="`Remove ${r.name}`" @click="remove(r.key)">
              <Icon name="x" :size="14" /></button>
            <span v-else class="drop-space" aria-hidden="true"></span>
          </span>
        </div>
      </div></PageSlide>
      <Pager :p="rowPages" />
      <p class="faint small">{{ connected ? "Groups are chosen here and set up in Groups below." : "Connect WhatsApp to find groups." }}
        Kept only on this {{ $pc }}. <a class="more" :href="manual('7-whatsapp')" target="_blank" rel="noopener noreferrer">More</a></p>
    </template>

    <!-- the chooser: what a search found for one row -->
    <template v-else>
      <div class="between sub">
        <b class="ell" :title="title">{{ title }}</b>
        <button class="btn small" @click="open = null"><Icon name="left" :size="14" />Back</button></div>
      <p class="faint small">{{ intro }}<template v-if="found.length"> Tick the ones {{ $name }} may read; each starts read-only.</template></p>
      <div v-if="open.kind === 'name'" class="picks">
        <button v-for="c in choices" :key="c" class="btn small pick" @click="pick(c)">{{ c }}</button></div>
      <template v-else-if="found.length">
        <div class="between tools"><span class="faint small mono">{{ tickedCount }} of {{ found.length }} ticked</span>
          <span class="acts"><button class="btn small" @click="tickAll(true)">All</button>
            <button class="btn small" @click="tickAll(false)">None</button></span></div>
        <PageSlide :p="foundPages"><div class="rows">
          <label v-for="g in foundPages.shown" :key="g.name" class="row tick">
            <input type="checkbox" v-model="ticked[g.name]" />
            <span class="what"><span class="ell" :title="g.name">{{ g.name }}</span>
              <span v-if="g.archived" class="faint small">archived</span>
              <span v-if="g.announcements" class="faint small">announcements: posts only with your yes</span></span>
          </label>
        </div></PageSlide>
        <Pager :p="foundPages" />
        <div class="steps end"><button class="btn small dark" @click="save">
          {{ open.key === OTHER ? `Add ${tickedCount} groups` : `Confirm ${tickedCount} groups` }}</button>
          <button class="btn small" @click="open = null">Cancel</button></div>
      </template>
    </template>
  </section>
</template>

<style scoped>
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
.between h2 { margin: 0; }
.small { font-size: 12px; }
.note { margin: 0 0 8px; color: var(--coral); }
.add { display: flex; gap: 8px; margin: 4px 0 8px; }
.grow { flex: 1; min-width: 0; }
.rows { display: grid; }
/* one community a row: icon, name and count, actions; the same row grid as Devices and Memory */
.row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 12px; align-items: center; padding: 10px 0;
       border-bottom: 1px solid var(--line); }
.what { display: grid; gap: 2px; min-width: 0; }
.acts { display: flex; gap: 8px; align-items: center; }
.drop, .drop-space { width: 24px; height: 24px; flex: none; }
.drop { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 0; }
.drop:hover { color: var(--red); }
.sub { margin: 0 0 4px; }
.sub b { font-size: 15px; flex: 1; }
.tools { margin: 8px 0 0; }
.tick { grid-template-columns: auto minmax(0, 1fr); cursor: pointer; font-size: 14px; }
.picks { display: grid; gap: 8px; justify-items: start; margin-top: 4px; }
.pick { overflow-wrap: anywhere; text-align: left; }
.steps { display: flex; gap: 10px; flex-wrap: wrap; }
.end { margin-top: auto; padding-top: 12px; } /* at the card's bottom, level with its partner */
</style>
