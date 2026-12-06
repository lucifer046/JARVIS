<!-- Devices (v1.28, D163): phone access on/off, pairing a phone by QR code, and the paired phones.
     Pairing: "Pair a phone" shows a QR (valid 2 minutes, once). The phone scans it and sends its code; both screens
     then show the same 6 digits, and Confirm lets the phone in. The QR is drawn as SVG squares from the daemon's
     rows of 0/1 (no v-html). Everything here is PC only: a phone can never pair, confirm or remove phones. -->
<script setup>
// D186: also shown as a tab inside Settings, then without its own big title
defineProps({ inside: Boolean });
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import Icon from "../components/Icon.vue";
import Seg from "../components/Seg.vue";
import { confirm as areYouSure } from "../components/Confirm.vue"; // D262: ask before removing (confirm() is the pairing check)
import { api, jarvis, when } from "../jarvis.js";

const info = ref({ enabled: false, addresses: {}, port: 8766, devices: [], firewall: "", tailscale: "" });
const qr = ref(null); // {payload, qr: ["0101…"], expires_in} while pairing
const left = ref(0); // seconds the QR is still valid
const error = ref("");
const busy = ref(false);
let ticker = null;
let refresher = null;
const ACCESS = [{ value: false, label: "Off" }, { value: true, label: "On" }];
const access = ref(false);

async function load() {
  info.value = await api("devices").catch((e) => { error.value = e.message; return info.value; });
  access.value = info.value.enabled;
}
async function setAccess(on) {
  if (on === info.value.enabled) return;
  busy.value = true;
  error.value = "";
  await api("phone_access", { on }).catch((e) => { error.value = e.message; });
  busy.value = false;
  load();
}
watch(access, setAccess);

async function pair() {
  error.value = "";
  jarvis.pairing = null;
  try {
    qr.value = await api("phone_pair");
  } catch (e) {
    error.value = e.message;
    return;
  }
  left.value = qr.value.expires_in;
  clearInterval(ticker);
  ticker = setInterval(() => {
    left.value -= 1;
    if (left.value <= 0) { clearInterval(ticker); qr.value = null; }
  }, 1000);
}
function stopPairing() {
  clearInterval(ticker);
  qr.value = null;
}
async function confirm(yes) {
  const phone = jarvis.pairing;
  if (!phone) return;
  await api(yes ? "device_confirm" : "device_revoke", { id: phone.device_id }).catch((e) => { error.value = e.message; });
  jarvis.pairing = null;
  stopPairing();
  load();
}
async function revoke(device) {
  if (!(await areYouSure({ title: `Remove ${device.name}?`, yes: "Remove",
                        text: "It is shut out at once. To use it again you pair it again with a new code." }))) return;
  await api("device_revoke", { id: device.id }).catch((e) => { error.value = e.message; });
  load();
}

// the QR's dark squares as SVG rectangles (one per module), with a 4-module quiet zone around them
const squares = computed(() => {
  const rows = qr.value?.qr || [];
  const found = [];
  rows.forEach((row, y) => [...row].forEach((bit, x) => { if (bit === "1") found.push({ x: x + 4, y: y + 4 }); }));
  return found;
});
const size = computed(() => (qr.value?.qr?.length || 0) + 8);
// the two "sudo ufw allow …" commands at the end of the daemon's firewall note (F146), one per line
const firewallCommands = computed(() => (info.value.firewall.split(": ").pop() || "").split(" && "));

watch(() => jarvis.devicesAt, load); // a phone paired or started looking at the screen
onMounted(() => {
  load();
  refresher = setInterval(load, 10000); // "connected" and "last seen" change while you watch
});
onUnmounted(() => { clearInterval(ticker); clearInterval(refresher); });
</script>

