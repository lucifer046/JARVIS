<!-- Memory (first version, v1.13): what Jarvis has learned from you. Learned shortcuts — sentences Claude
     answered with the same simple action three times, now done instantly — with their count and a
     Remove button; and the names you corrected ("no, I said …"). Typed memories arrive in v1.24. -->
<script setup>
import { computed, onMounted, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import Stat from "../components/Stat.vue";
import { api, jarvis, when } from "../jarvis.js";

const emit = defineEmits(["go"]);
const learned = ref([]);
const corrections = ref([]);

async function load() {
  learned.value = await api("learned").catch(() => []);
  corrections.value = await api("corrections", { count: 60 }).catch(() => []);
}
async function remove(entry) {
  await api("unlearn", { sentence: entry.sentence }).catch(() => {});
  learned.value = learned.value.filter((e) => e.sentence !== entry.sentence);
}
function status(e) {
  // learned (instant now) / blocked (you said it was wrong) / learning (still counting)
  return e.blocked ? "blocked" : e.learned ? "learned" : "learning";
}
function args(e) {
  // {"level": "+10"} -> "level +10" (short, for the list)
  return Object.entries(e.args || {}).map(([k, v]) => `${k} ${v}`).join(", ");
}
const counts = computed(() => ({
  learned: learned.value.filter((e) => e.learned && !e.blocked).length,
  learning: learned.value.filter((e) => !e.learned && !e.blocked).length,
  uses: learned.value.reduce((sum, e) => sum + (e.uses || 0), 0),
}));

watch(() => jarvis.learnedAt, load); // something was learned or marked wrong
watch(() => jarvis.turns.length, load); // a Claude turn may have counted towards a shortcut
onMounted(load);
</script>

<template>
  <div class="page">
    <div class="head rise"><div><h1>Memory</h1><p class="muted">What Jarvis has learned from you. Remove anything you don't want it to keep.</p></div></div>

    <div class="stats">
      <Stat class="rise" style="--i: 1" icon="bolt" label="Learned shortcuts" :value="counts.learned" note="answered instantly" />
      <Stat class="rise" style="--i: 2" icon="clock" label="Still learning" :value="counts.learning" note="seen fewer than 3 times" />
      <Stat class="rise" style="--i: 3" icon="check" label="Times used" :value="counts.uses" note="without asking Claude" />
    </div>

    <section class="card rise" style="--i: 4">
      <h2>Learned shortcuts</h2>
      <p class="faint small">When Claude answers the same sentence with the same simple action three times, Jarvis does it
        instantly from then on (it still passes the safety gate). Say "that was wrong" after one to block it.</p>
      <TransitionGroup name="list" tag="div" class="rows">
        <div v-for="e in learned" :key="e.sentence" class="row">
          <div class="what"><b>“{{ e.sentence }}”</b>
            <span class="faint mono small" v-if="e.kind">→ {{ e.kind }} {{ args(e) }}</span></div>
          <span class="progress inset" :title="`${e.hits} of ${e.needed}`">
            <span :style="{ width: Math.min(100, (e.hits / e.needed) * 100) + '%' }"></span></span>
          <span class="chip" :class="{ up: status(e) === 'learned', down: status(e) === 'blocked' }">{{ status(e) }}</span>
          <span class="faint small">{{ e.uses ? `used ${e.uses}×` : "" }} {{ e.last_at ? when(e.last_at) : "" }}</span>
          <button class="btn small" @click="remove(e)" :aria-label="`Remove ${e.sentence}`"><Icon name="x" :size="14" />Remove</button>
        </div>
      </TransitionGroup>
      <p v-if="!learned.length" class="faint empty">Nothing learned yet. Ask Jarvis something Claude handles, a few times.</p>
    </section>

    <section class="card rise" style="--i: 5">
      <div class="between"><h2>Names you corrected</h2>
        <button class="btn small" @click="emit('go', 'settings')"><Icon name="settings" :size="14" />Your name list</button></div>
      <p class="faint small">Said with "no, I said …" or the Fix button in Chat. These names are sent to the speech engine first.</p>
      <div class="rows">
        <div v-for="(c, i) in corrections" :key="c.at + '-' + i" class="row fix">
          <span class="faint mono small">{{ when(c.at) }}</span>
          <span><span class="faint">{{ c.heard || "…" }}</span> → <b>{{ c.meant }}</b></span>
          <span class="faint small">{{ c.origin }}</span>
        </div>
      </div>
      <p v-if="!corrections.length" class="faint empty">No corrections yet.</p>
    </section>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
.small { font-size: 12px; }
.rows { display: grid; }
.row { display: grid; grid-template-columns: 1fr 90px auto 130px auto; gap: 14px; align-items: center; padding: 10px 0;
       border-bottom: 1px solid rgba(80, 55, 35, 0.07); font-size: 14px; }
.row.fix { grid-template-columns: 96px 1fr auto; }
.what { display: grid; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
.progress { display: block; height: 8px; border-radius: 99px; overflow: hidden; padding: 0; }
.progress span { display: block; height: 100%; background: var(--mint); transition: width 0.9s var(--ease); }
.empty { text-align: center; margin: 28px 0; }
@media (max-width: 900px) { .stats { grid-template-columns: 1fr; } }
@media (max-width: 760px) { .row { grid-template-columns: 1fr auto; } .row .progress, .row > .faint.small { display: none; } }
</style>
