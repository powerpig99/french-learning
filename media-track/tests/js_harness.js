// Minimal fake DOM used by test_server_and_ui.py to exercise reader.js and Anki template scripts.
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

function el(tag, attrs = {}, text = "") {
  const classes = new Set((attrs.class || "").split(" ").filter(Boolean));
  const e = {
    tagName: tag.toUpperCase(), attrs, style: {}, listeners: {}, children: [], textContent: text, value: "",
    classList: {
      add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c),
      toggle: (c, on) => { (on === undefined ? !classes.has(c) : on) ? classes.add(c) : classes.delete(c); },
    },
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    setAttribute: (k, v) => { attrs[k] = v; },
    addEventListener: (t, f) => { (e.listeners[t] = e.listeners[t] || []).push(f); },
    click: () => (e.listeners.click || []).forEach((f) => f({ target: e })),
    querySelector: (s) => (e.q && e.q[s]) || null,
    querySelectorAll: () => [],
    closest: () => null,
    scrollIntoView: () => {},
    blur: () => { e.blurred = true; },
  };
  return e;
}

function runReader(src) {
  const ids = {};
  const cards = [1, 2, 3, 4, 5, 6].map((i) => ({ card_id: "c" + i, timestamp: "T" + i, sentence_verbatim_html: "x" }));
  const toggle = el("button");
  const vocab = el("article", { "data-card-id": "c1" });
  vocab.q = { ".btn-study-toggle": toggle };
  const verbatim = el("div");
  const label = el("strong", {}, "Standard FR:");
  const std = el("div");
  std.q = { strong: label };
  const play = el("button", { "data-audio": "a.mp3" });
  const line = el("article");
  line.q = { ".play-btn.native-play": play };
  const panel = el("section", { class: "active" });
  const root = el("div");
  let html = "";
  Object.defineProperty(root, "innerHTML", {
    get: () => html,
    set: (v) => {
      html = v;
      Object.keys(ids).filter((k) => k.startsWith("btnRecall")).forEach((k) => delete ids[k]);
      for (const m of v.matchAll(/id="(\w+)"/g)) ids[m[1]] = el("button");
    },
  });
  ids.recallTrainerRoot = root;
  ids.recallCardsData = el("script", {}, JSON.stringify(cards));
  const doc = el("document");
  doc.body = el("body");
  doc.documentElement = el("html");
  doc.getElementById = (i) => ids[i] || null;
  doc.q = { '.view-panel[data-view="transcript"]': panel };
  doc.querySelectorAll = (s) => ({
    ".vocab-card[data-card-id]": [vocab],
    ".line-card[data-line-row]": [line],
    ".line-verbatim, .target-title, .footnote-card .line-meta > strong": [verbatim],
    ".line-standard, .compare-box > div": [std],
  })[s] || [];
  let audio;
  function Audio() { audio = this; this.paused = true; this.currentTime = 0; }
  Audio.prototype.addEventListener = () => {};
  Audio.prototype.play = function () { this.paused = false; return Promise.resolve(); };
  Audio.prototype.pause = function () { this.paused = true; };
  const store = {};
  vm.runInNewContext(src, {
    document: doc, window: { scrollTo() {} }, Audio,
    localStorage: { getItem: (k) => store[k] || null, setItem: (k, v) => { store[k] = v; } },
  });
  const key = (k, extra = {}) => {
    const ev = Object.assign({ key: k, target: doc.body, prevented: false, preventDefault() { this.prevented = true; } }, extra);
    doc.listeners.keydown.forEach((f) => f(ev));
    return ev.prevented;
  };

  assert.strictEqual(verbatim.attrs.lang, "fr");
  assert.strictEqual(std.attrs.lang, "fr");
  assert.strictEqual(label.attrs.lang, "en");

  for (const mod of ["metaKey", "ctrlKey", "altKey"]) assert.strictEqual(key("r", { [mod]: true }), false);
  assert.strictEqual(key(" ", { target: play }), false);
  assert.strictEqual(audio.paused, true);
  play.closest = (s) => (s === "button" ? play : null);
  doc.listeners.click.forEach((f) => f({ target: play, detail: 1 }));
  assert.strictEqual(play.blurred, true);

  assert.strictEqual(key(" "), true);
  audio.currentTime = 2;
  key("r");
  assert.strictEqual(audio.paused, false);
  assert.strictEqual(audio.currentTime, 0);

  const shown = () => html.match(/T\d/)[0];
  const answer = (id) => { ids.btnRecallReveal.click(); ids[id].click(); };
  answer("btnRecallGot");
  assert.ok(vocab.classList.contains("is-studied"));
  assert.strictEqual(toggle.textContent, "✓ Studied");
  answer("btnRecallAgain");
  const order = [];
  for (let i = 0; i < 5; i++) { order.push(shown()); answer("btnRecallGot"); }
  assert.deepStrictEqual(order, ["T3", "T4", "T5", "T2", "T6"]);
  assert.ok(html.includes("Round complete"));
  ids.btnRecallRestart.click();
  assert.strictEqual(shown(), "T1");
}

function runTyping(src, typed, expected) {
  // Like Anki, mark missing characters on the typed line with '-' placeholders.
  let nodes = [{ className: "typeGood", textContent: typed }, { className: "typeMissed", textContent: "--" },
    { textContent: "↓" }, { textContent: expected }];
  let arrow = nodes[2];
  if (expected === undefined) {
    // A single argument is real Anki compare_answer() output.
    nodes = [...typed.matchAll(/<span (class|id)=(\w+)>(.*?)<\/span>/g)].map(([, k, v, t]) => {
      const n = { className: k === "class" ? v : "", textContent: t.replace(/&#x27;/g, "'") };
      if (k === "id") arrow = n;
      return n;
    });
  }
  nodes.forEach((n, i) => { n.nextSibling = nodes[i + 1] || null; });
  arrow.parentNode = { firstChild: nodes[0] };
  const box = { tagName: "CODE", textContent: typed, querySelector: () => arrow, appendChild(c) { this.child = c; } };
  vm.runInNewContext(src, {
    document: {
      querySelector: () => null,
      getElementById: (i) => (i === "typeans" ? box : null),
      createElement: () => ({}),
    },
  });
  return box.child ? box.child.textContent : null;
}

const [mode, file, ...rest] = process.argv.slice(2);
const src = fs.readFileSync(file, "utf8");
if (mode === "reader") runReader(src);
else console.log(JSON.stringify(JSON.parse(rest[0]).map(([t, e]) => runTyping(src, t, e))));
