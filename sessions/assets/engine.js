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

  const C = window.FrenchCommon;
  const STORAGE_KEY = opts.storageKey || `french_class${num}_guided_v1`;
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
    missed: [],
    ...EXTRA_DEFAULTS,
  };

  const cardsById = Object.fromEntries(DATA.cards.map((c) => [c.id, c]));

  function normalizeState(raw) {
    const parsed = C.isObj(raw) ? raw : {};
    const out = { ...C.clone(DEFAULT_STATE), ...parsed };
    Object.keys(DEFAULT_STATE).forEach((k) => {
      if (Array.isArray(DEFAULT_STATE[k])) out[k] = Array.isArray(out[k]) ? [...new Set(out[k])] : [];
    });
    Object.keys(EXTRA_DEFAULTS).forEach((k) => {
      out[k] = { ...EXTRA_DEFAULTS[k], ...(C.isObj(parsed[k]) ? parsed[k] : {}) };
    });
    if (typeof out.bestMockScore !== "number") out.bestMockScore = null;
    out.masteredCards = out.masteredCards.filter((id) => Boolean(cardsById[id]));
    out.theme = C.readTheme(parsed.theme);
    return out;
  }

  // `state` keeps one identity because per-class modules hold a reference to it.
  const state = normalizeState(C.readJSON(STORAGE_KEY));
  let baseState = C.clone(state);

  function adopt(next) {
    const fresh = normalizeState(next);
    Object.keys(state).forEach((k) => {
      if (!(k in fresh)) delete state[k];
    });
    Object.keys(fresh).forEach((k) => {
      if (C.isObj(state[k]) && C.isObj(fresh[k])) {
        Object.keys(state[k]).forEach((f) => {
          if (!(f in fresh[k])) delete state[k][f];
        });
        Object.assign(state[k], fresh[k]);
      } else {
        state[k] = fresh[k];
      }
    });
    baseState = C.clone(state);
  }

  function mergedWithStorage() {
    const remote = C.readJSON(STORAGE_KEY);
    if (!C.isObj(remote)) return C.clone(state);
    const merged = C.merge(baseState, state, { ...C.clone(DEFAULT_STATE), ...remote });
    if (typeof remote.bestMockScore === "number" && typeof state.bestMockScore === "number") {
      merged.bestMockScore = Math.max(remote.bestMockScore, state.bestMockScore);
    }
    return merged;
  }

  function adoptKeepingPlace(next) {
    // Each tab keeps its own place; storage keeps the most recent one.
    const keep = { activeView: state.activeView, activeDay: state.activeDay };
    adopt(next);
    Object.assign(state, keep);
    Object.assign(baseState, keep);
  }

  function saveState() {
    const merged = normalizeState(mergedWithStorage());
    if (C.write(STORAGE_KEY, JSON.stringify(merged))) adoptKeepingPlace(merged);
    updateSidebarProgress();
  }

  const cardsByCat = (key) => DATA.cards.filter((c) => c.cat_key === key);
  const catCount = (...keys) => keys.reduce((n, k) => n + cardsByCat(k).length, 0);
  const TOTAL_CARDS = DATA.cards.length;
  const DAILY_NEW = Math.ceil(TOTAL_CARDS / 5);

  const esc = C.esc;

  function shuffle(list) {
    const out = [...list];
    for (let i = out.length - 1; i > 0; i -= 1) {
      const j = Math.floor(Math.random() * (i + 1));
      [out[i], out[j]] = [out[j], out[i]];
    }
    return out;
  }

  // Missed items are stored as stable keys and resolved against current data.
  function recordResult(key, ok) {
    const i = state.missed.indexOf(key);
    if (ok && i !== -1) state.missed.splice(i, 1);
    else if (!ok && i === -1) state.missed.push(key);
    else return;
    saveState();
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
      if (activeAudio !== audio) return;
      if (activeBtn) activeBtn.classList.remove("playing");
      activeAudio = null;
      activeBtn = null;
      if (onEnded) onEnded();
    });
    audio.addEventListener("error", () => {
      if (activeAudio !== audio) return;
      if (activeBtn) activeBtn.classList.remove("playing");
      activeAudio = null;
      activeBtn = null;
      toast("Audio could not be loaded: " + src, 2200);
    });
    audio.play().catch(() => {
      if (activeAudio === audio && activeBtn) activeBtn.classList.remove("playing");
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

  let timerEls = null;
  function stopReflexTimer() {
    if (activeCountdown) clearInterval(activeCountdown);
    activeCountdown = null;
  }

  /** Redraws a drill while keeping its timer bar, label and playing button state. */
  function redrawKeepingTimer(container, redraw) {
    const bar = container.querySelector(".timer-bar");
    const lbl = bar && bar.parentElement.nextElementSibling;
    const playing = activeBtn && container.contains(activeBtn) ? activeBtn.className : null;
    const playingSrc = playing ? activeBtn.dataset.src : null;
    redraw();
    const newBar = container.querySelector(".timer-bar");
    if (bar && newBar) {
      const newLbl = newBar.parentElement.nextElementSibling;
      newBar.style.width = bar.style.width;
      if (lbl && newLbl) newLbl.textContent = lbl.textContent;
      if (timerEls && timerEls.bar === bar) timerEls = { bar: newBar, lbl: newLbl };
    }
    if (playing) {
      const again = [...container.querySelectorAll("button")].find(
        (b) => b.className === playing.replace(/ ?playing/, "") && b.dataset.src === playingSrc
      );
      if (again) {
        activeBtn = again;
        again.classList.add("playing");
      }
    }
  }

  function startReflexTimer(barEl, labelEl) {
    if (!barEl || !labelEl) return;
    if (activeCountdown) clearInterval(activeCountdown);
    timerEls = { bar: barEl, lbl: labelEl };
    const totalMs = 3500;
    const t0 = performance.now();
    barEl.style.width = "0%";
    labelEl.textContent = "🎙️ Speak your French reply OUT LOUD now! (3.5s reflex target)";
    activeCountdown = setInterval(() => {
      const elapsed = performance.now() - t0;
      const pct = Math.min(100, (elapsed / totalMs) * 100);
      timerEls.bar.style.width = `${pct}%`;
      if (elapsed >= totalMs) {
        clearInterval(activeCountdown);
        activeCountdown = null;
        timerEls.lbl.textContent = "⏱️ Time — reveal the model French reply below to check!";
      }
    }, 50);
  }

  let lastFocusedInput = null;
  document.addEventListener("focusin", (e) => {
    if (e.target && e.target.tagName === "INPUT" && e.target.type === "text") {
      lastFocusedInput = e.target;
    }
  });

  function accentBarHtml() {
    return `
      <div class="accent-bar" role="group" aria-label="Insert French characters">
        <span>${config.accentLabel || "Insert French character:"}</span>
        ${(config.accents || ["é", "è", "ê", "û", "î", "ç", "à", "œ", "'"]).map((ch) => `<button class="accent-key" data-accent="${ch}" type="button" aria-label="Insert ${ch}">${ch}</button>`).join("")}
      </div>
    `;
  }

  function bindAccentBars(scope) {
    scope.querySelectorAll(".accent-key").forEach((btn) => {
      btn.addEventListener("mousedown", (e) => e.preventDefault());
      btn.addEventListener("click", () => {
        const usable = (el) => el && el.isConnected && !el.disabled && !el.readOnly;
        if (!usable(lastFocusedInput) || !scope.contains(lastFocusedInput)) {
          const inputs = [...scope.querySelectorAll('input[type="text"]')].filter(usable);
          lastFocusedInput = inputs.find((el) => !el.value) || inputs[0] || null;
        }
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
            <button class="btn btn-sm btn-soft pl-blind ${blind ? "playing" : ""}" type="button" aria-pressed="${blind}">👁 ${blind ? "Blind: ON" : "Blind Listening"}</button>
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
                    <button type="button" class="p-row-text" aria-expanded="${isOpen}" title="Click to toggle pronunciation &amp; grammar notes">
                      <span class="p-fr ${blind ? "blind-hidden" : ""}" lang="fr">${c.french_html}</span>
                      <span class="p-en">${esc(c.english)} <span style="color:var(--ink-faint); font-size:12px;">· ${esc(c.register)}</span></span>
                    </button>
                    <div class="p-row-actions">
                      <button class="btn btn-icon btn-primary p-play" type="button" title="Play Natural speed" aria-label="Play: ${esc(c.french)}">▶</button>
                      <button class="btn btn-icon p-slow" type="button" title="Play 0.75× Slow" aria-label="Play slowly: ${esc(c.french)}">🐢</button>
                      <button class="btn btn-icon btn-soft p-shadow" type="button" title="Shadow Loop: Natural → 2.6s pause → Slow" aria-label="Shadow loop: ${esc(c.french)}">🔁</button>
                      <button class="btn btn-icon ${done ? "btn-sage" : "btn-soft"} p-master" type="button" title="Mark mastered" aria-label="Mastered: ${esc(c.french)}" aria-pressed="${done}">${done ? "✓" : "○"}</button>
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
          row.querySelector(".p-row-text").setAttribute("aria-expanded", String(row.classList.toggle("expanded")));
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
    let turn = 0;
    let isRetry = false;
    const retryQueue = []; // { i, due }

    function go(step) {
      stopAudio();
      revealed = false;
      isRetry = false;
      if (step < 0) {
        idx = (idx - 1 + items.length) % items.length;
        draw();
        return;
      }
      turn += 1;
      const due = retryQueue.findIndex((q) => q.due <= turn && q.i !== idx);
      if (due !== -1) {
        idx = retryQueue.splice(due, 1)[0].i;
        isRetry = true;
      } else {
        idx = (idx + 1) % items.length;
        const again = retryQueue.findIndex((q) => q.i === idx);
        if (again !== -1) {
          retryQueue.splice(again, 1);
          isRetry = true;
        }
      }
      draw();
    }

    function draw() {
      const item = items[idx];
      const done = state.masteredReflex.includes(item.id);
      container.innerHTML = `
        <div class="panel">
          <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
            <div style="display:flex; flex-wrap:wrap; gap:6px; align-items:center;">
              <span class="badge badge-blue">${esc(item.category)}</span>
              <span class="badge badge-soft">Prompt ${idx + 1} of ${items.length}</span>
              ${isRetry ? '<span class="badge badge-terracotta">🔄 Second try</span>' : ""}
              ${done ? '<span class="badge badge-sage">⚡ Nailed</span>' : ""}
            </div>
            <div style="display:flex; gap:6px;">
              <button class="btn btn-sm btn-soft sit-prev" type="button" aria-label="Previous prompt">←</button>
              <button class="btn btn-sm btn-soft sit-next" type="button" aria-label="Next prompt" data-key="next">→</button>
            </div>
          </div>

          <div style="font-family:var(--font-display); font-size:20px; font-weight:700; margin-bottom:6px;">
            « <span lang="fr">${esc(item.prompt_fr)}</span> »${item.prompt_cue ? ` <span class="badge badge-soft" style="vertical-align:middle; font-family:var(--font-sans);">${esc(item.prompt_cue)}</span>` : ""}
          </div>
          <div class="sit-en-cue" style="font-size:14px; color:var(--ink-muted); margin-bottom:12px; display:${showEn ? "block" : "none"};">
            English cue: ${esc(item.prompt_en)}
          </div>

          <div style="display:flex; flex-wrap:wrap; gap:8px;">
            <button class="btn btn-primary sit-play" type="button" data-key="play">▶ Hear Prompt &amp; Start 3.5s Timer</button>
            <button class="btn btn-soft sit-en" type="button" aria-expanded="${showEn}">${showEn ? "Hide" : "Show"} English</button>
            <button class="btn sit-reveal" type="button" data-key="reveal" aria-expanded="${revealed}">${revealed ? "Hide Reply" : "Reveal Model Reply"}</button>
          </div>

          <div class="timer-bar-wrap"><div class="timer-bar sit-bar"></div></div>
          <div class="sit-lbl" style="font-size:13px; color:var(--ink-muted); font-weight:600;">Listen to the prompt, then speak your French response aloud before revealing!</div>
          ${keyHint([["P", "play"], ["R", "reveal"], ["N", "next"]])}

          ${
            revealed
              ? `
            <div class="reveal-box">
              <div style="font-size:20px; font-weight:700; margin-bottom:8px;"><span lang="fr">« ${esc(item.ideal_fr)} »</span></div>
              <div style="display:flex; flex-wrap:wrap; gap:7px; margin-bottom:10px;">
                <button class="btn btn-sm btn-primary sit-m-norm" type="button" data-key="play2">▶ Natural</button>
                <button class="btn btn-sm sit-m-slow" type="button">🐢 Slow</button>
                <button class="btn btn-sm btn-soft sit-m-shad" type="button">🔁 Shadow</button>
              </div>
              <div style="font-size:13.5px; color:var(--ink-muted); margin-bottom:6px;"><strong>Also natural:</strong> <span lang="fr">${item.alternatives.map(esc).join(" · ")}</span></div>
              <div style="font-size:13.5px; color:var(--ink-muted);">${esc(item.tip)}</div>
              <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px;">
                <button class="btn btn-sm btn-sage sit-ok" type="button">⚡ Got It Instantly → Next</button>
                <button class="btn btn-sm btn-soft sit-retry" type="button">🔄 Practice Again Soon → Next</button>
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
      container.querySelector(".sit-en").addEventListener("click", (e) => {
        showEn = !showEn;
        container.querySelector(".sit-en-cue").style.display = showEn ? "block" : "none";
        e.currentTarget.textContent = `${showEn ? "Hide" : "Show"} English`;
        e.currentTarget.setAttribute("aria-expanded", String(showEn));
      });
      container.querySelector(".sit-reveal").addEventListener("click", () => {
        revealed = !revealed;
        if (revealed) stopReflexTimer();
        redrawKeepingTimer(container, draw);
      });
      container.querySelector(".sit-prev").addEventListener("click", () => go(-1));
      container.querySelector(".sit-next").addEventListener("click", () => go(1));

      if (revealed) {
        container.querySelector(".sit-m-norm").addEventListener("click", (e) => playAudio(item.idealAudio, e.currentTarget));
        container.querySelector(".sit-m-slow").addEventListener("click", (e) => playAudio(item.idealAudioSlow, e.currentTarget));
        container.querySelector(".sit-m-shad").addEventListener("click", (e) => shadowLoop(item.idealAudio, item.idealAudioSlow, e.currentTarget));
        container.querySelector(".sit-ok").addEventListener("click", () => {
          if (!state.masteredReflex.includes(item.id)) state.masteredReflex.push(item.id);
          state.missed = state.missed.filter((k) => k !== `sit:${item.id}`);
          for (let q = retryQueue.length - 1; q >= 0; q -= 1) if (retryQueue[q].i === idx) retryQueue.splice(q, 1);
          saveState();
          go(1);
        });
        container.querySelector(".sit-retry").addEventListener("click", () => {
          state.masteredReflex = state.masteredReflex.filter((x) => x !== item.id);
          if (!state.missed.includes(`sit:${item.id}`)) state.missed.push(`sit:${item.id}`);
          saveState();
          if (!retryQueue.some((q) => q.i === idx)) retryQueue.push({ i: idx, due: turn + 3 });
          go(1);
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
          <span class="badge badge-soft ex-score" role="status">Not checked</span>
        </div>
        <div style="font-size:13.5px; color:var(--ink-muted); margin-bottom:12px;">${esc(ex.instructions)} <span class="first-try-note">Only your first answer to each item counts.</span></div>
        ${accentBarHtml()}
        ${ex.items
          .map((item, idx) => {
            const tokens = useTiles ? item.prompt.split("/").map((t) => t.trim()) : [];
            return `
              <div class="quiz-row" data-idx="${idx}">
                <div class="quiz-prompt">
                  ${idx + 1}. <span lang="fr" id="exp_${exKey}_${idx}">${esc(item.prompt)}</span>
                  ${
                    useTiles
                      ? `<div class="tile-pool">${tokens
                          .map((tok) => `<button type="button" class="word-tile" lang="fr" data-tok="${esc(tok)}">${esc(tok)}</button>`)
                          .join("")}</div>`
                      : ""
                  }
                </div>
                <input class="text-input quiz-input" id="ex_${exKey}_${idx}" name="ex_${exKey}_${idx}" type="text" lang="fr" aria-label="Answer ${idx + 1}: ${esc(item.prompt)}" placeholder="Type French answer..." autocomplete="off" autocapitalize="off" spellcheck="false" />
                ${useTiles ? `<button class="btn btn-sm btn-soft quiz-row-clear" type="button" title="Clear this row" aria-label="Clear answer ${idx + 1}">⌫</button>` : ""}
                <button class="btn btn-sm btn-soft quiz-audio" data-src="${esc(item.audio || item.direct_audio || "")}" type="button" title="Hear exact sentence (Natural)" aria-label="Hear sentence ${idx + 1}">▶</button>
                ${item.audioSlow ? `<button class="btn btn-sm btn-soft quiz-audio" data-src="${esc(item.audioSlow)}" type="button" title="Hear exact sentence (0.75× Slow)" aria-label="Hear sentence ${idx + 1} slowly">🐢</button>` : ""}
                <div class="quiz-feedback" aria-live="polite"></div>
              </div>
            `;
          })
          .join("")}
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px;">
          <button class="btn btn-sm btn-primary ex-check" type="button">✓ Check Answers</button>
          <button class="btn btn-sm btn-soft ex-reveal" type="button">👁 Show Solution</button>
          <button class="btn btn-sm btn-soft ex-reset" type="button">↺ Reset</button>
        </div>
      </div>
    `;

    bindAccentBars(container);
    const scoreBadge = container.querySelector(".ex-score");
    const rows = [...container.querySelectorAll(".quiz-row")];
    let firstTry = []; // per row: true / false once locked

    function showScore() {
      const locked = firstTry.filter((v) => v !== undefined).length;
      const okCount = firstTry.filter(Boolean).length;
      if (!locked) {
        scoreBadge.textContent = "Not checked";
        scoreBadge.className = "badge badge-soft ex-score";
        return;
      }
      const left = ex.items.length - locked;
      scoreBadge.textContent = `Score: ${okCount} / ${ex.items.length}${left ? ` · ${left} left` : ""}`;
      scoreBadge.className = `badge ex-score ${okCount === ex.items.length ? "badge-sage" : "badge-blue"}`;
    }

    function lock(idx, ok) {
      if (firstTry[idx] !== undefined) return;
      firstTry[idx] = ok;
      recordResult(`ex:${exKey}:${idx}`, ok);
    }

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
          if (firstTry[Number(row.dataset.idx)] === undefined) row.querySelector(".quiz-feedback").innerHTML = "";
          inp.focus();
        });
      });
    }

    container.querySelectorAll(".quiz-audio").forEach((b) => {
      b.addEventListener("click", () => {
        if (b.dataset.src) playAudio(b.dataset.src, b);
      });
    });

    rows.forEach((row, idx) => {
      row.querySelector("input").addEventListener("keydown", (e) => {
        if (e.key !== "Enter" || e.isComposing) return;
        e.preventDefault();
        const next = rows[idx + 1];
        if (next) next.querySelector("input").focus();
        else container.querySelector(".ex-check").focus();
      });
    });

    container.querySelector(".ex-check").addEventListener("click", () => {
      rows.forEach((row, idx) => {
        const item = ex.items[idx];
        const raw = row.querySelector("input").value;
        const val = normFr(raw);
        const fbEl = row.querySelector(".quiz-feedback");
        if (!val) {
          row.classList.remove("is-correct", "is-wrong");
          if (firstTry[idx] === undefined) fbEl.textContent = "Not answered yet.";
          return;
        }
        const ok = item.answer.map(normFr).includes(val);
        const accentNear = !ok && item.answer.map(stripAccents).includes(stripAccents(raw));
        const retry = firstTry[idx] === false && ok;
        lock(idx, ok);
        row.classList.toggle("is-correct", ok);
        row.classList.toggle("is-wrong", !ok);
        const full = `« <span lang="fr">${esc(item.full)}</span> » — ${esc(item.explain)}`;
        fbEl.innerHTML = ok
          ? `<strong style="color:var(--sage);">✓ Correct${retry ? " on retry (not scored)" : ""}!</strong> ${full}`
          : accentNear
          ? `<strong style="color:var(--amber);">⚠ Almost — check the French accent!</strong> Exact spelling: <code lang="fr">${esc(item.answer[0])}</code> → ${full}`
          : `<strong style="color:var(--terracotta);">✗ Expected:</strong> <code lang="fr">${esc(item.answer[0])}</code> → ${full}`;
      });
      showScore();
    });

    container.querySelector(".ex-reveal").addEventListener("click", () => {
      rows.forEach((row, idx) => {
        const item = ex.items[idx];
        lock(idx, false);
        row.querySelector("input").value = item.answer[0];
        row.querySelectorAll(".word-tile").forEach((t) => t.classList.remove("used"));
        row.classList.remove("is-wrong");
        row.classList.add("is-correct");
        row.querySelector(".quiz-feedback").innerHTML = `« <span lang="fr">${esc(item.full)}</span> » — ${esc(item.explain)}`;
      });
      showScore();
    });

    container.querySelector(".ex-reset").addEventListener("click", () => {
      stopAudio();
      firstTry = [];
      rows.forEach((row) => {
        row.querySelector("input").value = "";
        row.querySelectorAll(".word-tile").forEach((t) => t.classList.remove("used"));
        row.classList.remove("is-correct", "is-wrong");
        row.querySelector(".quiz-feedback").innerHTML = "";
      });
      showScore();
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
          <button class="btn btn-soft ps-en-btn" type="button" aria-expanded="false">Show / Hide English</button>
        </div>
        <div class="passage-quote ps-box" lang="fr"></div>
        <div class="ps-en" style="display:none; font-size:14px; color:var(--ink-muted); margin-top:6px;">${esc(passage.english)}</div>
        <div class="ps-cue" aria-live="polite" style="font-size:13.5px; color:var(--accent); font-weight:600; margin-top:8px;">Click any sentence above to play it alone and inspect its IPA &amp; liaison cue.</div>
      </div>
    `;

    const quoteBox = container.querySelector(".ps-box");
    const enBox = container.querySelector(".ps-en");
    const cueBox = container.querySelector(".ps-cue");

    quoteBox.innerHTML =
      "« " +
      passage.sentences
        .map((cid) => `<button type="button" class="passage-sent" data-cid="${cid}">${esc(cardsById[cid].french)}</button>`)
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
    container.querySelector(".ps-en-btn").addEventListener("click", (e) => {
      enBox.style.display = enBox.style.display === "none" ? "block" : "none";
      e.currentTarget.setAttribute("aria-expanded", String(enBox.style.display === "block"));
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
                     return `<button type="button" class="day-pill rp-pick ${s.id === activeId ? "active" : ""} ${done ? "done" : ""}" data-rpid="${s.id}" aria-pressed="${s.id === activeId}">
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
              <button class="btn btn-sm btn-soft rp-imm ${immersion ? "playing" : ""}" type="button" aria-pressed="${immersion}">🎧 Hide Text: ${immersion ? "ON" : "OFF"}</button>
              <button class="btn btn-sm btn-soft rp-reset" type="button">↺ Restart</button>
            </div>
          </div>

          ${finished ? "" : keyHint([["P", "play"], ["R", "model reply"], ["N", "next turn"]])}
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
                      <button class="btn btn-sm btn-primary rp-audio" data-src="${t.partnerAudio}" type="button" ${isCurr ? 'data-key="play"' : ""}>▶ Hear Partner</button>
                      <button class="btn btn-sm rp-audio" data-src="${t.partnerAudioSlow}" type="button">🐢 Slow</button>
                      ${
                        immersion
                          ? `<button class="btn btn-sm btn-soft rp-t-text" data-i="${i}" type="button">${showPartner ? "Hide" : "Reveal"} Transcript</button>`
                          : ""
                      }
                    </div>
                    ${
                      showPartner
                        ? `<div lang="fr" style="font-size:16.5px; font-weight:700;">« ${esc(t.partner_fr)} »</div>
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
                             <div lang="fr" style="font-size:15.5px; font-weight:700;">« ${esc(t.sample_fr)} »</div>
                             <div class="p-ipa" style="margin-top:2px;">${esc(t.sample_ipa)}</div>
                             <div style="display:flex; flex-wrap:wrap; gap:6px; margin-top:6px;">
                               <button class="btn btn-sm btn-soft rp-audio" data-src="${t.sampleAudio}" type="button">▶ Reference Model</button>
                               ${t.sampleAudioSlow ? `<button class="btn btn-sm btn-soft rp-audio" data-src="${t.sampleAudioSlow}" type="button">🐢 Slow</button>` : ""}
                             </div>
                           </div>`
                        : ""
                    }
                    <div style="display:flex; flex-wrap:wrap; gap:7px;">
                      <button class="btn btn-sm btn-soft rp-t-sample" data-i="${i}" type="button" aria-expanded="${ts.showSample}" ${isCurr ? 'data-key="reveal"' : ""}>${ts.showSample ? "Hide" : "Show"} Model Reply</button>
                      ${
                        isCurr
                          ? `<button class="btn btn-sm btn-sage rp-next" type="button" data-key="next">${i === rp.turns.length - 1 ? "✓ Finish Dialogue" : "I Said It Aloud → Next Turn"}</button>`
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
          <button class="btn ${done ? "btn-sage" : "btn-soft"} btn-ch-done" data-ch="${chId}" type="button" aria-pressed="${done}">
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
        doneBtn.setAttribute("aria-pressed", String(isNow));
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
    let picks = {};
    const tfKey = Object.keys(DATA).find((k) => DATA[k] && DATA[k].questions === qs) || "tf";

    function draw() {
      const answeredCount = Object.keys(picks).length;
      const rightCount = qs.filter((q, i) => picks[i] === q.answer).length;
      box.innerHTML = `
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
          <strong style="font-size:15.5px;">${esc(title)}</strong>
          <div style="display:flex; gap:6px; align-items:center;">
          <span role="status" class="tf-score badge ${answeredCount === qs.length && rightCount === qs.length ? "badge-sage" : "badge-soft"}">
            ${answeredCount ? `${rightCount} / ${qs.length} correct` : "Pick True or False"}
          </span>
          <button type="button" class="btn btn-sm btn-soft tf-reset" ${answeredCount ? "" : "disabled"}>↺ Reset</button>
          </div>
        </div>
        ${qs
          .map((q, i) => {
            const p = picks[i];
            const has = p !== undefined;
            const ok = p === q.answer;
            return `
              <div class="quiz-row ${has ? (ok ? "is-correct" : "is-wrong") : ""}">
                <div class="quiz-prompt">${i + 1}. ${esc(q.stmt)}</div>
                <div class="tf-group" role="group" aria-label="Statement ${i + 1}">
                  <button type="button" class="btn btn-sm ${p === true ? "btn-primary" : "btn-soft"} tf-btn" data-i="${i}" data-v="true" aria-pressed="${p === true}" ${has ? "disabled" : ""}>True (Vrai)</button>
                  <button type="button" class="btn btn-sm ${p === false ? "btn-primary" : "btn-soft"} tf-btn" data-i="${i}" data-v="false" aria-pressed="${p === false}" ${has ? "disabled" : ""}>False (Faux)</button>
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
          const i = Number(b.dataset.i);
          if (picks[i] !== undefined) return;
          picks[i] = b.dataset.v === "true";
          recordResult(`tf:${tfKey}:${i}`, picks[i] === qs[i].answer);
          draw();
        });
      });
      box.querySelector(".tf-reset").addEventListener("click", () => {
        picks = {};
        draw();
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
            <strong lang="fr">▶ ${esc(pt.a.text)}</strong>
            <span>${esc(pt.a.ipa)} · ${esc(pt.a.cue)}</span>
          </button>
          <button type="button" class="trap-btn" data-src="${pt.b.audio}">
            <strong lang="fr">▶ ${esc(pt.b.text)}</strong>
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

  function earChoices(items, target) {
    const others = items.filter((x) => x.id !== target.id && x.display !== target.display);
    const sameMode = others.filter((x) => x.mode === target.mode);
    const distractors = shuffle(sameMode.length >= 3 ? sameMode : others).slice(0, 3);
    return shuffle([target, ...distractors]);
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
      stopAudio();
      const p = pool();
      let target = p[Math.floor(Math.random() * p.length)];
      if (curr && p.length > 1 && target.id === curr.id) {
        target = p[(p.indexOf(target) + 1) % p.length];
      }
      curr = target;
      choices = earChoices(items, target);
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
      recordResult(`ear:${curr.id}`, id === curr.id);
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
            ${modes.map((m) => `<button type="button" class="day-pill ear-mode ${modeFilter === m ? "active" : ""}" data-m="${esc(m)}" aria-pressed="${modeFilter === m}">${m === "ALL" ? esc(cfg.allLabel) : esc(cfg.modeLabel ? cfg.modeLabel(m, items.filter((x) => x.mode === m).length) : m)}</button>`).join("")}
          </div>
          <div style="display:flex; gap:6px;">
            <span class="badge badge-sage">🔥 ${streak}</span>
            <span class="badge badge-soft">${ok}/${total} (${acc}%)</span>
          </div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
          <button class="btn btn-primary ear-play" type="button" data-key="play">${esc(cfg.playLabel || "🔊 Play Mystery Clip")}</button>
          <button class="btn ear-slow" type="button">🐢 Slow (0.75×)</button>
          <button class="btn btn-soft ear-next" type="button" data-key="next">${esc(cfg.nextLabel || "Next Clip →")}</button>
        </div>
        ${keyHint([["P", "play"], ["1–4", "choose"], ["N", "next"]])}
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
        <div aria-live="polite">${fb}</div>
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
                <button type="button" class="btn btn-sm btn-soft ear-row-btn" data-src="${se.audio}">▶ <span lang="fr">${esc(se.french)}</span></button><br/>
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
                  <strong lang="fr" style="font-size:15.5px;">« ${esc(c.french)} »</strong>
                  <div style="font-size:13px; color:var(--ink-muted); margin-top:2px;">${esc(c.english)} · <code>${esc(c.ipa)}</code></div>
                </div>
                <div style="display:flex; gap:5px; flex-shrink:0;">
                  <button type="button" class="btn btn-sm btn-primary dlg-audio" data-src="${c.audioNormal}" aria-label="Play: ${esc(c.french)}">▶</button>
                  <button type="button" class="btn btn-sm dlg-audio" data-src="${c.audioSlow}" aria-label="Play slowly: ${esc(c.french)}">🐢</button>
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
    let tried = false;
    let fb = "";

    function pool() {
      return activeGroup === "All" ? DATA.grammarDrills : DATA.grammarDrills.filter((d) => d.group === activeGroup);
    }

    function nextItem(focus = true) {
      if (curr) stopAudio();
      const p = pool();
      let pick = p[Math.floor(Math.random() * p.length)];
      if (curr && p.length > 1 && pick.id === curr.id) {
        pick = p[(p.indexOf(pick) + 1) % p.length];
      }
      curr = pick;
      solved = false;
      tried = false;
      fb = "";
      draw();
      if (focus) container.querySelector(".grd-inp")?.focus();
    }

    function draw() {
      if (!curr) return nextItem(false);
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
            ${groups.map((g) => `<button type="button" class="day-pill grd-grp ${activeGroup === g ? "active" : ""}" data-g="${esc(g)}" aria-pressed="${activeGroup === g}">${esc(g)}</button>`).join("")}
          </div>
          ${accentBarHtml()}
          <div style="font-size:19px; font-weight:750; margin-bottom:10px;">
            <span class="badge badge-blue" style="margin-right:6px; vertical-align:middle;">${esc(curr.group)}</span>
            <span lang="fr" id="grdPrompt">${esc(curr.prompt)}</span>
          </div>
          <form class="grd-form" style="display:flex; flex-wrap:wrap; gap:8px;">
            <input class="text-input grd-inp" id="grdInput" name="grdInput" type="text" lang="fr" aria-describedby="grdPrompt" aria-label="Missing French word(s)" placeholder="Type missing French word(s)..." autocomplete="off" autocapitalize="off" spellcheck="false" style="width:240px; max-width:100%; font-weight:600;" />
            <button class="btn btn-sm btn-primary" type="submit">${solved ? "Next →" : "Check"}</button>
            <button class="btn btn-sm btn-soft grd-skip" type="button">Reveal</button>
            ${solved ? `<button class="btn btn-sm btn-soft grd-audio" type="button">▶ Hear « ${esc(curr.full)} »</button>` : ""}
          </form>
          <div aria-live="polite">${fb}</div>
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
        if (!u) return;
        const ok = curr.answer.map(normFr).includes(u);
        if (!tried) recordResult(`grd:${curr.id}`, ok);
        tried = true;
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
        if (!tried) recordResult(`grd:${curr.id}`, false);
        tried = true;
        streak = 0;
        solved = true;
        fb = `<div class="callout info" style="margin-top:10px;">Answer: <strong>${esc(curr.answer[0])}</strong> → « ${esc(curr.full)} » — ${esc(curr.explain)}</div>`;
        playAudio(curr.audio, null);
        draw();
        container.querySelector(".grd-inp")?.focus();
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
    const newOrder = () => DATA.mockTest.map((q) => shuffle(q.options.map((_, i) => i)));
    let order = newOrder();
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
            ${score < total ? '<button class="btn btn-soft mk-review" type="button">Review missed items</button>' : ""}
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
        box.querySelector(".mk-review")?.addEventListener("click", () => navigate("review"));
        box.querySelector(".mk-restart").addEventListener("click", () => {
          order = newOrder();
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
        ${q.audio_id ? `<div style="margin-bottom:10px;"><button class="btn btn-sm btn-primary mk-audio" type="button" data-key="play">🔊 Play Audio Clip</button></div>` : ""}
        ${keyHint([...(q.audio_id ? [["P", "play"]] : []), ["1–" + q.options.length, "choose"], ["N", "next"]])}
        <div class="mc-options">
          ${order[idx]
            .map((oi) => {
              const opt = q.options[oi];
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
            ? `<div class="reveal-box" role="status">
                 <strong style="color:${chosen === q.correct ? "var(--sage)" : "var(--terracotta)"};">${chosen === q.correct ? "✓ Correct!" : "✗ Not quite"}</strong>
                 <div style="font-size:13.5px; color:var(--ink-muted); margin-top:3px;">${esc(q.explain)}</div>
                 <button class="btn btn-sm btn-primary mk-next" style="margin-top:10px;" type="button" data-key="next">${idx === total - 1 ? "See Score →" : "Next Question →"}</button>
               </div>`
            : ""
        }
      `;

      if (q.audio_id) {
        box.querySelector(".mk-audio").addEventListener("click", (e) => playAudio(`audio/${q.audio_id}.mp3`, e.currentTarget));
      }
      box.querySelectorAll(".mk-opt").forEach((b) =>
        b.addEventListener("click", () => {
          if (chosen !== null) return;
          const oi = Number(b.dataset.oi);
          chosen = oi;
          const ok = oi === q.correct;
          recordResult(`mock:${idx}`, ok);
          if (ok) score += 1;
          hist.push({ q: q.q, ok, correctText: q.options[q.correct], explain: q.explain });
          draw();
        })
      );
      const nxt = box.querySelector(".mk-next");
      if (nxt) {
        nxt.addEventListener("click", () => {
          stopAudio();
          idx += 1;
          chosen = null;
          draw();
        });
      }
    }

    draw();
  }

  function keyHint(keys) {
    return `<div class="key-hint" aria-hidden="true">${keys.map(([k, l]) => `<span><kbd>${k}</kbd> ${l}</span>`).join("")}</div>`;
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
    recordResult, shuffle, redrawKeepingTimer, stopReflexTimer, keyHint,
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

      ${reviewQueue().length ? `<div class="callout review-callout"><span><strong>${reviewQueue().length} missed item${reviewQueue().length === 1 ? "" : "s"}</strong> waiting for review.</span> <button class="btn btn-sm btn-primary btn-go" data-view="review" type="button">Review missed →</button></div>` : ""}

      <div class="day-strip">
        ${DAYS.map((x) => {
          const done = state.completedDays.includes(x.day);
          return `<button type="button" class="day-pill ${x.day === state.activeDay ? "active" : ""} ${done ? "done" : ""}" data-day="${x.day}" aria-pressed="${x.day === state.activeDay}">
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
    let q = pendingSearch;
    pendingSearch = "";
    let cat = "ALL";

    root.innerHTML = `
      <div class="chapter-eyebrow">${config.index?.eyebrow || `Quick Reference · Companion to ${esc(LABEL)} Anki Deck`}</div>
      <h2 class="chapter-title">All ${TOTAL_CARDS} ${esc(LABEL)} Phrases</h2>
      <p class="chapter-lead">${config.index?.lead || `Search or filter across every sentence in ${esc(LABEL)} without leaving your linear study flow.`}</p>

      <div style="display:flex; flex-wrap:wrap; gap:8px; margin:18px 0 14px;">
        <input id="idxSearch" name="idxSearch" class="text-input" type="search" aria-label="Search phrases" placeholder="Search French, English, IPA, or note..." style="flex:1 1 240px;" />
        <select id="idxCat" name="idxCat" class="select-input" aria-label="Filter by module">
          <option value="ALL">All ${DATA.categories.length} Modules (${TOTAL_CARDS})</option>
          ${DATA.categories.map((c) => `<option value="${c.key}">${esc(c.title)}</option>`).join("")}
        </select>
      </div>
      <div id="idxList"></div>
    `;

    const listEl = document.getElementById("idxList");
    const searchEl = document.getElementById("idxSearch");
    const catEl = document.getElementById("idxCat");

    searchEl.value = q;
    const haystack = new Map(DATA.cards.map((c) => [c.id, C.fold(`${c.french} ${c.english} ${c.ipa} ${c.sound_cue} ${c.grammar_note}`)]));

    function update() {
      const nq = C.fold(q);
      const filtered = DATA.cards.filter((c) => (cat === "ALL" || c.cat_key === cat) && C.matches(haystack.get(c.id), nq));
      if (nq) filtered.sort((a, b) => C.fold(b.french).includes(nq) - C.fold(a.french).includes(nq));
      if (!filtered.length) {
        listEl.innerHTML = `<div class="panel" role="status" style="color:var(--ink-muted);">No phrases match this search.</div>`;
        return;
      }
      mountPhraseList(listEl, filtered, { title: `Matching Sentences (${filtered.length})`, defaultExpanded: filtered.length === 1 && Boolean(nq) });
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
  // REVIEW MISSED QUEUE
  // =========================================================================
  function resolveMissed(key) {
    if (typeof key !== "string") return null;
    const cut = key.indexOf(":");
    const kind = key.slice(0, cut);
    const id = key.slice(cut + 1);
    const typed = (label, it) => ({
      label, type: "type", prompt: it.prompt, answer: it.answer, full: it.full,
      explain: it.explain, audio: it.audio || it.direct_audio, slow: it.audioSlow,
    });
    const choice = (label, o) => ({ label, type: "choice", ...o });

    if (kind === "ex") {
      const [exKey, i] = id.split(":");
      const ex = DATA.exercises && DATA.exercises[exKey];
      const it = ex && ex.items[Number(i)];
      return it ? typed(ex.title, it) : null;
    }
    if (kind === "grd") {
      const it = (DATA.grammarDrills || []).find((d) => d.id === id);
      return it ? typed(`Grammar · ${it.group}`, it) : null;
    }
    if (kind === "conj") {
      const [verb, subj] = id.split("|");
      const v = DATA.verbDrills && DATA.verbDrills[verb];
      const form = v && v.forms[subj];
      return form ? typed("Conjugation", { prompt: `${subj} + ${verb}`, answer: [form], full: `${subj} ${form}`, explain: v.meaning }) : null;
    }
    if (kind === "num") {
      const it = (DATA.numbers || []).find((n) => String(n.n) === id);
      return it
        ? { ...typed("Numbers", { prompt: "Which number do you hear?", answer: [String(it.n)], full: `${it.n} = ${it.word}`, explain: it.formula, audio: it.audio }), listen: true }
        : null;
    }
    if (kind === "mock") {
      const q = (DATA.mockTest || [])[Number(id)];
      return q
        ? choice("Mock test", { prompt: q.q, options: q.options, correct: q.correct, explain: q.explain, audio: q.audio_id ? `audio/${q.audio_id}.mp3` : "", listen: Boolean(q.audio_id), mixed: true })
        : null;
    }
    if (kind === "tf") {
      const [p, i] = id.split(":");
      const q = DATA[p] && DATA[p].questions && DATA[p].questions[Number(i)];
      return q
        ? choice("True or False", { prompt: q.stmt, options: ["True (Vrai)", "False (Faux)"], correct: q.answer ? 0 : 1, explain: q.evidence, audio: DATA[p].audioNormal, listen: true, fixed: true, mixed: true })
        : null;
    }
    if (kind === "ear") {
      for (const list of Object.values(DATA)) {
        const it = Array.isArray(list) && list.find((x) => x && x.id === id && x.display !== undefined && x.mode !== undefined);
        if (it) {
          const opts4 = earChoices(list, it);
          return choice("Listening", { prompt: "What do you hear?", options: opts4.map((x) => x.display), correct: opts4.indexOf(it), full: it.french, explain: it.cue, audio: it.audio, slow: it.audioSlow, listen: true, mixed: true });
        }
      }
      return null;
    }
    if (kind === "pair") {
      for (const pair of DATA.earPairs || []) {
        const it = [pair.sing, pair.plur].find((x) => x.id === id);
        if (it) return choice("Listening", { prompt: "Singular or plural?", options: [`Singular · ${pair.sing.text}`, `Plural · ${pair.plur.text}`], correct: it === pair.plur ? 1 : 0, full: it.text, explain: pair.cue, audio: it.audio, listen: true, fixed: true, mixed: true });
      }
      return null;
    }
    if (kind === "sit") {
      const it = (DATA.situations || []).find((x) => x.id === id);
      return it
        ? { label: "Speaking", type: "speak", prompt: it.prompt_fr, cue: it.prompt_en, full: it.ideal_fr, explain: it.tip, audio: it.promptAudio, answerAudio: it.idealAudio, slow: it.idealAudioSlow, listen: true }
        : null;
    }
    return null;
  }

  function reviewQueue() {
    return state.missed.filter((k) => resolveMissed(k));
  }

  function renderReview(root) {
    let queue = reviewQueue();
    let cleared = 0;
    let result = null; // { ok, picked, near }
    let item = null;
    let order = [];
    let current = null;

    root.innerHTML = `
      <div class="chapter-eyebrow">Spaced Practice · ${esc(LABEL)}</div>
      <h2 class="chapter-title">Review Missed</h2>
      <p class="chapter-lead">Items you missed in exercises, drills and the mock test wait here. Get one right to clear it; miss it and it comes back a few items later.</p>
      <div id="rvBox" style="margin-top:18px;"></div>
    `;
    const box = root.querySelector("#rvBox");

    function load() {
      stopAudio();
      queue = queue.filter((k) => state.missed.includes(k));
      current = queue[0] || null;
      item = current ? resolveMissed(current) : null;
      order = item && item.options ? item.options.map((_, i) => i) : [];
      if (item && !item.fixed) order = shuffle(order);
      result = null;
      draw();
    }

    function grade(ok, extra = {}) {
      if (result) return;
      result = { ok, ...extra };
      if (ok) {
        cleared += 1;
        recordResult(current, true);
        if (current.startsWith("sit:")) {
          const sid = current.slice(4);
          if (!state.masteredReflex.includes(sid)) {
            state.masteredReflex.push(sid);
            saveState();
          }
        }
      }
      draw();
      const target = box.querySelector(".rv-inp") || box.querySelector(".rv-next");
      if (target) target.focus({ preventScroll: true });
      const after = item.answerAudio || (!item.listen && item.audio);
      if (after && item.type !== "speak") playAudio(after, box.querySelector(".rv-after"));
    }

    function advance() {
      queue.shift();
      if (result && !result.ok) queue.splice(Math.min(3, queue.length), 0, current);
      else if (!result) queue.push(current);
      load();
      const target = box.querySelector(".rv-inp") || box.querySelector(".rv-play") || box.querySelector(".mc-btn") || box.querySelector(".btn");
      if (target) target.focus({ preventScroll: true });
    }

    function draw() {
      if (!item) {
        box.innerHTML = `
          <div class="panel" style="text-align:center;">
            <strong style="font-size:17px;">${cleared ? `🎉 All caught up — ${cleared} item${cleared === 1 ? "" : "s"} cleared.` : "Nothing to review right now."}</strong>
            <p style="color:var(--ink-muted); font-size:14px;">Missed answers and prompts marked “Practice Again Soon” will show up here.</p>
            <button class="btn btn-primary btn-go" data-view="plan" type="button">Back to Today's Plan</button>
          </div>`;
        bindChapterFooter(box);
        return;
      }
      const lang = item.mixed || item.listen && item.type === "type" ? "" : 'lang="fr"';
      const audioBtn = item.listen && item.audio
        ? `<div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
             <button class="btn btn-sm btn-primary rv-play" data-key="play" type="button">🔊 Play Audio</button>
             ${item.slow && item.type !== "speak" ? '<button class="btn btn-sm rv-slow" type="button">🐢 Slow</button>' : ""}
           </div>`
        : "";
      let body = "";
      if (item.type === "type") {
        body = `${item.listen ? "" : accentBarHtml()}
          <form class="rv-form" style="display:flex; flex-wrap:wrap; gap:8px;">
            <input class="text-input rv-inp" name="rvInput" type="text" lang="fr" aria-label="Your answer" aria-describedby="rvPrompt" placeholder="${item.listen ? "Type digits..." : "Type French answer..."}" autocomplete="off" autocapitalize="off" spellcheck="false" style="flex:1 1 220px; font-weight:600;" value="${esc(result ? result.raw || "" : "")}" ${result ? "readonly" : ""} />
            <button class="btn btn-sm btn-primary" type="submit">${result ? "Next →" : "Check"}</button>
            ${result ? "" : '<button class="btn btn-sm btn-soft rv-reveal" data-key="reveal" type="button">Reveal</button>'}
          </form>`;
      } else if (item.type === "choice") {
        body = `<div class="mc-options">${order
          .map((oi) => {
            const cls = !result ? "" : oi === item.correct ? "correct" : oi === result.picked ? "wrong" : "";
            return `<button type="button" class="mc-btn rv-opt ${cls}" data-oi="${oi}" ${result ? "disabled" : ""}>${esc(item.options[oi])}</button>`;
          })
          .join("")}</div>`;
      } else if (!result) {
        body = `<button class="btn btn-sm rv-reveal" data-key="reveal" type="button">Reveal Model Reply</button>`;
      } else if (result.pending) {
        body = `<div class="reveal-box">
            <div lang="fr" style="font-size:19px; font-weight:700;">« ${esc(item.full)} »</div>
            <div style="display:flex; gap:7px; flex-wrap:wrap; margin:8px 0;">
              <button class="btn btn-sm btn-primary rv-after" data-key="play2" type="button">▶ Natural</button>
              <button class="btn btn-sm rv-slow" type="button">🐢 Slow</button>
            </div>
            <div style="font-size:13.5px; color:var(--ink-muted);">${esc(item.explain)}</div>
            <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:12px;">
              <button class="btn btn-sm btn-sage rv-ok" type="button">⚡ Got It</button>
              <button class="btn btn-sm btn-soft rv-again" type="button">🔄 Again Soon</button>
            </div>
          </div>`;
      }
      const done = result && !result.pending;
      const expected = item.type === "type" ? `<code lang="fr">${esc(item.answer[0])}</code>` : item.type === "choice" ? `<strong>${esc(item.options[item.correct])}</strong>` : "";
      const after = !item.listen && item.audio;
      box.innerHTML = `
        <div class="panel">
          <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
            <span class="badge badge-blue">${esc(item.label)}</span>
            <span style="display:flex; gap:6px;">
              <span class="badge badge-sage">✓ ${cleared} cleared</span>
              <span class="badge badge-soft rv-left">${reviewQueue().length} left</span>
            </span>
          </div>
          <div id="rvPrompt" ${lang} style="font-family:var(--font-display); font-size:19px; font-weight:700; margin-bottom:10px;">${esc(item.prompt)}</div>
          ${item.cue ? `<div style="font-size:14px; color:var(--ink-muted); margin:-6px 0 10px;">${esc(item.cue)}</div>` : ""}
          ${audioBtn}
          ${body}
          <div aria-live="polite">${done ? `
            <div class="callout ${result.ok ? "sage" : "warn"}" style="margin-top:12px;">
              <strong>${result.ok ? "✓ Cleared!" : result.near ? "⚠ Check the accent:" : "✗ Coming back soon:"}</strong> ${expected}
              ${item.full ? `${expected ? "→" : ""} « <span lang="fr">${esc(item.full)}</span> »` : ""}
              <div style="font-size:13.5px; color:var(--ink-muted); margin-top:3px;">${esc(item.explain)}</div>
              <div style="display:flex; gap:8px; flex-wrap:wrap; margin-top:10px;">
                ${after ? '<button class="btn btn-sm btn-soft rv-after" data-key="play" type="button">▶ Hear it</button>' : ""}
                ${item.type === "type" ? "" : '<button class="btn btn-sm btn-primary rv-next" data-key="next" type="button">Next →</button>'}
              </div>
            </div>` : ""}</div>
          <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-top:14px;">
            ${keyHint([...(item.listen && item.audio ? [["P", "play"]] : []), ...(item.type === "choice" ? [["1–" + order.length, "choose"], ["N", "next"]] : item.type === "speak" ? [["R", "reveal"]] : [["Enter", "check / next"]])])}
            ${result ? "" : `<span style="display:flex; gap:6px; margin-left:auto;">
              ${queue.length > 1 ? '<button class="btn btn-sm btn-soft rv-skip" type="button">Skip</button>' : ""}
              <button class="btn btn-sm btn-soft rv-drop" type="button">Remove</button></span>`}
          </div>
        </div>`;

      bindAccentBars(box);
      const on = (sel, fn) => box.querySelector(sel)?.addEventListener("click", (e) => fn(e.currentTarget));
      on(".rv-play", (b) => playAudio(item.audio, b));
      on(".rv-slow", (b) => playAudio(item.slow, b));
      on(".rv-after", (b) => playAudio(item.answerAudio || item.audio, b));
      on(".rv-next", advance);
      on(".rv-skip", advance);
      on(".rv-drop", () => {
        recordResult(current, true);
        advance();
      });
      on(".rv-reveal", () => {
        if (item.type !== "speak") return grade(false);
        result = { pending: true };
        draw();
        box.querySelector(".rv-ok").focus({ preventScroll: true });
        playAudio(item.answerAudio, box.querySelector(".rv-after"));
      });
      on(".rv-ok", () => {
        result = null;
        grade(true);
        advance();
      });
      on(".rv-again", () => {
        result = { ok: false };
        advance();
      });
      box.querySelectorAll(".rv-opt").forEach((b) =>
        b.addEventListener("click", () => grade(Number(b.dataset.oi) === item.correct, { picked: Number(b.dataset.oi) }))
      );
      box.querySelector(".rv-form")?.addEventListener("submit", (e) => {
        e.preventDefault();
        if (result) return advance();
        const raw = box.querySelector(".rv-inp").value;
        if (!normFr(raw)) return;
        const ok = item.answer.map(normFr).includes(normFr(raw));
        grade(ok, { raw, near: !ok && item.answer.map(stripAccents).includes(stripAccents(raw)) });
      });
    }

    load();
  }

  // =========================================================================
  // Router & Sidebar Controls
  // =========================================================================
  const VIEWS = { plan: renderPlan, ...content.views, review: renderReview, index: renderIndex };
  const CHAPTER_COUNT = Object.keys(content.views).length;

  const sidebar = document.getElementById("sidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  const stageRoot = document.getElementById("stageRoot");
  const menuBtn = document.getElementById("btnMobileMenu");
  const narrow = window.matchMedia("(max-width: 860px)");
  let pendingSearch = "";
  let activeDrill = null;

  const planNav = document.getElementById("sbNavPlan");
  if (planNav && !document.querySelector('.sb-link[data-view="review"]')) {
    planNav.insertAdjacentHTML(
      "beforeend",
      `<button class="sb-link" data-view="review" type="button"><span class="sb-num">↻</span><span class="sb-label" id="sbReviewLabel">Review Missed</span></button>`
    );
  }
  document.querySelectorAll(".sb-num").forEach((n) => n.setAttribute("aria-hidden", "true"));
  stageRoot.setAttribute("tabindex", "-1");
  const skip = document.createElement("a");
  skip.className = "skip-link";
  skip.href = "#stageRoot";
  skip.textContent = "Skip to content";
  skip.addEventListener("click", (e) => {
    e.preventDefault();
    stageRoot.focus();
  });
  document.body.prepend(skip);

  function syncDrawer() {
    const open = sidebar.classList.contains("open");
    sidebar.inert = narrow.matches && !open;
    menuBtn.setAttribute("aria-expanded", String(open));
  }

  function closeMobileDrawer() {
    const hadFocus = narrow.matches && sidebar.contains(document.activeElement);
    sidebar.classList.remove("open");
    backdrop.classList.remove("open");
    syncDrawer();
    if (hadFocus) menuBtn.focus();
  }

  function updateSidebarProgress() {
    const done = state.completedChapters.filter((c) => content.views[c]).length;
    document.getElementById("sbProgressText").textContent = `${done} / ${CHAPTER_COUNT} chapters`;
    const bar = document.getElementById("sbProgressBar");
    bar.style.width = `${Math.round((done / CHAPTER_COUNT) * 100)}%`;
    const track = bar.parentElement;
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-label", "Course progress");
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", String(CHAPTER_COUNT));
    track.setAttribute("aria-valuenow", String(done));

    const rv = document.getElementById("sbReviewLabel");
    if (rv) {
      const n = reviewQueue().length;
      rv.textContent = n ? `Review Missed (${n})` : "Review Missed";
    }

    document.querySelectorAll(".sb-link").forEach((btn) => {
      const v = btn.dataset.view;
      btn.classList.toggle("active", v === state.activeView);
      if (v === state.activeView) btn.setAttribute("aria-current", "page");
      else btn.removeAttribute("aria-current");
      const isDone = state.completedChapters.includes(v);
      btn.classList.toggle("completed", isDone);
      if (v.startsWith("ch")) {
        btn.querySelector(".sb-num").textContent = isDone ? "✓" : v.replace("ch", "");
        btn.title = isDone ? "Completed" : "";
      }
    });
  }

  function navigate(view, { keepFocus = false } = {}) {
    if (!VIEWS[view]) view = "plan";
    stopAudio();
    activeDrill = null;
    lastFocusedInput = null;
    state.activeView = view;
    saveState();
    closeMobileDrawer();
    VIEWS[view](stageRoot);
    window.scrollTo({ top: 0, behavior: "instant" });
    if (!keepFocus) stageRoot.focus({ preventScroll: true });
  }

  // ---- Focus restoration after a component re-renders ----
  const GENERIC = new Set(["btn", "btn-sm", "btn-icon", "btn-primary", "btn-sage", "btn-soft", "playing", "active", "done", "correct", "wrong", "day-pill", "mc-btn"]);
  function controlKey(el) {
    if (el.id) return `#${el.id}`;
    const cls = [...el.classList].filter((c) => !GENERIC.has(c)).join(".");
    const data = Object.entries(el.dataset).filter(([k]) => k !== "key").map(([k, v]) => `${k}=${v}`).join("&");
    const row = el.closest("[data-cid]");
    return `${row ? row.dataset.cid : ""}|${cls}|${data}`;
  }

  function keepFocus(el) {
    if (!el || el === stageRoot || !stageRoot.contains(el)) return;
    const chain = [];
    for (let p = el.parentElement; p; p = p.parentElement) {
      chain.push(p);
      if (p === stageRoot) break;
    }
    const key = controlKey(el);
    const wasInput = el.tagName === "INPUT";
    // A timeout, because microtasks run between listeners of a real user event.
    setTimeout(() => {
      if (el.isConnected) return;
      const now = document.activeElement;
      if (now && now !== document.body && now !== stageRoot) return;
      const host = chain.find((p) => p.isConnected);
      if (!host) return;
      const controls = [...host.querySelectorAll("button:not(:disabled), input:not(:disabled), select")];
      let target = controls.find((c) => controlKey(c) === key);
      if (!target) target = controls.find((c) => c.dataset.key === "next" || c.matches(".mk-restart, .tf-btn"));
      if (!target) target = controls.find((c) => wasInput || c.tagName !== "INPUT");
      if (target) target.focus({ preventScroll: true });
    }, 0);
  }
  document.addEventListener("click", (e) => {
    const el = e.target.closest && e.target.closest("button, input, select");
    if (el) {
      markDrill(el);
      keepFocus(el);
    }
  }, true);
  document.addEventListener("submit", (e) => {
    markDrill(e.target);
    keepFocus(document.activeElement);
  }, true);

  // ---- Keyboard shortcuts ----
  function drillOf(el) {
    for (let p = el; p && p !== stageRoot; p = p.parentElement) {
      if (p.querySelector(":scope > .key-hint, :scope > div > .key-hint") && p.querySelector("[data-key], .mc-options")) return p;
    }
    return null;
  }
  function markDrill(el) {
    if (stageRoot.contains(el)) activeDrill = drillOf(el) || activeDrill;
  }
  document.addEventListener("focusin", (e) => markDrill(e.target));

  function visibleDrill() {
    const inView = (el) => {
      const r = el.getBoundingClientRect();
      return r.bottom > 0 && r.top < window.innerHeight;
    };
    if (activeDrill && activeDrill.isConnected && inView(activeDrill)) return activeDrill;
    const first = [...stageRoot.querySelectorAll(".key-hint")].find(inView);
    return first ? drillOf(first) : null;
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && sidebar.classList.contains("open")) {
      closeMobileDrawer();
      menuBtn.focus();
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey || e.repeat || e.isComposing) return;
    const t = e.target;
    if (t.closest && t.closest("input, textarea, select, [contenteditable]")) return;
    if (sidebar.classList.contains("open")) return;
    const k = e.key.toLowerCase();
    if (k === "/" ) {
      e.preventDefault();
      if (state.activeView !== "index") navigate("index");
      document.getElementById("idxSearch")?.focus();
      return;
    }
    const drill = visibleDrill();
    if (!drill) return;
    const find = (name) => drill.querySelector(`[data-key="${name}"]:not(:disabled)`);
    let btn = null;
    if (k === "p") btn = find("play2") || find("play");
    else if (k === "r") btn = find("reveal");
    else if (k === "n") btn = find("next");
    else if (/^[1-9]$/.test(k)) btn = drill.querySelectorAll(".mc-options .mc-btn:not(:disabled)")[Number(k) - 1];
    if (!btn) return;
    e.preventDefault();
    activeDrill = drill;
    btn.focus({ preventScroll: true });
    btn.click();
  });

  document.querySelectorAll(".sb-link").forEach((btn) => {
    btn.addEventListener("click", () => navigate(btn.dataset.view, { keepFocus: !narrow.matches }));
  });

  menuBtn.setAttribute("aria-controls", "sidebar");
  menuBtn.addEventListener("click", () => {
    if (sidebar.classList.contains("open")) return closeMobileDrawer();
    sidebar.classList.add("open");
    backdrop.classList.add("open");
    syncDrawer();
    (sidebar.querySelector(".sb-link.active") || sidebar.querySelector("a, button")).focus();
  });
  backdrop.addEventListener("click", closeMobileDrawer);
  narrow.addEventListener("change", () => {
    closeMobileDrawer();
    syncDrawer();
  });
  syncDrawer();

  const btnTheme = document.getElementById("btnThemeToggle");
  const btnMobileTheme = document.getElementById("btnMobileTheme");
  const btnSpeed = document.getElementById("btnSpeedToggle");

  function syncUtilButtons() {
    document.documentElement.setAttribute("data-theme", state.theme);
    const dark = state.theme === "dark";
    btnTheme.textContent = dark ? "☀️ Light" : "🌙 Dark";
    btnMobileTheme.textContent = dark ? "☀️" : "🌙";
    [btnTheme, btnMobileTheme].forEach((b) => b.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme"));
    const slow = state.defaultSpeed === "slow";
    btnSpeed.textContent = slow ? "🐢 0.75×" : "🔊 1.0×";
    btnSpeed.classList.toggle("active", slow);
    btnSpeed.setAttribute("aria-label", "Default to slow audio");
    btnSpeed.setAttribute("aria-pressed", String(slow));
  }

  function toggleTheme() {
    state.theme = state.theme === "dark" ? "light" : "dark";
    C.writeTheme(state.theme);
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

  // ---- Cross-tab sync ----
  let staleView = false;
  function refreshIfStale() {
    if (!staleView || document.hidden) return;
    staleView = false;
    // Re-render only views without in-progress quiz state.
    if (state.activeView === "plan" || state.activeView === "index") {
      const y = window.scrollY;
      stopAudio();
      if (state.activeView === "index") pendingSearch = document.getElementById("idxSearch")?.value || "";
      VIEWS[state.activeView](stageRoot);
      window.scrollTo({ top: y, behavior: "instant" });
    }
  }
  window.addEventListener("storage", (e) => {
    if (e.key !== null && e.key !== STORAGE_KEY && e.key !== C.THEME_KEY) return;
    const before = C.clone(state);
    adoptKeepingPlace(mergedWithStorage());
    syncUtilButtons();
    updateSidebarProgress();
    const strip = ({ theme, defaultSpeed, ...rest }) => rest;
    if (!C.same(strip(before), strip(state))) {
      staleView = true;
      if (document.hasFocus()) refreshIfStale();
    }
  });
  window.addEventListener("focus", refreshIfStale);
  document.addEventListener("visibilitychange", refreshIfStale);

  // Boot!
  const sbAll = document.getElementById("sbAllPhrasesLabel");
  if (sbAll) sbAll.textContent = `All ${TOTAL_CARDS} Phrases`;
  syncUtilButtons();
  C.probeStorage();
  const params = new URLSearchParams(window.location.search);
  let startView = state.activeView || "plan";
  if (params.has("q") || params.has("view")) {
    pendingSearch = params.get("q") || "";
    startView = params.get("view") || "index";
    try {
      history.replaceState(null, "", window.location.pathname + window.location.hash);
    } catch {
      // file:// in some browsers
    }
  }
  navigate(startView, { keepFocus: true });
  }

  window.FrenchWorkbook = { start };
})();
