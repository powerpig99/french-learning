/* ==========================================================================
   Class 2 French Guided Workbook — Linear Chapter Engine
   (Cours de français 2 — 22 Slides: Recall, Family, Descriptions, Tastes,
    Articles, Plurals, Possessives & pas de)
   ========================================================================== */

(function () {
  "use strict";

  const DATA = window.CLASS_02_DATA;
  if (!DATA) {
    document.body.innerHTML =
      "<div style='padding:40px;font-family:sans-serif;'><h2>Missing data.js</h2><p>Run <code>uv run --with edge-tts --with genanki python3 scripts/build_class_02.py</code> first.</p></div>";
    return;
  }

  const STORAGE_KEY = "french_class02_guided_v1";
  const THEME_KEY = "french_companion_theme";

  const DEFAULT_STATE = {
    theme: "light",
    defaultSpeed: "normal",
    activeView: "plan",
    activeDay: 1,
    completedChapters: [],
    completedDays: [],
    masteredCards: [],
    masteredReflex: [],
    completedRoleplays: [],
    bestMockScore: null,
    family: {
      p1Rel: "Ma mère|F",
      p1Name: "Mei",
      p1Age: 58,
      p1Adj1: "petit|petite",
      p1Adj2: "gentil|gentille",
      p1Very: true,
      p2Rel: "Mon frère|M",
      p2Name: "Lin",
      p2Age: 27,
      p2Adj1: "grand|grande",
      p2Adj2: "sérieux|sérieuse",
      p2Very: false,
    },
    tastes: {
      like1: "la musique",
      like2: "les voyages",
      like3: "la cuisine",
      dislike: "le froid",
      dislikeVerb: "déteste",
    },
  };

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const sharedTheme = localStorage.getItem(THEME_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      return {
        ...structuredClone(DEFAULT_STATE),
        ...parsed,
        theme: sharedTheme || parsed.theme || DEFAULT_STATE.theme,
        family: { ...DEFAULT_STATE.family, ...(parsed.family || {}) },
        tastes: { ...DEFAULT_STATE.tastes, ...(parsed.tastes || {}) },
      };
    } catch {
      return structuredClone(DEFAULT_STATE);
    }
  }

  let state = loadState();
  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      localStorage.setItem(THEME_KEY, state.theme);
    } catch {
      // Ignore private-browsing quota issues
    }
    updateSidebarProgress();
  }

  const cardsById = Object.fromEntries(DATA.cards.map((c) => [c.id, c]));
  state.masteredCards = Array.isArray(state.masteredCards)
    ? state.masteredCards.filter((id) => Boolean(cardsById[id]))
    : [];
  const cardsByCat = (key) => DATA.cards.filter((c) => c.cat_key === key);
  const catCount = (...keys) => keys.reduce((n, k) => n + cardsByCat(k).length, 0);
  const TOTAL_CARDS = DATA.cards.length;
  const DAILY_NEW = Math.ceil(TOTAL_CARDS / 5);

  function esc(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  }

  function normFr(str) {
    return String(str || "")
      .trim()
      .toLowerCase()
      .replaceAll("’", "'")
      .replaceAll("œ", "oe")
      .replace(/[.!?]+$/g, "")
      .replace(/\s+/g, " ")
      .trim();
  }

  function stripAccents(str) {
    return normFr(str).normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  }

  function frenchAgeWord(n) {
    const units = [
      "zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
      "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf",
    ];
    if (n < 20) return units[n] || String(n);
    const tens = { 20: "vingt", 30: "trente", 40: "quarante", 50: "cinquante", 60: "soixante" };
    if (n < 70) {
      const t = Math.floor(n / 10) * 10;
      const u = n % 10;
      if (u === 0) return tens[t];
      if (u === 1) return `${tens[t]}-et-un`;
      return `${tens[t]}-${units[u]}`;
    }
    if (n < 80) {
      const rem = n - 60;
      return rem === 11 ? "soixante-et-onze" : `soixante-${units[rem]}`;
    }
    if (n === 80) return "quatre-vingts";
    return `quatre-vingt-${units[n - 80]}`;
  }

  // =========================================================================
  // Audio Controller (Single Active Clip + Shadow Loop)
  // =========================================================================
  let activeAudio = null;
  let activeBtn = null;
  let shadowTimer = null;
  let activeCountdown = null;

  const shadowBanner = document.getElementById("shadowBanner");
  const shadowText = document.getElementById("shadowText");

  function stopAudio() {
    if (shadowTimer) {
      clearTimeout(shadowTimer);
      shadowTimer = null;
    }
    if (activeCountdown) {
      clearInterval(activeCountdown);
      activeCountdown = null;
    }
    if (activeAudio) {
      activeAudio.pause();
      activeAudio.currentTime = 0;
      activeAudio = null;
    }
    if (activeBtn) {
      activeBtn.classList.remove("playing");
      activeBtn = null;
    }
    shadowBanner.classList.remove("visible");
  }

  function playAudio(src, btn, onEnded) {
    stopAudio();
    const audio = new Audio(src);
    activeAudio = audio;
    if (btn) {
      activeBtn = btn;
      btn.classList.add("playing");
    }
    audio.addEventListener("ended", () => {
      if (activeBtn) activeBtn.classList.remove("playing");
      activeAudio = null;
      activeBtn = null;
      if (onEnded) onEnded();
    });
    audio.addEventListener("error", () => {
      if (activeBtn) activeBtn.classList.remove("playing");
      activeAudio = null;
      activeBtn = null;
      toast("Audio could not be loaded: " + src, 2200);
    });
    audio.play().catch(() => {
      if (activeBtn) activeBtn.classList.remove("playing");
    });
  }

  function shadowLoop(normalSrc, slowSrc, btn) {
    stopAudio();
    shadowText.textContent = "1/3 · Listening (Natural speed)...";
    shadowBanner.classList.add("visible");
    playAudio(normalSrc, btn, () => {
      shadowText.textContent = "2/3 · YOUR TURN — Speak aloud now!";
      shadowBanner.classList.add("visible");
      shadowTimer = setTimeout(() => {
        shadowText.textContent = "3/3 · Listening (0.75× Slow)...";
        playAudio(slowSrc, btn, () => shadowBanner.classList.remove("visible"));
      }, 2600);
    });
  }

  function toast(msg, ms = 2000) {
    shadowText.textContent = msg;
    shadowBanner.classList.add("visible");
    if (shadowTimer) clearTimeout(shadowTimer);
    shadowTimer = setTimeout(() => shadowBanner.classList.remove("visible"), ms);
  }

  function startReflexTimer(barEl, labelEl) {
    if (activeCountdown) clearInterval(activeCountdown);
    const totalMs = 3500;
    const t0 = performance.now();
    barEl.style.width = "0%";
    labelEl.textContent = "🎙️ Speak your French reply OUT LOUD now! (3.5s reflex target)";
    activeCountdown = setInterval(() => {
      const elapsed = performance.now() - t0;
      const pct = Math.min(100, (elapsed / totalMs) * 100);
      barEl.style.width = `${pct}%`;
      if (elapsed >= totalMs) {
        clearInterval(activeCountdown);
        activeCountdown = null;
        labelEl.textContent = "⏱️ Time — reveal the model French reply below to check!";
      }
    }, 50);
  }

  // Last focused text input for French accent insertion
  let lastFocusedInput = null;
  document.addEventListener("focusin", (e) => {
    if (e.target && e.target.tagName === "INPUT" && (e.target.type === "text" || e.target.type === "search")) {
      lastFocusedInput = e.target;
    }
  });

  function accentBarHtml() {
    return `
      <div class="accent-bar">
        <span>Insert French character:</span>
        ${["é", "è", "ê", "ç", "à", "œ", "'"].map((ch) => `<button class="accent-key" data-accent="${ch}" type="button">${ch}</button>`).join("")}
      </div>
    `;
  }

  function bindAccentBars(scope) {
    scope.querySelectorAll(".accent-key").forEach((btn) => {
      btn.addEventListener("mousedown", (e) => e.preventDefault());
      btn.addEventListener("click", () => {
        if (!lastFocusedInput) return;
        const ch = btn.dataset.accent;
        const s = lastFocusedInput.selectionStart ?? lastFocusedInput.value.length;
        const e = lastFocusedInput.selectionEnd ?? lastFocusedInput.value.length;
        lastFocusedInput.value = lastFocusedInput.value.slice(0, s) + ch + lastFocusedInput.value.slice(e);
        lastFocusedInput.focus();
        lastFocusedInput.setSelectionRange(s + ch.length, s + ch.length);
        lastFocusedInput.dispatchEvent(new Event("input", { bubbles: true }));
      });
    });
  }

  // =========================================================================
  // Reusable Component 1: Calm Compact Audio Phrase List
  // =========================================================================
  function mountPhraseList(container, cards, opts = {}) {
    let blind = false;
    let expandAll = Boolean(opts.defaultExpanded);
    const expandedSet = new Set();

    function draw() {
      const masteredCount = cards.filter((c) => state.masteredCards.includes(c.id)).length;
      container.innerHTML = `
        <div class="phrase-toolbar">
          <strong style="font-size:14px;">${esc(opts.title || "Audio Phrases")}</strong>
          <span class="badge badge-soft">${masteredCount}/${cards.length} mastered</span>
          <div style="margin-left:auto; display:flex; gap:6px; flex-wrap:wrap;">
            <button class="btn btn-sm btn-soft pl-blind ${blind ? "playing" : ""}" type="button">👁 ${blind ? "Blind: ON" : "Blind Listening"}</button>
            <button class="btn btn-sm btn-soft pl-expand" type="button">${expandAll ? "Hide Notes" : "Expand All Notes"}</button>
          </div>
        </div>
        <div class="phrase-list ${blind ? "blind-active" : ""}">
          ${cards
            .map((c) => {
              const done = state.masteredCards.includes(c.id);
              const isOpen = expandAll || expandedSet.has(c.id);
              return `
                <div class="p-row ${done ? "mastered" : ""} ${isOpen ? "expanded" : ""}" data-cid="${c.id}">
                  <div class="p-row-main">
                    <div class="p-row-text" title="Click to toggle pronunciation &amp; grammar notes">
                      <div class="p-fr ${blind ? "blind-hidden" : ""}">${c.french_html}</div>
                      <div class="p-en">${esc(c.english)} <span style="color:var(--ink-faint); font-size:12px;">· ${esc(c.register)}</span></div>
                    </div>
                    <div class="p-row-actions">
                      <button class="btn btn-icon btn-primary p-play" type="button" title="Play Natural speed">▶</button>
                      <button class="btn btn-icon p-slow" type="button" title="Play 0.75× Slow">🐢</button>
                      <button class="btn btn-icon btn-soft p-shadow" type="button" title="Shadow Loop: Natural → 2.6s pause → Slow">🔁</button>
                      <button class="btn btn-icon ${done ? "btn-sage" : "btn-soft"} p-master" type="button" title="Mark mastered">${done ? "✓" : "○"}</button>
                    </div>
                  </div>
                  <div class="p-details">
                    <div><span class="p-ipa">${esc(c.ipa)}</span><span class="p-cue">— ${esc(c.sound_cue)}</span></div>
                    <div class="p-note">${esc(c.grammar_note)}</div>
                    <div class="p-speak">🎙️ ${esc(c.speaking_cue)}</div>
                  </div>
                </div>
              `;
            })
            .join("")}
        </div>
      `;

      container.querySelector(".pl-blind").addEventListener("click", () => {
        blind = !blind;
        draw();
      });
      container.querySelector(".pl-expand").addEventListener("click", () => {
        expandAll = !expandAll;
        if (!expandAll) expandedSet.clear();
        draw();
      });

      container.querySelectorAll(".p-row").forEach((row) => {
        const card = cardsById[row.dataset.cid];
        const frEl = row.querySelector(".p-fr");
        row.querySelector(".p-row-text").addEventListener("click", () => {
          if (blind && frEl.classList.contains("blind-hidden")) {
            frEl.classList.remove("blind-hidden");
            return;
          }
          if (expandedSet.has(card.id)) expandedSet.delete(card.id);
          else expandedSet.add(card.id);
          row.classList.toggle("expanded");
        });
        row.querySelector(".p-play").addEventListener("click", (e) => {
          const src = state.defaultSpeed === "slow" ? card.audioSlow : card.audioNormal;
          playAudio(src, e.currentTarget);
        });
        row.querySelector(".p-slow").addEventListener("click", (e) => playAudio(card.audioSlow, e.currentTarget));
        row.querySelector(".p-shadow").addEventListener("click", (e) => shadowLoop(card.audioNormal, card.audioSlow, e.currentTarget));
        row.querySelector(".p-master").addEventListener("click", () => {
          const i = state.masteredCards.indexOf(card.id);
          if (i === -1) state.masteredCards.push(card.id);
          else state.masteredCards.splice(i, 1);
          saveState();
          draw();
        });
      });
    }

    draw();
  }

  // =========================================================================
  // Reusable Component 2: Situational Speaking Reflex Drill
  // =========================================================================
  function mountSituationDrill(container, items) {
    let idx = 0;
    let revealed = false;
    let showEn = false;

    function draw() {
      const item = items[idx];
      const done = state.masteredReflex.includes(item.id);
      container.innerHTML = `
        <div class="panel">
          <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
            <div style="display:flex; gap:6px; align-items:center;">
              <span class="badge badge-blue">${esc(item.category)}</span>
              <span class="badge badge-soft">Prompt ${idx + 1} of ${items.length}</span>
              ${done ? '<span class="badge badge-sage">⚡ Nailed</span>' : ""}
            </div>
            <div style="display:flex; gap:6px;">
              <button class="btn btn-sm btn-soft sit-prev" type="button">←</button>
              <button class="btn btn-sm btn-soft sit-next" type="button">→</button>
            </div>
          </div>

          <div style="font-family:var(--font-display); font-size:20px; font-weight:700; margin-bottom:6px;">
            « ${esc(item.prompt_fr)} »${item.prompt_cue ? ` <span class="badge badge-soft" style="vertical-align:middle; font-family:var(--font-sans);">${esc(item.prompt_cue)}</span>` : ""}
          </div>
          <div style="font-size:14px; color:var(--ink-muted); margin-bottom:12px; display:${showEn ? "block" : "none"};">
            English cue: ${esc(item.prompt_en)}
          </div>

          <div style="display:flex; flex-wrap:wrap; gap:8px;">
            <button class="btn btn-primary sit-play" type="button">▶ Hear Prompt &amp; Start 3.5s Timer</button>
            <button class="btn btn-soft sit-en" type="button">${showEn ? "Hide" : "Show"} English</button>
            <button class="btn sit-reveal" type="button">${revealed ? "Hide Reply" : "Reveal Model Reply"}</button>
          </div>

          <div class="timer-bar-wrap"><div class="timer-bar sit-bar"></div></div>
          <div class="sit-lbl" style="font-size:13px; color:var(--ink-muted); font-weight:600;">Listen to the prompt, then speak your French response aloud before revealing!</div>

          ${
            revealed
              ? `
            <div class="reveal-box">
              <div style="font-size:20px; font-weight:700; margin-bottom:8px;">« ${esc(item.ideal_fr)} »</div>
              <div style="display:flex; flex-wrap:wrap; gap:7px; margin-bottom:10px;">
                <button class="btn btn-sm btn-primary sit-m-norm" type="button">▶ Natural</button>
                <button class="btn btn-sm sit-m-slow" type="button">🐢 Slow</button>
                <button class="btn btn-sm btn-soft sit-m-shad" type="button">🔁 Shadow</button>
              </div>
              <div style="font-size:13.5px; color:var(--ink-muted); margin-bottom:6px;"><strong>Also natural:</strong> ${item.alternatives.map(esc).join(" · ")}</div>
              <div style="font-size:13.5px; color:var(--ink-muted);">${esc(item.tip)}</div>
              <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px;">
                <button class="btn btn-sm btn-sage sit-ok" type="button">⚡ Got It Instantly → Next</button>
                <button class="btn btn-sm btn-soft sit-retry" type="button">🔄 Practice Again Later → Next</button>
              </div>
            </div>
          `
              : ""
          }
        </div>
      `;

      container.querySelector(".sit-play").addEventListener("click", (e) => {
        playAudio(item.promptAudio, e.currentTarget, () =>
          startReflexTimer(container.querySelector(".sit-bar"), container.querySelector(".sit-lbl"))
        );
      });
      container.querySelector(".sit-en").addEventListener("click", () => {
        showEn = !showEn;
        draw();
      });
      container.querySelector(".sit-reveal").addEventListener("click", () => {
        revealed = !revealed;
        draw();
      });
      container.querySelector(".sit-prev").addEventListener("click", () => {
        idx = (idx - 1 + items.length) % items.length;
        revealed = false;
        draw();
      });
      container.querySelector(".sit-next").addEventListener("click", () => {
        idx = (idx + 1) % items.length;
        revealed = false;
        draw();
      });

      if (revealed) {
        container.querySelector(".sit-m-norm").addEventListener("click", (e) => playAudio(item.idealAudio, e.currentTarget));
        container.querySelector(".sit-m-slow").addEventListener("click", (e) => playAudio(item.idealAudioSlow, e.currentTarget));
        container.querySelector(".sit-m-shad").addEventListener("click", (e) => shadowLoop(item.idealAudio, item.idealAudioSlow, e.currentTarget));
        container.querySelector(".sit-ok").addEventListener("click", () => {
          if (!state.masteredReflex.includes(item.id)) state.masteredReflex.push(item.id);
          saveState();
          idx = (idx + 1) % items.length;
          revealed = false;
          draw();
        });
        container.querySelector(".sit-retry").addEventListener("click", () => {
          state.masteredReflex = state.masteredReflex.filter((x) => x !== item.id);
          saveState();
          idx = (idx + 1) % items.length;
          revealed = false;
          draw();
        });
      }
    }

    draw();
  }

  // =========================================================================
  // Reusable Component 3: Self-Grading Written Exercise (with optional tiles)
  // =========================================================================
  function mountExercise(container, exKey, opts = {}) {
    const ex = DATA.exercises[exKey];
    const useTiles = Boolean(opts.wordTiles);

    container.innerHTML = `
      <div class="panel" data-ex="${exKey}">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:4px;">
          <strong style="font-size:16px;">${esc(ex.title)}</strong>
          <span class="badge badge-soft ex-score">Not checked</span>
        </div>
        <div style="font-size:13.5px; color:var(--ink-muted); margin-bottom:12px;">${esc(ex.instructions)}</div>
        ${accentBarHtml()}
        ${ex.items
          .map((item, idx) => {
            const tokens = useTiles ? item.prompt.split("/").map((t) => t.trim()) : [];
            return `
              <div class="quiz-row" data-idx="${idx}">
                <div class="quiz-prompt">
                  ${idx + 1}. ${esc(item.prompt)}
                  ${
                    useTiles
                      ? `<div class="tile-pool">${tokens
                          .map((tok) => `<button type="button" class="word-tile" data-tok="${esc(tok)}">${esc(tok)}</button>`)
                          .join("")}</div>`
                      : ""
                  }
                </div>
                <input class="text-input quiz-input" id="ex_${exKey}_${idx}" name="ex_${exKey}_${idx}" type="text" placeholder="Type French answer..." autocomplete="off" />
                ${useTiles ? `<button class="btn btn-sm btn-soft quiz-row-clear" type="button" title="Clear this row">⌫</button>` : ""}
                <button class="btn btn-sm btn-soft quiz-audio" data-src="${esc(item.audio || item.direct_audio || "")}" type="button" title="Hear exact sentence (Natural)">▶</button>
                ${item.audioSlow ? `<button class="btn btn-sm btn-soft quiz-audio" data-src="${esc(item.audioSlow)}" type="button" title="Hear exact sentence (0.75× Slow)">🐢</button>` : ""}
                <div class="quiz-feedback"></div>
              </div>
            `;
          })
          .join("")}
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px;">
          <button class="btn btn-sm btn-primary ex-check" type="button">✓ Check Answers</button>
          <button class="btn btn-sm btn-soft ex-reveal" type="button">👁 Show Solution</button>
          <button class="btn btn-sm btn-soft ex-reset" type="button">↺ Clear</button>
        </div>
      </div>
    `;

    bindAccentBars(container);
    const scoreBadge = container.querySelector(".ex-score");

    if (useTiles) {
      container.querySelectorAll(".quiz-row").forEach((row) => {
        const inp = row.querySelector("input");
        const tiles = row.querySelectorAll(".word-tile");
        tiles.forEach((tile) => {
          tile.addEventListener("click", () => {
            if (tile.classList.contains("used")) return;
            const tok = tile.dataset.tok;
            const cur = inp.value;
            if (!cur) inp.value = tok;
            else if (cur.endsWith("'") || cur.endsWith("’")) inp.value = cur + tok;
            else inp.value = cur + " " + tok;
            tile.classList.add("used");
            inp.focus();
          });
        });
        row.querySelector(".quiz-row-clear")?.addEventListener("click", () => {
          inp.value = "";
          tiles.forEach((t) => t.classList.remove("used"));
          row.classList.remove("is-correct", "is-wrong");
          row.querySelector(".quiz-feedback").innerHTML = "";
          inp.focus();
        });
      });
    }

    container.querySelectorAll(".quiz-audio").forEach((b) => {
      b.addEventListener("click", () => {
        if (b.dataset.src) playAudio(b.dataset.src, b);
      });
    });

    container.querySelector(".ex-check").addEventListener("click", () => {
      let okCount = 0;
      container.querySelectorAll(".quiz-row").forEach((row, idx) => {
        const item = ex.items[idx];
        const raw = row.querySelector("input").value;
        const val = normFr(raw);
        const ok = item.answer.map(normFr).includes(val);
        const accentNear = !ok && val.length > 0 && item.answer.map(stripAccents).includes(stripAccents(raw));
        if (ok) okCount += 1;
        row.classList.toggle("is-correct", ok);
        row.classList.toggle("is-wrong", !ok);
        row.querySelector(".quiz-feedback").innerHTML = ok
          ? `<strong style="color:var(--sage);">✓ Correct!</strong> « ${esc(item.full)} » — ${esc(item.explain)}`
          : accentNear
          ? `<strong style="color:var(--amber);">⚠ Almost — check the French accent!</strong> Exact spelling: <code>${esc(item.answer[0])}</code> → « ${esc(item.full)} » — ${esc(item.explain)}`
          : `<strong style="color:var(--terracotta);">✗ Expected:</strong> <code>${esc(item.answer[0])}</code> → « ${esc(item.full)} » — ${esc(item.explain)}`;
      });
      scoreBadge.textContent = `Score: ${okCount} / ${ex.items.length}`;
      scoreBadge.className = `badge ex-score ${okCount === ex.items.length ? "badge-sage" : "badge-blue"}`;
    });

    container.querySelector(".ex-reveal").addEventListener("click", () => {
      container.querySelectorAll(".quiz-row").forEach((row, idx) => {
        const item = ex.items[idx];
        row.querySelector("input").value = item.answer[0];
        row.querySelectorAll(".word-tile").forEach((t) => t.classList.remove("used"));
        row.classList.remove("is-wrong");
        row.classList.add("is-correct");
        row.querySelector(".quiz-feedback").innerHTML = `« ${esc(item.full)} » — ${esc(item.explain)}`;
      });
    });

    container.querySelector(".ex-reset").addEventListener("click", () => {
      container.querySelectorAll(".quiz-row").forEach((row) => {
        row.querySelector("input").value = "";
        row.querySelectorAll(".word-tile").forEach((t) => t.classList.remove("used"));
        row.classList.remove("is-correct", "is-wrong");
        row.querySelector(".quiz-feedback").innerHTML = "";
      });
      scoreBadge.textContent = "Not checked";
      scoreBadge.className = "badge badge-soft ex-score";
    });
  }

  // =========================================================================
  // Reusable Component 4: Read-Aloud Audio Passage Studio (Lucas & Catherine)
  // =========================================================================
  function mountPassageStudio(container, passage) {
    container.innerHTML = `
      <div class="panel">
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
          <button class="btn btn-primary ps-norm" type="button">▶ Full Passage (Natural)</button>
          <button class="btn ps-slow" type="button">🐢 Full Passage (0.75× Slow)</button>
          <button class="btn btn-soft ps-en-btn" type="button">Show / Hide English</button>
        </div>
        <div class="passage-quote ps-box"></div>
        <div class="ps-en" style="display:none; font-size:14px; color:var(--ink-muted); margin-top:6px;">${esc(passage.english)}</div>
        <div class="ps-cue" style="font-size:13.5px; color:var(--accent); font-weight:600; margin-top:8px;">Click any sentence above to play it alone and inspect its IPA &amp; liaison cue.</div>
      </div>
    `;

    const quoteBox = container.querySelector(".ps-box");
    const enBox = container.querySelector(".ps-en");
    const cueBox = container.querySelector(".ps-cue");

    quoteBox.innerHTML =
      "« " +
      passage.sentences
        .map((cid) => `<span class="passage-sent" data-cid="${cid}">${esc(cardsById[cid].french)}</span>`)
        .join(" ") +
      " »";

    quoteBox.querySelectorAll(".passage-sent").forEach((sp) => {
      sp.addEventListener("click", () => {
        const c = cardsById[sp.dataset.cid];
        quoteBox.querySelectorAll(".passage-sent").forEach((s) => s.classList.remove("active-sent"));
        sp.classList.add("active-sent");
        playAudio(state.defaultSpeed === "slow" ? c.audioSlow : c.audioNormal, null);
        cueBox.innerHTML = `<code>${esc(c.ipa)}</code> — ${esc(c.sound_cue)}`;
      });
    });

    container.querySelector(".ps-norm").addEventListener("click", (e) => playAudio(passage.audioNormal, e.currentTarget));
    container.querySelector(".ps-slow").addEventListener("click", (e) => playAudio(passage.audioSlow, e.currentTarget));
    container.querySelector(".ps-en-btn").addEventListener("click", () => {
      enBox.style.display = enBox.style.display === "none" ? "block" : "none";
    });
  }

  // =========================================================================
  // Reusable Component 5: Interactive Role-Play Simulator
  // =========================================================================
  function mountRoleplay(container, rpIds) {
    const scenarios = rpIds.map((id) => DATA.roleplays.find((r) => r.id === id)).filter(Boolean);
    let activeId = scenarios[0].id;
    let step = 0;
    let immersion = true;
    let turnState = {};

    function draw() {
      const rp = scenarios.find((r) => r.id === activeId) || scenarios[0];
      const visible = rp.turns.slice(0, step + 1);
      const finished = step >= rp.turns.length;

      container.innerHTML = `
        ${
          scenarios.length > 1
            ? `<div style="display:flex; flex-wrap:wrap; gap:7px; margin-bottom:12px;">
                 ${scenarios
                   .map((s) => {
                     const done = state.completedRoleplays.includes(s.id);
                     return `<button type="button" class="day-pill rp-pick ${s.id === activeId ? "active" : ""} ${done ? "done" : ""}" data-rpid="${s.id}">
                       ${done ? "✓ " : ""}${esc(s.title)}
                     </button>`;
                   })
                   .join("")}
               </div>`
            : ""
        }

        <div class="panel">
          <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:14px; padding-bottom:10px; border-bottom:1px solid var(--border);">
            <div>
              <strong style="font-size:16px;">${esc(rp.title)}</strong>
              <div style="font-size:13px; color:var(--ink-muted);">Partner: ${esc(rp.partner_name)} · Turn ${Math.min(step + 1, rp.turns.length)} of ${rp.turns.length}</div>
            </div>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              <button class="btn btn-sm btn-soft rp-imm ${immersion ? "playing" : ""}" type="button">🎧 Hide Text: ${immersion ? "ON" : "OFF"}</button>
              <button class="btn btn-sm btn-soft rp-reset" type="button">↺ Restart</button>
            </div>
          </div>

          <div class="chat-stage">
            ${visible
              .map((t, i) => {
                const ts = turnState[i] || { showPartner: !immersion, showSample: false };
                const showPartner = !immersion || ts.showPartner;
                const isCurr = i === step && !finished;
                return `
                  <div class="bubble bubble-partner">
                    <div style="font-size:11.5px; font-weight:700; color:var(--ink-muted); margin-bottom:6px;">${esc(rp.partner_name)} · Turn ${i + 1}</div>
                    <div style="display:flex; flex-wrap:wrap; gap:6px; margin-bottom:8px;">
                      <button class="btn btn-sm btn-primary rp-audio" data-src="${t.partnerAudio}" type="button">▶ Hear Partner</button>
                      <button class="btn btn-sm rp-audio" data-src="${t.partnerAudioSlow}" type="button">🐢 Slow</button>
                      ${
                        immersion
                          ? `<button class="btn btn-sm btn-soft rp-t-text" data-i="${i}" type="button">${showPartner ? "Hide" : "Reveal"} Transcript</button>`
                          : ""
                      }
                    </div>
                    ${
                      showPartner
                        ? `<div style="font-size:16.5px; font-weight:700;">« ${esc(t.partner_fr)} »</div>
                           <div style="font-size:13px; color:var(--ink-muted); margin-top:2px;">${esc(t.partner_en)}</div>`
                        : `<div style="font-size:13px; color:var(--ink-faint); font-style:italic;">Listen first! Click "Reveal Transcript" only if needed.</div>`
                    }
                  </div>
                  <div class="bubble bubble-user">
                    <div style="font-size:11px; font-weight:700; color:var(--accent); text-transform:uppercase; letter-spacing:0.05em; margin-bottom:4px;">🎙️ Your turn (say aloud)</div>
                    <div style="font-size:14.5px; font-weight:600; margin-bottom:9px;">${esc(t.cue)}</div>
                    ${
                      ts.showSample
                        ? `<div style="background:var(--surface); border:1px solid var(--border); border-radius:8px; padding:10px 12px; margin-bottom:9px;">
                             <div style="font-size:15.5px; font-weight:700;">« ${esc(t.sample_fr)} »</div>
                             <div class="p-ipa" style="margin-top:2px;">${esc(t.sample_ipa)}</div>
                             <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:6px;">
                               <button class="btn btn-sm btn-soft rp-audio" data-src="${t.sampleAudio}" type="button">▶ Reference Model</button>
                               ${t.sampleAudioSlow ? `<button class="btn btn-sm btn-soft rp-audio" data-src="${t.sampleAudioSlow}" type="button">🐢 Slow</button>` : ""}
                             </div>
                           </div>`
                        : ""
                    }
                    <div style="display:flex; flex-wrap:wrap; gap:7px;">
                      <button class="btn btn-sm btn-soft rp-t-sample" data-i="${i}" type="button">${ts.showSample ? "Hide" : "Show"} Model Reply</button>
                      ${
                        isCurr
                          ? `<button class="btn btn-sm btn-sage rp-next" type="button">${i === rp.turns.length - 1 ? "✓ Finish Dialogue" : "I Said It Aloud → Next Turn"}</button>`
                          : ""
                      }
                    </div>
                  </div>
                `;
              })
              .join("")}
          </div>

          ${
            finished
              ? `<div class="callout sage" style="margin-top:14px; text-align:center;">
                   <strong>🎉 Bravo ! Dialogue complete.</strong> Try once more with transcripts hidden!
                 </div>`
              : ""
          }
        </div>
      `;

      container.querySelectorAll(".rp-pick").forEach((b) => {
        b.addEventListener("click", () => {
          stopAudio();
          activeId = b.dataset.rpid;
          step = 0;
          turnState = {};
          draw();
        });
      });
      container.querySelector(".rp-imm").addEventListener("click", () => {
        immersion = !immersion;
        draw();
      });
      container.querySelector(".rp-reset").addEventListener("click", () => {
        stopAudio();
        step = 0;
        turnState = {};
        draw();
      });
      container.querySelectorAll(".rp-audio").forEach((b) => {
        b.addEventListener("click", () => playAudio(b.dataset.src, b));
      });
      container.querySelectorAll(".rp-t-text").forEach((b) => {
        b.addEventListener("click", () => {
          const i = Number(b.dataset.i);
          turnState[i] = turnState[i] || { showPartner: false, showSample: false };
          turnState[i].showPartner = !turnState[i].showPartner;
          draw();
        });
      });
      container.querySelectorAll(".rp-t-sample").forEach((b) => {
        b.addEventListener("click", () => {
          const i = Number(b.dataset.i);
          turnState[i] = turnState[i] || { showPartner: !immersion, showSample: false };
          turnState[i].showSample = !turnState[i].showSample;
          draw();
        });
      });
      const nxt = container.querySelector(".rp-next");
      if (nxt) {
        nxt.addEventListener("click", () => {
          stopAudio();
          step += 1;
          if (step >= rp.turns.length && !state.completedRoleplays.includes(rp.id)) {
            state.completedRoleplays.push(rp.id);
            saveState();
          }
          draw();
        });
      }
    }

    draw();
  }

  // =========================================================================
  // Reusable Chapter Footer
  // =========================================================================
  function chapterFooterHtml(chId, ankiText, nextView, nextLabel) {
    const done = state.completedChapters.includes(chId);
    return `
      <div class="chapter-footer">
        <div class="anki-chip">🗂️ <strong>Anki companion:</strong> ${esc(ankiText)}</div>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button class="btn ${done ? "btn-sage" : "btn-soft"} btn-ch-done" data-ch="${chId}" type="button">
            ${done ? "✓ Chapter Completed" : "Mark Chapter Complete"}
          </button>
          ${nextView ? `<button class="btn btn-primary btn-go" data-view="${nextView}" type="button">Next: ${esc(nextLabel)} →</button>` : ""}
        </div>
      </div>
    `;
  }

  function bindChapterFooter(root) {
    const doneBtn = root.querySelector(".btn-ch-done");
    if (doneBtn) {
      doneBtn.addEventListener("click", () => {
        const ch = doneBtn.dataset.ch;
        const i = state.completedChapters.indexOf(ch);
        if (i === -1) state.completedChapters.push(ch);
        else state.completedChapters.splice(i, 1);
        saveState();
        const isNow = i === -1;
        doneBtn.className = `btn ${isNow ? "btn-sage" : "btn-soft"} btn-ch-done`;
        doneBtn.textContent = isNow ? "✓ Chapter Completed" : "Mark Chapter Complete";
      });
    }
    root.querySelectorAll(".btn-go").forEach((b) => {
      b.addEventListener("click", () => navigate(b.dataset.view));
    });
  }

  // =========================================================================
  // VIEW 0: TODAY'S PLAN (DAY 1–7 GUIDED LAUNCHER)
  // =========================================================================
  const DAYS = [
    {
      day: 1,
      title: "Day 1 — Class 1 Recall & Lucas Listening Studio",
      goal: "Ace all 7 Class 1 recall exercises (Slides 2–8) and shadow Lucas's text without hesitating.",
      chapter: "ch1",
      chapterLabel: "Open Chapter 1: Class 1 Recall Warm-Up",
      drill: "Complete Recall Ex. 1–6 (including Lucas True/False) + deliver your 5-sentence personal introduction aloud.",
      anki: `Keep Class 1 due reviews green + unlock Class02::01_Class1_Recall_Warmup + 02_Family_Members_Status (${catCount("01_Class1_Recall_Warmup", "02_Family_Members_Status")} new cards).`,
      duolingo: "Read every Duolingo prompt aloud — check silent final -s, -t, -ent!",
    },
    {
      day: 2,
      title: "Day 2 — Family Members, Status & Family Q&A",
      goal: "Pronounce femme (/fam/) & fils (/fis/) accurately and answer all family questions under 3.5 seconds.",
      chapter: "ch2",
      chapterLabel: "Open Chapter 2: Family & Status",
      drill: `Shadow the ${catCount("02_Family_Members_Status", "03_Family_Questions_QA")} family & Q&A sentences, then nail all 4 Family Reflex prompts under the 3.5s timer.`,
      anki: `Review due cards + unlock 03_Family_Questions_QA + 04_Describing_People_Adjectives (${catCount("03_Family_Questions_QA", "04_Describing_People_Adjectives")} new cards).`,
      duolingo: "Whenever you see a family member on Duolingo, say it aloud WITH 'mon / ma / mes'!",
    },
    {
      day: 3,
      title: "Day 3 — Describing People & Your 2-Person Family Script",
      goal: "Describe two people in your family aloud cleanly with agreed adjectives (grand/grande, gentil/gentille, sérieux/sérieuse).",
      chapter: "ch3",
      chapterLabel: "Open Chapter 3: Describing People",
      drill: "Shadow Catherine's model passage ×5, craft your 2-person description in the Family Builder, and recite it aloud without peeking.",
      anki: `Review due cards + unlock 05_Likes_Dislikes_Intensity + 06_Articles_Indefinite_Definite (${catCount("05_Likes_Dislikes_Intensity", "06_Articles_Indefinite_Definite")} new cards).`,
      duolingo: "Notice adjective agreement in every Duolingo sentence — say masculine & feminine pairs aloud.",
    },
    {
      day: 4,
      title: "Day 4 — Likes, Dislikes & Intensity (3 Likes + 1 Dislike)",
      goal: "Express tastes naturally using aimer / adorer / détester + beaucoup / un peu / pas du tout + le/la/les.",
      chapter: "ch4",
      chapterLabel: "Open Chapter 4: Tastes & Intensity",
      drill: "Build your '3 likes + 1 dislike' spoken answer inside Chapter 4 and complete all Tastes Reflex prompts.",
      anki: `Review due cards + unlock 07_Plurals_Agreement + 08_Possessive_Adjectives (${catCount("07_Plurals_Agreement", "08_Possessive_Adjectives")} new cards).`,
      duolingo: "Whenever Duolingo uses 'aimer', check that a definite article (le/la/les) follows for general nouns!",
    },
    {
      day: 5,
      title: "Day 5 — Articles, Plurals by Ear, Possessives & pas de",
      goal: "Hear singular vs. plural by article, nail mon amie / son frère, and switch un/une/des → pas de (while keeping pas le!).",
      chapter: "ch5",
      chapterLabel: "Open Chapter 5: Articles & Plurals → then Chapter 6",
      drill: "Score 90%+ on the Singular-vs-Plural Ear Trainer (Ch. 5), then complete Part III Ex. 1, 2, 3 + the 10-item Trap Drill (Ch. 6).",
      anki: `Unlock final tags: 09_Negation_Pas_De_vs_Le + 10_Conversations_Real_Life (${catCount("09_Negation_Pas_De_vs_Le", "10_Conversations_Real_Life")} new cards — all ${TOTAL_CARDS} active!).`,
      duolingo: "Try negating positive 'J'ai un/une/des...' sentences aloud into 'Je n'ai pas de/d'...'",
    },
    {
      day: 6,
      title: "Day 6 — Immersion Conversations & Spoken Fluency",
      goal: "Hold multi-turn conversations about family, weekend tastes, and dinner introductions with transcripts hidden.",
      chapter: "ch7",
      chapterLabel: "Open Chapter 7: Class 3 Dress Rehearsal",
      drill: "Complete all 4 Role-Plays (Coffee Chat, Weekend Tastes, French Friend's Family, Tutor Warm-Up) with Hide Text: ON.",
      anki: "Zero new cards — finish 100% of Class 1 + Class 2 due reviews and shadow any 'Again/Hard' cards aloud.",
      duolingo: "Use overflow energy for Duolingo listening lessons + record a 60s French voice memo on your phone!",
    },
    {
      day: 7,
      title: "Day 7 — Class 3 Dress Rehearsal",
      goal: "Score 90%+ on the 16-question Class 3 Readiness Mock Test and walk into Class 3 speaking automatically.",
      chapter: "ch7",
      chapterLabel: "Open Chapter 7: Class 3 Dress Rehearsal",
      drill: "Take the 16-Question Mock Test (including audio ear checks) + recite your 2-person family description & 3 likes / 1 dislike aloud.",
      anki: "Finish all due reviews (~20 min) — every possessive, liaison, and pas de should feel automatic now!",
      duolingo: "Relaxed Duolingo review before your tutoring session. Bravo !",
    },
  ];

  function renderPlan(root) {
    const d = DAYS.find((x) => x.day === state.activeDay) || DAYS[0];
    const isDayDone = state.completedDays.includes(d.day);

    root.innerHTML = `
      <div class="chapter-eyebrow">Guided 7-Day Companion · Cours de français 2 (22 Slides)</div>
      <h2 class="chapter-title">Today's Study Plan</h2>
      <p class="chapter-lead">One calm linear path through all 22 slides of Class 2: Class 1 recall warm-up, family &amp; descriptions, tastes &amp; intensity, articles, plurals, possessives, and <code>pas de</code>.</p>

      <div class="day-strip">
        ${DAYS.map((x) => {
          const done = state.completedDays.includes(x.day);
          return `<button type="button" class="day-pill ${x.day === state.activeDay ? "active" : ""} ${done ? "done" : ""}" data-day="${x.day}">
            ${done ? "✓ " : ""}Day ${x.day}
          </button>`;
        }).join("")}
      </div>

      <div class="panel">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; margin-bottom:6px;">
          <h3 style="margin:0; font-family:var(--font-display); font-size:21px;">${esc(d.title)}</h3>
          ${isDayDone ? '<span class="badge badge-sage">✓ Day Completed</span>' : '<span class="badge badge-blue">In Focus</span>'}
        </div>
        <p style="margin:0 0 14px; font-size:14.5px; color:var(--ink-muted);"><strong>Today's goal:</strong> ${esc(d.goal)}</p>

        <div class="plan-step">
          <div class="plan-step-num">1</div>
          <div>
            <div style="font-weight:700; font-size:15px;">Work through today's guided chapter</div>
            <div style="font-size:13.5px; color:var(--ink-muted); margin:3px 0 9px;">${esc(d.drill)}</div>
            <button class="btn btn-primary btn-go" data-view="${d.chapter}" type="button">${esc(d.chapterLabel)} →</button>
          </div>
        </div>

        <div class="plan-step">
          <div class="plan-step-num">2</div>
          <div>
            <div style="font-weight:700; font-size:15px;">Run your matching Anki deck session (~30–40 min)</div>
            <div style="font-size:13.5px; color:var(--ink-muted); margin-top:3px;">${esc(d.anki)}</div>
          </div>
        </div>

        <div class="plan-step">
          <div class="plan-step-num">3</div>
          <div>
            <div style="font-weight:700; font-size:15px;">Duolingo overflow</div>
            <div style="font-size:13.5px; color:var(--ink-muted); margin-top:3px;">${esc(d.duolingo)}</div>
          </div>
        </div>

        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:10px; margin-top:16px; padding-top:14px; border-top:1px solid var(--border);">
          <button class="btn ${isDayDone ? "btn-sage" : "btn-soft"}" id="btnToggleDayDone" type="button">
            ${isDayDone ? "✓ Day " + d.day + " Completed" : "Mark Day " + d.day + " Complete"}
          </button>
          ${
            d.day < 7
              ? `<button class="btn btn-soft" id="btnNextDay" type="button">Preview Day ${d.day + 1} →</button>`
              : `<button class="btn btn-primary btn-go" data-view="ch7" type="button">Launch Dress Rehearsal →</button>`
          }
        </div>
      </div>

      <details class="clean-details" open>
        <summary>🔑 5 Signature Class 2 Pronunciation &amp; Grammar Traps (Watch Everywhere!)</summary>
        <ul style="padding-left:18px; margin:0; font-size:14px; color:var(--ink-muted); display:flex; flex-direction:column; gap:7px;">
          <li><strong style="color:var(--ink);"><code>la femme</code> = /fam/ (FAHM):</strong> Means BOTH <em>woman</em> and <em>wife</em>. Never pronounce it "fehm"!</li>
          <li><strong style="color:var(--ink);"><code>le fils</code> = /fis/ (FEES) vs. <code>la fille</code> = /fij/ (FEEY):</strong> In <em>fils</em>, <code>l</code> is silent and <code>s</code> IS pronounced!</li>
          <li><strong style="color:var(--ink);">Hear plural by the article:</strong> Final <code>-s</code> is silent, so listen to <code>le</code> (/lə/) vs. <code>les</code> (/le/) and liaisons (<code>un‿ami</code> [n] vs. <code>des‿amis</code> [z]).</li>
          <li><strong style="color:var(--ink);">Possessive Rule 1 &amp; Rule 2:</strong> Match the <em>owned noun</em> (<em>Claire → son frère</em>), and use <strong><code>mon / ton / son</code></strong> before vowel-start feminine nouns (<em>mon amie, ton école, son adresse</em>).</li>
          <li><strong style="color:var(--ink);"><code>pas de</code> vs. <code>pas le</code>:</strong> Negation turns <code>un / une / des</code> into <strong><code>pas de / pas d'</code></strong> (<em>Elle n'a pas d'enfants</em>), but NEVER changes <code>le / la / les</code> (<em>Je n'aime pas le café</em>)!</li>
        </ul>
      </details>

      <details class="clean-details">
        <summary>🗂️ Anki Setup Reminder (${TOTAL_CARDS} Sentences · ${TOTAL_CARDS * 3} Cards · ${TOTAL_CARDS * 2} Embedded Audio Clips)</summary>
        <p style="margin:0; font-size:14px; color:var(--ink-muted);">
          Synced automatically via AnkiConnect (or import <a href="../anki/class-02-french-mastery.apkg" download style="color:var(--accent); font-weight:600;"><code>class-02-french-mastery.apkg</code></a>) under <code>French Tutoring::Class 02</code> right alongside Class 1! Each sentence generates <strong>3 cards</strong>: Recognition (FR → EN), Dictation (Audio → Type FR), and Production (EN → Type FR) with a clickable French accent bar. Set <strong>${DAILY_NEW} new cards/day</strong> with <strong>FSRS</strong> (0.90 retention).
        </p>
      </details>
    `;

    root.querySelectorAll(".day-pill").forEach((b) => {
      b.addEventListener("click", () => {
        state.activeDay = Number(b.dataset.day);
        saveState();
        renderPlan(root);
      });
    });

    document.getElementById("btnToggleDayDone").addEventListener("click", () => {
      const i = state.completedDays.indexOf(d.day);
      if (i === -1) {
        state.completedDays.push(d.day);
        if (d.day < 7) state.activeDay = d.day + 1;
      } else {
        state.completedDays.splice(i, 1);
      }
      saveState();
      renderPlan(root);
    });

    const nxtDay = document.getElementById("btnNextDay");
    if (nxtDay) {
      nxtDay.addEventListener("click", () => {
        state.activeDay = d.day + 1;
        saveState();
        renderPlan(root);
      });
    }

    bindChapterFooter(root);
  }

  // =========================================================================
  // CHAPTER 1: CLASS 1 RECALL WARM-UP (Slides 2–8)
  // =========================================================================
  function renderCh1(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 1 · Slides 2–8 (Exercices de rappel du premier cours)</div>
      <h2 class="chapter-title">Class 1 Recall Warm-Up</h2>
      <p class="chapter-lead">Your tutor opened Class 2 with 7 fast recall exercises from Class 1. Clear all 6 interactive checks below, shadow Lucas's bio, and speak your 5-sentence intro aloud before moving into new Class 2 material.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slides 2–4</div><h3 class="step-title">Grammar Recall (Ex. 1–3)</h3></div>
        </div>
        <div id="ch1Ex1"></div>
        <div id="ch1Ex2"></div>
        <div id="ch1Ex3"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slides 5–6</div><h3 class="step-title">Numbers &amp; Word Order (Ex. 4–5)</h3></div>
        </div>
        <div id="ch1Ex4"></div>
        <div id="ch1Ex5"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Slide 7 · Exercice 6</div>
            <h3 class="step-title">Compréhension d'un texte — Lucas</h3>
            <p class="step-sub">Listen to Lucas first, shadow each sentence, then answer the 5 True / False statements from Slide 7.</p>
          </div>
        </div>
        <div id="ch1LucasStudio"></div>
        <div id="ch1LucasTF" class="panel"></div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: All ${catCount("01_Class1_Recall_Warmup")} Class 1 Recall Sentences</summary>
          <div id="ch1Phrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slide 8 · Exercice 7</div><h3 class="step-title">Expression orale — Présentez-vous en cinq phrases</h3></div>
        </div>
        <div class="panel">
          <p style="margin-top:0; font-size:14.5px; color:var(--ink-muted);">Deliver 5 crisp spoken sentences aloud right now without peeking (tap each box as you say it out loud):</p>
          <div style="display:flex; flex-direction:column; gap:8px; font-size:14.5px;">
            <label style="display:flex; gap:9px; align-items:center; cursor:pointer;"><input type="checkbox" /> <strong>1. Name &amp; Greeting:</strong> <em>Bonjour ! Je m'appelle …</em></label>
            <label style="display:flex; gap:9px; align-items:center; cursor:pointer;"><input type="checkbox" /> <strong>2. Nationality &amp; Age (AVOIR):</strong> <em>Je suis … et j'ai … ans.</em></label>
            <label style="display:flex; gap:9px; align-items:center; cursor:pointer;"><input type="checkbox" /> <strong>3. Origin / City:</strong> <em>Je viens de/d'/du/des …, mais j'habite à …</em></label>
            <label style="display:flex; gap:9px; align-items:center; cursor:pointer;"><input type="checkbox" /> <strong>4. Profession (no article!):</strong> <em>Je suis …</em></label>
            <label style="display:flex; gap:9px; align-items:center; cursor:pointer;"><input type="checkbox" /> <strong>5. Languages (+ bonus from Lucas!):</strong> <em>Je parle … et j'aimerais apprendre le français !</em></label>
          </div>
        </div>
      </div>

      ${chapterFooterHtml("ch1", `Class02::01_Class1_Recall_Warmup (${catCount("01_Class1_Recall_Warmup")} cards)`, "ch2", "2. Family & Status")}
    `;

    mountExercise(document.getElementById("ch1Ex1"), "recall_ex1");
    mountExercise(document.getElementById("ch1Ex2"), "recall_ex2");
    mountExercise(document.getElementById("ch1Ex3"), "recall_ex3");
    mountExercise(document.getElementById("ch1Ex4"), "recall_ex4");
    mountExercise(document.getElementById("ch1Ex5"), "recall_ex5", { wordTiles: true });
    mountPassageStudio(document.getElementById("ch1LucasStudio"), DATA.lucas);
    mountLucasTF(document.getElementById("ch1LucasTF"));
    mountPhraseList(document.getElementById("ch1Phrases"), cardsByCat("01_Class1_Recall_Warmup"), {
      title: `Class 1 Recall & Lucas Sentences (${catCount("01_Class1_Recall_Warmup")})`,
    });
    bindChapterFooter(root);
  }

  function mountLucasTF(box) {
    const qs = DATA.lucas.questions;
    const picks = {};

    function draw() {
      const answeredCount = Object.keys(picks).length;
      const rightCount = qs.filter((q, i) => picks[i] === q.answer).length;
      box.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
          <strong style="font-size:15.5px;">True or False? (Slide 7 Comprehension Check)</strong>
          <span class="badge ${answeredCount === qs.length && rightCount === qs.length ? "badge-sage" : "badge-soft"}">
            ${answeredCount ? `${rightCount} / ${qs.length} correct` : "Pick True or False"}
          </span>
        </div>
        ${qs
          .map((q, i) => {
            const p = picks[i];
            const has = p !== undefined;
            const ok = p === q.answer;
            return `
              <div class="quiz-row ${has ? (ok ? "is-correct" : "is-wrong") : ""}">
                <div class="quiz-prompt">${i + 1}. ${esc(q.stmt)}</div>
                <div class="tf-group">
                  <button type="button" class="btn btn-sm ${p === true ? "btn-primary" : "btn-soft"} tf-btn" data-i="${i}" data-v="true">True (Vrai)</button>
                  <button type="button" class="btn btn-sm ${p === false ? "btn-primary" : "btn-soft"} tf-btn" data-i="${i}" data-v="false">False (Faux)</button>
                </div>
                ${
                  has
                    ? `<div class="quiz-feedback">
                         <strong style="color:${ok ? "var(--sage)" : "var(--terracotta)"};">${ok ? "✓ Correct!" : "✗ Actually " + (q.answer ? "True" : "False") + ":"}</strong>
                         ${esc(q.evidence)}
                       </div>`
                    : ""
                }
              </div>
            `;
          })
          .join("")}
      `;

      box.querySelectorAll(".tf-btn").forEach((b) => {
        b.addEventListener("click", () => {
          picks[Number(b.dataset.i)] = b.dataset.v === "true";
          draw();
        });
      });
    }

    draw();
  }

  // =========================================================================
  // CHAPTER 2: FAMILY MEMBERS, STATUS & Q&A (Slides 9–10)
  // =========================================================================
  function renderCh2(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 2 · Slides 9–10 (Partie I — La famille)</div>
      <h2 class="chapter-title">Family Members &amp; Relationship Status</h2>
      <p class="chapter-lead">Master every family member WITH its gender article, lock in the critical pronunciations of <code>femme</code> and <code>fils</code>, and build instant spoken reflexes for family questions.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Family Tree &amp; Relationship Status</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Masculine</th><th>Feminine</th><th>Plural / Meaning</th></tr></thead>
            <tbody>
              <tr><td><strong>le père</strong></td><td><strong>la mère</strong></td><td><strong>les parents</strong> · father / mother / parents</td></tr>
              <tr><td><strong>le frère</strong></td><td><strong>la sœur</strong> <em>(suhr)</em></td><td><strong>les frères et sœurs</strong> · brother / sister</td></tr>
              <tr><td><strong>le fils</strong> <code>/fis/</code> ⚠️</td><td><strong>la fille</strong> <code>/fij/</code> ⚠️</td><td><strong>l'enfant · les enfants</strong> · son / daughter / children</td></tr>
              <tr><td><strong>le mari</strong></td><td><strong>la femme</strong> <code>/fam/</code> ⚠️</td><td>husband / wife <em>(or woman)</em></td></tr>
              <tr><td><strong>le grand-père</strong></td><td><strong>la grand-mère</strong></td><td><strong>les grands-parents</strong> · grandfather / grandmother</td></tr>
              <tr><td><strong>l'oncle</strong></td><td><strong>la tante</strong></td><td>uncle / aunt</td></tr>
              <tr><td><strong>le cousin</strong> <em>(-ZAN)</em></td><td><strong>la cousine</strong> <em>(-ZEEN)</em></td><td><strong>les cousins</strong> · cousin (m / f)</td></tr>
              <tr><td><strong>l'ami</strong> <em>(un ami)</em></td><td><strong>l'amie</strong> <em>(une amie)</em></td><td><strong>les amis</strong> · friend (m / f)</td></tr>
            </tbody>
          </table>
          <div class="callout warn">
            <strong>Attention !! (Slide 10):</strong>
            <strong>« Femme »</strong> (<code>/fam/</code>, <em>FAHM</em>) means BOTH <em>wife</em> and <em>woman</em>. ·
            In <strong>« fils »</strong> (<em>son</em>), <code>l</code> is silent and <code>s</code> IS pronounced: <strong><code>[fis]</code></strong> (<em>FEES</em>)!
          </div>
          <div class="callout info" style="margin-bottom:0;">
            <strong>La situation (uses <em>être</em>):</strong>
            <code>marié / mariée</code> (married) · <code>célibataire</code> (single, invariable) · <code>divorcé / divorcée</code> (divorced) · <code>en couple</code> (in a relationship).
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 1.5 · Ear Spotlight</div>
            <h3 class="step-title">🔊 Pronunciation Trap Soundboard (Tap to Compare!)</h3>
            <p class="step-sub">Compare Class 2's 4 biggest spoken sound traps back-to-back until your ear locks onto every consonant and vowel shift.</p>
          </div>
        </div>
        <div id="ch2Traps" class="trap-grid"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 2 · Listen &amp; Shadow</div><h3 class="step-title">Family Vocabulary &amp; Questions (${catCount("02_Family_Members_Status", "03_Family_Questions_QA")} Sentences)</h3></div>
        </div>
        <div id="ch2Family"></div>
        <div id="ch2QA"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now</div>
            <h3 class="step-title">Family Q&amp;A Reflex Drill (Slide 10 Questions)</h3>
            <p class="step-sub">Listen to each family question and answer aloud in French before the 3.5s timer runs out!</p>
          </div>
        </div>
        <div id="ch2Situations"></div>
      </div>

      ${chapterFooterHtml("ch2", `Class02::02_Family_Members_Status + 03_Family_Questions_QA (${catCount("02_Family_Members_Status", "03_Family_Questions_QA")} cards)`, "ch3", "3. Describing People")}
    `;

    mountPronTraps(document.getElementById("ch2Traps"));
    mountPhraseList(document.getElementById("ch2Family"), cardsByCat("02_Family_Members_Status"), {
      title: `Les membres de la famille & la situation (${catCount("02_Family_Members_Status")})`,
    });
    mountPhraseList(document.getElementById("ch2QA"), cardsByCat("03_Family_Questions_QA"), {
      title: `Questions sur la famille (${catCount("03_Family_Questions_QA")})`,
    });
    mountSituationDrill(
      document.getElementById("ch2Situations"),
      DATA.situations.filter((s) => s.category === "Family")
    );
    bindChapterFooter(root);
  }

  function mountPronTraps(container) {
    if (!Array.isArray(DATA.pronTraps)) return;
    container.innerHTML = DATA.pronTraps
      .map(
        (pt) => `
      <div class="trap-card">
        <strong style="font-size:14.5px;">${esc(pt.title)}</strong>
        <div class="trap-pair">
          <button type="button" class="trap-btn" data-src="${pt.a.audio}">
            <strong>▶ ${esc(pt.a.text)}</strong>
            <span>${esc(pt.a.ipa)} · ${esc(pt.a.cue)}</span>
          </button>
          <button type="button" class="trap-btn" data-src="${pt.b.audio}">
            <strong>▶ ${esc(pt.b.text)}</strong>
            <span>${esc(pt.b.ipa)} · ${esc(pt.b.cue)}</span>
          </button>
        </div>
        <div style="font-size:13px; color:var(--ink-muted);">${esc(pt.note)}</div>
      </div>
    `
      )
      .join("");
    container.querySelectorAll(".trap-btn").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
  }

  // =========================================================================
  // CHAPTER 3: DESCRIBING PEOPLE (Slide 11)
  // =========================================================================
  function renderCh3(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 3 · Slide 11 (Décrire quelqu'un)</div>
      <h2 class="chapter-title">Describing People &amp; Adjectives</h2>
      <p class="chapter-lead">Pair <code>être</code> (personality &amp; appearance) with <code>avoir</code> (age), wake up feminine consonant endings cleanly, shadow Catherine's model, and craft your own 2-person family portrait.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Masculine vs. Feminine Adjectives</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Masculine</th><th>Feminine</th><th>Meaning &amp; Sound Shift</th></tr></thead>
            <tbody>
              <tr><td><strong>grand</strong> <em>(grahn)</em></td><td><strong>grande</strong> <em>(grahnd)</em></td><td>tall / big · <code>-e</code> wakes up <strong>[d]</strong></td></tr>
              <tr><td><strong>petit</strong> <em>(puh-tee)</em></td><td><strong>petite</strong> <em>(puh-teet)</em></td><td>short / small · <code>-e</code> wakes up <strong>[t]</strong></td></tr>
              <tr><td><strong>jeune</strong> <em>(zhuhn)</em></td><td><strong>jeune</strong> <em>(zhuhn)</em></td><td>young · invariable (ends in <code>-e</code>)</td></tr>
              <tr><td><strong>âgé</strong> <em>(ah-zhay)</em></td><td><strong>âgée</strong> <em>(ah-zhay)</em></td><td>elderly / old · same sound, add <code>-e</code></td></tr>
              <tr><td><strong>gentil</strong> <em>(zhahn-TEE)</em> ⚠️</td><td><strong>gentille</strong> <em>(zhahn-TEEY)</em> ⚠️</td><td>kind / nice · silent <code>-l</code> → <strong>[ij]</strong> glide!</td></tr>
              <tr><td><strong>sérieux</strong> <em>(say-RYUH)</em></td><td><strong>sérieuse</strong> <em>(say-RYUHZ)</em></td><td>serious · <code>-eux → -euse</code> wakes up <strong>[z]</strong></td></tr>
              <tr><td><strong>timide</strong> <em>(tee-MEED)</em></td><td><strong>timide</strong> <em>(tee-MEED)</em></td><td>shy · invariable (ends in <code>-e</code>)</td></tr>
            </tbody>
          </table>
          <div class="callout info" style="margin-bottom:0;">
            <strong>Intensifier <code>très</code> (very):</strong> Never changes form (<em>très grand, très grande, très sérieux, très‿âgé</em> with <code>[z]</code> liaison!).
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Shadow Model</div>
            <h3 class="step-title">Catherine's Model Passage (Slide 11 Modèle)</h3>
          </div>
        </div>
        <div id="ch3Catherine"></div>
        <div id="ch3Phrases"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now (Slide 11 Activité)</div>
            <h3 class="step-title">Describe Two People in Your Family</h3>
            <p class="step-sub">Automatically adjusts <code>mon/ma</code>, <code>il/elle</code>, French age words, and masculine/feminine adjective agreement — then recite aloud!</p>
          </div>
        </div>
        <div class="panel" id="ch3FamilyBuilder"></div>
        <div id="ch3Situations"></div>
      </div>

      ${chapterFooterHtml("ch3", `Class02::04_Describing_People_Adjectives (${catCount("04_Describing_People_Adjectives")} cards)`, "ch4", "4. Tastes & Intensity")}
    `;

    mountPassageStudio(document.getElementById("ch3Catherine"), DATA.catherine);
    mountPhraseList(document.getElementById("ch3Phrases"), cardsByCat("04_Describing_People_Adjectives"), {
      title: `Describing People & Agreement (${catCount("04_Describing_People_Adjectives")})`,
    });
    mountFamilyBuilder(document.getElementById("ch3FamilyBuilder"));
    mountSituationDrill(
      document.getElementById("ch3Situations"),
      DATA.situations.filter((s) => s.category === "Descriptions")
    );
    bindChapterFooter(root);
  }

  function mountFamilyBuilder(box) {
    const relOpts = [
      ["Ma mère|F", "Ma mère (mother)"],
      ["Mon père|M", "Mon père (father)"],
      ["Ma sœur|F", "Ma sœur (sister)"],
      ["Mon frère|M", "Mon frère (brother)"],
      ["Ma femme|F", "Ma femme (wife)"],
      ["Mon mari|M", "Mon mari (husband)"],
      ["Ma fille|F", "Ma fille (daughter)"],
      ["Mon fils|M", "Mon fils (son)"],
      ["Ma grand-mère|F", "Ma grand-mère (grandmother)"],
      ["Mon grand-père|M", "Mon grand-père (grandfather)"],
      ["Mon amie|F", "Mon amie (female friend · Rule 2!)"],
      ["Mon ami|M", "Mon ami (male friend)"],
    ];
    const adjOpts = [
      ["grand|grande", "grand / grande (tall)"],
      ["petit|petite", "petit / petite (short)"],
      ["jeune|jeune", "jeune (young)"],
      ["âgé|âgée", "âgé / âgée (elderly)"],
      ["gentil|gentille", "gentil / gentille (kind)"],
      ["sérieux|sérieuse", "sérieux / sérieuse (serious)"],
      ["timide|timide", "timide (shy)"],
    ];

    const optsHtml = (arr) => arr.map(([v, lbl]) => `<option value="${esc(v)}">${esc(lbl)}</option>`).join("");

    box.innerHTML = `
      <div class="grid-2">
        <div style="border:1px solid var(--border); border-radius:var(--radius-sm); padding:14px;">
          <strong style="display:block; margin-bottom:10px; color:var(--accent);">Person 1</strong>
          <div class="form-grid">
            <div class="field"><label for="fbP1Rel">Relative</label><select id="fbP1Rel" class="select-input">${optsHtml(relOpts)}</select></div>
            <div class="field"><label for="fbP1Name">First Name</label><input id="fbP1Name" class="text-input" type="text" /></div>
            <div class="field"><label for="fbP1Age">Age (1–99)</label><input id="fbP1Age" class="text-input" type="number" min="1" max="99" /></div>
            <div class="field"><label for="fbP1Adj1">Adjective 1</label><select id="fbP1Adj1" class="select-input">${optsHtml(adjOpts)}</select></div>
            <div class="field"><label for="fbP1Adj2">Adjective 2</label><select id="fbP1Adj2" class="select-input">${optsHtml(adjOpts)}</select></div>
          </div>
          <label style="display:flex; align-items:center; gap:7px; margin-top:10px; font-size:13px; cursor:pointer;">
            <input id="fbP1Very" type="checkbox" /> Add <strong>très</strong> before Adjective 2
          </label>
        </div>

        <div style="border:1px solid var(--border); border-radius:var(--radius-sm); padding:14px;">
          <strong style="display:block; margin-bottom:10px; color:var(--accent);">Person 2</strong>
          <div class="form-grid">
            <div class="field"><label for="fbP2Rel">Relative</label><select id="fbP2Rel" class="select-input">${optsHtml(relOpts)}</select></div>
            <div class="field"><label for="fbP2Name">First Name</label><input id="fbP2Name" class="text-input" type="text" /></div>
            <div class="field"><label for="fbP2Age">Age (1–99)</label><input id="fbP2Age" class="text-input" type="number" min="1" max="99" /></div>
            <div class="field"><label for="fbP2Adj1">Adjective 1</label><select id="fbP2Adj1" class="select-input">${optsHtml(adjOpts)}</select></div>
            <div class="field"><label for="fbP2Adj2">Adjective 2</label><select id="fbP2Adj2" class="select-input">${optsHtml(adjOpts)}</select></div>
          </div>
          <label style="display:flex; align-items:center; gap:7px; margin-top:10px; font-size:13px; cursor:pointer;">
            <input id="fbP2Very" type="checkbox" /> Add <strong>très</strong> before Adjective 2
          </label>
        </div>
      </div>

      <div class="script-output" id="fbOut"></div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center;">
        <button class="btn btn-sm btn-primary" id="btnCopyFam" type="button">📋 Copy 2-Person Script</button>
        <button class="btn btn-sm btn-soft" id="btnHearCath" type="button">▶ Hear Catherine's Rhythm Model</button>
        <span id="fbMsg" style="font-size:13px; color:var(--sage); font-weight:600;"></span>
      </div>
    `;

    const f = state.family;
    const els = {
      p1Rel: box.querySelector("#fbP1Rel"),
      p1Name: box.querySelector("#fbP1Name"),
      p1Age: box.querySelector("#fbP1Age"),
      p1Adj1: box.querySelector("#fbP1Adj1"),
      p1Adj2: box.querySelector("#fbP1Adj2"),
      p1Very: box.querySelector("#fbP1Very"),
      p2Rel: box.querySelector("#fbP2Rel"),
      p2Name: box.querySelector("#fbP2Name"),
      p2Age: box.querySelector("#fbP2Age"),
      p2Adj1: box.querySelector("#fbP2Adj1"),
      p2Adj2: box.querySelector("#fbP2Adj2"),
      p2Very: box.querySelector("#fbP2Very"),
    };

    Object.keys(els).forEach((k) => {
      if (els[k].type === "checkbox") els[k].checked = Boolean(f[k]);
      else els[k].value = f[k];
    });

    function buildPerson(relVal, nameVal, ageVal, a1Val, a2Val, very) {
      const [relLabel, gen] = relVal.split("|");
      const fem = gen === "F";
      const pron = fem ? "Elle" : "Il";
      const nm = (nameVal || "[Prénom]").trim();
      const age = Math.max(1, Math.min(99, parseInt(ageVal, 10) || 30));
      const [a1M, a1F] = a1Val.split("|");
      const [a2M, a2F] = a2Val.split("|");
      const adj1 = fem ? a1F : a1M;
      const adj2 = (very ? "très " : "") + (fem ? a2F : a2M);
      return `${relLabel} s'appelle ${nm}. ${pron} a ${frenchAgeWord(age)} ans. ${pron} est ${adj1} et ${adj2}.`;
    }

    let latestPlainScript = "";
    function refresh() {
      Object.keys(els).forEach((k) => {
        state.family[k] = els[k].type === "checkbox" ? els[k].checked : els[k].value;
      });
      saveState();
      const s1 = buildPerson(els.p1Rel.value, els.p1Name.value, els.p1Age.value, els.p1Adj1.value, els.p1Adj2.value, els.p1Very.checked);
      const s2 = buildPerson(els.p2Rel.value, els.p2Name.value, els.p2Age.value, els.p2Adj1.value, els.p2Adj2.value, els.p2Very.checked);
      latestPlainScript = `« ${s1}\n${s2} »`;
      box.querySelector("#fbOut").innerHTML = `« ${esc(s1)}<br/>${esc(s2)} »`;
    }

    Object.values(els).forEach((el) => {
      el.addEventListener("input", refresh);
      el.addEventListener("change", refresh);
    });
    box.querySelector("#btnCopyFam").addEventListener("click", () => {
      navigator.clipboard?.writeText(latestPlainScript).then(() => {
        const msg = box.querySelector("#fbMsg");
        msg.textContent = "✓ Copied!";
        setTimeout(() => (msg.textContent = ""), 2000);
      });
    });
    box.querySelector("#btnHearCath").addEventListener("click", (e) => {
      playAudio(DATA.catherine.audioNormal, e.currentTarget);
    });

    refresh();
  }

  // =========================================================================
  // CHAPTER 4: TASTES & INTENSITY (Slide 12)
  // =========================================================================
  function renderCh4(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 4 · Slide 12 (Partie I — Les goûts)</div>
      <h2 class="chapter-title">Likes, Dislikes &amp; Intensity</h2>
      <p class="chapter-lead">Master the 3 taste verbs (<code>aimer</code>, <code>adorer</code>, <code>détester</code>), shade your opinions with <code>beaucoup</code> / <code>un peu</code> / <code>pas du tout</code>, and ALWAYS keep definite articles (<code>le / la / les</code>) before general likes!</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Intensity Scale &amp; Slide 12 Vocabulary</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">Intensity Scale</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>J'adore …</strong></td><td>I love …</td></tr>
                <tr><td><strong>J'aime beaucoup …</strong></td><td>I really like …</td></tr>
                <tr><td><strong>J'aime …</strong></td><td>I like …</td></tr>
                <tr><td><strong>J'aime un peu …</strong></td><td>I like … a little</td></tr>
                <tr><td><strong>Je n'aime pas …</strong></td><td>I don't like …</td></tr>
                <tr><td><strong>Je n'aime pas du tout …</strong></td><td>I don't like … at all</td></tr>
                <tr><td><strong>Je déteste …</strong></td><td>I hate …</td></tr>
              </tbody>
            </table>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">Core Taste Vocabulary (With Gender!)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>le</strong> (masc.)</td><td>le café · le thé · le cinéma · le sport · le football · le chocolat · le froid</td></tr>
                <tr><td><strong>la</strong> (fem.)</td><td>la musique · la cuisine</td></tr>
                <tr><td><strong>les</strong> (pl.)</td><td>les voyages · les films · les lundis <em>(Mondays)</em></td></tr>
              </tbody>
            </table>
            <div class="callout info" style="margin-bottom:0;">
              <strong>People micro-gap:</strong> <code>J'aime [person]</code> = love; for friends/colleagues use <strong><code>J'aime bien</code></strong>!
            </div>
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 2 · Listen &amp; Shadow</div><h3 class="step-title">${catCount("05_Likes_Dislikes_Intensity")} Taste &amp; Intensity Sentences</h3></div>
        </div>
        <div id="ch4Phrases"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now (Slide 12 Activité)</div>
            <h3 class="step-title">« Quelles sont trois choses que tu aimes et une chose que tu détestes ? »</h3>
          </div>
        </div>
        <div class="panel" id="ch4TastesBuilder"></div>
        <div id="ch4Situations"></div>
      </div>

      ${chapterFooterHtml("ch4", `Class02::05_Likes_Dislikes_Intensity (${catCount("05_Likes_Dislikes_Intensity")} cards)`, "ch5", "5. Articles & Plurals")}
    `;

    mountPhraseList(document.getElementById("ch4Phrases"), cardsByCat("05_Likes_Dislikes_Intensity"), {
      title: `Les goûts & l'intensité (${catCount("05_Likes_Dislikes_Intensity")})`,
    });
    mountTastesBuilder(document.getElementById("ch4TastesBuilder"));
    mountSituationDrill(
      document.getElementById("ch4Situations"),
      DATA.situations.filter((s) => s.category === "Tastes")
    );
    bindChapterFooter(root);
  }

  function mountTastesBuilder(box) {
    const items = [
      "le café", "le thé", "la musique", "le cinéma", "le sport",
      "la cuisine", "le football", "le chocolat", "les voyages",
      "les films", "le froid", "les lundis",
    ];
    const opts = items.map((x) => `<option value="${esc(x)}">${esc(x)}</option>`).join("");

    box.innerHTML = `
      <div class="form-grid">
        <div class="field"><label for="tbL1">❤️ #1 — J'adore …</label><select id="tbL1" class="select-input">${opts}</select></div>
        <div class="field"><label for="tbL2">👍 #2 — J'aime beaucoup …</label><select id="tbL2" class="select-input">${opts}</select></div>
        <div class="field"><label for="tbL3">🙂 #3 — J'aime aussi …</label><select id="tbL3" class="select-input">${opts}</select></div>
        <div class="field"><label for="tbDis">👎 Dislike item</label><select id="tbDis" class="select-input">${opts}</select></div>
        <div class="field">
          <label for="tbDisV">Dislike intensity</label>
          <select id="tbDisV" class="select-input">
            <option value="déteste">je déteste …</option>
            <option value="pas du tout">je n'aime pas du tout …</option>
          </select>
        </div>
      </div>
      <div class="script-output" id="tbOut"></div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center;">
        <button class="btn btn-sm btn-primary" id="btnCopyTastes" type="button">📋 Copy Spoken Answer</button>
        <button class="btn btn-sm btn-soft" id="btnHearModelTaste" type="button">▶ Hear Tutor Model (c02_074)</button>
        <span id="tbMsg" style="font-size:13px; color:var(--sage); font-weight:600;"></span>
      </div>
    `;

    const els = {
      like1: box.querySelector("#tbL1"),
      like2: box.querySelector("#tbL2"),
      like3: box.querySelector("#tbL3"),
      dislike: box.querySelector("#tbDis"),
      dislikeVerb: box.querySelector("#tbDisV"),
    };
    Object.keys(els).forEach((k) => (els[k].value = state.tastes[k]));

    function refresh() {
      Object.keys(els).forEach((k) => (state.tastes[k] = els[k].value));
      saveState();
      const disClause =
        els.dislikeVerb.value === "déteste"
          ? `je déteste ${els.dislike.value}`
          : `je n'aime pas du tout ${els.dislike.value}`;
      box.querySelector("#tbOut").textContent =
        `« J'adore ${els.like1.value}, j'aime beaucoup ${els.like2.value} et j'aime aussi ${els.like3.value}, mais ${disClause} ! »`;
    }

    Object.values(els).forEach((el) => el.addEventListener("change", refresh));
    box.querySelector("#btnCopyTastes").addEventListener("click", () => {
      navigator.clipboard?.writeText(box.querySelector("#tbOut").textContent).then(() => {
        const msg = box.querySelector("#tbMsg");
        msg.textContent = "✓ Copied!";
        setTimeout(() => (msg.textContent = ""), 2000);
      });
    });
    box.querySelector("#btnHearModelTaste").addEventListener("click", (e) => {
      playAudio(cardsById["c02_074"].audioNormal, e.currentTarget);
    });
    refresh();
  }

  // =========================================================================
  // CHAPTER 5: ARTICLES & PLURALS BY EAR (Slides 13–15 & Part III Ex. 1)
  // =========================================================================
  function renderCh5(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 5 · Slides 13–15 &amp; Slide 19 (Grammaire 1–3 + Exercice 1)</div>
      <h2 class="chapter-title">Articles &amp; Plurals by Ear</h2>
      <p class="chapter-lead">Master indefinite (<code>un / une / des</code>) vs. definite (<code>le / la / l' / les</code>) articles, train your ear to catch silent-<code>s</code> plurals from the article alone, and clear Part III Exercise 1.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Articles &amp; Plural Rules at a Glance</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Type</th><th>Masc.</th><th>Fem.</th><th>Vowel / Mute <code>h</code></th><th>Plural</th><th>Use</th></tr></thead>
            <tbody>
              <tr>
                <td><strong>Indefinite</strong></td>
                <td><strong>un</strong> frère</td>
                <td><strong>une</strong> sœur</td>
                <td><strong>un / une</strong> ami(e)</td>
                <td><strong>des</strong> enfants</td>
                <td><em>a / an / some</em> — NEVER drop <code>des</code>!</td>
              </tr>
              <tr>
                <td><strong>Definite</strong></td>
                <td><strong>le</strong> père</td>
                <td><strong>la</strong> mère</td>
                <td><strong>l'</strong>oncle, <strong>l'</strong>amie, <strong>l'</strong>hôtel</td>
                <td><strong>les</strong> parents</td>
                <td><em>the</em> (specific: <em>la mère de Manon</em>) OR general tastes (<em>J'aime le café</em>)</td>
              </tr>
            </tbody>
          </table>
          <div class="callout info" style="margin-bottom:0;">
            <strong>4 Plural Rules (Slide 15):</strong>
            1) Add silent <code>-s</code> (<em>le frère → les frères</em> — listen to the article!) ·
            2) Ending in <code>-s</code> stays unchanged (<em>un fils → des fils</em>) ·
            3) <code>-eau → -eaux</code> (<em>un bateau → des bateaux</em>, silent <code>-x</code>) ·
            4) <code>-al → -aux</code> (<em>un animal → des animaux</em>, AUDIBLE <code>/al/ → /o/</code>!).
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Ear Training (Slide 15)</div>
            <h3 class="step-title">Singular vs. Plural Audio Ear Trainer</h3>
            <p class="step-sub">Press Play without reading — decide whether you heard Singular or Plural from the article &amp; liaison alone!</p>
          </div>
        </div>
        <div id="ch5EarTrainer" class="panel"></div>
        <details class="clean-details">
          <summary>🎧 Compare All 8 Singular / Plural Minimal Pairs Side-by-Side</summary>
          <div id="ch5PairTable"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 3 · Listen &amp; Practice</div><h3 class="step-title">Audio Sentences &amp; Part III Exercice 1</h3></div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("06_Articles_Indefinite_Definite")} Indefinite vs. Definite Article Sentences</summary>
          <div id="ch5ArtPhrases"></div>
        </details>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("07_Plurals_Agreement")} Plurals &amp; Adjective Agreement Sentences</summary>
          <div id="ch5PlurPhrases"></div>
        </details>
        <div id="ch5Ex1"></div>
      </div>

      ${chapterFooterHtml("ch5", `Class02::06_Articles_Indefinite_Definite + 07_Plurals_Agreement (${catCount("06_Articles_Indefinite_Definite", "07_Plurals_Agreement")} cards)`, "ch6", "6. Possessives & pas de")}
    `;

    mountEarTrainer(document.getElementById("ch5EarTrainer"));
    mountPairTable(document.getElementById("ch5PairTable"));
    mountPhraseList(document.getElementById("ch5ArtPhrases"), cardsByCat("06_Articles_Indefinite_Definite"), {
      title: `Articles indéfinis & définis (${catCount("06_Articles_Indefinite_Definite")})`,
    });
    mountPhraseList(document.getElementById("ch5PlurPhrases"), cardsByCat("07_Plurals_Agreement"), {
      title: `Le pluriel & l'accord des adjectifs (${catCount("07_Plurals_Agreement")})`,
    });
    mountExercise(document.getElementById("ch5Ex1"), "part3_ex1");
    bindChapterFooter(root);
  }

  function mountEarTrainer(box) {
    let curr = null;
    let answered = false;
    let streak = 0;
    let ok = 0;
    let total = 0;
    let fb = "";

    function nextRound(autoPlay) {
      const pair = DATA.earPairs[Math.floor(Math.random() * DATA.earPairs.length)];
      const isPlural = Math.random() < 0.5;
      curr = { pair, isPlural, item: isPlural ? pair.plur : pair.sing };
      answered = false;
      fb = "";
      draw();
      if (autoPlay) playAudio(curr.item.audio, box.querySelector(".et-play"));
    }

    function guess(pickPlural) {
      if (answered) return;
      answered = true;
      total += 1;
      if (pickPlural === curr.isPlural) {
        ok += 1;
        streak += 1;
        fb = `<div class="callout sage" style="margin-top:12px;"><strong>✓ Exact!</strong> You heard <strong>« ${esc(curr.item.text)} »</strong> (<code>${esc(curr.item.ipa)}</code>) — ${esc(curr.pair.cue)}</div>`;
      } else {
        streak = 0;
        fb = `<div class="callout warn" style="margin-top:12px;"><strong>✗ That was ${curr.isPlural ? "Plural" : "Singular"}:</strong> <strong>« ${esc(curr.item.text)} »</strong> (<code>${esc(curr.item.ipa)}</code>) — ${esc(curr.pair.cue)}</div>`;
      }
      draw();
    }

    function draw() {
      if (!curr) return nextRound(false);
      const acc = total ? Math.round((ok / total) * 100) : 0;
      box.innerHTML = `
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
          <span class="badge badge-blue">Pair Focus: ${esc(curr.pair.label)}</span>
          <div style="display:flex; gap:6px;">
            <span class="badge badge-sage">🔥 ${streak}</span>
            <span class="badge badge-soft">${ok}/${total} (${acc}%)</span>
          </div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
          <button class="btn btn-primary et-play" type="button">🔊 Play Mystery Clip</button>
          <button class="btn btn-soft et-next" type="button">Next Pair →</button>
        </div>
        <div class="mc-options">
          <button type="button" class="mc-btn et-pick ${answered && !curr.isPlural ? "correct" : ""}" data-p="false" ${answered ? "disabled" : ""} style="text-align:center;">
            1️⃣ Singular<br/><span style="font-size:12.5px; font-weight:500; color:var(--ink-muted);">${esc(curr.pair.sing.text)}</span>
          </button>
          <button type="button" class="mc-btn et-pick ${answered && curr.isPlural ? "correct" : ""}" data-p="true" ${answered ? "disabled" : ""} style="text-align:center;">
            2️⃣ Plural<br/><span style="font-size:12.5px; font-weight:500; color:var(--ink-muted);">${esc(curr.pair.plur.text)}</span>
          </button>
        </div>
        ${fb}
      `;

      box.querySelector(".et-play").addEventListener("click", (e) => playAudio(curr.item.audio, e.currentTarget));
      box.querySelector(".et-next").addEventListener("click", () => nextRound(true));
      box.querySelectorAll(".et-pick").forEach((b) =>
        b.addEventListener("click", () => guess(b.dataset.p === "true"))
      );
    }

    draw();
  }

  function mountPairTable(container) {
    container.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Singular</th><th>Plural</th><th>Ear Cue</th></tr></thead>
        <tbody>
          ${DATA.earPairs
            .map(
              (ep) => `
            <tr>
              <td><button type="button" class="btn btn-sm btn-soft ep-btn" data-src="${ep.sing.audio}">▶ ${esc(ep.sing.text)}</button><br/><span class="p-ipa">${esc(ep.sing.ipa)}</span></td>
              <td><button type="button" class="btn btn-sm btn-soft ep-btn" data-src="${ep.plur.audio}">▶ ${esc(ep.plur.text)}</button><br/><span class="p-ipa">${esc(ep.plur.ipa)}</span></td>
              <td style="font-size:13px; color:var(--ink-muted);">${esc(ep.cue)}</td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;
    container.querySelectorAll(".ep-btn").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
  }

  // =========================================================================
  // CHAPTER 6: POSSESSIVE ADJECTIVES & NEGATION pas de (Slides 16–21)
  // =========================================================================
  function renderCh6(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 6 · Slides 16–18 &amp; Slides 20–21 (Grammaire 4–5 + Ex. 2–3)</div>
      <h2 class="chapter-title">Possessive Adjectives &amp; <code>pas de</code></h2>
      <p class="chapter-lead">Lock in French's 6-person possessive grid (including the two essential rules on Slide 17), distinguish <code>pas de / pas d'</code> from unchanged <code>pas le / la / les</code>, and complete Part III Exercises 2–3 + the 10-item Trap Drill.</p>

      <!-- 6.1 Possessives -->
      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 6.1 · Slides 16–17</div><h3 class="step-title">Les adjectifs possessifs</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Owner</th><th>Masc. Sing. (+ Fem. Vowel!)</th><th>Fem. Sing.</th><th>Plural (M &amp; F)</th></tr></thead>
            <tbody>
              <tr><td><strong>je</strong></td><td><strong>mon</strong> frère · <strong>mon</strong> amie</td><td><strong>ma</strong> sœur</td><td><strong>mes</strong> parents</td></tr>
              <tr><td><strong>tu</strong></td><td><strong>ton</strong> frère · <strong>ton</strong> école</td><td><strong>ta</strong> sœur</td><td><strong>tes</strong> parents</td></tr>
              <tr><td><strong>il / elle</strong></td><td><strong>son</strong> frère · <strong>son</strong> adresse</td><td><strong>sa</strong> sœur</td><td><strong>ses</strong> parents</td></tr>
              <tr><td><strong>nous</strong></td><td><strong>notre</strong> frère</td><td><strong>notre</strong> sœur</td><td><strong>nos</strong> parents</td></tr>
              <tr><td><strong>vous</strong></td><td><strong>votre</strong> frère</td><td><strong>votre</strong> sœur</td><td><strong>vos</strong> parents</td></tr>
              <tr><td><strong>ils / elles</strong></td><td><strong>leur</strong> frère</td><td><strong>leur</strong> sœur</td><td><strong>leurs</strong> parents</td></tr>
            </tbody>
          </table>
          <div class="callout warn" style="margin-bottom:0;">
            <strong>2 Golden Rules (Slide 17):</strong><br/>
            • <strong>Règle 1:</strong> Match the <strong>owned noun</strong>, NOT the owner! <em>« Son frère »</em> = <em>his brother</em> OR <em>her brother</em>.<br/>
            • <strong>Règle 2:</strong> Before a feminine noun starting with a vowel, ALWAYS use <strong><code>mon / ton / son</code></strong>: <em>mon amie, ton école, son adresse</em> — NEVER <s>ma amie</s>!
          </div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("08_Possessive_Adjectives")} Possessive Adjective Sentences</summary>
          <div id="ch6PossPhrases"></div>
        </details>
        <div id="ch6Ex2"></div>
      </div>

      <!-- 6.2 Negation pas de vs pas le -->
      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 6.2 · Slide 18</div><h3 class="step-title">La négation avec <code>un, une, des</code> → <code>pas de / pas d'</code></h3></div>
        </div>
        <div class="panel">
          <ul style="margin:0 0 12px; padding-left:18px; font-size:14.5px; display:flex; flex-direction:column; gap:5px;">
            <li>J'ai <strong>un</strong> frère → Je n'ai <strong>pas de</strong> frère.</li>
            <li>Elle a <strong>des</strong> enfants → Elle n'a <strong>pas d'</strong>enfants. <em>(vowel → d')</em></li>
            <li>Nous avons <strong>une</strong> voiture → Nous n'avons <strong>pas de</strong> voiture.</li>
          </ul>
          <div class="callout warn" style="margin-bottom:0;">
            <strong>Attention !! (Slide 18):</strong> This rule NEVER changes <strong><code>le / la / les</code></strong>!
            <em>J'aime le café → Je n'aime pas <strong>le</strong> café.</em>
            (Bonus micro-gap: also unchanged after <code>être</code> → <em>Ce n'est pas <strong>un</strong> problème.</em>)
          </div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("09_Negation_Pas_De_vs_Le")} <code>pas de</code> vs. <code>pas le</code> Sentences</summary>
          <div id="ch6NegPhrases"></div>
        </details>
        <div id="ch6Ex3"></div>
        <div id="ch6ExExpanded"></div>
        <div id="ch6ReflexDrill"></div>
        <div id="ch6Situations"></div>
      </div>

      ${chapterFooterHtml("ch6", `Class02::08_Possessive_Adjectives + 09_Negation_Pas_De_vs_Le (${catCount("08_Possessive_Adjectives", "09_Negation_Pas_De_vs_Le")} cards)`, "ch7", "7. Class 3 Dress Rehearsal")}
    `;

    mountPhraseList(document.getElementById("ch6PossPhrases"), cardsByCat("08_Possessive_Adjectives"), {
      title: `Les adjectifs possessifs (${catCount("08_Possessive_Adjectives")})`,
    });
    mountExercise(document.getElementById("ch6Ex2"), "part3_ex2");

    mountPhraseList(document.getElementById("ch6NegPhrases"), cardsByCat("09_Negation_Pas_De_vs_Le"), {
      title: `La négation : pas de vs. pas le (${catCount("09_Negation_Pas_De_vs_Le")})`,
    });
    mountExercise(document.getElementById("ch6Ex3"), "part3_ex3");
    mountExercise(document.getElementById("ch6ExExpanded"), "expanded_c2");
    mountGrammarReflexDrill(document.getElementById("ch6ReflexDrill"));
    mountSituationDrill(
      document.getElementById("ch6Situations"),
      DATA.situations.filter((s) => s.category === "Grammar")
    );
    bindChapterFooter(root);
  }

  function mountGrammarReflexDrill(container) {
    if (!Array.isArray(DATA.grammarDrills) || !DATA.grammarDrills.length) return;
    const groups = ["All", ...new Set(DATA.grammarDrills.map((d) => d.group))];
    let activeGroup = "All";
    let curr = null;
    let streak = 0;
    let solved = false;
    let fb = "";

    function pool() {
      return activeGroup === "All" ? DATA.grammarDrills : DATA.grammarDrills.filter((d) => d.group === activeGroup);
    }

    function nextItem() {
      const p = pool();
      let pick = p[Math.floor(Math.random() * p.length)];
      if (curr && p.length > 1 && pick.id === curr.id) {
        pick = p[(p.indexOf(pick) + 1) % p.length];
      }
      curr = pick;
      solved = false;
      fb = "";
      draw();
      container.querySelector(".grd-inp")?.focus();
    }

    function draw() {
      if (!curr) return nextItem();
      container.innerHTML = `
        <div class="panel">
          <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
            <div>
              <strong style="font-size:15.5px;">⚡ Rapid-Fire Class 2 Grammar Reflex Drill</strong>
              <div style="font-size:12.5px; color:var(--ink-muted);">Articles · Possessives (mon amie / son frère) · pas de vs. pas le · Plurals &amp; Adjectives</div>
            </div>
            <span class="badge badge-sage">🔥 Streak: ${streak}</span>
          </div>
          <div style="display:flex; flex-wrap:wrap; gap:5px; margin-bottom:12px;">
            ${groups.map((g) => `<button type="button" class="day-pill grd-grp ${activeGroup === g ? "active" : ""}" data-g="${esc(g)}">${esc(g)}</button>`).join("")}
          </div>
          ${accentBarHtml()}
          <div style="font-size:19px; font-weight:750; margin-bottom:10px;">
            <span class="badge badge-blue" style="margin-right:6px; vertical-align:middle;">${esc(curr.group)}</span>
            ${esc(curr.prompt)}
          </div>
          <form class="grd-form" style="display:flex; flex-wrap:wrap; gap:8px;">
            <input class="text-input grd-inp" id="grdInput" name="grdInput" type="text" placeholder="Type missing French word(s)..." autocomplete="off" style="width:240px; font-weight:600;" />
            <button class="btn btn-sm btn-primary" type="submit">${solved ? "Next →" : "Check"}</button>
            <button class="btn btn-sm btn-soft grd-skip" type="button">Reveal</button>
            ${solved ? `<button class="btn btn-sm btn-soft grd-audio" type="button">▶ Hear « ${esc(curr.full)} »</button>` : ""}
          </form>
          ${fb}
        </div>
      `;

      bindAccentBars(container);
      container.querySelectorAll(".grd-grp").forEach((b) =>
        b.addEventListener("click", () => {
          activeGroup = b.dataset.g;
          nextItem();
        })
      );
      const inp = container.querySelector(".grd-inp");
      container.querySelector(".grd-form").addEventListener("submit", (e) => {
        e.preventDefault();
        if (solved) return nextItem();
        const raw = inp.value;
        const u = normFr(raw);
        const ok = curr.answer.map(normFr).includes(u);
        const near = !ok && u.length > 0 && curr.answer.map(stripAccents).includes(stripAccents(raw));
        if (ok) {
          streak += 1;
          solved = true;
          fb = `<div class="callout sage" style="margin-top:10px;"><strong>✓ Exact!</strong> « ${esc(curr.full)} » — ${esc(curr.explain)} Press Enter for next!</div>`;
          playAudio(curr.audio, null);
        } else if (near) {
          fb = `<div class="callout" style="margin-top:10px;"><strong>⚠ Almost — check the French accent!</strong> Exact spelling: <strong>${esc(curr.answer[0])}</strong>.</div>`;
        } else {
          streak = 0;
          solved = true;
          fb = `<div class="callout warn" style="margin-top:10px;"><strong>✗ Expected:</strong> <code>${esc(curr.answer[0])}</code> → « ${esc(curr.full)} » — ${esc(curr.explain)} Press Enter for next!</div>`;
          playAudio(curr.audio, null);
        }
        draw();
        container.querySelector(".grd-inp")?.focus();
      });
      container.querySelector(".grd-skip").addEventListener("click", () => {
        streak = 0;
        solved = true;
        fb = `<div class="callout info" style="margin-top:10px;">Answer: <strong>${esc(curr.answer[0])}</strong> → « ${esc(curr.full)} » — ${esc(curr.explain)}</div>`;
        playAudio(curr.audio, null);
        draw();
      });
      container.querySelector(".grd-audio")?.addEventListener("click", (e) => playAudio(curr.audio, e.currentTarget));
    }

    draw();
  }

  // =========================================================================
  // CHAPTER 7: CLASS 3 DRESS REHEARSAL (Conversations, 4 Role-Plays & Mock Test)
  // =========================================================================
  function renderCh7(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 7 · Slide 22 Bravo ! &amp; Class 3 Readiness</div>
      <h2 class="chapter-title">Class 3 Dress Rehearsal</h2>
      <p class="chapter-lead">Weave Class 1 + Class 2 together across 4 realistic immersion role-plays (with transcripts hidden!) and aim for 90%+ on the 16-question Class 3 Readiness Mock Test.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Real-Life Synthesis</div><h3 class="step-title">${catCount("10_Conversations_Real_Life")} Flowing Conversational Sentences</h3></div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("10_Conversations_Real_Life")} Class 2+1 Real-Life Sentences</summary>
          <div id="ch7Phrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Live Simulation</div>
            <h3 class="step-title">4 Interactive French Role-Plays (Immersion Mode)</h3>
            <p class="step-sub">Practice your Class 3 tutor warm-up, coffee family chat, weekend tastes, and meeting a French friend's family.</p>
          </div>
        </div>
        <div id="ch7Roleplays"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Final Check</div>
            <h3 class="step-title">16-Question Class 3 Readiness Mock Test</h3>
          </div>
        </div>
        <div id="ch7Mock" class="panel"></div>
      </div>

      ${chapterFooterHtml("ch7", `All ${TOTAL_CARDS} Class 2 cards reviewed (0 new cards on Days 6–7!)`, "plan", "Back to Today's Plan")}
    `;

    mountPhraseList(document.getElementById("ch7Phrases"), cardsByCat("10_Conversations_Real_Life"), {
      title: `Real-Life Conversations (${catCount("10_Conversations_Real_Life")})`,
    });
    mountRoleplay(document.getElementById("ch7Roleplays"), ["rp2_tutor", "rp2_coffee", "rp2_tastes", "rp2_dinner"]);
    mountMockTest(document.getElementById("ch7Mock"));
    bindChapterFooter(root);
  }

  function mountMockTest(box) {
    let idx = 0;
    let score = 0;
    let chosen = null;
    let hist = [];
    const total = DATA.mockTest.length;

    function draw() {
      if (idx >= total) {
        const pct = Math.round((score / total) * 100);
        if (state.bestMockScore === null || score > state.bestMockScore) {
          state.bestMockScore = score;
          saveState();
        }
        const msg =
          pct >= 90
            ? "🎉 Bravo ! You are completely ready to talk about family, tastes, possessives & pas de effortlessly in Class 3!"
            : pct >= 75
            ? "👏 Strong command! Review the missed traps below once more."
            : "💪 Great diagnostic — revisit the missed chapter and retake tomorrow.";

        box.innerHTML = `
          <div style="text-align:center; padding:8px 0 16px;">
            <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:var(--accent);">Class 3 Readiness Score</div>
            <div style="font-family:var(--font-display); font-size:38px; font-weight:800; margin:4px 0;">${score} / ${total} (${pct}%)</div>
            <p style="font-size:14.5px; color:var(--ink-muted); max-width:520px; margin:0 auto 14px;">${msg}</p>
            <button class="btn btn-primary mk-restart" type="button">↺ Retake Mock Test</button>
          </div>
          <div style="display:flex; flex-direction:column; gap:8px; margin-top:14px;">
            ${hist
              .map(
                (h, i) => `
              <div style="padding:9px 12px; border-radius:8px; font-size:13.5px; border:1px solid ${h.ok ? "var(--sage)" : "var(--terracotta)"}; background:${h.ok ? "var(--sage-soft)" : "var(--terracotta-soft)"};">
                <strong>Q${i + 1}: ${h.ok ? "✓" : "✗"}</strong> ${esc(h.q)}<br/>
                <span style="color:var(--ink-muted);">Correct: <strong>${esc(h.correctText)}</strong> — ${esc(h.explain)}</span>
              </div>
            `
              )
              .join("")}
          </div>
        `;
        box.querySelector(".mk-restart").addEventListener("click", () => {
          idx = 0;
          score = 0;
          chosen = null;
          hist = [];
          draw();
        });
        return;
      }

      const q = DATA.mockTest[idx];
      box.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
          <span class="badge badge-blue">Question ${idx + 1} / ${total}</span>
          <span class="badge badge-sage">Score: ${score}${state.bestMockScore !== null ? ` · Best: ${state.bestMockScore}/${total}` : ""}</span>
        </div>
        <div class="progress-track" style="margin-bottom:14px;">
          <div class="progress-fill" style="width:${Math.round((idx / total) * 100)}%"></div>
        </div>
        <div style="font-family:var(--font-display); font-size:19px; font-weight:700; margin-bottom:10px;">${esc(q.q)}</div>
        ${q.audio_id ? `<div style="margin-bottom:10px;"><button class="btn btn-sm btn-primary mk-audio" type="button">🔊 Play Audio Clip</button></div>` : ""}
        <div class="mc-options">
          ${q.options
            .map((opt, oi) => {
              let cls = "";
              if (chosen !== null) {
                if (oi === q.correct) cls = "correct";
                else if (oi === chosen) cls = "wrong";
              }
              return `<button type="button" class="mc-btn mk-opt ${cls}" data-oi="${oi}" ${chosen !== null ? "disabled" : ""}>${esc(opt)}</button>`;
            })
            .join("")}
        </div>
        ${
          chosen !== null
            ? `<div class="reveal-box">
                 <strong style="color:${chosen === q.correct ? "var(--sage)" : "var(--terracotta)"};">${chosen === q.correct ? "✓ Correct!" : "✗ Not quite"}</strong>
                 <div style="font-size:13.5px; color:var(--ink-muted); margin-top:3px;">${esc(q.explain)}</div>
                 <button class="btn btn-sm btn-primary mk-next" style="margin-top:10px;" type="button">${idx === total - 1 ? "See Score →" : "Next Question →"}</button>
               </div>`
            : ""
        }
      `;

      if (q.audio_id) {
        box.querySelector(".mk-audio").addEventListener("click", (e) => playAudio(`audio/${q.audio_id}.mp3`, e.currentTarget));
      }
      box.querySelectorAll(".mk-opt").forEach((b) =>
        b.addEventListener("click", () => {
          const oi = Number(b.dataset.oi);
          chosen = oi;
          const ok = oi === q.correct;
          if (ok) score += 1;
          hist.push({ q: q.q, ok, correctText: q.options[q.correct], explain: q.explain });
          draw();
        })
      );
      const nxt = box.querySelector(".mk-next");
      if (nxt) {
        nxt.addEventListener("click", () => {
          idx += 1;
          chosen = null;
          draw();
        });
      }
    }

    draw();
  }

  // =========================================================================
  // REFERENCE VIEW: ALL SEARCHABLE PHRASES
  // =========================================================================
  function renderIndex(root) {
    let q = "";
    let cat = "ALL";

    root.innerHTML = `
      <div class="chapter-eyebrow">Quick Reference · Companion to Class 2 Anki Deck</div>
      <h2 class="chapter-title">All ${TOTAL_CARDS} Class 2 Phrases</h2>
      <p class="chapter-lead">Search or filter across every sentence in Class 2 without leaving your linear study flow.</p>

      <div style="display:flex; flex-wrap:wrap; gap:8px; margin:18px 0 14px;">
        <input id="idxSearch" name="idxSearch" class="text-input" type="search" placeholder="Search French, English, IPA, or note..." style="flex:1 1 240px;" />
        <select id="idxCat" name="idxCat" class="select-input">
          <option value="ALL">All ${DATA.categories.length} Modules (${TOTAL_CARDS})</option>
          ${DATA.categories.map((c) => `<option value="${c.key}">${esc(c.title)}</option>`).join("")}
        </select>
      </div>
      <div id="idxList"></div>
    `;

    const listEl = document.getElementById("idxList");
    const searchEl = document.getElementById("idxSearch");
    const catEl = document.getElementById("idxCat");

    function update() {
      const nq = normFr(q);
      const filtered = DATA.cards.filter((c) => {
        if (cat !== "ALL" && c.cat_key !== cat) return false;
        if (!nq) return true;
        return normFr(`${c.french} ${c.english} ${c.ipa} ${c.sound_cue} ${c.grammar_note}`).includes(nq);
      });
      mountPhraseList(listEl, filtered, { title: `Matching Sentences (${filtered.length})` });
    }

    searchEl.addEventListener("input", () => {
      q = searchEl.value;
      update();
    });
    catEl.addEventListener("change", () => {
      cat = catEl.value;
      update();
    });
    update();
  }

  // =========================================================================
  // Router & Sidebar Controls
  // =========================================================================
  const VIEWS = {
    plan: renderPlan,
    ch1: renderCh1,
    ch2: renderCh2,
    ch3: renderCh3,
    ch4: renderCh4,
    ch5: renderCh5,
    ch6: renderCh6,
    ch7: renderCh7,
    index: renderIndex,
  };

  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const stageRoot = document.getElementById("stageRoot");

  function closeMobileDrawer() {
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");
  }

  function updateSidebarProgress() {
    const done = state.completedChapters.length;
    document.getElementById("sbProgressText").textContent = `${done} / 7 chapters`;
    document.getElementById("sbProgressBar").style.width = `${Math.round((done / 7) * 100)}%`;

    document.querySelectorAll(".sb-link").forEach((btn) => {
      const v = btn.dataset.view;
      btn.classList.toggle("active", v === state.activeView);
      const isDone = state.completedChapters.includes(v);
      btn.classList.toggle("completed", isDone);
      if (v.startsWith("ch")) {
        btn.querySelector(".sb-num").textContent = isDone ? "✓" : v.replace("ch", "");
      }
    });
  }

  function navigate(view) {
    if (!VIEWS[view]) view = "plan";
    stopAudio();
    state.activeView = view;
    saveState();
    closeMobileDrawer();
    VIEWS[view](stageRoot);
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  document.querySelectorAll(".sb-link").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.view));
  });

  document.getElementById("btnMobileMenu").addEventListener("click", () => {
    sidebar.classList.toggle("open");
    backdrop.classList.toggle("open");
  });
  backdrop.addEventListener("click", closeMobileDrawer);

  // Theme & Default Speed Toggles
  const btnTheme = document.getElementById("btnThemeToggle");
  const btnMobileTheme = document.getElementById("btnMobileTheme");
  const btnSpeed = document.getElementById("btnSpeedToggle");

  function syncUtilButtons() {
    document.documentElement.setAttribute("data-theme", state.theme);
    btnTheme.textContent = state.theme === "dark" ? "☀️ Light" : "🌙 Dark";
    btnMobileTheme.textContent = state.theme === "dark" ? "☀️" : "🌙";
    const slow = state.defaultSpeed === "slow";
    btnSpeed.textContent = slow ? "🐢 0.75×" : "🔊 1.0×";
    btnSpeed.classList.toggle("active", slow);
  }

  function toggleTheme() {
    state.theme = state.theme === "dark" ? "light" : "dark";
    syncUtilButtons();
    saveState();
  }

  btnTheme.addEventListener("click", toggleTheme);
  btnMobileTheme.addEventListener("click", toggleTheme);
  btnSpeed.addEventListener("click", () => {
    state.defaultSpeed = state.defaultSpeed === "normal" ? "slow" : "normal";
    syncUtilButtons();
    saveState();
  });

  // Boot!
  const sbAll = document.getElementById("sbAllPhrasesLabel");
  if (sbAll) sbAll.textContent = `All ${TOTAL_CARDS} Phrases`;
  syncUtilButtons();
  navigate(state.activeView || "plan");
})();
