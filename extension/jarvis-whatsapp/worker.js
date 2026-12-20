// Jarvis for WhatsApp: the extension's service worker (v1.19, D103).
//
// It keeps the Native Messaging link to Jarvis open (an open native port also keeps this worker alive,
// Chrome 116+), and passes each request from Jarvis to the content script in the WhatsApp tab, and the
// answer back. It never acts on its own and never stores chat text.
//
//   Jarvis daemon <-> host.py (started by Chrome) <-> this worker <-> content.js in web.whatsapp.com
//
// The list of allowed chats ("allow") is kept here in memory and given to the content script with every
// request, so the page side can refuse anything outside it (the second boundary check). Since v1.46 (D312) it holds
// the groups of several communities and standalone groups: {community, communities, groups, test}.
// "scripting" is used for one thing only: putting our own content script into a WhatsApp page that doesn't
// have it yet (only web.whatsapp.com, the extension's single host permission).

const HOST = "com.jarvis.whatsapp";
const VERSION = chrome.runtime.getManifest().version;

let port = null;
// from Jarvis; empty until Jarvis says otherwise = nothing allowed. `community` (the newest community) is still
// read by the probe's row counts; list_chats uses `communities` to leave out announcements groups
let allowed = { community: "", communities: [], groups: [], test: "", listed: [], communityGroups: [], archived: [],
                groupCommunity: {} };

// ---------- the link to Jarvis ----------

function connect() {
  // Open the native port once; when Jarvis or the host goes away, the alarm below tries again.
  if (port) return;
  try {
    port = chrome.runtime.connectNative(HOST);
  } catch (error) {
    port = null;
    return;
  }
  port.onMessage.addListener(onRequest);
  port.onDisconnect.addListener(() => {
    void chrome.runtime.lastError; // read it so Chrome doesn't log it as unchecked (Jarvis is simply not running)
    port = null;
  });
  port.postMessage({ hello: true, version: VERSION });
}

// try again every 30 s (the shortest alarm Chrome allows) while Jarvis is away
chrome.alarms.create("jarvis-connect", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener((alarm) => { if (alarm.name === "jarvis-connect") connect(); });
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(connect);
connect();

// ---------- requests from Jarvis ----------

async function onRequest(message) {
  // One request: {id, cmd, args}. Always answers {id, ok, result | error}.
  if (!message || typeof message !== "object" || !message.cmd) return; // e.g. the host's "Jarvis isn't running"
  if (message.cmd === "reload") {  // Jarvis asks for the new files after an update (no click in chrome://extensions)
    if (port) port.postMessage({ id: message.id, ok: true, result: { reloading: VERSION } });
    setTimeout(() => chrome.runtime.reload(), 200);
    return;
  }
  if (message.cmd === "allow") {
    allowed = { community: String(message.args.community || ""),
                communities: (message.args.communities || []).map(String),
                groups: (message.args.groups || []).map(String),
                test: String(message.args.test || ""), // the owner's test chat ("" = none)
                listed: (message.args.listed || []).map(String), // every confirmed group, any mode (chat command)
                // D315: the groups of a community (the only ones looked for in Archived) and those seen there; a group in
                // no community is in neither. Left out here, archived groups would never be found or kept archived.
                communityGroups: (message.args.communityGroups || []).map(String),
                archived: (message.args.archived || []).map(String),
                // F475: {group: its community}, to tell a group from a same-named chat in another community
                groupCommunity: Object.fromEntries(Object.entries(message.args.groupCommunity || {})
                  .map(([name, community]) => [String(name), String(community)])) };
    return;
  }
  let reply;
  try {
    reply = { id: message.id, ok: true, result: await askPage(message) };
  } catch (error) {
    reply = { id: message.id, ok: false, error: String(error && error.message ? error.message : error) };
  }
  if (port) port.postMessage(reply);
}

async function askPage(message) {
  // Pass the request to a WhatsApp tab, with the allowed groups. Several may be open (a web-app window and a
  // tab, or one left from before): try them most recently used first, and use the first one that answers
  // with WhatsApp ready. A page without our script (open since before the extension was installed or
  // reloaded: "Receiving end does not exist") gets it put in, so no tab ever needs reloading by hand.
  const tabs = await chrome.tabs.query({ url: "https://web.whatsapp.com/*" });
  if (!tabs.length) throw new Error("WhatsApp isn't open in this Chrome profile");
  tabs.sort((a, b) => (b.lastAccessed || 0) - (a.lastAccessed || 0));
  const request = { cmd: message.cmd, args: message.args || {}, allowed };
  let lastError = null;
  for (const tab of tabs) {
    try {
      const answer = await ask(tab.id, request);
      if (!answer.error) return answer.result;
      lastError = new Error(answer.error);
      // this tab's WhatsApp isn't ready (another tab may be the live one): try the next; anything else is final
      if (!/logged out|changed its page|still loading/.test(answer.error)) break;
    } catch (error) {
      lastError = error;
    }
  }
  throw lastError;
}

async function ask(tabId, request) {
  // One request to one tab; if our script isn't in that page yet, put it in and ask once more.
  try {
    const answer = await chrome.tabs.sendMessage(tabId, request);
    if (answer) return answer;
  } catch (error) {
    if (!/Receiving end does not exist/i.test(String(error && error.message))) throw error;
  }
  // the same files, in the same order, as manifest.json's content_scripts (F130: people.js was missing here, so
  // after a reload "whoAmI is not defined" broke every check until WhatsApp itself was reloaded)
  const files = chrome.runtime.getManifest().content_scripts[0].js;
  await chrome.scripting.executeScript({ target: { tabId }, files });
  const answer = await chrome.tabs.sendMessage(tabId, request);
  if (!answer) throw new Error("the WhatsApp page didn't answer");
  return answer;
}
