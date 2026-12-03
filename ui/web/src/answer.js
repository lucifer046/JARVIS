// An answer's Markdown with LaTeX formulas -> HTML, for the answer reader (D214, Reader.vue).
//   render("Since $x^2 \\ge 0$, ...")  -> "<p>Since <span class=\"katex\">…</span>, ...</p>"
// Safe by construction (the D214 exception to "never v-html with daemon data"): markdown-it runs with raw HTML off,
// so anything in the text that looks like HTML is shown as text, and KaTeX runs with trust off. Plain JavaScript
// with no Vue, so it can be checked with Node:  node -e 'import("./src/answer.js").then((m) => console.log(m.render("$x$")))'
import katex from "katex";
import MarkdownIt from "markdown-it";

const md = new MarkdownIt({ html: false, linkify: false, typographer: false });
const OPEN = "\uE000", SHUT = "\uE001"; // private-use characters: markers for the formulas markdown-it never touches
// F281: every table cell gets its column's name (data-label), and a table of three columns or more the class "many":
// a narrow reader shows such a table as one block per row (Reader.vue). markdown-it escapes the attribute; a formula's
// markers are left out of it, as they become HTML later.
md.core.ruler.push("table_labels", (state) => {
  let table = null, labels = [], column = 0, inHead = false;
  for (const [i, token] of state.tokens.entries()) {
    if (token.type === "table_open") [table, labels] = [token, []];
    else if (token.type === "thead_open") inHead = true;
    else if (token.type === "thead_close") {
      inHead = false;
      if (labels.length > 2) table.attrSet("class", "many");
    } else if (token.type === "tr_open") column = 0;
    else if (token.type === "th_open" && inHead) {
      const text = (state.tokens[i + 1].children || []).map((child) => child.content).join("");
      labels.push(text.replace(new RegExp(`${OPEN}\\d+${SHUT}`, "g"), "").trim());
    } else if (token.type === "td_open") token.attrSet("data-label", labels[column++] || "");
  }
});

export function render(text) {
  // Markdown with KaTeX formulas -> HTML (see the safety note at the top).
  // 1. take the formulas out first, so Markdown never changes them (its _ * and \ mean other things), but leave
  //    code alone: a $ inside `code` or a ``` block is just a dollar sign
  const formulas = [];
  const keep = (tex, display) => {
    formulas.push(katex.renderToString(tex.trim(), { displayMode: display, throwOnError: false, trust: false }));
    return `${OPEN}${formulas.length - 1}${SHUT}`;
  };
  const parts = String(text || "").split(/(```[\s\S]*?```|`[^`\n]*`)/);
  for (let i = 0; i < parts.length; i += 2) { // even parts are prose, odd parts are code
    parts[i] = parts[i]
      .replace(/\$\$([\s\S]+?)\$\$/g, (_, tex) => keep(tex, true))
      .replace(/\\\[([\s\S]+?)\\\]/g, (_, tex) => keep(tex, true))
      .replace(/\\\(([\s\S]+?)\\\)/g, (_, tex) => keep(tex, false))
      // $x$ inline: no space just inside the dollars and no digit right after, so "$5 and $10" stays money
      .replace(/(^|[^\\$])\$(?=\S)([^$\n]*?\S)\$(?!\d)/g, (_, before, tex) => before + keep(tex, false));
  }
  // 2. Markdown (raw HTML off), 3. the formulas back in
  return md.render(parts.join("")).replace(new RegExp(`${OPEN}(\\d+)${SHUT}`, "g"), (_, n) => formulas[Number(n)]);
}
