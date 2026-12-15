<!-- WhatsAppChats: which chats the WhatsApp assistant works in (v1.46 part 3, D312): any number of communities, each
     with the groups you confirmed, and "Other groups" (groups that are in no community). Used by SettingsWhatsApp.vue,
     which gives it the daemon's answer to `whatsapp` and merges what changed back.

       <WhatsAppChats :whatsapp="whatsapp" @changed="merge" @saved="(text) => emit('saved', text)" />

     Steps: add a community's name, "Find it" (saved with WhatsApp's own spelling), "Find its groups", tick, confirm.
     "Other groups": "Find my groups" lists the groups in no community, tick, add. Each change goes to the daemon at
     once, which checks it (a name used twice is refused with its reason, shown in the note). Removing asks first (D262). -->
<script setup>
import { computed, reactive, ref } from "vue";
import Icon from "./Icon.vue";
import { confirm } from "./Confirm.vue";
import { api, manual } from "../jarvis.js";

const props = defineProps({ whatsapp: { type: Object, default: () => ({}) } });
const emit = defineEmits(["changed", "saved"]);

const communities = computed(() => props.whatsapp.communities || []);
const connected = computed(() => !!props.whatsapp.connected);
const groupsOf = (name) => (props.whatsapp.groups || []).filter((g) => g.community === name);
const standalone = computed(() => groupsOf(""));

const note = ref("");
const busy = ref(""); // "" or what is being looked up: the community's name, or "other"
const typed = ref("");
// what each search found, by community ("" = Other groups): {matches?, communities?, groups, scanned}; ticks by name
const search = reactive({});
const found = reactive({});
const ticked = reactive({});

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

async function add() {
  const name = typed.value.trim();
  if (name && await call("whatsapp_add_community", { name }, "Community added")) typed.value = "";
}
async function remove(name) {
  if (!(await confirm({ title: "Remove this community?", text: "Its groups are taken out too: the assistant stops reading and sending there.",
                        yes: "Remove" }))) return;
  delete found[name];
  delete search[name];
  await call("whatsapp_remove_community", { name }, "Community removed");
}
async function removeGroup(group) {
  if (!(await confirm({ title: "Remove this group?", text: "The assistant stops reading and sending there.", yes: "Remove" }))) return;
  await call("whatsapp_remove_group", { group }, "Group removed");
}

async function findCommunity(name) {
  // 1. look for the typed name in WhatsApp; exactly one match is saved with WhatsApp's own spelling
  busy.value = name;
  try {
    const answer = await api("whatsapp_find_community", { name });
    search[answer.community] = answer;
    if (answer.community !== name) { // respelled: the saved name changed
      emit("changed", await api("whatsapp"));
    }
  } catch (e) { say(e.message || "WhatsApp didn't answer in time"); }
  busy.value = "";
}
async function pick(name, chosen) {
  // none or several matched: swap the typed name for one WhatsApp shows
  if (await call("whatsapp_add_community", { name: chosen })) { await call("whatsapp_remove_community", { name }); delete search[name]; }
}
async function findGroups(name) {
  // 2. list that community's groups (nothing saved yet); all start ticked
  busy.value = name;
  try {
    const answer = await api("whatsapp_groups", { community: name });
    found[name] = answer;
    for (const g of answer.groups) ticked[`${name}/${g.name}`] = true;
  } catch (e) { say(e.message || "WhatsApp didn't answer in time"); }
  busy.value = "";
}
async function confirmGroups(name) {
  const groups = found[name].groups.filter((g) => ticked[`${name}/${g.name}`]);
  if (await call("whatsapp_confirm", { community: name, groups }, "Groups saved")) delete found[name];
}

async function findOther() {
  busy.value = "other";
  try {
    const answer = await api("whatsapp_chats");
    found[""] = { groups: answer.chats, scanned: answer.scanned };
    for (const c of answer.chats) ticked[`/${c.name}`] = true;
  } catch (e) { say(e.message || "WhatsApp didn't answer in time"); }
  busy.value = "";
}
async function addOther() {
  const groups = found[""].groups.filter((c) => ticked[`/${c.name}`]).map((c) => ({ name: c.name }));
  if (await call("whatsapp_add_groups", { groups }, "Groups saved")) delete found[""];
}
</script>

