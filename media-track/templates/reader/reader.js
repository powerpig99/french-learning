(function () {
  const THEME_KEY = "french_companion_theme";
  const storageKey = document.body.getAttribute("data-storage-key") || "fr_media_reader_v1";

  function loadState() {
    try {
      return JSON.parse(localStorage.getItem(storageKey) || "{}");
    } catch (_) {
      return {};
    }
  }
  const state = Object.assign({ studied: [], completedViews: [] }, loadState());
  function saveState() {
    try { localStorage.setItem(storageKey, JSON.stringify(state)); } catch (_) {}
  }

  // ---------- Theme Sync ----------
  const themeBtns = [
    document.getElementById("btnTheme"),
    document.getElementById("btnMobileTheme"),
  ].filter(Boolean);

  function applyTheme(theme) {
    const mode = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", mode);
    themeBtns.forEach(function (btn) {
      btn.textContent = btn.id === "btnMobileTheme"
        ? (mode === "dark" ? "☀️" : "🌙")
        : (mode === "dark" ? "☀️ Light" : "🌙 Dark");
    });
  }

  let currentTheme = "light";
  try { currentTheme = localStorage.getItem(THEME_KEY) || "light"; } catch (_) {}
  applyTheme(currentTheme);

  themeBtns.forEach(function (btn) {
    btn.addEventListener("click", function () {
      currentTheme = currentTheme === "dark" ? "light" : "dark";
      applyTheme(currentTheme);
      try { localStorage.setItem(THEME_KEY, currentTheme); } catch (_) {}
    });
  });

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

  // ---------- Sidebar Chapter Switching ----------
  const navLinks = Array.from(document.querySelectorAll(".sb-link[data-view]"));
  const panels = Array.from(document.querySelectorAll(".view-panel[data-view]"));

  function updateProgressUI() {
    const totalCards = document.querySelectorAll(".vocab-card[data-card-id]").length;
    const studiedCount = state.studied.length;
    const doneViews = state.completedViews.length;
    const progText = document.getElementById("sbProgressText");
    const progBar = document.getElementById("sbProgressBar");
    if (progText && progBar) {
      const denom = Math.max(1, totalCards);
      const pct = Math.min(100, Math.round((studiedCount / denom) * 100));
      progText.textContent = studiedCount + " / " + totalCards + " targets · " + doneViews + "/5 sections";
      progBar.style.width = pct + "%";
    }
    navLinks.forEach(function (link) {
      const v = link.getAttribute("data-view");
      link.classList.toggle("completed", state.completedViews.includes(v));
    });
  }

  function showView(viewId) {
    if (!panels.length) return;
    panels.forEach(function (p) {
      p.classList.toggle("active", p.getAttribute("data-view") === viewId);
    });
    navLinks.forEach(function (l) {
      l.classList.toggle("active", l.getAttribute("data-view") === viewId);
    });
    closeDrawer();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  navLinks.forEach(function (link) {
    link.addEventListener("click", function () {
      showView(link.getAttribute("data-view"));
    });
  });

  // ---------- Act Filtering (Vocab, Recall, Transcript) ----------
  let vocabAct = "all";
  let transcriptAct = "all";
  let recallAct = "all";

  const vocabCards = Array.from(document.querySelectorAll(".vocab-card[data-card-id]"));
  const vocabSearch = document.getElementById("vocabSearch");
  const lineCards = Array.from(document.querySelectorAll(".line-card[data-line-row]"));
  const btnToggleStd = document.getElementById("btnToggleStd");
  const btnCardsOnly = document.getElementById("btnCardsOnly");
  const searchInput = document.getElementById("transcriptSearch");
  let cardsOnly = false;

  function setActPillUI(scope, actVal) {
    const bar = document.querySelector('.act-filter-bar[data-act-scope="' + scope + '"]');
    if (!bar) return;
    bar.querySelectorAll("[data-act-filter]").forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-act-filter") === String(actVal));
    });
  }

  function applyVocabFilters() {
    const q = (vocabSearch ? vocabSearch.value : "").trim().toLowerCase();
    vocabCards.forEach(function (el) {
      const matchAct = vocabAct === "all" || el.getAttribute("data-act") === String(vocabAct);
      const matchText = !q || el.textContent.toLowerCase().includes(q);
      el.style.display = (matchAct && matchText) ? "" : "none";
    });
  }

  function applyTranscriptFilters() {
    const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
    lineCards.forEach(function (el) {
      const matchAct = transcriptAct === "all" || el.getAttribute("data-act") === String(transcriptAct);
      const matchCard = !cardsOnly || el.classList.contains("is-card");
      const matchText = !q || el.textContent.toLowerCase().includes(q);
      el.style.display = (matchAct && matchCard && matchText) ? "" : "none";
    });
  }

  if (vocabSearch) {
    vocabSearch.addEventListener("input", applyVocabFilters);
  }
  if (btnToggleStd) {
    btnToggleStd.addEventListener("click", function () {
      const hidden = document.body.classList.toggle("hide-standard");
      btnToggleStd.classList.toggle("active", !hidden);
      btnToggleStd.textContent = hidden ? "Show Standard FR" : "Hide Standard FR";
    });
  }
  if (btnCardsOnly) {
    btnCardsOnly.addEventListener("click", function () {
      cardsOnly = !cardsOnly;
      btnCardsOnly.classList.toggle("active", cardsOnly);
      applyTranscriptFilters();
    });
  }
  if (searchInput) {
    searchInput.addEventListener("input", applyTranscriptFilters);
  }

  // ---------- Studied Target Checkboxes ----------
  const cardSyncers = {};
  vocabCards.forEach(function (cardEl) {
    const cid = cardEl.getAttribute("data-card-id");
    const btn = cardEl.querySelector(".btn-study-toggle");
    function syncCard() {
      const isDone = state.studied.includes(cid);
      cardEl.classList.toggle("is-studied", isDone);
      if (btn) {
        btn.textContent = isDone ? "✓ Studied" : "Mark Studied";
        btn.classList.toggle("btn-sage", isDone);
      }
    }
    cardSyncers[cid] = syncCard;
    syncCard();
    if (btn) {
      btn.addEventListener("click", function () {
        if (state.studied.includes(cid)) {
          state.studied = state.studied.filter(function (x) { return x !== cid; });
        } else {
          state.studied.push(cid);
        }
        saveState();
        syncCard();
        updateProgressUI();
      });
    }
  });

  // ---------- Mark French Text for Screen Readers ----------
  function markFrench(root) {
    root.querySelectorAll(".line-verbatim, .target-title, .footnote-card .line-meta > strong").forEach(function (el) {
      el.setAttribute("lang", "fr");
    });
    root.querySelectorAll(".line-standard, .compare-box > div").forEach(function (el) {
      const label = el.querySelector("strong");
      if (label && /^(Standard FR|Spoken|Scene line)/.test(label.textContent)) {
        el.setAttribute("lang", "fr");
        label.setAttribute("lang", "en");
      }
    });
  }
  markFrench(document);

  // ---------- Shared Audio Player ----------
  const player = new Audio();
  let activeBtn = null;
  let activeIdx = -1;

  function clearPlaying() {
    if (activeBtn) {
      activeBtn.classList.remove("playing");
      activeBtn = null;
    }
  }

  function setActiveLine(idx) {
    lineCards.forEach(function (el) { el.classList.remove("active-line"); });
    if (idx >= 0 && idx < lineCards.length) {
      activeIdx = idx;
      lineCards[idx].classList.add("active-line");
      lineCards[idx].scrollIntoView({ behavior: "smooth", block: "nearest" });
    }
  }

  function playButton(btn, restart) {
    const src = btn.getAttribute("data-audio");
    if (!src) return;
    if (restart && activeBtn === btn) {
      player.currentTime = 0;
      player.play().catch(function () {});
      return;
    }
    const isSame = activeBtn === btn && !player.paused;
    clearPlaying();
    if (isSame) {
      player.pause();
      return;
    }
    const cardEl = btn.closest(".line-card[data-line-row]");
    if (cardEl) {
      const idx = lineCards.indexOf(cardEl);
      if (idx !== -1) setActiveLine(idx);
    }
    player.src = src;
    player.play().catch(function () {});
    activeBtn = btn;
    btn.classList.add("playing");
  }

  player.addEventListener("ended", clearPlaying);
  player.addEventListener("pause", function () {
    if (player.ended) clearPlaying();
  });

  document.addEventListener("click", function (ev) {
    const btn = ev.target.closest(".play-btn[data-audio]");
    if (btn) playButton(btn);
    // Release focus after mouse clicks so keyboard shortcuts keep working.
    const clicked = ev.detail > 0 && ev.target.closest("button");
    if (clicked) clicked.blur();
  });

  // ---------- Listening & Meaning Recall Trainer ----------
  const recallDataEl = document.getElementById("recallCardsData");
  const recallRoot = document.getElementById("recallTrainerRoot");
  let allRecallCards = [];
  let recallCards = [];
  let recallTotal = 0;
  const REQUEUE_GAP = 3;
  let revealed = false;
  let gotCount = 0;

  function esc(s) {
    return String(s || "").replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function renderRecall() {
    if (!recallRoot) return;
    if (!recallCards.length) {
      if (!recallTotal) {
        recallRoot.innerHTML = "<p>No approved cards in this selection yet.</p>";
        return;
      }
      recallRoot.innerHTML = "<p>Round complete: " + gotCount + " / " + recallTotal + " cards recalled.</p>" +
        '<button id="btnRecallRestart" class="btn btn-primary" type="button">Start Again</button>';
      document.getElementById("btnRecallRestart").addEventListener("click", function () { applyRecallAct(recallAct); });
      return;
    }
    const c = recallCards[0];
    let html = '<div class="line-header"><span class="line-meta">' +
      '<span class="badge badge-accent">Card ' + (gotCount + 1) + ' / ' + recallTotal + '</span>' +
      (c.chunk_idx ? '<span class="badge badge-soft">Act ' + esc(c.chunk_idx) + '</span>' : '') +
      '<span>' + esc(c.timestamp) + '</span>' +
      (c.is_mwe ? '<span class="badge badge-sage">MWE / Chunk</span>' : '') +
      (c.has_spoken_reduction ? '<span class="badge badge-terracotta">Spoken Reduction</span>' : '') +
      '</span><span class="badge badge-soft">Got it: ' + gotCount + '</span></div>';

    html += '<p style="margin:6px 0;color:var(--ink-muted);font-size:14px;">Listen to the actor first without reading, shadow aloud, then reveal the transcript and full English translation.</p>';
    html += '<div class="recall-audio-row">';
    if (c.native_audio) {
      html += '<button class="play-btn" type="button" data-audio="' + esc(c.native_audio) + '">▶ Play Native Clip</button>';
    }
    if (c.slow_audio) {
      html += '<button class="play-btn" type="button" data-audio="' + esc(c.slow_audio) + '">🐢 Play 0.75× Slow</button>';
    }
    if (!revealed) {
      html += '<button id="btnRecallReveal" class="btn btn-primary" type="button">Reveal Answer</button>';
    }
    html += '</div>';

    if (revealed) {
      html += '<div class="recall-reveal"><div class="vocab-grid"><div>' +
        '<div class="line-verbatim">' + c.sentence_verbatim_html + '</div>' +
        (c.sentence_standard ? '<div class="line-standard"><strong>Standard FR:</strong> ' + esc(c.sentence_standard) + '</div>' : '') +
        (c.sentence_translation ? '<div class="sentence-translation"><strong>English:</strong> ' + esc(c.sentence_translation) + '</div>' : '') +
        '<div class="target-title" style="margin-top:10px;">' + esc(c.target_display) + '</div>' +
        '<div class="target-gloss">' + esc(c.gloss) + '</div>' +
        (c.phonetic_note ? '<div class="phonetic-cue">🗣 ' + esc(c.phonetic_note) + '</div>' : '') +
        '</div>' +
        (c.screenshot ? '<img class="card-thumb" src="' + esc(c.screenshot) + '" alt="Scene frame" />' : '') +
        '</div>' +
        '<div class="controls-bar" style="margin-top:16px;">' +
        '<button id="btnRecallGot" class="btn btn-sage" type="button">✓ Got It — Next</button>' +
        '<button id="btnRecallAgain" class="btn" type="button">↻ Replay Later — Next</button>' +
        '</div></div>';
    }
    recallRoot.innerHTML = html;
    markFrench(recallRoot);

    const btnRev = document.getElementById("btnRecallReveal");
    if (btnRev) btnRev.addEventListener("click", function () { revealed = true; renderRecall(); });
    const btnGot = document.getElementById("btnRecallGot");
    if (btnGot) btnGot.addEventListener("click", function () {
      gotCount += 1;
      if (!state.studied.includes(c.card_id)) { state.studied.push(c.card_id); saveState(); updateProgressUI(); }
      if (cardSyncers[c.card_id]) cardSyncers[c.card_id]();
      recallCards.shift();
      revealed = false;
      renderRecall();
    });
    const btnAgain = document.getElementById("btnRecallAgain");
    if (btnAgain) btnAgain.addEventListener("click", function () {
      recallCards.shift();
      recallCards.splice(Math.min(REQUEUE_GAP, recallCards.length), 0, c);
      revealed = false;
      renderRecall();
    });
  }

  function applyRecallAct(actVal) {
    recallAct = String(actVal);
    setActPillUI("recall", recallAct);
    recallCards = recallAct === "all"
      ? allRecallCards.slice()
      : allRecallCards.filter(function (c) { return String(c.chunk_idx) === recallAct; });
    recallTotal = recallCards.length;
    gotCount = 0;
    revealed = false;
    renderRecall();
  }

  if (recallDataEl && recallRoot) {
    try { allRecallCards = JSON.parse(recallDataEl.textContent || "[]"); } catch (_) {}
    applyRecallAct("all");
  }

  // Bind act filter bars
  document.querySelectorAll(".act-filter-bar[data-act-scope]").forEach(function (bar) {
    const scope = bar.getAttribute("data-act-scope");
    bar.querySelectorAll("[data-act-filter]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        const val = btn.getAttribute("data-act-filter");
        if (scope === "vocab") {
          vocabAct = val;
          setActPillUI("vocab", val);
          applyVocabFilters();
        } else if (scope === "transcript") {
          transcriptAct = val;
          setActPillUI("transcript", val);
          applyTranscriptFilters();
        } else if (scope === "recall") {
          applyRecallAct(val);
        }
      });
    });
  });

  // Bind view jump buttons (including optional data-jump-act)
  document.querySelectorAll("[data-jump-view]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const mark = btn.getAttribute("data-mark-done");
      if (mark && !state.completedViews.includes(mark)) {
        state.completedViews.push(mark);
        saveState();
        updateProgressUI();
      }
      const targetView = btn.getAttribute("data-jump-view");
      const jumpAct = btn.getAttribute("data-jump-act");
      if (jumpAct) {
        if (targetView === "vocab") {
          vocabAct = jumpAct;
          setActPillUI("vocab", jumpAct);
          applyVocabFilters();
        } else if (targetView === "transcript") {
          transcriptAct = jumpAct;
          setActPillUI("transcript", jumpAct);
          applyTranscriptFilters();
        } else if (targetView === "recall") {
          applyRecallAct(jumpAct);
        }
      }
      showView(targetView);
    });
  });

  // ---------- Keyboard Shortcuts (Active in Transcript View) ----------
  document.addEventListener("keydown", function (ev) {
    if (ev.ctrlKey || ev.metaKey || ev.altKey || ev.defaultPrevented) return;
    const focused = ev.target;
    if (focused && (focused.isContentEditable ||
        ["INPUT", "TEXTAREA", "SELECT", "BUTTON", "A", "AUDIO", "SUMMARY"].includes(focused.tagName))) return;
    const txPanel = document.querySelector('.view-panel[data-view="transcript"]');
    if (txPanel && !txPanel.classList.contains("active")) return;
    const visible = lineCards.filter(function (el) { return el.style.display !== "none"; });
    if (!visible.length) return;

    if (ev.key === "j" || ev.key === "J") {
      ev.preventDefault();
      const curPos = visible.indexOf(lineCards[activeIdx]);
      const nextEl = visible[Math.min(visible.length - 1, curPos + 1)];
      setActiveLine(lineCards.indexOf(nextEl));
    } else if (ev.key === "k" || ev.key === "K") {
      ev.preventDefault();
      const curPos = visible.indexOf(lineCards[activeIdx]);
      const prevEl = visible[Math.max(0, curPos - 1)];
      setActiveLine(lineCards.indexOf(prevEl));
    } else if (ev.key === " ") {
      ev.preventDefault();
      const target = lineCards[activeIdx >= 0 ? activeIdx : 0];
      const btn = target && target.querySelector(".play-btn.native-play");
      if (btn) playButton(btn);
    } else if (ev.key === "r" || ev.key === "R") {
      ev.preventDefault();
      const target = lineCards[activeIdx >= 0 ? activeIdx : 0];
      const btn = target && target.querySelector(".play-btn.native-play");
      if (btn) playButton(btn, true);
    } else if (ev.key === "s" || ev.key === "S") {
      if (btnToggleStd) btnToggleStd.click();
    }
  });

  updateProgressUI();
})();
