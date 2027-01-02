/* ==========================================================================
   Shared French Guided Workbook Engine
   Each sessions/class-XX/workbook/app.js calls FrenchWorkbook.start({...})
   with its storage key, defaults and chapter content.
   ========================================================================== */

(function () {
  "use strict";

  function start(opts) {
  const num = String(opts.classNumber).padStart(2, "0");
  const LABEL = `Class ${opts.classNumber}`;
  const DATA = window[`CLASS_${num}_DATA`];
  if (!DATA) {
    document.body.innerHTML =
      `<div style='padding:40px;font-family:sans-serif;'><h2>Missing data.js</h2><p>Run <code>uv run --with edge-tts --with genanki python3 scripts/build_class_${num}.py</code> first.</p></div>`;
    return;
  }

  const STORAGE_KEY = opts.storageKey || `french_class${num}_guided_v1`;
  const THEME_KEY = "french_companion_theme";
  const EXTRA_DEFAULTS = opts.defaults || {};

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
    ...EXTRA_DEFAULTS,
  };

  function loadState() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      const sharedTheme = localStorage.getItem(THEME_KEY);
      const parsed = raw ? JSON.parse(raw) : {};
      const merged = {
        ...structuredClone(DEFAULT_STATE),
        ...parsed,
        theme: sharedTheme || parsed.theme || DEFAULT_STATE.theme,
      };
      Object.keys(EXTRA_DEFAULTS).forEach((k) => {
        merged[k] = { ...EXTRA_DEFAULTS[k], ...(parsed[k] || {}) };
      });
      return merged;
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
      .replace(/\s*,\s*/g, ", ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function stripAccents(str) {
    return normFr(str).normalize("NFD").replace(/[\u0300-\u036f]/g, "");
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

  let lastFocusedInput = null;
  document.addEventListener("focusin", (e) => {
    if (e.target && e.target.tagName === "INPUT" && (e.target.type === "text" || e.target.type === "search")) {
      lastFocusedInput = e.target;
    }
  });

  function accentBarHtml() {
    return `
      <div class="accent-bar">
        <span>${config.accentLabel || "Insert French character:"}</span>
        ${(config.accents || ["é", "è", "ê", "û", "î", "ç", "à", "œ", "'"]).map((ch) => `<button class="accent-key" data-accent="${ch}" type="button">${ch}</button>`).join("")}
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
  // Reusable Component 3: Self-Grading Written Exercise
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
  // Reusable Component 4: Read-Aloud Audio Passage Studio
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
  // Reusable Components: True/False, Soundboard, Ear Trainer, Dialogue, Grammar Drill
  // =========================================================================
  function mountTrueFalse(box, qs, title) {
    const picks = {};

    function draw() {
      const answeredCount = Object.keys(picks).length;
      const rightCount = qs.filter((q, i) => picks[i] === q.answer).length;
      box.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
          <strong style="font-size:15.5px;">${esc(title)}</strong>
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

  function mountChoiceEarTrainer(box, cfg) {
    const items = cfg.items;
    const modes = ["ALL", ...new Set(items.map((x) => x.mode))];
    let modeFilter = "ALL";
    let curr = null;
    let choices = [];
    let answered = false;
    let picked = null;
    let streak = 0;
    let ok = 0;
    let total = 0;
    let fb = "";

    function pool() {
      return modeFilter === "ALL" ? items : items.filter((x) => x.mode === modeFilter);
    }

    function nextRound(autoPlay) {
      const p = pool();
      let target = p[Math.floor(Math.random() * p.length)];
      if (curr && p.length > 1 && target.id === curr.id) {
        target = p[(p.indexOf(target) + 1) % p.length];
      }
      curr = target;
      const sameMode = items.filter((x) => x.id !== target.id && x.mode === target.mode);
      const distractors = (sameMode.length >= 3 ? sameMode : items.filter((x) => x.id !== target.id))
        .sort(() => Math.random() - 0.5)
        .slice(0, 3);
      choices = [target, ...distractors].sort(() => Math.random() - 0.5);
      answered = false;
      picked = null;
      fb = "";
      draw();
      if (autoPlay) playAudio(curr.audio, box.querySelector(".ear-play"));
    }

    function pickChoice(id) {
      if (answered) return;
      answered = true;
      picked = id;
      total += 1;
      if (id === curr.id) {
        ok += 1;
        streak += 1;
        fb = `<div class="callout sage" style="margin-top:12px;"><strong>✓ Exact (${esc(curr.display)})!</strong> « ${esc(curr.french)} » (<code>${esc(curr.ipa)}</code>) — ${esc(curr.cue)}</div>`;
      } else {
        streak = 0;
        fb = `<div class="callout warn" style="margin-top:12px;"><strong>✗ That was ${esc(curr.display)}:</strong> « ${esc(curr.french)} » (<code>${esc(curr.ipa)}</code>) — ${esc(curr.cue)}</div>`;
      }
      draw();
    }

    function draw() {
      if (!curr) return nextRound(false);
      const acc = total ? Math.round((ok / total) * 100) : 0;
      box.innerHTML = `
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
          <div style="display:flex; gap:5px; flex-wrap:wrap;">
            ${modes.map((m) => `<button type="button" class="day-pill ear-mode ${modeFilter === m ? "active" : ""}" data-m="${m}">${m === "ALL" ? esc(cfg.allLabel) : esc(cfg.modeLabel ? cfg.modeLabel(m, items.filter((x) => x.mode === m).length) : m)}</button>`).join("")}
          </div>
          <div style="display:flex; gap:6px;">
            <span class="badge badge-sage">🔥 ${streak}</span>
            <span class="badge badge-soft">${ok}/${total} (${acc}%)</span>
          </div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
          <button class="btn btn-primary ear-play" type="button">${esc(cfg.playLabel || "🔊 Play Mystery Clip")}</button>
          <button class="btn ear-slow" type="button">🐢 Slow (0.75×)</button>
          <button class="btn btn-soft ear-next" type="button">${esc(cfg.nextLabel || "Next Clip →")}</button>
        </div>
        <div class="mc-options">
          ${choices
            .map((ch) => {
              let cls = "";
              if (answered) {
                if (ch.id === curr.id) cls = "correct";
                else if (ch.id === picked) cls = "wrong";
              }
              return `<button type="button" class="mc-btn clock-option ear-pick ${cls}" data-id="${ch.id}" ${answered ? "disabled" : ""} ${cfg.optionSize ? `style="font-size:${cfg.optionSize};"` : ""}>
                ${esc(ch.display)}
                <div style="font-family:var(--font-sans); font-size:11.5px; font-weight:600; color:var(--ink-muted); margin-top:2px;">${esc(ch.mode)}</div>
              </button>`;
            })
            .join("")}
        </div>
        ${fb}
      `;

      box.querySelectorAll(".ear-mode").forEach((b) =>
        b.addEventListener("click", () => {
          modeFilter = b.dataset.m;
          nextRound(false);
        })
      );
      box.querySelector(".ear-play").addEventListener("click", (e) => playAudio(curr.audio, e.currentTarget));
      box.querySelector(".ear-slow").addEventListener("click", (e) => playAudio(curr.audioSlow, e.currentTarget));
      box.querySelector(".ear-next").addEventListener("click", () => nextRound(true));
      box.querySelectorAll(".ear-pick").forEach((b) =>
        b.addEventListener("click", () => pickChoice(b.dataset.id))
      );
    }

    draw();
  }

  function mountEarTable(container, items, firstCol = "Item") {
    container.innerHTML = `
      <table class="data-table">
        <thead><tr><th>${esc(firstCol)}</th><th>French Spoken</th><th>Note</th></tr></thead>
        <tbody>
          ${items
            .map(
              (se) => `
            <tr>
              <td><strong><code>${esc(se.display)}</code></strong> <span class="badge badge-soft">${esc(se.mode)}</span></td>
              <td>
                <button type="button" class="btn btn-sm btn-soft ear-row-btn" data-src="${se.audio}">▶ ${esc(se.french)}</button><br/>
                <span class="p-ipa">${esc(se.ipa)}</span>
              </td>
              <td style="font-size:13px; color:var(--ink-muted);">${esc(se.cue)}</td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;
    container.querySelectorAll(".ear-row-btn").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
  }

  function mountDialogueStudio(box, d, cfg = {}) {
    const isLearner = cfg.isLearner || ((sp) => sp === d.lines[0].speaker);
    box.innerHTML = `
      <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
        <strong style="font-size:15.5px;">${cfg.icon || "🎭"} ${esc(d.title)}</strong>
        ${cfg.practiceView ? `<button class="btn btn-sm btn-primary btn-go" data-view="${cfg.practiceView}" type="button">${esc(cfg.practiceLabel || "Practice Live in Role-Play →")}</button>` : ""}
      </div>
      <div>
        ${d.lines
          .map((ln) => {
            const c = cardsById[ln.card_id];
            return `
              <div class="dialogue-line">
                <div>
                  <span class="badge ${isLearner(ln.speaker) ? "badge-blue" : "badge-soft"}" style="margin-right:6px;">${esc(ln.speaker)}</span>
                  <strong style="font-size:15.5px;">« ${esc(c.french)} »</strong>
                  <div style="font-size:13px; color:var(--ink-muted); margin-top:2px;">${esc(c.english)} · <code>${esc(c.ipa)}</code></div>
                </div>
                <div style="display:flex; gap:5px; flex-shrink:0;">
                  <button type="button" class="btn btn-sm btn-primary dlg-audio" data-src="${c.audioNormal}">▶</button>
                  <button type="button" class="btn btn-sm dlg-audio" data-src="${c.audioSlow}">🐢</button>
                </div>
              </div>
            `;
          })
          .join("")}
      </div>
    `;
    box.querySelectorAll(".dlg-audio").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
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
              <strong style="font-size:15.5px;">⚡ Rapid-Fire ${esc(LABEL)} Grammar Reflex Drill</strong>
              <div style="font-size:12.5px; color:var(--ink-muted);">${config.grammarDrillSubtitle || groups.slice(1).map(esc).join(" · ")}</div>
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

  function mountMockTest(box) {
    let idx = 0;
    let score = 0;
    let chosen = null;
    let hist = [];
    const total = DATA.mockTest.length;
    const mockCfg = {
      label: `${LABEL} Mastery Score`,
      messages: [
        "🎉 Bravo ! You are completely ready!",
        "👏 Strong command! Review the missed traps below once more.",
        "💪 Great diagnostic — revisit the missed chapter and retake tomorrow.",
      ],
      ...(config.mock || {}),
    };

    function draw() {
      if (idx >= total) {
        const pct = Math.round((score / total) * 100);
        if (state.bestMockScore === null || score > state.bestMockScore) {
          state.bestMockScore = score;
          saveState();
        }
        const msg =
          pct >= 90
            ? mockCfg.messages[0]
            : pct >= 75
            ? mockCfg.messages[1]
            : mockCfg.messages[2];

        box.innerHTML = `
          <div style="text-align:center; padding:8px 0 16px;">
            <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:var(--accent);">${esc(mockCfg.label)}</div>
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
  // Per-class content
  // =========================================================================
  const content = opts.setup({
    DATA, state, saveState, cardsById, cardsByCat, catCount,
    TOTAL_CARDS, DAILY_NEW, esc, normFr, stripAccents, stopAudio,
    playAudio, shadowLoop, toast, startReflexTimer, accentBarHtml, bindAccentBars,
    mountPhraseList, mountSituationDrill, mountExercise, mountPassageStudio, mountRoleplay, chapterFooterHtml,
    bindChapterFooter, mountTrueFalse, mountPronTraps, mountChoiceEarTrainer, mountEarTable, mountDialogueStudio,
    mountGrammarReflexDrill, mountMockTest, navigate,
  });
  const config = { ...opts, ...content };
  const DAYS = content.days || [];

  // =========================================================================
  // VIEW 0: TODAY'S PLAN (DAY 1–7 GUIDED LAUNCHER)
  // =========================================================================
  function renderPlan(root) {
    const d = DAYS.find((x) => x.day === state.activeDay) || DAYS[0];
    const isDayDone = state.completedDays.includes(d.day);

    root.innerHTML = `
      <div class="chapter-eyebrow">${config.plan.eyebrow}</div>
      <h2 class="chapter-title">Today's Study Plan</h2>
      <p class="chapter-lead">${config.plan.lead}</p>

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
            <div style="font-weight:700; font-size:15px;">${config.plan.step3 || "Duolingo overflow"}</div>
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

${config.plan.extra || ""}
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
  // REFERENCE VIEW: ALL SEARCHABLE PHRASES
  // =========================================================================
  function renderIndex(root) {
    let q = "";
    let cat = "ALL";

    root.innerHTML = `
      <div class="chapter-eyebrow">${config.index?.eyebrow || `Quick Reference · Companion to ${esc(LABEL)} Anki Deck`}</div>
      <h2 class="chapter-title">All ${TOTAL_CARDS} ${esc(LABEL)} Phrases</h2>
      <p class="chapter-lead">${config.index?.lead || `Search or filter across every sentence in ${esc(LABEL)} without leaving your linear study flow.`}</p>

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
  const VIEWS = { plan: renderPlan, ...content.views, index: renderIndex };
  const CHAPTER_COUNT = Object.keys(content.views).length;

  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const stageRoot = document.getElementById("stageRoot");

  function closeMobileDrawer() {
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");
  }

  function updateSidebarProgress() {
    const done = state.completedChapters.length;
    document.getElementById("sbProgressText").textContent = `${done} / ${CHAPTER_COUNT} chapters`;
    document.getElementById("sbProgressBar").style.width = `${Math.round((done / CHAPTER_COUNT) * 100)}%`;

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
  }

  window.FrenchWorkbook = { start };
})();