<template>
  <section class="card panel chats">
    <div class="between"><h2>Chats</h2>
      <span class="chip" :class="connected ? 'up' : ''">{{ connected ? "WhatsApp connected" : "WhatsApp not connected" }}</span></div>
    <p v-if="note" class="note small">{{ note }}</p>

    <form class="add" @submit.prevent="add">
      <input class="field grow" v-model="typed" autocomplete="off" placeholder="Add a community (fancy fonts are fine)" />
      <button class="btn small dark" type="submit" :disabled="!typed.trim()">Add</button></form>
    <p class="faint small">Kept only on this {{ $pc }}. <a class="more" :href="manual('7-whatsapp')" target="_blank" rel="noopener noreferrer">More</a></p>

    <!-- one block per community -->
    <div v-for="name in communities" :key="name" class="block inset">
      <div class="between"><b class="cname">{{ name }}</b>
        <button type="button" class="drop" :aria-label="`Remove ${name}`" @click="remove(name)"><Icon name="x" :size="12" /></button></div>
      <div class="names"><span v-for="g in groupsOf(name)" :key="g.name" class="name chip">{{ g.name }}
        <button type="button" :aria-label="`Remove ${g.name}`" @click="removeGroup(g.name)"><Icon name="x" :size="12" /></button></span></div>
      <p v-if="!groupsOf(name).length" class="faint small">No groups confirmed yet.</p>
      <div class="steps">
        <button class="btn small" :disabled="!connected || !!busy" @click="findCommunity(name)">
          {{ busy === name && !found[name] ? "Looking through your chats…" : "1. Find it" }}</button>
        <button class="btn small dark" :disabled="!connected || !!busy" @click="findGroups(name)">2. Find its groups</button>
      </div>
      <div v-if="search[name]" class="found">
        <p class="small">{{ search[name].matches.length === 1 ? "Found in WhatsApp." :
          search[name].matches.length ? "Several communities match. Pick yours:" :
          `Not found among ${search[name].scanned} chats. The communities WhatsApp shows:` }}</p>
        <template v-if="search[name].matches.length !== 1">
          <button v-for="c in (search[name].matches.length ? search[name].matches : search[name].communities)" :key="c"
                  class="btn small pick" @click="pick(name, c)">{{ c }}</button></template>
      </div>
      <div v-if="found[name]" class="found">
        <p class="faint small">{{ found[name].groups.length ? `Found ${found[name].groups.length} groups among ${found[name].scanned} chats. Tick the ones ${$name} may read; each starts read-only.`
                                                              : `No groups of this community among ${found[name].scanned} chats.` }}</p>
        <label v-for="g in found[name].groups" :key="g.name" class="tick">
          <input type="checkbox" v-model="ticked[`${name}/${g.name}`]" /> {{ g.name }}
          <span v-if="g.announcements" class="faint small">announcements: posts only with your yes</span></label>
        <button v-if="found[name].groups.length" class="btn small dark" @click="confirmGroups(name)">Confirm these groups</button>
      </div>
    </div>
    <p v-if="!communities.length" class="faint small">No community yet. Add one above, or choose groups under Other groups.</p>

    <!-- groups that are in no community -->
    <div class="block inset">
      <b class="cname">Other groups</b>
      <div class="names"><span v-for="g in standalone" :key="g.name" class="name chip">{{ g.name }}
        <button type="button" :aria-label="`Remove ${g.name}`" @click="removeGroup(g.name)"><Icon name="x" :size="12" /></button></span></div>
      <p v-if="!standalone.length" class="faint small">None yet.</p>
      <div class="steps"><button class="btn small" :disabled="!connected || !!busy" @click="findOther">
        {{ busy === "other" ? "Looking through your chats…" : "Find my groups" }}</button></div>
      <div v-if="found['']" class="found">
        <p class="faint small">{{ found[""].groups.length ? `Found ${found[""].groups.length} more groups. Tick the ones ${$name} may read; each starts read-only.`
                                                            : "No other groups to add." }}</p>
        <label v-for="c in found[''].groups" :key="c.name" class="tick">
          <input type="checkbox" v-model="ticked[`/${c.name}`]" /> {{ c.name }}</label>
        <button v-if="found[''].groups.length" class="btn small dark" @click="addOther">Add these groups</button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
.between h2 { margin: 0; }
.small { font-size: 12px; }
.note { margin: 0 0 8px; color: var(--coral); }
.add { display: flex; gap: 8px; margin: 4px 0 8px; }
.grow { flex: 1; }
.block { padding: 12px 14px; margin-top: 12px; display: grid; gap: 8px; justify-items: start; }
.block .between { width: 100%; margin: 0; }
.cname { font-size: 15px; overflow-wrap: anywhere; }
.steps { display: flex; gap: 10px; flex-wrap: wrap; }
.found { display: grid; gap: 8px; justify-items: start; }
.pick { overflow-wrap: anywhere; text-align: left; }
.tick { display: flex; gap: 10px; align-items: center; font-size: 14px; overflow-wrap: anywhere; }
.names { display: flex; flex-wrap: wrap; gap: 8px; }
.name { height: 28px; padding: 0 6px 0 12px; font-weight: 500; color: var(--text); background: var(--grid); }
.name button, .drop { border: 0; background: none; cursor: pointer; color: var(--ink-3); display: grid; place-items: center; padding: 2px; }
.name button:hover, .drop:hover { color: var(--red); }
</style>
