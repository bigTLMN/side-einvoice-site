"use strict";

// Normalize only the platform newline representation; do not trim spaces,
// indentation, extra blank lines, line numbers, or other code characters.
const normalizeEol = s => {
  if (typeof s !== "string") throw new TypeError("expected text");
  return s.replace(/\r\n/g, "\n");
};

function extractSnippets(raw) {
  const matches = [...normalizeEol(raw).matchAll(/^\x60\x60\x60(js|python)\n([\s\S]*?)^\x60\x60\x60[ \t]*$/gm)];
  const result = {};
  for (const [, lang, body] of matches) {
    if (Object.prototype.hasOwnProperty.call(result, lang)) throw new Error("duplicate source block: " + lang);
    result[lang] = body.replace(/\n$/, ""); // only the fence delimiter newline
    if (!result[lang]) throw new Error("empty source block: " + lang);
  }
  if (matches.length !== 2 || !result.js || !result.python) {
    throw new Error("expected exactly one non-empty js and python source block; found " + matches.map(m => m[1]).join(","));
  }
  return result;
}

function compareCode(expected, actual) {
  const want = normalizeEol(expected), got = normalizeEol(actual);
  let mismatch = 0;
  while (mismatch < want.length && mismatch < got.length && want[mismatch] === got[mismatch]) mismatch++;
  const ok = want === got;
  // Include only lengths and divergence location, not copied content.
  return {ok, expectedLength: want.length, actualLength: got.length, firstDifference: ok ? null : mismatch};
}

// A TOC contains real section links AND one explicitly designated top link.
// Every section must be linked once, and every href must resolve uniquely.
function checkToc(sections, links) {
  const errors = [];
  if (sections.length < 8 || new Set(sections).size !== sections.length) errors.push("missing/duplicate section IDs");
  const headings = links.filter(x => !x.top);
  const top = links.filter(x => x.top);
  if (top.length !== 1 || top[0].id !== "main" || top[0].dataToc !== null ||
      top[0].matches !== 1 || top[0].targetTag !== "MAIN") errors.push("invalid back-to-top target");
  if (headings.length !== sections.length || headings.some((x, i) =>
      x.id !== sections[i] || x.dataToc !== x.id || x.matches !== 1 ||
      !["H2", "H3"].includes(x.targetTag) || !x.inContent)) errors.push("invalid/missing/out-of-order section links");
  return {ok: errors.length === 0, sections, links, errors};
}

module.exports = {normalizeEol, extractSnippets, compareCode, checkToc};
