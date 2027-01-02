/* Course hub (index.html): class cards, media guides, search, progress backup. */
(function () {
  "use strict";

  const C = window.FrenchCommon;
  const { esc, fold, isObj } = C;
  const $ = (id) => document.getElementById(id);
  const arr = (v) => (Array.isArray(v) ? v : []);
  const CLASSES = arr(window.FRENCH_CLASSES).filter(isObj);
  const MEDIA = arr(window.MEDIA_NOTES_CATALOG).filter(isObj);
  const REPO = "https://github.com/powerpig99/french-learning/blob/main/";
  const PAGE = 8;

  const rich = (s) => esc(s).replace(/`([^`]+)`/g, '<code lang="fr">$1</code>').replace(/\*([^*]+)\*/g, "<em>$1</em>");
  const safeHref = (h) => (/^[\w./-]+(\?.*)?$/.test(String(h || "")) && !String(h).startsWith("//") ? esc(h) : "#");

  function progress(key, total, totalItems) {
    const raw = C.readJSON(key);
    const s = isObj(raw) ? raw : {};
    const ch = Math.min(arr(s.completedChapters).length, total);
    const mastered = Math.min(arr(s.masteredCards).length, totalItems || Infinity);
    const missed = arr(s.missed).length + arr(s.missedDrills).length;
    const done = total > 0 && ch >= total;
    return { ch, total, mastered, missed, done, active: !done && (ch > 0 || mastered > 0), pct: total ? Math.round((ch / total) * 100) : 0 };
  }
  const classProgress = (c) => progress(c.storageKey, c.chapters || 7, c.cards);
  const mediaProgress = (m) => progress(m.storage_key, Number(m.total_chapters) || 4, Number(m.vocab_count) || 0);
  const status = (p) =>
    p.done ? '<span class="badge badge-sage">✓ Completed</span>'
      : p.active ? `<span class="badge badge-accent">In Progress · ${p.pct}%</span>` : "";
  const bar = (p, label) =>
    `<div class="progress-track" role="progressbar" aria-label="${esc(label)} progress" aria-valuemin="0" aria-valuemax="${p.total}" aria-valuenow="${p.ch}"><div class="progress-fill" style="width:${p.pct}%"></div></div>`;

  // ---------- Continue ----------
  function renderContinue() {
    const items = [];
    CLASSES.forEach((c) => {
      const p = classProgress(c);
      if (p.active || p.missed) items.push({ href: c.href, title: c.label, sub: `${p.ch}/${p.total} chapters`, p, review: `${c.href}?view=review` });
    });
    MEDIA.forEach((m) => {
      const p = mediaProgress(m);
      if (p.active || p.missed) items.push({ href: m.href, title: m.short_title || m.slug, sub: `${p.ch}/${p.total} chapters`, p, review: `${m.href}?view=drills&retry=1` });
    });
    const box = $("continueBox");
    box.hidden = !items.length;
    $("continueList").innerHTML = items
      .slice(0, 6)
      .map((it) => `<li class="cont-item">
          <a class="cont-main" href="${safeHref(it.href)}"><strong>${esc(it.title)}</strong><span>${esc(it.sub)}</span>${bar(it.p, it.title)}</a>
          ${it.p.missed ? `<a class="cont-review" href="${safeHref(it.review || it.href)}">↻ ${it.p.missed} missed</a>` : ""}
        </li>`)
      .join("");
  }

  // ---------- Classes ----------
  const openClasses = new Set();
  function renderClasses() {
    $("classCount").textContent = `${CLASSES.length} Session${CLASSES.length === 1 ? "" : "s"} Live`;
    const next = Math.max(0, ...CLASSES.map((c) => c.number)) + 1;
    $("nextClass").textContent = `sessions/class-${String(next).padStart(2, "0")}/`;
    $("classList").innerHTML = CLASSES.map((c, i) => {
      const p = classProgress(c);
      const open = openClasses.has(c.number);
      return `<article class="session-card ${i === 0 ? "latest" : ""}">
        <div class="session-meta">
          <span class="badge badge-soft">${esc(c.badge)}</span>
          ${i === 0 ? '<span class="badge badge-accent">Newest</span>' : ""}
          ${status(p)}
        </div>
        <h3 class="session-title"><a href="${safeHref(c.href)}">${rich(c.title)}</a></h3>
        <div class="stats-row">
          <span><strong>${c.chapters}</strong> chapters</span>
          <span><strong>${c.cards}</strong> sentences · <strong>${c.ankiCards}</strong> Anki cards</span>
          <span><strong>${c.audio}</strong> audio clips</span>
          <span><strong>7-day</strong> plan</span>
        </div>
        <div class="progress-line">
          ${bar(p, c.label)}
          <span class="progress-text">${p.ch} / ${p.total} chapters · ${p.mastered} / ${c.cards} phrases mastered</span>
        </div>
        <div class="cta-row">
          <a class="btn ${i === 0 || p.active ? "btn-primary" : ""}" href="${safeHref(c.href)}">${p.active ? "Continue" : "Open"} ${esc(c.label)} →</a>
          ${p.missed ? `<a class="btn" href="${safeHref(c.href + "?view=review")}">↻ Review ${p.missed} missed</a>` : ""}
          <a class="btn" href="${safeHref(c.apkg)}" download aria-label="Download ${esc(c.label)} Anki deck">⬇ Anki deck</a>
          <button class="btn btn-quiet" type="button" data-more="${c.number}" aria-expanded="${open}" aria-controls="more-${c.number}">${open ? "Less" : "Details"}</button>
        </div>
        <div class="more" id="more-${c.number}" ${open ? "" : "hidden"}>
          <p class="session-desc">${rich(c.summary)}</p>
          <div class="sub-links">
            <a href="${safeHref(c.tsv)}" download>Anki TSV Backup</a>
            ${arr(c.docs).map((d) => `<a href="${REPO}${esc(d.path)}" target="_blank" rel="noopener noreferrer">${esc(d.label)}</a>`).join("")}
          </div>
        </div>
      </article>`;
    }).join("") || '<div class="upcoming-card">No classes found.</div>';
  }
  $("classList").addEventListener("click", (e) => {
    const b = e.target.closest("[data-more]");
    if (!b) return;
    const n = Number(b.dataset.more);
    const open = !openClasses.has(n);
    if (open) openClasses.add(n);
    else openClasses.delete(n);
    b.setAttribute("aria-expanded", String(open));
    b.textContent = open ? "Less" : "Details";
    $(`more-${n}`).hidden = !open;
  });

  // ---------- Media ----------
  function groupOf(item) {
    if (item.group_key && item.group_label) return { key: String(item.group_key), label: String(item.group_label) };
    const m = String(item.slug || "").match(/^([a-z0-9-]+?)-s(\d+)e\d+$/i);
    if (m) {
      const title = m[1].replace(/(^|-)([a-z])/g, (_, d, c) => (d ? " " : "") + c.toUpperCase());
      return { key: `${m[1].toLowerCase()}-s${m[2]}`, label: `${title} · S${m[2]}` };
    }
    return { key: "other", label: "Films & Specials" };
  }
  const groups = new Map();
  MEDIA.forEach((m) => {
    const g = groupOf(m);
    if (!groups.has(g.key)) groups.set(g.key, { ...g, n: 0 });
    groups.get(g.key).n += 1;
  });
  let activeGroup = "all";
  let showAll = false;
  let mediaQuery = "";

  function renderFilters() {
    const active = MEDIA.filter((m) => mediaProgress(m).active).length;
    const pills = [{ key: "all", label: `All (${MEDIA.length})` }];
    if (active || activeGroup === "__active") pills.push({ key: "__active", label: `In progress (${active})` });
    groups.forEach((g) => pills.push({ key: g.key, label: `${g.label} (${g.n})` }));
    $("seasonFilterBar").innerHTML = MEDIA.length
      ? pills.map((p) => `<button type="button" class="filter-pill ${activeGroup === p.key ? "active" : ""}" aria-pressed="${activeGroup === p.key}" data-group="${esc(p.key)}">${esc(p.label)}</button>`).join("")
      : "";
  }

  function mediaRow(m) {
    const p = mediaProgress(m);
    const title = m.short_title || m.badge || m.slug;
    const stats = [
      m.vocab_count && `${m.vocab_count} expressions`,
      m.grammar_count && `${m.grammar_count} grammar`,
      m.cultural_count && `${m.cultural_count} culture`,
      m.audio_clip_count && `${m.audio_clip_count} clips`,
    ].filter(Boolean).join(" · ");
    const source = m.own_authored && /^https?:\/\//.test(m.source_url || "")
      ? `<a class="row-ext" href="${esc(m.source_url)}" target="_blank" rel="noopener noreferrer" title="${esc(m.source_label || "Original essay")}" aria-label="${esc(m.source_label || "Read original essay")}">Essay ↗</a>` : "";
    return `<li class="media-row">
      <a class="row-main" href="${safeHref(m.href)}" title="${esc(m.card_summary)}">
        <span class="row-title"><strong>${esc(title)}</strong> <span class="row-sub">${esc(m.card_title)}</span></span>
        <span class="row-meta">${esc(stats)}</span>
      </a>
      ${source}
      <span class="row-progress">
        ${p.missed ? `<span class="badge badge-warn" title="Missed drills">↻ ${p.missed}</span>` : ""}
        ${p.done ? '<span class="badge badge-sage">✓ Done</span>' : p.active ? `<span class="row-bar">${bar(p, title)}</span><span>${p.ch}/${p.total} · ${p.mastered}✓</span>` : '<span class="row-go" aria-hidden="true">→</span>'}
      </span>
    </li>`;
  }

  function renderMedia() {
    const q = fold(mediaQuery);
    const items = MEDIA.filter((m) => {
      if (activeGroup === "__active" ? !mediaProgress(m).active : activeGroup !== "all" && groupOf(m).key !== activeGroup) return false;
      return C.matches(fold(`${m.short_title} ${m.badge} ${m.card_title} ${m.card_summary} ${m.slug}`), q);
    });
    $("mediaNotesCountBadge").textContent = `${items.length} Guide${items.length === 1 ? "" : "s"}`;
    const limited = !showAll && !q && activeGroup === "all" && items.length > PAGE;
    const shown = limited ? items.slice(0, PAGE) : items;
    $("mediaNotesList").innerHTML = shown.length
      ? `<ul class="media-list">${shown.map(mediaRow).join("")}</ul>${limited ? `<button type="button" class="btn show-all" id="showAllMedia">Show all ${items.length} guides</button>` : ""}`
      : `<div class="upcoming-card">${MEDIA.length ? "No guides match this filter." : "No public guides built yet."}</div>`;
  }

  $("seasonFilterBar").addEventListener("click", (e) => {
    const b = e.target.closest("[data-group]");
    if (!b) return;
    activeGroup = b.dataset.group;
    renderFilters();
    renderMedia();
    [...$("seasonFilterBar").children].find((x) => x.dataset.group === activeGroup)?.focus();
  });
  $("mediaNotesList").addEventListener("click", (e) => {
    if (e.target.id !== "showAllMedia") return;
    showAll = true;
    renderMedia();
    $("mediaNotesList").querySelectorAll(".row-main")[PAGE]?.focus();
  });
  $("mediaFilter").addEventListener("input", (e) => {
    mediaQuery = e.target.value;
    renderMedia();
  });

  // ---------- Search ----------
  const KIND = { phrase: "Phrase", vocab: "Expression", culture: "Culture", grammar: "Grammar", guide: "Guide" };
  let index = null;
  let loading = null;
  let partial = false;
  let scope = "all";
  let level = "all";
  let limit = 20;

  function loadScript(src) {
    return new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = resolve;
      s.onerror = reject;
      document.head.appendChild(s);
    });
  }

  function prepare(data) {
    const sources = arr(data.sources).slice();
    const rows = arr(data.rows).filter(Array.isArray).slice();
    const guide = (kind, label, href, title, summary) => {
      sources.push({ kind, label, href, guide: true });
      rows.push([sources.length - 1, "guide", String(title || "").replace(/[`*]/g, ""), String(summary || "").replace(/[`*]/g, "")]);
    };
    CLASSES.forEach((c) => guide("class", c.label, c.href, c.title, c.summary));
    MEDIA.forEach((m) => guide("media", m.short_title || m.slug, m.href, `${m.badge || ""} — ${m.card_title || ""}`, m.card_summary));
    return rows
      .filter((r) => sources[r[0]])
      .map(([s, kind, fr, en, ex, lv, std]) => {
        const f = fold(fr);
        return { src: sources[s], kind, fr, en: en || "", ex: ex || "", lv: lv || "", std: std || "", f, all: `${f} ${fold(en)} ${fold(ex)} ${fold(std)}` };
      });
  }

  // Mirrors scripts/build_search_index.py for servers that have no generated index.
  async function fallbackIndex() {
    const data = { sources: [], rows: [] };
    const str = (o, ...ks) => ks.map((k) => o[k]).find((v) => typeof v === "string" && v.trim()) || "";
    const list = (o, k) => arr(o[k]).filter(isObj);
    const std = (o, sp = "spoken", st = "standard") => ((o.show_standard ?? o.has_reduction ?? true) && str(o, st) !== str(o, sp) ? str(o, st) : "");
    const dataUrl = (h) => String(h).replace(/index\.html$/, "data.js");
    const add = (i, kind, fr, en, ex = "", lv = "", sd = "") => {
      if (fr) data.rows.push([i, kind, fr, en.slice(0, 220), ex === fr ? "" : ex, lv, sd]);
    };
    await Promise.all(CLASSES.map((c) => loadScript(dataUrl(c.href)).catch(() => null)));
    CLASSES.forEach((c) => {
      const d = window[`CLASS_${String(c.number).padStart(2, "0")}_DATA`];
      if (!isObj(d)) return (partial = true);
      const i = data.sources.push({ kind: "class", label: c.label, href: c.href }) - 1;
      list(d, "cards").forEach((card) => add(i, "phrase", str(card, "french"), str(card, "english")));
    });
    // Every guide assigns the same global, so read each one as soon as it loads.
    await Promise.all(MEDIA.map((m) => new Promise((resolve) => {
      const s = document.createElement("script");
      s.src = dataUrl(m.href);
      s.async = true;
      s.onerror = () => { partial = true; resolve(null); };
      s.onload = () => { resolve(window.MEDIA_NOTES_DATA); window.MEDIA_NOTES_DATA = null; };
      document.head.appendChild(s);
    }))).then((all) => all.forEach((d, n) => {
      if (!isObj(d)) return;
      const m = MEDIA[n];
      const i = data.sources.push({ kind: "media", label: m.short_title || m.slug, href: m.href }) - 1;
      [["vocab", "vocab"], ["cultural", "culture"]].forEach(([k, kind]) => list(d, k).forEach((v) =>
        add(i, kind, str(v, "term", "french", "spoken"), str(v, "meaning", "english"), str(v, "spoken", "french", "standard"), str(v, "level"), std(v))));
      list(d, "grammar").forEach((g) => add(i, "grammar", str(g, "title"), str(g, "summary", "tip").slice(0, 160), "", str(g, "level")));
      list(d, "situational_drills").forEach((x) => add(i, "phrase", str(x, "model_spoken", "model_standard"), str(x, "english"), "", "", std(x, "model_spoken", "model_standard")));
    }));
    return data;
  }

  function ensureIndex() {
    if (!loading) {
      loading = loadScript("sessions/assets/search-index.js")
        .then(() => (isObj(window.FRENCH_SEARCH_INDEX) ? window.FRENCH_SEARCH_INDEX : fallbackIndex()))
        .catch(fallbackIndex)
        .then((d) => (index = prepare(d)));
    }
    return loading;
  }

  function score(r, q) {
    if (!C.matches(r.all, q)) return 0;
    let s = 1;
    if (r.f === q) s = 100;
    else if (r.f.startsWith(q)) s = 60;
    else if (` ${r.f} `.includes(` ${q} `)) s = 45;
    else if (r.f.includes(q)) s = 30;
    else if (C.matches(r.f, q)) s = 20;
    else if (r.all.includes(q)) s = 10;
    return s + (r.kind === "guide" ? 5 : 0);
  }

  const MEDIA_VIEW = { vocab: "vocab", culture: "culture", grammar: "grammar", phrase: "drills" };

  function resultHref(r) {
    if (r.src.guide) return r.src.href;
    const q = `q=${encodeURIComponent(r.fr)}`;
    if (r.src.kind === "class") return `${r.src.href}?${q}`;
    return `${r.src.href}?view=${MEDIA_VIEW[r.kind] || "index"}&${q}`;
  }

  function resultHtml(r) {
    const href = resultHref(r);
    const lang = r.kind === "guide" || r.kind === "grammar" ? "" : 'lang="fr"';
    return `<li><a class="result" href="${safeHref(href)}">
      <span class="result-fr" ${lang}>${esc(r.fr)}</span>
      <span class="result-en">${esc(r.en)}</span>
      ${r.ex ? `<span class="result-ex" lang="fr">${esc(r.ex)}</span>` : ""}
      ${r.std ? `<span class="result-ex">Standard: <span lang="fr">${esc(r.std)}</span></span>` : ""}
      <span class="result-meta"><span class="badge ${r.src.kind === "class" ? "badge-accent" : "badge-soft"}">${esc(r.src.label)}</span> ${KIND[r.kind] || ""}${r.lv ? ` <span class="badge badge-soft" title="Approximate level">${esc(r.lv)}</span>` : ""}</span>
    </a></li>`;
  }

  const pill = (attr, val, cur, label) =>
    `<button type="button" class="filter-pill ${cur === val ? "active" : ""}" aria-pressed="${cur === val}" data-${attr}="${esc(val)}">${esc(label)}</button>`;

  async function runSearch() {
    const out = $("searchResults");
    const q = fold($("siteSearch").value);
    if (q.length < 2) {
      out.hidden = true;
      out.innerHTML = "";
      $("searchStatus").textContent = "";
      return;
    }
    out.hidden = false;
    if (!index) {
      out.innerHTML = '<p class="muted">Loading search index…</p>';
      await ensureIndex();
      return runSearch();
    }
    const hits = [];
    index.forEach((r) => {
      const s = score(r, q);
      if (s) hits.push([s, r]);
    });
    hits.sort((a, b) => b[0] - a[0]);
    const levels = ["A1", "A2", "B1", "B2", "B2+", "C1"].filter((l) => l === level || hits.some(([, r]) => r.lv === l));
    const shown = hits.filter(([, r]) => (scope === "all" || r.src.kind === scope) && (level === "all" || r.lv === level));
    const focused = document.activeElement && out.contains(document.activeElement) ? document.activeElement.outerHTML.match(/data-(scope|level)="[^"]*"/) : null;
    $("searchStatus").textContent = `${shown.length} result${shown.length === 1 ? "" : "s"}`;
    out.innerHTML = `
      <div class="season-filter-bar" role="group" aria-label="Filter search results">
        ${pill("scope", "all", scope, `All (${hits.length})`)}${pill("scope", "class", scope, "Classes")}${pill("scope", "media", scope, "Media")}
        ${levels.length ? `<span class="filter-gap">Level</span>${pill("level", "all", level, "Any")}${levels.map((l) => pill("level", l, level, l)).join("")}` : ""}
      </div>
      ${partial ? '<p class="muted">Some content could not be loaded for search.</p>' : ""}
      ${shown.length ? `<ul class="result-list">${shown.slice(0, limit).map(([, r]) => resultHtml(r)).join("")}</ul>` : '<p class="muted">No matches. Try fewer words or another filter.</p>'}
      ${shown.length > limit ? `<button type="button" class="btn show-all" id="moreResults">Show more (${shown.length - limit} left)</button>` : ""}`;
    if (focused) out.querySelector(`[${focused[0]}]`)?.focus();
  }

  let timer = null;
  $("siteSearch").addEventListener("focus", ensureIndex, { once: true });
  $("siteSearch").addEventListener("input", () => {
    limit = 20;
    clearTimeout(timer);
    timer = setTimeout(runSearch, 120);
  });
  $("siteSearch").addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      e.target.value = "";
      runSearch();
    } else if (e.key === "ArrowDown") {
      e.preventDefault();
      $("searchResults").querySelector(".result")?.focus();
    } else if (e.key === "Enter") {
      $("searchResults").querySelector(".result")?.click();
    }
  });
  $("searchResults").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.id === "moreResults") {
      const prev = limit;
      limit += 30;
      runSearch().then(() => $("searchResults").querySelectorAll(".result")[prev]?.focus());
      return;
    }
    if (b.dataset.scope) scope = b.dataset.scope;
    if (b.dataset.level) level = b.dataset.level;
    limit = 20;
    runSearch();
  });
  $("searchResults").addEventListener("keydown", (e) => {
    if (!e.target.classList.contains("result") || !["ArrowDown", "ArrowUp"].includes(e.key)) return;
    e.preventDefault();
    const list = [...$("searchResults").querySelectorAll(".result")];
    const i = list.indexOf(e.target) + (e.key === "ArrowDown" ? 1 : -1);
    (i < 0 ? $("siteSearch") : list[i] || e.target).focus();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !e.ctrlKey && !e.metaKey && !e.target.closest("input, textarea, select")) {
      e.preventDefault();
      $("siteSearch").focus();
    }
  });

  // ---------- Theme ----------
  const legacyTheme = () => CLASSES.map((c) => (C.readJSON(c.storageKey) || {}).theme).find(Boolean);
  let theme = C.readTheme(legacyTheme());
  function applyTheme() {
    document.documentElement.setAttribute("data-theme", theme);
    $("btnTheme").textContent = theme === "dark" ? "☀️ Light" : "🌙 Dark";
    $("btnTheme").setAttribute("aria-label", theme === "dark" ? "Switch to light theme" : "Switch to dark theme");
  }
  $("btnTheme").addEventListener("click", () => {
    theme = theme === "dark" ? "light" : "dark";
    applyTheme();
    C.writeTheme(theme);
  });

  // ---------- Export / import ----------
  const FORMAT = "french-learning-progress";
  const LIST_FIELDS = ["completedChapters", "completedDays", "masteredCards", "masteredReflex", "completedRoleplays", "missed", "missedDrills"];
  const KEY_RE = /^french_[\w.-]{1,120}$/;

  function storedKeys() {
    const keys = [];
    try {
      for (let i = 0; i < localStorage.length; i += 1) {
        const k = localStorage.key(i);
        if (k && k.startsWith(C.KEY_PREFIX)) keys.push(k);
      }
    } catch {
      C.warnStorage();
    }
    return keys.sort();
  }

  function say(msg, isError) {
    const el = $("backupStatus");
    el.textContent = msg;
    el.classList.toggle("error", Boolean(isError));
  }

  $("btnExport").addEventListener("click", () => {
    const data = {};
    storedKeys().forEach((k) => {
      const raw = C.read(k);
      if (k === C.THEME_KEY) data[k] = raw;
      else {
        try {
          data[k] = JSON.parse(raw);
        } catch {
          data[k] = raw;
        }
      }
    });
    const n = Object.keys(data).length;
    if (!n) return say("There is no saved progress to export yet.", true);
    const blob = new Blob([JSON.stringify({ format: FORMAT, version: 1, exportedAt: new Date().toISOString(), data }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `french-progress-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    say(`Exported ${n} saved entr${n === 1 ? "y" : "ies"}.`);
  });

  function hasUnsafeKey(v, depth = 0) {
    if (depth > 20) return true;
    if (Array.isArray(v)) return v.some((x) => hasUnsafeKey(x, depth + 1));
    if (isObj(v)) return Object.keys(v).some((k) => ["__proto__", "constructor", "prototype"].includes(k) || hasUnsafeKey(v[k], depth + 1));
    return false;
  }

  /** Returns [[key, serialized]] or throws an Error describing the first problem. */
  function validateBackup(doc) {
    if (!isObj(doc) || doc.format !== FORMAT || !isObj(doc.data)) throw new Error("This is not a French Learning progress file.");
    if (doc.version !== 1) throw new Error(`Unsupported backup version: ${doc.version}.`);
    const entries = Object.entries(doc.data);
    if (!entries.length) throw new Error("The backup file is empty.");
    if (entries.length > 2000) throw new Error("The backup file has too many entries.");
    return entries.map(([k, v]) => {
      if (!KEY_RE.test(k)) throw new Error(`Unexpected key "${k.slice(0, 60)}".`);
      if (k === C.THEME_KEY) {
        if (v !== "light" && v !== "dark") throw new Error("Invalid theme value.");
        return [k, v];
      }
      if (hasUnsafeKey(v)) throw new Error(`Unsafe content in "${k}".`);
      if (/^french_(class|media)/.test(k)) {
        if (!isObj(v)) throw new Error(`"${k}" must be an object.`);
        LIST_FIELDS.forEach((f) => {
          if (f in v && !(Array.isArray(v[f]) && v[f].every((x) => typeof x === "string" || typeof x === "number"))) {
            throw new Error(`"${k}.${f}" must be a list.`);
          }
        });
        if ("bestMockScore" in v && v.bestMockScore !== null && typeof v.bestMockScore !== "number") throw new Error(`"${k}.bestMockScore" must be a number.`);
        if ("activeDay" in v && typeof v.activeDay !== "number") throw new Error(`"${k}.activeDay" must be a number.`);
        if ("activeView" in v && typeof v.activeView !== "string") throw new Error(`"${k}.activeView" must be text.`);
      }
      return [k, typeof v === "string" ? v : JSON.stringify(v)];
    });
  }

  $("btnImport").addEventListener("click", () => $("importFile").click());
  $("importFile").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    let entries;
    try {
      if (file.size > 5 * 1024 * 1024) throw new Error("The file is too large.");
      let doc;
      try {
        doc = JSON.parse(await file.text());
      } catch {
        throw new Error("The file is not valid JSON.");
      }
      entries = validateBackup(doc);
    } catch (err) {
      return say(`Import cancelled: ${err.message} Nothing was changed.`, true);
    }
    const overlap = entries.filter(([k]) => C.read(k) !== null).length;
    if (overlap && !window.confirm(`Import ${entries.length} entries? ${overlap} existing entr${overlap === 1 ? "y" : "ies"} in this browser will be replaced.`)) {
      return say("Import cancelled.");
    }
    const before = entries.map(([k]) => [k, C.read(k)]);
    try {
      entries.forEach(([k, v]) => localStorage.setItem(k, v));
    } catch {
      before.forEach(([k, v]) => {
        try {
          if (v === null) localStorage.removeItem(k);
          else localStorage.setItem(k, v);
        } catch {
          /* storage unavailable */
        }
      });
      C.warnStorage();
      return say("Import failed: the browser refused to save the data.", true);
    }
    refresh();
    say(`Imported ${entries.length} entr${entries.length === 1 ? "y" : "ies"}.`);
  });

  function refresh() {
    theme = C.readTheme(legacyTheme() || theme);
    applyTheme();
    renderContinue();
    renderClasses();
    renderFilters();
    renderMedia();
  }
  window.addEventListener("storage", (e) => {
    if (e.key === null || e.key.startsWith(C.KEY_PREFIX)) refresh();
  });
  window.addEventListener("pageshow", (e) => {
    if (e.persisted) refresh();
  });

  refresh();
  C.probeStorage();
})();
