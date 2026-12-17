"use strict";
// Offline self-tests for the strict assertions used by p6qa, no browser.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {extractSnippets, compareCode, checkToc} = require("./phase6_browser_checks");
const article = fs.readFileSync(path.join(__dirname, "../content/articles/2026-12-17-newebpay-mpg-tutorial.md"), "utf8")
  .replace(/\r\n/g, "\n");
const lf = extractSnippets(article);
const cases = [];
const test = (name, fn) => cases.push([name, fn]);
test("actual article LF extracts both nonempty blocks", () => {
  assert.deepEqual(Object.keys(lf).sort(), ["js", "python"]);
  assert.ok(lf.js.length > 100 && lf.python.length > 100);
});
test("actual article CRLF checkout extracts identical blocks", () => {
  assert.deepEqual(extractSnippets(article.replace(/\n/g, "\r\n")), lf);
});
test("missing block cannot silently pass", () => assert.throws(() => extractSnippets("missing")));
test("duplicate language block fails", () => assert.throws(() => extractSnippets(article + "\n" + article)));
test("empty block fails", () => assert.throws(() => extractSnippets("\x60\x60\x60js\n\x60\x60\x60\n\x60\x60\x60python\nx\n\x60\x60\x60\n")));
for (const lang of ["js", "python"]) {
  test(lang + " exact LF text", () => assert.equal(compareCode(lf[lang], lf[lang]).ok, true));
  test(lang + " clipboard CRLF accepted", () => assert.equal(compareCode(lf[lang], lf[lang].replace(/\n/g, "\r\n")).ok, true));
  test(lang + " line number corruption rejected", () => assert.equal(compareCode(lf[lang], "1 " + lf[lang]).ok, false));
  test(lang + " extra newline rejected", () => assert.equal(compareCode(lf[lang], lf[lang] + "\n").ok, false));
  test(lang + " changed whitespace rejected", () => assert.equal(compareCode(lf[lang], lf[lang] + " ").ok, false));
}
const sections = ["_1","_2","_3","tradeinfo-tradesha","_4","nodejs","python","_5","notifyurl","_6","_7","_8"];
const valid = sections.map(id => ({id, top: false, dataToc: id, matches: 1, targetTag: "H2", inContent: true}));
valid.push({id: "main", top: true, dataToc: null, matches: 1, targetTag: "MAIN", inContent: false});
test("all actual section IDs plus explicit top link accepted", () => assert.equal(checkToc(sections, valid).ok, true));
test("missing section link rejected", () => assert.equal(checkToc(sections, valid.slice(1)).ok, false));
test("missing top link rejected", () => assert.equal(checkToc(sections, valid.slice(0,-1)).ok, false));
test("top link with nonexistent target rejected", () => assert.equal(checkToc(sections, [...valid.slice(0,-1), {...valid.at(-1), matches: 0}]).ok, false));
test("duplicate main target rejected", () => assert.equal(checkToc(sections, [...valid.slice(0,-1), {...valid.at(-1), matches: 2}]).ok, false));
test("broken heading href rejected", () => assert.equal(checkToc(sections, [{...valid[0], id:"missing", matches:0}, ...valid.slice(1)]).ok, false));
test("non-heading target rejected", () => assert.equal(checkToc(sections, [{...valid[0], targetTag:"DIV"}, ...valid.slice(1)]).ok, false));
test("out-of-order TOC rejected", () => assert.equal(checkToc(sections, [valid[1],valid[0],...valid.slice(2)]).ok,false));
let fails = 0;
for (const [name, fn] of cases) {
  try { fn(); console.log("PASS", name); }
  catch (e) { fails++; console.error("FAIL", name, e.message); }
}
console.log("TOTAL", cases.length, "PASS", cases.length - fails, "FAIL", fails);
process.exitCode = fails || cases.length === 0 ? 1 : 0;
