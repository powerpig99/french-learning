(function () {
  const DATA = window.MEDIA_NOTES_DATA;
  if (!DATA) return;

  const THEME_KEY = "french_companion_theme";
  const STORAGE_KEY = DATA.meta.storage_key || "french_media_notes_v1";
  const LIST_KEYS = ["completedChapters", "masteredCards", "missedDrills"];

  // Returns null when storage is unavailable, so in-memory state survives.
  function loadState() {
    let raw;
    try { raw = localStorage.getItem(STORAGE_KEY); } catch (_) { return null; }
    try {
      const parsed = JSON.parse(raw || "{}");
      return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
    } catch (_) {
      return {};
    }
  }

  function normalizeState(saved) {
    const s = Object.assign({ speed: "normal", theme: null }, saved);
    LIST_KEYS.forEach(function (k) { if (!Array.isArray(s[k])) s[k] = []; });
    return s;
  }

  let storageOk = true;
  const state = normalizeState(loadState() || {});

  // Pull in whatever another tab saved since we last looked.
  function syncState() {
    if (!storageOk) return;
    const saved = loadState();
    if (saved === null) return;
    Object.keys(state).forEach(function (k) { delete state[k]; });
    Object.assign(state, normalizeState(saved));
  }

  function updateState(mutate) {
    syncState();
    mutate(state);
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); storageOk = true; } catch (_) { storageOk = false; }
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function fr(s) { return '<span lang="fr">' + esc(s) + '</span>'; }

  // Some cultural titles are English with quoted French; tag only the French part.
  function termHtml(s) {
    const t = String(s || "");
    if (/^(the|a|an|how|why|what|when)\s/i.test(t) || /\s(of|the|and|without|with|in)\s/i.test(t.split("(")[0])) {
      return esc(t).replace(/&#39;(.+?)&#39;(?=[\s),.;:]|$)/g, "'<span lang=\"fr\">$1</span>'");
    }
    return fr(t);
  }

  function fold(s) {
    return String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "")
      .replace(/œ/g, "oe").replace(/æ/g, "ae").replace(/[’‘`´]/g, "'").replace(/\s+/g, " ").trim();
  }

  function matches(q, fields) {
    return !q || fields.some(function (f) { return fold(f).includes(q); });
  }

  function showStandard(item, spoken, standard) {
    if (!standard || standard === spoken) return false;
    return item.show_standard === undefined ? true : !!item.show_standard;
  }

  function stdLine(label, text) {
    return '<div class="example-std"><strong>' + label + ':</strong> ' + fr(text) + '</div>';
  }

  // ---------- Hydrate Shell Metadata Dynamically ----------
  const shortTitle = DATA.meta.short_title || DATA.meta.slug || "Media Immersion";
  document.title = shortTitle + " — French Media Immersion Study Notes";
  const elEyebrow = document.getElementById("sbEyebrow");
  const elTitle = document.getElementById("sbTitle");
  const elMobTitle = document.getElementById("mobileTitle");
  const elNavVocab = document.getElementById("navVocabLabel");
  const elNavGrammar = document.getElementById("navGrammarLabel");
  const elNavCulture = document.getElementById("navCultureLabel");
  if (elEyebrow) elEyebrow.textContent = DATA.meta.eyebrow || "Media Immersion";
  if (elTitle) elTitle.textContent = shortTitle;
  if (elMobTitle) elMobTitle.textContent = shortTitle;
  if (elNavVocab) elNavVocab.textContent = "New Words & Expressions (" + DATA.vocab.length + ")";
  if (elNavGrammar) elNavGrammar.textContent = "Spoken Grammar & Reductions (" + DATA.grammar.length + ")";
  if (elNavCulture) elNavCulture.textContent = "Slang, Idioms & Culture (" + DATA.cultural.length + ")";

  // ---------- Theme Sync ----------
  const btnTheme = document.getElementById("btnThemeToggle");
  const btnMobileTheme = document.getElementById("btnMobileTheme");
  function applyTheme(mode) {
    const t = mode === "dark" ? "dark" : "light";
    const label = t === "dark" ? "Switch to light theme" : "Switch to dark theme";
    document.documentElement.setAttribute("data-theme", t);
    if (btnTheme) { btnTheme.textContent = t === "dark" ? "☀️ Light" : "🌙 Dark"; btnTheme.setAttribute("aria-label", label); }
    if (btnMobileTheme) { btnMobileTheme.textContent = t === "dark" ? "☀️" : "🌙"; btnMobileTheme.setAttribute("aria-label", label); }
  }

  let currentTheme = "light";
  try {
    currentTheme = localStorage.getItem(THEME_KEY) || state.theme || "light";
  } catch (_) {}
  applyTheme(currentTheme);

  function toggleTheme() {
    currentTheme = currentTheme === "dark" ? "light" : "dark";
    applyTheme(currentTheme);
    updateState(function (s) { s.theme = currentTheme; });
    try { localStorage.setItem(THEME_KEY, currentTheme); } catch (_) {}
  }
  if (btnTheme) btnTheme.addEventListener("click", toggleTheme);
  if (btnMobileTheme) btnMobileTheme.addEventListener("click", toggleTheme);

  // ---------- Default Speed Toggle ----------
  const btnSpeed = document.getElementById("btnSpeedToggle");
  function applySpeedBtn() {
    if (!btnSpeed) return;
    const isSlow = state.speed === "slow";
    btnSpeed.textContent = isSlow ? "🐢 0.75×" : "🔊 1.0×";
    btnSpeed.classList.toggle("active", isSlow);
    btnSpeed.setAttribute("aria-pressed", String(isSlow));
    btnSpeed.setAttribute("aria-label", "Slow default playback speed (now " + (isSlow ? "0.75×" : "1.0×") + ")");
  }
  applySpeedBtn();
  if (btnSpeed) {
    btnSpeed.addEventListener("click", function () {
      const next = state.speed === "slow" ? "normal" : "slow";
      updateState(function (s) { s.speed = next; });
      applySpeedBtn();
    });
  }

  // ---------- Mobile Drawer ----------
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const btnMobileMenu = document.getElementById("btnMobileMenu");
  function setDrawer(open) {
    if (sidebar) sidebar.classList.toggle("open", open);
    if (backdrop) backdrop.classList.toggle("open", open);
    if (btnMobileMenu) btnMobileMenu.setAttribute("aria-expanded", String(open));
  }
  function drawerOpen() { return !!sidebar && sidebar.classList.contains("open"); }
  function closeDrawer() { setDrawer(false); }
  if (btnMobileMenu && sidebar && backdrop) {
    btnMobileMenu.setAttribute("aria-controls", "sidebar");
    btnMobileMenu.setAttribute("aria-expanded", "false");
    btnMobileMenu.setAttribute("aria-label", "Chapters menu");
    btnMobileMenu.addEventListener("click", function () { setDrawer(!drawerOpen()); });
    backdrop.addEventListener("click", closeDrawer);
  }

  // ---------- Shared Audio Player ----------
  const player = new Audio();
  let activeBtn = null;
  let activeKey = "";
  function btnKey(btn) { return (btn.getAttribute("data-kind") || "slow") + "|" + btn.getAttribute("data-audio"); }
  function clearPlaying() {
    if (activeBtn) { activeBtn.classList.remove("playing"); activeBtn = null; }
    activeKey = "";
  }
  function stopAudio() {
    player.pause();
    clearPlaying();
  }
  function playFor(btn) {
    const preferSlow = btn.getAttribute("data-kind") === "default" && state.speed === "slow";
    const src = (preferSlow && btn.getAttribute("data-slow-audio")) || btn.getAttribute("data-audio");
    if (!src) return;
    const isSame = activeBtn === btn && !player.paused;
    stopAudio();
    if (isSame) return;
    player.src = src;
    const p = player.play();
    if (p && p.catch) p.catch(function () {});
    activeBtn = btn;
    activeKey = btnKey(btn);
    btn.classList.add("playing");
  }
  // Keep the playing highlight attached when the same view re-renders.
  function reattachPlaying() {
    if (!activeKey || (activeBtn && document.contains(activeBtn))) return;
    const again = Array.from(document.querySelectorAll(".play-btn[data-audio]")).find(function (b) { return btnKey(b) === activeKey; });
    if (again) { activeBtn = again; again.classList.add("playing"); } else { stopAudio(); }
  }
  player.addEventListener("ended", clearPlaying);

  document.addEventListener("click", function (ev) {
    const btn = ev.target.closest(".play-btn[data-audio]");
    if (btn) playFor(btn);
  });

  // ---------- Progress Bar ----------
  const navLinks = Array.from(document.querySelectorAll(".sb-link[data-view]"));
  function updateProgress() {
    const totalCh = DATA.meta.total_chapters || 4;
    const doneCh = state.completedChapters.length;
    const pct = Math.min(100, Math.round((doneCh / totalCh) * 100));
    const txt = document.getElementById("sbProgressText");
    const bar = document.getElementById("sbProgressBar");
    if (txt) txt.textContent = doneCh + " / " + totalCh + " chapters · " + state.masteredCards.length + "/" + DATA.vocab.length;
    if (bar) {
      bar.style.width = pct + "%";
      const track = bar.parentElement;
      track.setAttribute("role", "progressbar");
      track.setAttribute("aria-label", "Chapters completed");
      track.setAttribute("aria-valuemin", "0");
      track.setAttribute("aria-valuemax", String(totalCh));
      track.setAttribute("aria-valuenow", String(doneCh));
    }
    navLinks.forEach(function (link) {
      const v = link.getAttribute("data-view");
      link.classList.toggle("completed", state.completedChapters.includes(v));
    });
  }

  function markChapterComplete(chId) {
    if (["vocab", "grammar", "culture", "drills"].includes(chId)) {
      updateState(function (s) { if (!s.completedChapters.includes(chId)) s.completedChapters.push(chId); });
      updateProgress();
    }
  }

  function toggleMastered(id) {
    const want = !state.masteredCards.includes(id);
    updateState(function (s) {
      s.masteredCards = s.masteredCards.filter(function (x) { return x !== id; });
      if (want) s.masteredCards.push(id);
    });
    updateProgress();
  }

  function audioButtons(audio, slowAudio, label) {
    const what = label ? ": " + esc(label) : "";
    return (
      '<button class="play-btn" type="button" data-kind="default" data-audio="' + esc(audio) + '" data-slow-audio="' + esc(slowAudio) + '" aria-label="Play audio' + what + '">▶ Natural</button>' +
      '<button class="play-btn" type="button" data-audio="' + esc(slowAudio) + '" aria-label="Play audio slowly' + what + '">🐢 0.75×</button>'
    );
  }

  // ---------- Render Views ----------
  const stage = document.getElementById("stageRoot");
  const acts = Array.isArray(DATA.acts) ? DATA.acts : [];
  const LEVELS = ["A2", "B1", "B2+"];
  let currentView = "brief";
  let vocabAct = "all";
  let vocabQuery = "";
  let levelFilter = "all";
  let cultureAct = "all";
  let earAnswers = {};
  const earOrder = {};
  let retrySet = null; // ids being retried, or null for all drills
  let sitRevealed = {};
  let indexFilter = "all";
  let indexAct = "all";
  let indexQuery = "";
  let recallOn = false;
  let recallDir = "fr-en";
  let recallIdx = 0;
  let recallShown = false;
  let linked = null; // item opened from a hub search result
  function linkClass(item) { return item === linked ? " is-linked" : ""; }

  function pill(attrs, active, label) {
    return '<button class="btn btn-sm ' + (active ? "btn-primary" : "") + '" type="button" aria-pressed="' + (active ? "true" : "false") + '" ' + attrs + '>' + label + '</button>';
  }

  function renderActPills(scope, activeVal, items) {
    if (!acts.length) return "";
    let html = '<div class="act-filter-bar" role="group" aria-label="Filter by act">' +
      pill('data-act-scope="' + scope + '" data-act-val="all"', activeVal === "all", 'All Acts (' + items.length + ')');
    acts.forEach(function (a) {
      const cnt = items.filter(function (it) { return Number(it.act) === Number(a.act); }).length;
      if (cnt === 0) return;
      html += pill('data-act-scope="' + scope + '" data-act-val="' + a.act + '"', String(activeVal) === String(a.act), 'Act ' + a.act + ' (' + cnt + ')');
    });
    html += '</div>';
    return html;
  }

  function levelOk(item) { return levelFilter === "all" || item.level === levelFilter; }

  function levelBadge(level) {
    return level ? '<span class="badge badge-level" title="Approximate level">' + esc(level) + '</span>' : '';
  }

  function renderLevelPills(items) {
    if (!items.some(function (it) { return it.level; })) return "";
    let html = '<div class="act-filter-bar level-filter-bar" role="group" aria-label="Filter by level">' +
      '<span class="filter-label" title="Approximate CEFR level, estimated from word frequency">Level</span>' +
      pill('data-level="all"', levelFilter === "all", 'All');
    LEVELS.forEach(function (lv) {
      const cnt = items.filter(function (it) { return it.level === lv; }).length;
      if (cnt === 0 && levelFilter !== lv) return;
      html += pill('data-level="' + lv + '"', levelFilter === lv, lv + ' (' + cnt + ')');
    });
    return html + '</div>';
  }

  function renderBrief() {
    const m = DATA.meta;
    let actMapHtml = "";
    if (acts.length) {
      const rows = acts.map(function (a) {
        const vCnt = DATA.vocab.filter(function (v) { return Number(v.act) === Number(a.act); }).length;
        const cCnt = DATA.cultural.filter(function (c) { return Number(c.act) === Number(a.act); }).length;
        return (
          '<div class="act-card">' +
            '<div class="card-top" style="margin-bottom:4px;">' +
              '<span class="card-meta">' +
                '<span class="badge badge-accent">Act ' + a.act + '</span>' +
                '<span style="font-size:12px;color:var(--ink-faint);font-family:var(--font-mono);">' + esc(a.span) + '</span>' +
              '</span>' +
              '<span class="badge badge-sage">' + vCnt + ' expressions' + (cCnt ? ' · ' + cCnt + ' notes' : '') + '</span>' +
            '</div>' +
            '<div class="act-card-title">' + esc(a.title) + '</div>' +
            '<p class="act-card-summary">' + esc(a.summary) + '</p>' +
            '<div style="display:flex;flex-wrap:wrap;gap:6px;">' +
              '<button class="btn btn-sm" type="button" data-go="vocab" data-jump-act="' + a.act + '">Study Act ' + a.act + ' Expressions →</button>' +
              (cCnt ? '<button class="btn btn-sm" type="button" data-go="culture" data-jump-act="' + a.act + '">Act ' + a.act + ' Slang &amp; Culture →</button>' : '') +
            '</div>' +
          '</div>'
        );
      }).join("");
      actMapHtml =
        '<div class="panel">' +
          '<h3 style="margin:0 0 4px;font-family:var(--font-display);font-size:19px;">Act-by-Act Map (Acts 1–' + acts.length + ')</h3>' +
          '<p style="margin:0 0 12px;font-size:13.5px;color:var(--ink-muted);">Work through the entire guide smoothly, or filter Chapters 1 &amp; 3 by act as you watch.</p>' +
          '<div class="act-grid">' + rows + '</div>' +
        '</div>';
    }

    const isPodcast = m.media_type === "podcast";
    const sourceCallout = m.source_url
      ? '<p style="margin:10px 0 0;font-size:13.5px;"><a href="' + esc(m.source_url) + '" target="_blank" rel="noopener noreferrer" style="color:var(--accent);font-weight:600;text-decoration:none;">' + esc(m.source_label || "Read original bilingual essay →") + '</a></p>'
      : "";
    const pairCopy = isPodcast
      ? '<strong>How this pairs with your local immersion track:</strong> Study and shadow Chapters 1–4 anywhere on phone or desktop with full English translations and neural audio — then listen to the French podcast and let your synced 3-mode <code>French::MediaImmersion::Not a ToE</code> Anki deck schedule Recognition, Dictation, and EN → FR Production reviews.'
      : '<strong>How this pairs with your local immersion track:</strong> Study and shadow Chapters 1–4 anywhere on phone or desktop using these original sentences, full English translations, and neural audio — then watch in French and let your local <code>French::MediaImmersion</code> Anki deck schedule FSRS reviews.';
    const step3Title = isPodcast ? "Listen to " + esc(shortTitle) : "Watch " + esc(shortTitle);
    const step3Body = isPodcast
      ? "Listen to the full French podcast — follow the concepts naturally without stopping to translate."
      : "Watch in French with French subtitles — enjoy effortless comprehension from start to finish.";

    return (
      '<div class="chapter-eyebrow">' + esc(m.eyebrow) + ' · ' + esc(m.learner_mode) + '</div>' +
      '<h2 class="chapter-title">' + esc(m.title) + '</h2>' +
      '<p class="chapter-lead">' + esc(m.lead) + '</p>' +
      '<div class="stats-row">' +
        '<span><strong>' + DATA.vocab.length + '</strong> Core Expressions</span>' +
        '<span><strong>' + DATA.grammar.length + '</strong> Spoken Grammar Pillars</span>' +
        '<span><strong>' + DATA.cultural.length + '</strong> Slang &amp; Cultural Notes</span>' +
        '<span><strong>' + m.audio_clip_count + '</strong> France FR Neural Clips</span>' +
      '</div>' +
      '<div class="panel">' +
        '<h3 style="margin:0 0 6px;font-family:var(--font-display);font-size:19px;">' + (isPodcast ? 'Overview &amp; Conceptual Anchor' : 'Overview (Spoiler-Light)') + '</h3>' +
        '<p style="margin:0;font-size:14.5px;color:var(--ink-muted);">' + esc(m.context_summary) + '</p>' +
        sourceCallout +
        '<div class="callout info" style="margin-top:14px;">' +
          pairCopy +
        '</div>' +
      '</div>' +
      '<div class="panel">' +
        '<h3 style="margin:0 0 6px;font-family:var(--font-display);font-size:19px;">4-Step Immersion Loop</h3>' +
        '<div class="study-steps">' +
          '<div class="study-step"><div class="study-step-num">Step 1 · Preview</div><h4>New Words (' + DATA.vocab.length + ')</h4><p>Shadow the expressions at Natural &amp; 0.75× speed (straight through or act-by-act) so your ear locks onto them.</p></div>' +
          '<div class="study-step"><div class="study-step-num">Step 2 · Decode</div><h4>Spoken Grammar</h4><p>Review the ' + DATA.grammar.length + ' recurring spoken patterns and register shifts before ' + (isPodcast ? 'listening.' : 'watching.') + '</p></div>' +
          '<div class="study-step"><div class="study-step-num">Step 3 · Immerse</div><h4>' + step3Title + '</h4><p>' + step3Body + '</p></div>' +
          '<div class="study-step"><div class="study-step-num">Step 4 · Lock In</div><h4>Ear Trainer &amp; Anki</h4><p>Run the ' + DATA.ear_drills.length + ' Ear Checks &amp; ' + DATA.situational_drills.length + ' Speaking Reflexes here, then review your synced Anki cards.</p></div>' +
        '</div>' +
      '</div>' +
      actMapHtml +
      '<div class="chapter-footer">' +
        '<a class="btn" href="../../index.html">← All Sessions &amp; Immersion</a>' +
        '<button class="btn btn-primary" type="button" data-go="vocab">Start Chapter 1: New Words &amp; Expressions →</button>' +
      '</div>'
    );
  }

  function filteredVocab() {
    const q = fold(vocabQuery);
    return DATA.vocab.filter(function (v) {
      const okAct = vocabAct === "all" || String(v.act) === String(vocabAct);
      return okAct && levelOk(v) && matches(q, [v.term, v.meaning, v.spoken, v.english]);
    });
  }

  function vocabMeta(v) {
    const globalIdx = DATA.vocab.indexOf(v);
    const reduced = v.show_standard === undefined ? v.has_reduction : v.show_standard;
    return '<span class="card-meta">' +
      '<span class="badge badge-accent">#' + String(globalIdx + 1).padStart(2, "0") + '</span>' +
      (v.act ? '<span class="badge badge-soft">Act ' + v.act + '</span>' : '') +
      levelBadge(v.level) +
      '<span class="badge badge-soft">' + esc(v.pos) + '</span>' +
      '<span class="badge ' + (reduced ? 'badge-terracotta' : 'badge-sage') + '">' + esc(v.register) + '</span>' +
    '</span>';
  }

  function masterBtn(v) {
    const done = state.masteredCards.includes(v.id);
    return '<button class="btn btn-sm ' + (done ? 'btn-sage' : '') + '" type="button" aria-pressed="' + done + '" data-master="' + esc(v.id) + '">' + (done ? '✓ Mastered' : 'Mark Mastered') + '</button>';
  }

  function vocabExample(v, showFr, showEn) {
    return '<div class="example-box">' +
      (showFr ? '<p class="example-fr" lang="fr">' + esc(v.spoken) + '</p>' : '') +
      (showFr && showStandard(v, v.spoken, v.standard) ? stdLine("Standard FR", v.standard) : '') +
      (showEn ? '<div class="example-en"><strong>English:</strong> ' + esc(v.english) + '</div>' : '') +
      (showFr && showEn && v.ipa_cue ? '<div class="ipa-cue">🗣 ' + esc(v.ipa_cue) + '</div>' : '') +
    '</div>';
  }

  function vocabCard(v) {
    const done = state.masteredCards.includes(v.id);
    return (
      '<article class="study-card' + (done ? ' is-mastered' : '') + linkClass(v) + '">' +
        '<div class="card-top">' +
          vocabMeta(v) +
          '<span class="card-actions">' + audioButtons(v.audio, v.slow_audio, v.term) + masterBtn(v) + '</span>' +
        '</div>' +
        '<div class="term-heading" lang="fr">' + esc(v.term) + '</div>' +
        '<p class="meaning-line">' + esc(v.meaning) + '</p>' +
        '<p class="usage-text">' + esc(v.usage) + '</p>' +
        vocabExample(v, true, true) +
      '</article>'
    );
  }

  // Many glosses quote French examples; strip those from the EN → FR prompt.
  function recallGloss(v) {
    const core = String(v.term).replace(/\([^)]*\)/g, " ").split(/\s+\/\s+/)[0].trim()
      .replace(/^(le|la|les|un|une|des|se)\s+|^(l|s)['’]/i, "").replace(/[\s!?…]+$/, "");
    const hasCore = function (s) { return core.length > 2 && fold(s).includes(fold(core)); };
    let g = String(v.meaning).replace(/\s*\((?:[^()]|\([^()]*\))*\)/g, function (m) {
      return /(^|[\s(])['‘"«“]/.test(m) || hasCore(m) ? "" : m;
    });
    const parts = g.split(/\s+·\s+/).filter(function (p) { return !/^\s*(\(\d\)\s*)?['‘"«“]/.test(p); });
    g = parts.join(" · ").trim();
    return /[a-z]{2}/i.test(g) ? g : v.english;
  }

  function recallCard(list) {
    if (recallIdx >= list.length) recallIdx = Math.max(0, list.length - 1);
    const v = list[recallIdx];
    const done = state.masteredCards.includes(v.id);
    const toEn = recallDir === "fr-en";
    let body;
    if (toEn) {
      body = '<div class="term-heading recall-prompt" lang="fr">' + esc(v.term) + '</div>' +
        (recallShown ? '<div class="recall-answer"><p class="meaning-line">' + esc(v.meaning) + '</p><p class="usage-text">' + esc(v.usage) + '</p>' + vocabExample(v, true, true) + '</div>'
          : vocabExample(v, true, false));
    } else {
      body = '<p class="meaning-line recall-prompt">' + esc(recallGloss(v)) + '</p>' +
        (recallShown ? '<div class="recall-answer"><div class="term-heading" lang="fr">' + esc(v.term) + '</div>' + (recallGloss(v) !== v.meaning ? '<p class="usage-text">' + esc(v.meaning) + '</p>' : '') + '<p class="usage-text">' + esc(v.usage) + '</p>' + vocabExample(v, true, true) + '</div>'
          : vocabExample(v, false, true));
    }
    const canHear = toEn || recallShown;
    return (
      '<div class="recall-status" aria-live="polite">Card ' + (recallIdx + 1) + ' of ' + list.length + ' · ' + (toEn ? 'Recall the meaning' : 'Recall the French') + '</div>' +
      '<article class="study-card recall-card' + (done ? ' is-mastered' : '') + '" data-card="' + esc(v.id) + '">' +
        '<div class="card-top">' +
          vocabMeta(v) +
          '<span class="card-actions">' + (canHear ? audioButtons(v.audio, v.slow_audio, v.term) : '') + masterBtn(v) + '</span>' +
        '</div>' +
        '<div aria-live="polite">' + body + '</div>' +
        '<div class="recall-controls">' +
          '<button class="btn" type="button" data-recall="prev"' + (recallIdx === 0 ? ' aria-disabled="true"' : '') + '>← Previous</button>' +
          '<button class="btn btn-primary" type="button" data-recall="reveal" aria-expanded="' + recallShown + '">' + (recallShown ? 'Hide answer' : 'Reveal answer') + '</button>' +
          '<button class="btn" type="button" data-recall="next"' + (recallIdx >= list.length - 1 ? ' aria-disabled="true"' : '') + '>Next →</button>' +
        '</div>' +
      '</article>' +
      '<p class="kbd-help"><kbd>Space</kbd> reveal · <kbd>←</kbd> <kbd>→</kbd> previous / next · <kbd>A</kbd> audio · <kbd>M</kbd> mastered · <kbd>D</kbd> switch direction · <kbd>Esc</kbd> exit</p>'
    );
  }

  function vocabResults() {
    const list = filteredVocab();
    if (!list.length) return '<div class="panel">No matching expressions.</div>';
    return recallOn ? recallCard(list) : list.map(vocabCard).join("");
  }

  function vocabCount() { return filteredVocab().length + ' / ' + DATA.vocab.length; }

  function renderVocab() {
    return (
      '<div class="chapter-eyebrow">Chapter 1 · High-Frequency Expressions (<span id="resultCount" aria-live="polite">' + vocabCount() + '</span>)</div>' +
      '<h2 class="chapter-title">New Words &amp; Everyday Expressions</h2>' +
      '<p class="chapter-lead">Play each original example sentence aloud, shadow the spoken rhythm, and check the full English translation and phonetic cue.</p>' +
      renderActPills("vocab", vocabAct, DATA.vocab) +
      renderLevelPills(DATA.vocab) +
      '<div class="controls-bar">' +
        '<input id="vocabSearch" class="search-input" type="search" value="' + esc(vocabQuery) + '" aria-label="Search expressions" placeholder="Search French expressions or English translations…" />' +
        pill('data-recall="toggle"', recallOn, '🧠 Recall mode') +
        (recallOn
          ? '<span class="card-actions" role="group" aria-label="Recall direction">' +
              pill('data-recall-dir="fr-en"', recallDir === "fr-en", 'FR → EN') +
              pill('data-recall-dir="en-fr"', recallDir === "en-fr", 'EN → FR') +
            '</span>'
          : '') +
      '</div>' +
      '<div class="item-list" id="results">' + vocabResults() + '</div>' +
      '<div class="chapter-footer">' +
        '<button class="btn" type="button" data-go="brief">← Brief &amp; Act Map</button>' +
        '<button class="btn btn-primary" type="button" data-go="grammar" data-done="vocab">Complete &amp; Continue: Spoken Grammar →</button>' +
      '</div>'
    );
  }

  function renderGrammar() {
    let blocks = DATA.grammar.map(function (g, idx) {
      if (!levelOk(g)) return "";
      let exHtml = g.examples.map(function (ex) {
        const showStd = ex.show_standard === undefined ? true : !!ex.show_standard;
        return (
          '<div class="grammar-ex">' +
            '<div class="card-top">' +
              '<span class="badge badge-soft">' + esc(ex.note) + '</span>' +
              '<span class="card-actions">' + audioButtons(ex.audio, ex.slow_audio, ex.spoken) + '</span>' +
            '</div>' +
            '<p class="example-fr" lang="fr">' + esc(ex.spoken) + '</p>' +
            (showStd ? stdLine("Standard FR", ex.standard) : '') +
            '<div class="example-en"><strong>English:</strong> ' + esc(ex.english) + '</div>' +
          '</div>'
        );
      }).join("");

      return (
        '<article class="grammar-card' + linkClass(g) + '">' +
          '<div class="chapter-eyebrow" style="color:var(--sage);">Pattern ' + (idx + 1) + ' of ' + DATA.grammar.length + ' ' + levelBadge(g.level) + '</div>' +
          '<h3>' + esc(g.title) + '</h3>' +
          '<p class="usage-text" style="margin-bottom:10px;">' + esc(g.summary) + '</p>' +
          '<div class="callout sage"><strong>Practical Rule:</strong> ' + esc(g.tip) + '</div>' +
          exHtml +
        '</article>'
      );
    }).join("");

    return (
      '<div class="chapter-eyebrow">Chapter 2 · How Native French Actually Sounds</div>' +
      '<h2 class="chapter-title">Spoken French Grammar &amp; Reductions</h2>' +
      '<p class="chapter-lead">Core spoken mechanisms driving real French dialogue in ' + esc(shortTitle) + ' — explaining why native speech sounds so different from classroom French.</p>' +
      renderLevelPills(DATA.grammar) +
      '<div class="item-list">' + (blocks || '<div class="panel">No grammar patterns at this level. Choose “All” to see every pattern.</div>') + '</div>' +
      '<div class="chapter-footer">' +
        '<button class="btn" type="button" data-go="vocab">← New Words</button>' +
        '<button class="btn btn-primary" type="button" data-go="culture" data-done="grammar">Complete &amp; Continue: Slang &amp; Culture →</button>' +
      '</div>'
    );
  }

  function renderCulture() {
    const filtered = DATA.cultural.filter(function (c) {
      return cultureAct === "all" || String(c.act) === String(cultureAct);
    });
    let cards = filtered.map(function (c) {
      const idx = DATA.cultural.indexOf(c);
      return (
        '<article class="study-card culture-card' + linkClass(c) + '">' +
          '<div class="card-top">' +
            '<span class="card-meta">' +
              '<span class="badge badge-terracotta">#' + String(idx + 1).padStart(2, "0") + '</span>' +
              (c.act ? '<span class="badge badge-soft">Act ' + c.act + '</span>' : '') +
              '<span class="badge badge-soft">' + esc(c.pos) + '</span>' +
              '<span class="badge badge-soft">' + esc(c.register) + '</span>' +
            '</span>' +
            '<span class="card-actions">' + audioButtons(c.audio, c.slow_audio, c.term) + '</span>' +
          '</div>' +
          '<div class="term-heading">' + termHtml(c.term) + '</div>' +
          '<p class="meaning-line">' + esc(c.meaning) + '</p>' +
          '<p class="usage-text">' + esc(c.explanation) + '</p>' +
          '<div class="example-box">' +
            '<p class="example-fr" lang="fr">' + esc(c.french) + '</p>' +
            '<div class="example-en"><strong>English:</strong> ' + esc(c.english) + '</div>' +
            (c.ipa_cue ? '<div class="ipa-cue">🗣 ' + esc(c.ipa_cue) + '</div>' : '') +
          '</div>' +
        '</article>'
      );
    }).join("");

    return (
      '<div class="chapter-eyebrow">Chapter 3 · Idioms, Street Speech &amp; Culture (' + filtered.length + ' / ' + DATA.cultural.length + ')</div>' +
      '<h2 class="chapter-title">Slang, Idioms &amp; Cultural Notes</h2>' +
      '<p class="chapter-lead">Decode French cultural touchstones and vivid street idioms from ' + esc(shortTitle) + ' so they feel effortless when you hear them.</p>' +
      renderActPills("culture", cultureAct, DATA.cultural) +
      '<div class="item-list">' + cards + '</div>' +
      '<div class="chapter-footer">' +
        '<button class="btn" type="button" data-go="grammar">← Spoken Grammar</button>' +
        '<button class="btn btn-primary" type="button" data-go="drills" data-done="culture">Complete &amp; Continue: Ear Trainer →</button>' +
      '</div>'
    );
  }

  // ---------- Ear drills ----------
  function shuffledOrder(n) {
    const order = [];
    for (let i = 0; i < n; i++) order.push(i);
    for (let i = n - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      const tmp = order[i]; order[i] = order[j]; order[j] = tmp;
    }
    return order;
  }

  function findDrill(id) { return DATA.ear_drills.find(function (d) { return d.id === id; }); }

  function missedIds() {
    return DATA.ear_drills.map(function (d) { return d.id; }).filter(function (id) { return state.missedDrills.includes(id); });
  }

  function answerDrill(id, picked) {
    const d = findDrill(id);
    if (!d || earAnswers[id] !== undefined) return;
    earAnswers[id] = picked;
    updateState(function (s) {
      s.missedDrills = s.missedDrills.filter(function (x) { return x !== id; });
      if (picked !== d.correct) s.missedDrills.push(id);
    });
  }

  function resetDrills(ids) {
    ids.forEach(function (id) { delete earAnswers[id]; delete earOrder[id]; });
  }

  function renderDrillBar(list) {
    const answered = list.filter(function (d) { return earAnswers[d.id] !== undefined; });
    const right = answered.filter(function (d) { return earAnswers[d.id] === d.correct; }).length;
    const missed = missedIds();
    const inProgress = retrySet && answered.length < list.length;
    return '<div class="controls-bar drill-bar">' +
      '<span class="drill-score" id="drillScore" aria-live="polite">' +
        (retrySet ? 'Retrying missed · ' : '') + 'Score: <strong>' + right + ' / ' + answered.length + '</strong> answered (' + list.length + ' total)' +
      '</span>' +
      (missed.length && !inProgress ? '<button class="btn btn-sm btn-primary" type="button" data-drills="retry">↻ Retry missed (' + missed.length + ')</button>' : '') +
      (retrySet ? '<button class="btn btn-sm" type="button" data-drills="all">Show all drills</button>' : '') +
      (!retrySet && answered.length ? '<button class="btn btn-sm" type="button" data-drills="reset">Start over</button>' : '') +
    '</div>';
  }

  function renderDrills() {
    const list = retrySet ? DATA.ear_drills.filter(function (d) { return retrySet.includes(d.id); }) : DATA.ear_drills;
    let earHtml = list.map(function (d) {
      const idx = DATA.ear_drills.indexOf(d);
      const picked = earAnswers[d.id];
      const answered = picked !== undefined;
      if (!earOrder[d.id]) earOrder[d.id] = shuffledOrder(d.options.length);
      let opts = earOrder[d.id].map(function (oIdx) {
        let cls = "opt-btn";
        let mark = "";
        if (answered) {
          if (oIdx === d.correct) { cls += " correct"; mark = '<span aria-hidden="true">✓ </span><span class="sr-only">Correct answer: </span>'; }
          else if (oIdx === picked) { cls += " wrong"; mark = '<span aria-hidden="true">✗ </span><span class="sr-only">Your answer, incorrect: </span>'; }
        }
        return '<button class="' + cls + '" type="button" data-ear="' + esc(d.id) + '" data-opt="' + oIdx + '"' + (answered ? ' aria-disabled="true"' : '') + '>' + mark + esc(d.options[oIdx]) + '</button>';
      }).join("");
      const showStd = d.show_standard === undefined ? true : !!d.show_standard;

      return (
        '<article class="drill-card" data-drill="' + esc(d.id) + '">' +
          '<div class="card-top">' +
            '<span class="card-meta"><span class="badge badge-accent">Ear Check ' + (idx + 1) + ' / ' + DATA.ear_drills.length + '</span>' +
              (!answered && state.missedDrills.includes(d.id) ? '<span class="badge badge-terracotta">Missed before</span>' : '') +
            '</span>' +
            '<span class="card-actions">' + audioButtons(d.audio, d.slow_audio, "Ear Check " + (idx + 1)) + '</span>' +
          '</div>' +
          '<p id="q-' + esc(d.id) + '" style="margin:6px 0 0;font-weight:600;font-size:14.5px;">' + esc(d.question) + '</p>' +
          '<div class="option-list" role="group" aria-labelledby="q-' + esc(d.id) + '">' + opts + '</div>' +
          (answered
            ? '<div class="drill-feedback" role="status">' +
                '<div class="drill-verdict ' + (picked === d.correct ? 'ok' : 'ko') + '">' + (picked === d.correct ? 'Correct!' : 'Not quite. Saved for retry.') + '</div>' +
                '<div><strong>Spoken:</strong> ' + fr(d.spoken) + '</div>' +
                (showStd ? '<div><strong>Standard FR:</strong> ' + fr(d.standard) + '</div>' : '') +
                (d.english ? '<div style="margin-top:4px;color:var(--ink);"><strong>English:</strong> ' + esc(d.english) + '</div>' : '') +
                '<div style="margin-top:4px;color:var(--ink-muted);">' + esc(d.explain) + '</div>' +
              '</div>'
            : '') +
        '</article>'
      );
    }).join("");

    let sitHtml = DATA.situational_drills.map(function (s, idx) {
      const shown = !!sitRevealed[s.id];
      return (
        '<article class="drill-card' + linkClass(s) + '">' +
          '<div class="card-top">' +
            '<span class="badge badge-sage">Speak Aloud ' + (idx + 1) + ' / ' + DATA.situational_drills.length + '</span>' +
            (shown ? '<span class="card-actions" data-focus="sit-' + esc(s.id) + '" tabindex="-1">' + audioButtons(s.audio, s.slow_audio, "model reply " + (idx + 1)) + '</span>' : '') +
          '</div>' +
          '<p style="margin:6px 0;font-weight:600;font-size:15px;">' + esc(s.prompt) + '</p>' +
          '<p style="margin:0 0 10px;font-size:13px;color:var(--ink-muted);">Hint: ' + esc(s.hint) + '</p>' +
          (!shown
            ? '<button class="btn btn-primary btn-sm" type="button" data-sit="' + esc(s.id) + '">Reveal &amp; Listen to Model Reply</button>'
            : '<div class="example-box">' +
                '<p class="example-fr" lang="fr">' + esc(s.model_spoken) + '</p>' +
                (showStandard(s, s.model_spoken, s.model_standard) ? stdLine("Standard FR", s.model_standard) : '') +
                '<div class="example-en"><strong>English:</strong> ' + esc(s.english) + '</div>' +
              '</div>') +
        '</article>'
      );
    }).join("");

    return (
      '<div class="chapter-eyebrow">Chapter 4 · Active Listening &amp; Spoken Reflexes</div>' +
      '<h2 class="chapter-title">Ear Trainer &amp; Situational Reflex Drills</h2>' +
      '<p class="chapter-lead">First test your ear on ' + DATA.ear_drills.length + ' fast spoken reductions without seeing the text, then speak out loud in ' + DATA.situational_drills.length + ' real-life scenarios before revealing the full French and English answer.</p>' +
      '<h3 style="margin:26px 0 8px;font-family:var(--font-display);font-size:21px;">Part A — Spoken Reduction Ear Trainer</h3>' +
      renderDrillBar(list) +
      '<div class="item-list">' + earHtml + '</div>' +
      '<h3 style="margin:32px 0 8px;font-family:var(--font-display);font-size:21px;">Part B — Real-Life Speaking Reflexes</h3>' +
      '<div class="item-list">' + sitHtml + '</div>' +
      '<div class="chapter-footer">' +
        '<button class="btn" type="button" data-go="culture">← Slang &amp; Culture</button>' +
        '<button class="btn btn-primary" type="button" data-go="index" data-done="drills">Finish Notes &amp; Open Full Index →</button>' +
      '</div>'
    );
  }

  // ---------- Index ----------
  // Grammar rows span the whole guide and carry no act; cultural rows carry no level.
  function indexHasActs() {
    return DATA.reference_index.some(function (r) { return (indexFilter === "all" || r.group === indexFilter) && r.act; });
  }
  function indexHasLevels() {
    return DATA.reference_index.some(function (r) { return (indexFilter === "all" || r.group === indexFilter) && r.level; });
  }

  function filteredIndex() {
    const q = fold(indexQuery);
    const useAct = indexAct !== "all" && indexHasActs();
    const useLevel = indexHasLevels();
    return DATA.reference_index.filter(function (row) {
      const okGroup = indexFilter === "all" || row.group === indexFilter;
      const okAct = !useAct || String(row.act || "") === String(indexAct);
      return okGroup && okAct && (!useLevel || levelOk(row)) && matches(q, [row.term, row.french, row.english]);
    });
  }

  function indexCount() { return filteredIndex().length + ' / ' + DATA.reference_index.length; }

  function indexResults() {
    const rowsHtml = filteredIndex().map(function (row) {
      const term = row.group === "grammar" ? esc(row.term) : row.group === "vocab" ? fr(row.term) : termHtml(row.term);
      return (
        '<article class="study-card" style="padding:14px 16px;">' +
          '<div class="card-top">' +
            '<span class="card-meta">' +
              '<span class="badge badge-accent">' + term + '</span>' +
              (row.act ? '<span class="badge badge-soft">Act ' + row.act + '</span>' : '') +
              levelBadge(row.level) +
              '<span class="badge badge-soft">' + esc(row.group_label) + '</span>' +
            '</span>' +
            '<span class="card-actions">' + audioButtons(row.audio, row.slow_audio, row.french) + '</span>' +
          '</div>' +
          '<p class="example-fr" lang="fr" style="font-size:17px;">' + esc(row.french) + '</p>' +
          (showStandard(row, row.french, row.standard) ? stdLine("Standard", row.standard) : '') +
          '<div class="example-en"><strong>English:</strong> ' + esc(row.english) + '</div>' +
        '</article>'
      );
    }).join("");
    return rowsHtml || '<div class="panel">No matching entries.</div>';
  }

  function renderIndex() {
    let actPills = "";
    if (acts.length && !indexHasActs()) {
      actPills = '<p class="filter-note">Grammar examples apply to the whole guide, so the act filter is off here.</p>';
    } else if (acts.length) {
      actPills = '<div class="act-filter-bar" role="group" aria-label="Filter by act">' +
        pill('data-act-scope="index" data-act-val="all"', indexAct === "all", 'All Acts') +
        acts.map(function (a) {
          return pill('data-act-scope="index" data-act-val="' + a.act + '"', String(indexAct) === String(a.act), 'Act ' + a.act);
        }).join("") +
        '</div>';
    }
    const groupRows = DATA.reference_index.filter(function (r) { return indexFilter === "all" || r.group === indexFilter; });
    const groups = [["all", "All"], ["vocab", "New Words"], ["grammar", "Grammar"], ["culture", "Slang &amp; Culture"]];

    return (
      '<div class="chapter-eyebrow">Quick Audio Reference (<span id="resultCount" aria-live="polite">' + indexCount() + '</span>)</div>' +
      '<h2 class="chapter-title">All Expressions &amp; Practice Sentences</h2>' +
      '<p class="chapter-lead">Search or filter every expression, grammar example, and cultural note from ' + esc(shortTitle) + ' with instant Natural &amp; 0.75× Slow playback.</p>' +
      actPills +
      renderLevelPills(groupRows) +
      '<div class="controls-bar">' +
        '<input id="idxSearch" class="search-input" type="search" value="' + esc(indexQuery) + '" aria-label="Search the index" placeholder="Search French or English…" />' +
        '<span class="card-actions" role="group" aria-label="Filter by type">' +
          groups.map(function (g) { return pill('data-filter="' + g[0] + '"', indexFilter === g[0], g[1]); }).join("") +
        '</span>' +
      '</div>' +
      '<div class="item-list" id="results">' + indexResults() + '</div>'
    );
  }

  // ---------- Rendering & focus ----------
  function focusSelector(el) {
    if (!el || !stage.contains(el) || el === stage) return "";
    if (el.id) return "#" + CSS.escape(el.id);
    const attrs = Array.from(el.attributes).filter(function (a) { return a.name.indexOf("data-") === 0; });
    return attrs.map(function (a) { return "[" + a.name + '="' + CSS.escape(a.value) + '"]'; }).join("");
  }

  function withFocus(mutate, fallback) {
    const el = document.activeElement;
    const sel = focusSelector(el);
    mutate();
    reattachPlaying();
    if (!sel) return;
    const target = stage.querySelector(sel) || (fallback && stage.querySelector(fallback));
    if (target && target !== document.activeElement) target.focus({ preventScroll: true });
  }

  function refreshResults(fallback) {
    const box = document.getElementById("results");
    const count = document.getElementById("resultCount");
    if (!box) return;
    withFocus(function () {
      const isVocab = currentView === "vocab";
      box.innerHTML = isVocab ? vocabResults() : indexResults();
      if (count) count.textContent = isVocab ? vocabCount() : indexCount();
    }, fallback);
  }

  const VIEWS = { brief: renderBrief, vocab: renderVocab, grammar: renderGrammar, culture: renderCulture, drills: renderDrills, index: renderIndex };

  function render(fallback) {
    if (!stage) return;
    navLinks.forEach(function (l) {
      const on = l.getAttribute("data-view") === currentView;
      l.classList.toggle("active", on);
      if (on) l.setAttribute("aria-current", "page"); else l.removeAttribute("aria-current");
    });
    withFocus(function () { stage.innerHTML = VIEWS[currentView](); }, fallback);
    updateProgress();
  }

  function goTo(view, moveFocus) {
    stopAudio();
    currentView = view;
    linked = null;
    if (window.location.search) {
      try { history.replaceState(null, "", window.location.pathname + window.location.hash); } catch (_) {}
    }
    render();
    if (moveFocus) {
      const h = stage.querySelector(".chapter-title");
      if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function resetRecall() { recallIdx = 0; recallShown = false; }

  function recallAction(action) {
    const list = filteredVocab();
    if (action === "toggle") { recallOn = !recallOn; resetRecall(); stopAudio(); render('[data-recall="toggle"]'); return; }
    if (!recallOn || !list.length) return;
    const v = list[Math.min(recallIdx, list.length - 1)];
    if (action === "reveal") recallShown = !recallShown;
    else if (action === "next" || action === "prev") {
      const next = recallIdx + (action === "next" ? 1 : -1);
      if (next < 0 || next >= list.length) return;
      recallIdx = next; recallShown = false; stopAudio();
    } else if (action === "master") toggleMastered(v.id);
    else if (action === "dir") { recallDir = recallDir === "fr-en" ? "en-fr" : "fr-en"; recallShown = false; stopAudio(); render(); return; }
    else if (action === "audio") {
      const b = stage.querySelector('.recall-card .play-btn[data-kind="default"]');
      if (b) playFor(b);
      return;
    }
    refreshResults('[data-recall="reveal"]');
  }

  navLinks.forEach(function (link) {
    link.addEventListener("click", function () {
      const wasOpen = drawerOpen();
      closeDrawer();
      goTo(link.getAttribute("data-view"), wasOpen);
    });
  });

  if (stage) {
    stage.addEventListener("input", function (e) {
      if (e.target.id === "vocabSearch") { vocabQuery = e.target.value; resetRecall(); refreshResults(); }
      else if (e.target.id === "idxSearch") { indexQuery = e.target.value; refreshResults(); }
    });
  }

  document.addEventListener("click", function (ev) {
    const go = ev.target.closest("[data-go]");
    if (go) {
      const done = go.getAttribute("data-done");
      if (done) markChapterComplete(done);
      const jumpAct = go.getAttribute("data-jump-act");
      const dest = go.getAttribute("data-go");
      if (jumpAct) {
        if (dest === "vocab") { vocabAct = jumpAct; vocabQuery = ""; levelFilter = "all"; resetRecall(); }
        if (dest === "culture") cultureAct = jumpAct;
      }
      goTo(dest, true);
      return;
    }
    const actBtn = ev.target.closest("[data-act-scope]");
    if (actBtn) {
      const sc = actBtn.getAttribute("data-act-scope");
      const val = actBtn.getAttribute("data-act-val");
      if (sc === "vocab") { vocabAct = val; resetRecall(); }
      else if (sc === "culture") cultureAct = val;
      else if (sc === "index") indexAct = val;
      render();
      return;
    }
    const lv = ev.target.closest("[data-level]");
    if (lv) { levelFilter = lv.getAttribute("data-level"); resetRecall(); render(); return; }
    const rc = ev.target.closest("[data-recall]");
    if (rc) { recallAction(rc.getAttribute("data-recall")); return; }
    const dir = ev.target.closest("[data-recall-dir]");
    if (dir) { recallDir = dir.getAttribute("data-recall-dir"); recallShown = false; stopAudio(); render(); return; }
    const master = ev.target.closest("[data-master]");
    if (master) {
      toggleMastered(master.getAttribute("data-master"));
      refreshResults();
      return;
    }
    const ear = ev.target.closest("[data-ear]");
    if (ear) {
      const id = ear.getAttribute("data-ear");
      if (earAnswers[id] !== undefined) return;
      answerDrill(id, parseInt(ear.getAttribute("data-opt"), 10));
      render();
      return;
    }
    const dr = ev.target.closest("[data-drills]");
    if (dr) {
      const mode = dr.getAttribute("data-drills");
      stopAudio();
      if (mode === "retry") { retrySet = missedIds(); resetDrills(retrySet); }
      else if (mode === "all") retrySet = null;
      else resetDrills(DATA.ear_drills.map(function (d) { return d.id; }));
      render("[data-drill] .play-btn");
      return;
    }
    const sit = ev.target.closest("[data-sit]");
    if (sit) {
      const id = sit.getAttribute("data-sit");
      sitRevealed[id] = true;
      render('[data-focus="sit-' + CSS.escape(id) + '"] .play-btn');
      return;
    }
    const filt = ev.target.closest("[data-filter]");
    if (filt) {
      indexFilter = filt.getAttribute("data-filter");
      render();
    }
  });

  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape" && drawerOpen()) { closeDrawer(); btnMobileMenu.focus(); return; }
    if (!recallOn || currentView !== "vocab" || ev.ctrlKey || ev.metaKey || ev.altKey) return;
    const t = ev.target;
    if (t.closest && t.closest("input, textarea, select, [contenteditable]")) return;
    const key = ev.key.length === 1 ? ev.key.toLowerCase() : ev.key;
    if (key === " " || key === "Enter") {
      // Let other focused controls keep their native activation.
      const ctl = t.closest && t.closest("button, a");
      if (ctl && !ctl.hasAttribute("data-recall")) return;
      if (ctl && key === "Enter") return;
      ev.preventDefault();
      if (!ev.repeat) recallAction("reveal");
      return;
    }
    const map = { ArrowRight: "next", ArrowLeft: "prev", a: "audio", m: "master", d: "dir", Escape: "toggle" };
    if (map[key]) {
      ev.preventDefault();
      if (!ev.repeat || key.indexOf("Arrow") === 0) recallAction(map[key]);
    }
  });
  // Stop Space from also clicking the focused recall button on keyup.
  document.addEventListener("keyup", function (ev) {
    if (recallOn && currentView === "vocab" && ev.key === " " && ev.target.closest && ev.target.closest("[data-recall]")) ev.preventDefault();
  });

  window.addEventListener("storage", function (ev) {
    if (ev.key === THEME_KEY && ev.newValue) { currentTheme = ev.newValue; applyTheme(currentTheme); return; }
    if (ev.key !== STORAGE_KEY && ev.key !== null) return;
    syncState();
    applySpeedBtn();
    updateProgress();
    if (currentView === "vocab") refreshResults();
    else if (currentView === "drills") render();
  });

  // ---------- Deep links from the hub: ?view=…&q=… or ?view=drills&retry=1 ----------
  function linkKey(s) {
    return fold(String(s || "").replace(/<[^>]+>/g, "")).replace(/[^a-z0-9]+/g, " ").trim();
  }

  function findLinked(list, q, field) {
    const key = linkKey(q);
    if (!key) return null;
    const keyOf = function (it) { return linkKey(field(it)); };
    // The search index truncates very long text with an ellipsis.
    const cut = /…$/.test(q) && q.length > 200;
    return list.find(function (it) { return keyOf(it) === key; }) ||
      (cut ? list.find(function (it) { return keyOf(it).indexOf(key) === 0; }) : null) || null;
  }

  function applyDeepLink() {
    const params = new URLSearchParams(window.location.search);
    const q = (params.get("q") || "").trim();
    let view = params.get("view") || (q ? "index" : "");
    if (!Object.prototype.hasOwnProperty.call(VIEWS, view)) return;
    currentView = view;
    if (view === "drills" && params.has("retry") && missedIds().length) retrySet = missedIds();
    if (!q) return;
    const term = function (it) { return it.term; };
    const targets = {
      vocab: [DATA.vocab, term],
      culture: [DATA.cultural, term],
      grammar: [DATA.grammar, function (g) { return g.title; }],
      drills: [DATA.situational_drills, function (s) { return s.model_spoken || s.model_standard; }]
    };
    if (targets[view]) linked = findLinked(targets[view][0], q, targets[view][1]);
    if (view === "vocab") vocabQuery = linked ? linked.term : q;
    else if (linked && view === "drills") sitRevealed[linked.id] = true; // the hub already showed this reply
    else if (!linked && view !== "brief") {
      currentView = "index";
      const row = findLinked(DATA.reference_index, q, term) || findLinked(DATA.reference_index, q, function (r) { return r.french; });
      indexQuery = row ? (linkKey(row.term) === linkKey(q) ? row.term : row.french) : q;
    }
  }

  function showLinked() {
    const el = stage && stage.querySelector(".is-linked");
    if (!el) return;
    if (currentView === "vocab" && filteredVocab().length < 2) return;
    el.setAttribute("tabindex", "-1");
    el.focus({ preventScroll: true });
    const jump = function () { el.scrollIntoView({ block: "start" }); };
    jump();
    // Web fonts can shift the layout after the first jump.
    if (document.fonts && document.fonts.ready) {
      const y = window.scrollY;
      document.fonts.ready.then(function () { if (window.scrollY === y && document.contains(el)) jump(); });
    }
  }

  applyDeepLink();
  render();
  showLinked();
})();
