(function () {
  const DATA = window.MEDIA_NOTES_DATA;
  if (!DATA) return;

  const THEME_KEY = "french_companion_theme";
  const STORAGE_KEY = DATA.meta.storage_key || "french_media_notes_v1";

  function loadState() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEY) || "{}");
    } catch (_) {
      return {};
    }
  }

  const state = Object.assign(
    { completedChapters: [], masteredCards: [], speed: "normal", theme: null },
    loadState()
  );

  function saveState() {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state)); } catch (_) {}
  }

  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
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
    document.documentElement.setAttribute("data-theme", t);
    if (btnTheme) btnTheme.textContent = t === "dark" ? "☀️ Light" : "🌙 Dark";
    if (btnMobileTheme) btnMobileTheme.textContent = t === "dark" ? "☀️" : "🌙";
  }

  let currentTheme = "light";
  try {
    currentTheme = localStorage.getItem(THEME_KEY) || state.theme || "light";
  } catch (_) {}
  applyTheme(currentTheme);

  function toggleTheme() {
    currentTheme = currentTheme === "dark" ? "light" : "dark";
    state.theme = currentTheme;
    applyTheme(currentTheme);
    saveState();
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
  }
  applySpeedBtn();
  if (btnSpeed) {
    btnSpeed.addEventListener("click", function () {
      state.speed = state.speed === "slow" ? "normal" : "slow";
      saveState();
      applySpeedBtn();
    });
  }

  // ---------- Mobile Drawer ----------
  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const btnMobileMenu = document.getElementById("btnMobileMenu");
  function closeDrawer() {
    if (sidebar) sidebar.classList.remove("open");
    if (backdrop) backdrop.classList.remove("open");
  }
  if (btnMobileMenu && sidebar && backdrop) {
    btnMobileMenu.addEventListener("click", function () {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });
    backdrop.addEventListener("click", closeDrawer);
  }

  // ---------- Shared Audio Player ----------
  const player = new Audio();
  let activeBtn = null;
  function clearPlaying() {
    if (activeBtn) { activeBtn.classList.remove("playing"); activeBtn = null; }
  }
  player.addEventListener("ended", clearPlaying);

  document.addEventListener("click", function (ev) {
    const btn = ev.target.closest(".play-btn[data-audio]");
    if (!btn) return;
    const preferSlow = btn.getAttribute("data-kind") === "default" && state.speed === "slow";
    const src = (preferSlow && btn.getAttribute("data-slow-audio")) || btn.getAttribute("data-audio");
    if (!src) return;
    const isSame = activeBtn === btn && !player.paused;
    clearPlaying();
    if (isSame) { player.pause(); return; }
    player.src = src;
    player.play().catch(function () {});
    activeBtn = btn;
    btn.classList.add("playing");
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
    if (bar) bar.style.width = pct + "%";
    navLinks.forEach(function (link) {
      const v = link.getAttribute("data-view");
      link.classList.toggle("completed", state.completedChapters.includes(v));
    });
  }

  function markChapterComplete(chId) {
    if (["vocab", "grammar", "culture", "drills"].includes(chId) && !state.completedChapters.includes(chId)) {
      state.completedChapters.push(chId);
      saveState();
      updateProgress();
    }
  }

  function toggleMastered(id) {
    if (state.masteredCards.includes(id)) {
      state.masteredCards = state.masteredCards.filter(function (x) { return x !== id; });
    } else {
      state.masteredCards.push(id);
    }
    saveState();
    updateProgress();
  }

  function audioButtons(audio, slowAudio) {
    return (
      '<button class="play-btn" type="button" data-kind="default" data-audio="' + esc(audio) + '" data-slow-audio="' + esc(slowAudio) + '">▶ Natural</button>' +
      '<button class="play-btn" type="button" data-audio="' + esc(slowAudio) + '">🐢 0.75×</button>'
    );
  }

  // ---------- Render Views ----------
  const stage = document.getElementById("stageRoot");
  const acts = Array.isArray(DATA.acts) ? DATA.acts : [];
  let currentView = "brief";
  let vocabAct = "all";
  let vocabQuery = "";
  let cultureAct = "all";
  let earAnswers = {};
  let sitRevealed = {};
  let indexFilter = "all";
  let indexAct = "all";
  let indexQuery = "";

  function renderActPills(scope, activeVal, items) {
    if (!acts.length) return "";
    let html = '<div class="act-filter-bar">' +
      '<button class="btn btn-sm ' + (activeVal === "all" ? "btn-primary" : "") + '" type="button" data-act-scope="' + scope + '" data-act-val="all">All Acts (' + items.length + ')</button>';
    acts.forEach(function (a) {
      const cnt = items.filter(function (it) { return Number(it.act) === Number(a.act); }).length;
      if (cnt === 0) return;
      html += '<button class="btn btn-sm ' + (String(activeVal) === String(a.act) ? "btn-primary" : "") + '" type="button" data-act-scope="' + scope + '" data-act-val="' + a.act + '">Act ' + a.act + ' (' + cnt + ')</button>';
    });
    html += '</div>';
    return html;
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

  function renderVocab() {
    const q = vocabQuery.trim().toLowerCase();
    const filtered = DATA.vocab.filter(function (v) {
      const okAct = vocabAct === "all" || String(v.act) === String(vocabAct);
      const okQ = !q ||
        v.term.toLowerCase().includes(q) ||
        v.meaning.toLowerCase().includes(q) ||
        v.spoken.toLowerCase().includes(q) ||
        v.english.toLowerCase().includes(q);
      return okAct && okQ;
    });

    let cardsHtml = filtered.map(function (v) {
      const globalIdx = DATA.vocab.indexOf(v);
      const done = state.masteredCards.includes(v.id);
      const showStd = v.standard && v.standard !== v.spoken;
      return (
        '<article class="study-card' + (done ? ' is-mastered' : '') + '">' +
          '<div class="card-top">' +
            '<span class="card-meta">' +
              '<span class="badge badge-accent">#' + String(globalIdx + 1).padStart(2, "0") + '</span>' +
              (v.act ? '<span class="badge badge-soft">Act ' + v.act + '</span>' : '') +
              '<span class="badge badge-soft">' + esc(v.pos) + '</span>' +
              '<span class="badge ' + (v.has_reduction ? 'badge-terracotta' : 'badge-sage') + '">' + esc(v.register) + '</span>' +
            '</span>' +
            '<span class="card-actions">' +
              audioButtons(v.audio, v.slow_audio) +
              '<button class="btn btn-sm ' + (done ? 'btn-sage' : '') + '" type="button" data-master="' + esc(v.id) + '">' + (done ? '✓ Mastered' : 'Mark Mastered') + '</button>' +
            '</span>' +
          '</div>' +
          '<div class="term-heading">' + esc(v.term) + '</div>' +
          '<p class="meaning-line">' + esc(v.meaning) + '</p>' +
          '<p class="usage-text">' + esc(v.usage) + '</p>' +
          '<div class="example-box">' +
            '<p class="example-fr">' + esc(v.spoken) + '</p>' +
            (showStd ? '<div class="example-std"><strong>Standard FR:</strong> ' + esc(v.standard) + '</div>' : '') +
            '<div class="example-en"><strong>English:</strong> ' + esc(v.english) + '</div>' +
            (v.ipa_cue ? '<div class="ipa-cue">🗣 ' + esc(v.ipa_cue) + '</div>' : '') +
          '</div>' +
        '</article>'
      );
    }).join("");

    return (
      '<div class="chapter-eyebrow">Chapter 1 · High-Frequency Expressions (' + filtered.length + ' / ' + DATA.vocab.length + ')</div>' +
      '<h2 class="chapter-title">New Words &amp; Everyday Expressions</h2>' +
      '<p class="chapter-lead">Play each original example sentence aloud, shadow the spoken rhythm, and check the full English translation and phonetic cue.</p>' +
      renderActPills("vocab", vocabAct, DATA.vocab) +
      '<div class="controls-bar">' +
        '<input id="vocabSearch" class="search-input" type="search" value="' + esc(vocabQuery) + '" placeholder="Search French expressions or English translations…" />' +
      '</div>' +
      '<div class="item-list">' + (cardsHtml || '<div class="panel">No matching expressions.</div>') + '</div>' +
      '<div class="chapter-footer">' +
        '<button class="btn" type="button" data-go="brief">← Brief &amp; Act Map</button>' +
        '<button class="btn btn-primary" type="button" data-go="grammar" data-done="vocab">Complete &amp; Continue: Spoken Grammar →</button>' +
      '</div>'
    );
  }

  function renderGrammar() {
    let blocks = DATA.grammar.map(function (g, idx) {
      let exHtml = g.examples.map(function (ex) {
        return (
          '<div class="grammar-ex">' +
            '<div class="card-top">' +
              '<span class="badge badge-soft">' + esc(ex.note) + '</span>' +
              '<span class="card-actions">' + audioButtons(ex.audio, ex.slow_audio) + '</span>' +
            '</div>' +
            '<p class="example-fr">' + esc(ex.spoken) + '</p>' +
            '<div class="example-std"><strong>Standard / Register:</strong> ' + esc(ex.standard) + '</div>' +
            '<div class="example-en"><strong>English:</strong> ' + esc(ex.english) + '</div>' +
          '</div>'
        );
      }).join("");

      return (
        '<article class="grammar-card">' +
          '<div class="chapter-eyebrow" style="color:var(--sage);">Pattern ' + (idx + 1) + ' of ' + DATA.grammar.length + '</div>' +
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
      '<div class="item-list">' + blocks + '</div>' +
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
        '<article class="study-card culture-card">' +
          '<div class="card-top">' +
            '<span class="card-meta">' +
              '<span class="badge badge-terracotta">#' + String(idx + 1).padStart(2, "0") + '</span>' +
              (c.act ? '<span class="badge badge-soft">Act ' + c.act + '</span>' : '') +
              '<span class="badge badge-soft">' + esc(c.pos) + '</span>' +
              '<span class="badge badge-soft">' + esc(c.register) + '</span>' +
            '</span>' +
            '<span class="card-actions">' + audioButtons(c.audio, c.slow_audio) + '</span>' +
          '</div>' +
          '<div class="term-heading">' + esc(c.term) + '</div>' +
          '<p class="meaning-line">' + esc(c.meaning) + '</p>' +
          '<p class="usage-text">' + esc(c.explanation) + '</p>' +
          '<div class="example-box">' +
            '<p class="example-fr">' + esc(c.french) + '</p>' +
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

  function renderDrills() {
    let earHtml = DATA.ear_drills.map(function (d, idx) {
      const picked = earAnswers[d.id];
      const answered = picked !== undefined;
      let opts = d.options.map(function (opt, oIdx) {
        let cls = "opt-btn";
        if (answered) {
          if (oIdx === d.correct) cls += " correct";
          else if (oIdx === picked) cls += " wrong";
        }
        return '<button class="' + cls + '" type="button" data-ear="' + esc(d.id) + '" data-opt="' + oIdx + '">' + esc(opt) + '</button>';
      }).join("");

      return (
        '<article class="drill-card">' +
          '<div class="card-top">' +
            '<span class="badge badge-accent">Ear Check ' + (idx + 1) + ' / ' + DATA.ear_drills.length + '</span>' +
            '<span class="card-actions">' + audioButtons(d.audio, d.slow_audio) + '</span>' +
          '</div>' +
          '<p style="margin:6px 0 0;font-weight:600;font-size:14.5px;">' + esc(d.question) + '</p>' +
          '<div class="option-list">' + opts + '</div>' +
          (answered
            ? '<div class="drill-feedback">' +
                '<div><strong>Spoken:</strong> ' + esc(d.spoken) + '</div>' +
                '<div><strong>Standard FR:</strong> ' + esc(d.standard) + '</div>' +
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
        '<article class="drill-card">' +
          '<div class="card-top">' +
            '<span class="badge badge-sage">Speak Aloud ' + (idx + 1) + ' / ' + DATA.situational_drills.length + '</span>' +
            (shown ? '<span class="card-actions">' + audioButtons(s.audio, s.slow_audio) + '</span>' : '') +
          '</div>' +
          '<p style="margin:6px 0;font-weight:600;font-size:15px;">' + esc(s.prompt) + '</p>' +
          '<p style="margin:0 0 10px;font-size:13px;color:var(--ink-muted);">Hint: ' + esc(s.hint) + '</p>' +
          (!shown
            ? '<button class="btn btn-primary btn-sm" type="button" data-sit="' + esc(s.id) + '">Reveal &amp; Listen to Model Reply</button>'
            : '<div class="example-box">' +
                '<p class="example-fr">' + esc(s.model_spoken) + '</p>' +
                (s.model_standard && s.model_standard !== s.model_spoken ? '<div class="example-std"><strong>Standard FR:</strong> ' + esc(s.model_standard) + '</div>' : '') +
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
      '<div class="item-list">' + earHtml + '</div>' +
      '<h3 style="margin:32px 0 8px;font-family:var(--font-display);font-size:21px;">Part B — Real-Life Speaking Reflexes</h3>' +
      '<div class="item-list">' + sitHtml + '</div>' +
      '<div class="chapter-footer">' +
        '<button class="btn" type="button" data-go="culture">← Slang &amp; Culture</button>' +
        '<button class="btn btn-primary" type="button" data-go="index" data-done="drills">Finish Notes &amp; Open Full Index →</button>' +
      '</div>'
    );
  }

  function renderIndex() {
    const q = indexQuery.trim().toLowerCase();
    const filtered = DATA.reference_index.filter(function (row) {
      const okGroup = indexFilter === "all" || row.group === indexFilter;
      const okAct = indexAct === "all" || String(row.act || "") === String(indexAct);
      const okText = !q ||
        row.term.toLowerCase().includes(q) ||
        row.french.toLowerCase().includes(q) ||
        row.english.toLowerCase().includes(q);
      return okGroup && okAct && okText;
    });

    const rowsHtml = filtered.map(function (row) {
      return (
        '<article class="study-card" style="padding:14px 16px;">' +
          '<div class="card-top">' +
            '<span class="card-meta">' +
              '<span class="badge badge-accent">' + esc(row.term) + '</span>' +
              (row.act ? '<span class="badge badge-soft">Act ' + row.act + '</span>' : '') +
              '<span class="badge badge-soft">' + esc(row.group_label) + '</span>' +
            '</span>' +
            '<span class="card-actions">' + audioButtons(row.audio, row.slow_audio) + '</span>' +
          '</div>' +
          '<p class="example-fr" style="font-size:17px;">' + esc(row.french) + '</p>' +
          (row.standard ? '<div class="example-std"><strong>Standard:</strong> ' + esc(row.standard) + '</div>' : '') +
          '<div class="example-en"><strong>English:</strong> ' + esc(row.english) + '</div>' +
        '</article>'
      );
    }).join("");

    let actPills = "";
    if (acts.length) {
      actPills = '<div class="act-filter-bar">' +
        '<button class="btn btn-sm ' + (indexAct === "all" ? "btn-primary" : "") + '" type="button" data-act-scope="index" data-act-val="all">All Acts</button>' +
        acts.map(function (a) {
          return '<button class="btn btn-sm ' + (String(indexAct) === String(a.act) ? "btn-primary" : "") + '" type="button" data-act-scope="index" data-act-val="' + a.act + '">Act ' + a.act + '</button>';
        }).join("") +
        '</div>';
    }

    return (
      '<div class="chapter-eyebrow">Quick Audio Reference (' + filtered.length + ' / ' + DATA.reference_index.length + ')</div>' +
      '<h2 class="chapter-title">All Expressions &amp; Practice Sentences</h2>' +
      '<p class="chapter-lead">Search or filter every expression, grammar example, and cultural note from ' + esc(shortTitle) + ' with instant Natural &amp; 0.75× Slow playback.</p>' +
      actPills +
      '<div class="controls-bar">' +
        '<input id="idxSearch" class="search-input" type="search" value="' + esc(indexQuery) + '" placeholder="Search French or English…" />' +
        '<button class="btn btn-sm ' + (indexFilter === "all" ? "btn-primary" : "") + '" type="button" data-filter="all">All</button>' +
        '<button class="btn btn-sm ' + (indexFilter === "vocab" ? "btn-primary" : "") + '" type="button" data-filter="vocab">New Words</button>' +
        '<button class="btn btn-sm ' + (indexFilter === "grammar" ? "btn-primary" : "") + '" type="button" data-filter="grammar">Grammar</button>' +
        '<button class="btn btn-sm ' + (indexFilter === "culture" ? "btn-primary" : "") + '" type="button" data-filter="culture">Slang &amp; Culture</button>' +
      '</div>' +
      '<div class="item-list">' + (rowsHtml || '<div class="panel">No matching entries.</div>') + '</div>'
    );
  }

  function render() {
    if (!stage) return;
    navLinks.forEach(function (l) { l.classList.toggle("active", l.getAttribute("data-view") === currentView); });
    if (currentView === "brief") stage.innerHTML = renderBrief();
    else if (currentView === "vocab") stage.innerHTML = renderVocab();
    else if (currentView === "grammar") stage.innerHTML = renderGrammar();
    else if (currentView === "culture") stage.innerHTML = renderCulture();
    else if (currentView === "drills") stage.innerHTML = renderDrills();
    else if (currentView === "index") stage.innerHTML = renderIndex();

    const vInput = document.getElementById("vocabSearch");
    if (vInput) {
      vInput.addEventListener("input", function (e) {
        vocabQuery = e.target.value;
        render();
        const fresh = document.getElementById("vocabSearch");
        if (fresh) { fresh.focus(); fresh.setSelectionRange(fresh.value.length, fresh.value.length); }
      });
    }
    const sInput = document.getElementById("idxSearch");
    if (sInput) {
      sInput.addEventListener("input", function (e) {
        indexQuery = e.target.value;
        render();
        const fresh = document.getElementById("idxSearch");
        if (fresh) { fresh.focus(); fresh.setSelectionRange(fresh.value.length, fresh.value.length); }
      });
    }
    updateProgress();
  }

  navLinks.forEach(function (link) {
    link.addEventListener("click", function () {
      currentView = link.getAttribute("data-view");
      closeDrawer();
      render();
      window.scrollTo({ top: 0, behavior: "smooth" });
    });
  });

  document.addEventListener("click", function (ev) {
    const go = ev.target.closest("[data-go]");
    if (go) {
      const done = go.getAttribute("data-done");
      if (done) markChapterComplete(done);
      const jumpAct = go.getAttribute("data-jump-act");
      if (jumpAct) {
        const dest = go.getAttribute("data-go");
        if (dest === "vocab") vocabAct = jumpAct;
        if (dest === "culture") cultureAct = jumpAct;
      }
      currentView = go.getAttribute("data-go");
      render();
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    const actBtn = ev.target.closest("[data-act-scope]");
    if (actBtn) {
      const sc = actBtn.getAttribute("data-act-scope");
      const val = actBtn.getAttribute("data-act-val");
      if (sc === "vocab") vocabAct = val;
      else if (sc === "culture") cultureAct = val;
      else if (sc === "index") indexAct = val;
      render();
      return;
    }
    const master = ev.target.closest("[data-master]");
    if (master) {
      toggleMastered(master.getAttribute("data-master"));
      render();
      return;
    }
    const ear = ev.target.closest("[data-ear]");
    if (ear) {
      earAnswers[ear.getAttribute("data-ear")] = parseInt(ear.getAttribute("data-opt"), 10);
      render();
      return;
    }
    const sit = ev.target.closest("[data-sit]");
    if (sit) {
      sitRevealed[sit.getAttribute("data-sit")] = true;
      render();
      return;
    }
    const filt = ev.target.closest("[data-filter]");
    if (filt) {
      indexFilter = filt.getAttribute("data-filter");
      render();
    }
  });

  render();
})();
