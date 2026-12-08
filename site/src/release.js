/* The latest release, from GitHub's API (D281): its version, the APK's size and the source archives of exactly
   that release. A reactive object the pages show; until the answer comes (or if it never does: offline, blocked)
   they show their fallback words, and the links point at the main branch. GitHub allows 60 unsigned API calls an
   hour per visitor: plenty for one visit, as this runs once per visit, not per page. */
import { reactive } from "vue";

export const REPO = "lucifer046/JARVIS";

export const release = reactive({
  tag: "",        // e.g. v0.1.42
  long: "",       // "version 0.1.42"
  apkSize: "",    // "37 MB"
  zip: `https://github.com/${REPO}/archive/refs/heads/main.zip`,
  tar: `https://github.com/${REPO}/archive/refs/heads/main.tar.gz`,
});

export async function fillRelease() {
  let latest;
  try {
    const answer = await fetch(`https://api.github.com/repos/${REPO}/releases/latest`);
    if (!answer.ok) return;
    latest = await answer.json();
  } catch {
    return;  // offline or blocked: the pages keep their fallback words and links
  }
  const tag = latest.tag_name;
  release.tag = tag;
  release.long = `version ${tag.replace(/^v/, "")}`;
  release.zip = `https://github.com/${REPO}/archive/refs/tags/${tag}.zip`;
  release.tar = `https://github.com/${REPO}/archive/refs/tags/${tag}.tar.gz`;
  const apk = (latest.assets || []).find((asset) => asset.name.endsWith(".apk"));
  if (apk) release.apkSize = `${Math.round(apk.size / 1048576)} MB`;
}