<template>
  <div class="page">
    <!-- inside Settings the page's own heading says this (D257: it showed twice) -->
    <div v-if="!inside" class="head"><div><h1>Devices</h1>
      <p class="muted">Control Jarvis from your Android phone, at home and anywhere through Tailscale.</p></div></div>
    <p v-if="error" class="chip down err" role="alert">{{ error }}</p>
    <div class="cols">
      <section class="card panel">
        <div class="between"><h2>Phone access</h2><Seg v-model="access" :options="ACCESS" /></div>
        <p class="small muted">
          Off by default. When on, Jarvis listens for paired phones only on this PC's Wi-Fi and Tailscale addresses
          (port {{ info.port }}), never on the internet. Say “turn off phone access” to switch it off.</p>
        <div class="rows">
          <div class="row two"><span class="faint">Wi-Fi address</span>
            <span class="mono">{{ info.addresses.lan || "none" }}</span></div>
          <div class="row two"><span class="faint">Tailscale</span>
            <span :class="info.addresses.tailscale ? 'mono' : 'chip warn'">
              {{ info.addresses.tailscale || "not running: mobile data won't work" }}</span></div>
        </div>
        <!-- F146: the firewall drops phone connections; the commands are shown, never run (they need your password) -->
        <div v-if="info.enabled && info.firewall" class="firewall" role="alert">
          <p class="chip warn">Phones can't get through the firewall</p>
          <p class="small">Run these in a terminal (they ask for your password), then pair:</p>
          <code class="mono small">{{ firewallCommands[0] }}</code>
          <code class="mono small">{{ firewallCommands[1] }}</code>
        </div>
        <!-- F149: no phone is on this PC's Tailscale, so phones connect only on the home Wi-Fi -->
        <div v-if="info.enabled && info.tailscale" class="firewall" role="status">
          <p class="chip warn">Only the home Wi-Fi works</p>
          <p class="small">{{ info.tailscale }}</p>
        </div>
        <div class="between pairbar">
          <h3>Pair a phone</h3>
          <button v-if="!qr" class="btn small dark" @click="pair" :disabled="!info.enabled || busy">
            <Icon name="plus" :size="14" />Pair a phone</button>
          <button v-else class="btn small" @click="stopPairing"><Icon name="x" :size="14" />Cancel</button>
        </div>
        <p v-if="!info.enabled" class="faint small">Turn phone access on to pair a phone.</p>
        <div v-if="qr && !jarvis.pairing" class="qr">
          <svg :viewBox="`0 0 ${size} ${size}`" role="img" aria-label="Pairing QR code" shape-rendering="crispEdges">
            <rect :width="size" :height="size" class="qr-light" />
            <rect v-for="(s, i) in squares" :key="i" :x="s.x" :y="s.y" width="1" height="1" class="qr-dark" />
          </svg>
          <p class="small">Open the Jarvis app and scan this. Valid for {{ left }} s, once.</p>
        </div>
        <div v-if="jarvis.pairing" class="check" role="alertdialog" aria-label="Confirm the new phone">
          <p><b>{{ jarvis.pairing.name }}</b> <span class="faint">({{ jarvis.pairing.model }})</span> wants to pair.</p>
          <p class="digits mono">{{ jarvis.pairing.check }}</p>
          <p class="small muted">Does the phone show the same 6 digits? Only then let it in.</p>
          <div class="actions">
            <button class="btn small dark" @click="confirm(true)"><Icon name="check" :size="14" />Same number, let it in</button>
            <button class="btn small" @click="confirm(false)"><Icon name="x" :size="14" />Different, refuse</button>
          </div>
        </div>
      </section>
      <section class="card panel">
        <h2>Paired phones</h2>
        <div class="rows">
          <div v-for="d in info.devices" :key="d.id" class="row">
            <i class="led" :class="{ off: !d.connected }" :title="d.connected ? 'connected now' : 'not connected'"></i>
            <div class="what"><b class="clip"><Icon name="phone" :size="14" /> {{ d.name }}</b>
              <span class="faint small clip">{{ d.model }} · {{ d.confirmed ? `last seen ${d.last_seen ? when(d.last_seen) : "never"}` : "not confirmed" }}</span></div>
            <button class="btn small" @click="revoke(d)" :aria-label="`Remove ${d.name}`"><Icon name="x" :size="14" />Remove</button>
          </div>
        </div>
        <p v-if="!info.devices.length" class="faint empty">No phone paired yet.</p>
        <!-- D257: the steps to connect a phone fill the card beside the longer access card -->
        <h3>Connect a phone</h3>
        <ol class="how">
          <li>Install the Jarvis app on your Android phone.</li>
          <li>Turn phone access on, then press <b>Pair a phone</b> and scan the code with the app.</li>
          <li>Check that both screens show the same 6 digits, then let it in.</li>
          <li>For mobile data, put both on Tailscale; at home the Wi-Fi is enough.</li>
        </ol>
        <p class="faint small">A removed phone is shut out at once. “Forget my phone” removes every phone.
          Risky requests from a phone always need your fingerprint on the phone.</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { display: grid; gap: 18px; }
.head { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
/* paired cards are as tall as each other (D257) */
.cols { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 18px; align-items: stretch; }
.how { margin: 8px 0 0; padding-left: 20px; display: grid; gap: 8px; font-size: 14px; }
.how li::marker { color: var(--signal); font-family: var(--mono); }
.between { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin-bottom: 8px; }
.between h2, .between h3 { margin: 0; }
.pairbar { margin-top: 18px; }
h3 { font-size: 14px; margin: 18px 0 0; }
.rows { display: grid; }
.row { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 10px; align-items: center; padding: 9px 0;
       border-bottom: 1px solid var(--line); font-size: 14px; }
.row.two { grid-template-columns: 1fr auto; }
.what { display: grid; gap: 2px; min-width: 0; }
.clip { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.led.off { background: var(--led-off); box-shadow: none; }
.small { font-size: 12px; }
.empty { text-align: center; margin: 20px 0; }
.err { justify-self: start; }
.qr { display: grid; justify-items: center; gap: 8px; margin-top: 8px; }
.qr svg { width: min(260px, 100%); height: auto; border-radius: 8px; }
.qr-light { fill: var(--qr-light); }
.qr-dark { fill: var(--qr-dark); }
.firewall { display: grid; gap: 6px; margin-top: 14px; }
.firewall .chip { justify-self: start; }
.firewall code { display: block; padding: 8px 10px; border-radius: 8px; background: var(--well); color: var(--on-choc);
                 overflow-wrap: anywhere; user-select: all; }
.check { display: grid; gap: 6px; margin-top: 8px; text-align: center; }
.digits { font-size: 34px; letter-spacing: 0.18em; margin: 4px 0; color: var(--ink); }
.actions { display: flex; gap: 8px; justify-content: center; flex-wrap: wrap; }
@media (max-width: 1000px) { .cols { grid-template-columns: 1fr; } }
</style>
