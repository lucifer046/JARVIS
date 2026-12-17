// Jarvis for WhatsApp: the file of a voice note, a picture or a document (v1.46 part 11, D313). Loaded after extras.js
// into the same page context, so it uses the helpers of content.js and sending.js (openChat, findMessage, until, $ …).
//
//   mediaKind(message)     "voice", "image", "document" or "": what file the message holds (used by parseMessage)
//   media(group, id)       the message's file: {id, kind, type, name, size, data} with `data` the file as base64.
//                          Refuses a file over MAX_MEDIA (8 MB) BEFORE anything is encoded or sent, and a message with
//                          no such file.
//   mediaProbe(rows)       for probe_send: which parts voice notes, pictures and documents have (structure only)
//
// Rules: the chat is opened through openChat() (the group-only guard: never a person's chat), and Jarvis asked only
// for a group the owner lets it read (GROUP_COMMANDS in content.js, the daemon's own check first). The file is the
// page's own blob: address, read where it already is: nothing is downloaded to disk (a document's download button is
// never clicked) and no request leaves the page. The parts WhatsApp draws for a file have never been seen on the real
// page (selectors.js says so): a part that isn't found is a clear error, never a guess. Playing a voice note to get
// its file is the one click here; everything playing is stopped again at once, even when the file wasn't found.

/* global SELECTORS, openChat, findMessage, until, click, $, $$, text */

const MAX_MEDIA = 8 * 1024 * 1024;   // the biggest file that is read (the daemon checks the same number again)
const MEDIA_WAIT_MS = 4000;          // a voice note's file appears within this after its play button is clicked

function mediaKind(message) {
  // What the message holds, by its parts: a voice note's player, a picture's thumbnail, a document's card.
  if ($(SELECTORS.messageVoice, message)) return "voice";
  if ($(SELECTORS.messageImage, message)) return "image";
  if ($(SELECTORS.messageDocument, message)) return "document";
  return "";
}

async function voiceUrl(message) {
  // The voice note's blob: address: its player already has one, else the play button is clicked once and clicked
  // again when the address is there (nothing keeps playing).
  const has = () => { const a = $(SELECTORS.blobAudio, message); return a ? a.getAttribute("src") : ""; };
  if (has()) return has();
  const play = $(SELECTORS.voicePlay, message);
  if (!play) return "";
  const button = play.closest("button, [role='button']") || play;
  click(button);
  try {
    return (await until(has, MEDIA_WAIT_MS)) || "";
  } finally {
    stopPlaying(button);  // whatever happened, nothing is left playing
  }
}

function stopPlaying(button) {
  // Silence the note: click its button again if it now offers to pause, and pause every audio or video element on the
  // page (WhatsApp may play from an element outside the message, and keeps playing after the chat is closed).
  const label = ((button.getAttribute("aria-label") || "") + " " + (button.getAttribute("data-icon") || "")
    + " " + $$("[data-icon]", button).map((i) => i.getAttribute("data-icon")).join(" ")).toLowerCase();
  if (/pause/.test(label)) click(button);
  for (const player of $$("audio, video", document)) { if (!player.paused) player.pause(); }
}

async function mediaUrl(message, kind) {
  // The blob: address of the message's file, or "" when its part isn't on the page.
  if (kind === "voice") return voiceUrl(message);
  if (kind === "image") { const img = $(SELECTORS.blobImage, message); return img ? img.getAttribute("src") : ""; }
  const link = $(SELECTORS.blobLink, message);
  return link ? link.getAttribute("href") : "";
}

function encoded(blob) {
  // The file as base64 (the part after the data: URL's comma).
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
    reader.onerror = () => reject(new Error("I couldn't read the file"));
    reader.readAsDataURL(blob);
  });
}

async function media(group, id) {
  // The file of one message in a group, as base64. Throws, having changed nothing, when the message or its file
  // isn't found, or when the file is over MAX_MEDIA (said before it is encoded, so nothing big is ever sent).
  // 1. the chat (checked by its exact name, and a group) and the message
  if (!id) throw new Error("I need the message to read the file of");
  await openChat(group);
  const message = await findMessage(id);
  if (!message) throw new Error("I can't find that message in the chat");
  const kind = mediaKind(message);
  if (!kind) throw new Error("that message has no voice note, picture or document");
  // 2. its blob: address, then the file itself (read where it already is on the page)
  const url = await mediaUrl(message, kind);
  if (!url || !url.startsWith("blob:")) {
    throw new Error(`I couldn't find the ${kind === "voice" ? "voice note" : kind === "image" ? "picture" : "document"}'s `
      + "file on the page (WhatsApp draws it in a way I haven't checked yet)");
  }
  let blob;
  try {
    blob = await (await fetch(url)).blob();
  } catch (error) {
    throw new Error("I couldn't open the file on the page");
  }
  // 3. the size limit, before any of it is encoded or sent
  if (blob.size > MAX_MEDIA) {
    throw new Error(`that file is over ${MAX_MEDIA / 1024 / 1024} MB, so I won't read it`);
  }
  const named = $(SELECTORS.documentName, message);
  return { id, kind, type: blob.type || "", name: kind === "document" ? text(named).slice(0, 120) : "",
           size: blob.size, data: await encoded(blob) };
}

function mediaProbe(rows) {
  // Which parts the drawn messages of each kind have, as counts only: no names, no words, no file content. Nothing
  // is clicked or played.
  const count = (list, selector) => list.filter((m) => $(selector, m)).length;
  const kinds = { voice: [], image: [], document: [] };
  for (const row of rows) { const kind = mediaKind(row); if (kind) kinds[kind].push(row); }
  return {
    voice: { messages: kinds.voice.length, play: count(kinds.voice, SELECTORS.voicePlay), audio: count(kinds.voice, "audio"),
             blobAudio: count(kinds.voice, SELECTORS.blobAudio) },
    image: { messages: kinds.image.length, blobImage: count(kinds.image, SELECTORS.blobImage) },
    document: { messages: kinds.document.length, name: count(kinds.document, SELECTORS.documentName),
                blobLink: count(kinds.document, SELECTORS.blobLink),
                // the parts around: which icon words a document card carries (WhatsApp's own words)
                icons: [...new Set(kinds.document.flatMap((m) => $$("[data-icon]", m).map((i) => i.getAttribute("data-icon"))))].slice(0, 8) },
  };
}
