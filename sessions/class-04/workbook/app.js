/* ==========================================================================
   Class 4 French Guided Workbook — Linear Chapter Engine
   (Cours de français 4 — 25 Slides: Class 3 Recall, Food/Drinks/Tastes,
    Shopping/Quantities/Prices, Restaurant Ordering & Bœuf Bourguignon,
    Partitives & Il y a, Prendre/Boire/Politeness & French Dining Culture)
   ========================================================================== */

(function () {
  "use strict";

  const DATA = window.CLASS_04_DATA;
  if (!DATA) {
    document.body.innerHTML =
      "<div style='padding:40px;font-family:sans-serif;'><h2>Missing data.js</h2><p>Run <code>uv run --with edge-tts --with genanki python3 scripts/build_class_04.py</code> first.</p></div>";
    return;
  }

  const STORAGE_KEY = "french_class04_guided_v1";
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
    meals: {
      bfFood: "du pain avec du beurre",
      bfDrink: "du café",
      bfExtra: "des œufs",
      lnMain: "du poulet",
      lnSide: "des légumes",
      lnDrink: "de l'eau plate",
      avoid: "de sucre",
      tastePref: "salé",
    },
    order: {
      party: "deux",
      starter: "une salade verte",
      main: "le bœuf bourguignon",
      side: "un peu de pain",
      drink: "une carafe d'eau et un verre de vin rouge",
      dessert: "un gâteau au chocolat",
      opener: "Je vais prendre",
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
        meals: { ...DEFAULT_STATE.meals, ...(parsed.meals || {}) },
        order: { ...DEFAULT_STATE.order, ...(parsed.order || {}) },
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
        <span>Insert French character:</span>
        ${["é", "è", "ê", "û", "î", "ç", "à", "œ", "'"].map((ch) => `<button class="accent-key" data-accent="${ch}" type="button">${ch}</button>`).join("")}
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
  function mountExercise(container, exKey) {
    const ex = DATA.exercises[exKey];

    container.innerHTML = `
      <div class="panel" data-ex="${exKey}">
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:4px;">
          <strong style="font-size:16px;">${esc(ex.title)}</strong>
          <span class="badge badge-soft ex-score">Not checked</span>
        </div>
        <div style="font-size:13.5px; color:var(--ink-muted); margin-bottom:12px;">${esc(ex.instructions)}</div>
        ${accentBarHtml()}
        ${ex.items
          .map(
            (item, idx) => `
              <div class="quiz-row" data-idx="${idx}">
                <div class="quiz-prompt">${idx + 1}. ${esc(item.prompt)}</div>
                <input class="text-input quiz-input" id="ex_${exKey}_${idx}" name="ex_${exKey}_${idx}" type="text" placeholder="Type French answer..." autocomplete="off" />
                <button class="btn btn-sm btn-soft quiz-audio" data-src="${esc(item.audio || item.direct_audio || "")}" type="button" title="Hear exact sentence (Natural)">▶</button>
                ${item.audioSlow ? `<button class="btn btn-sm btn-soft quiz-audio" data-src="${esc(item.audioSlow)}" type="button" title="Hear exact sentence (0.75× Slow)">🐢</button>` : ""}
                <div class="quiz-feedback"></div>
              </div>
            `
          )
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
        row.classList.remove("is-wrong");
        row.classList.add("is-correct");
        row.querySelector(".quiz-feedback").innerHTML = `« ${esc(item.full)} » — ${esc(item.explain)}`;
      });
    });

    container.querySelector(".ex-reset").addEventListener("click", () => {
      container.querySelectorAll(".quiz-row").forEach((row) => {
        row.querySelector("input").value = "";
        row.classList.remove("is-correct", "is-wrong");
        row.querySelector(".quiz-feedback").innerHTML = "";
      });
      scoreBadge.textContent = "Not checked";
      scoreBadge.className = "badge badge-soft ex-score";
    });
  }

  // =========================================================================
  // Reusable Component 4: Read-Aloud Audio Passage Studio (Emma)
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
      title: "Day 1 — Class 3 Recall Lock-In & Core Food/Drink Vocab",
      goal: "Ace all 6 Class 3 recall exercises (Slides 2–7) including Emma's text, and master core foods/drinks + un œuf vs. des œufs.",
      chapter: "ch1",
      chapterLabel: "Open Chapter 1: Class 3 Recall → then Chapter 2",
      drill: "Complete Recall Ex. 1–4 + Emma True/False + Slide 7 oral prompts, then hit the Ch. 2 Pronunciation Trap Soundboard.",
      anki: `Keep Classes 1–3 reviews green + unlock Class04::01_Class3_Recall_Warmup + 02_Food_Drinks_Vocab (${catCount("01_Class3_Recall_Warmup", "02_Food_Drinks_Vocab")} new cards).`,
      duolingo: "Before every meal today, name each food & drink aloud with its gender ('le pain, la salade, les œufs')!",
    },
    {
      day: 2,
      title: "Day 2 — Meals, Hunger/Thirst & Your Breakfast/Lunch Script",
      goal: "Nail 'J'ai faim / J'ai soif', the 4 meals, flavor adjectives (sucré/salé/épicé/amer), and your personal Slide 10 answer.",
      chapter: "ch2",
      chapterLabel: "Open Chapter 2: Food, Drinks & Tastes",
      drill: `Shadow all ${catCount("02_Food_Drinks_Vocab", "03_Meals_Tastes_Hunger")} food/drink/meal sentences and craft your real answer to Slide 10's Activité in the Meal & Taste Builder.`,
      anki: `Review due cards + unlock 03_Meals_Tastes_Hunger + 04_Shopping_Quantities_Prices (${catCount("03_Meals_Tastes_Hunger", "04_Shopping_Quantities_Prices")} new cards).`,
      duolingo: "Say 'J'ai faim / J'ai soif' aloud whenever you grab a snack or glass of water today!",
    },
    {
      day: 3,
      title: "Day 3 — Shopping, Quantities ('toujours DE') & Market Prices",
      goal: "Lock in the 4 shops, quantity + 'de / d'' (NEVER 'des'!), and catch euro prices effortlessly by ear.",
      chapter: "ch3",
      chapterLabel: "Open Chapter 3: Shopping & Quantities",
      drill: "Hit 90%+ on the Interactive Quantity & Price Ear Trainer and clear all 3 Shopping reflexes under 3.5s.",
      anki: `Review due cards + unlock 05_Ordering_Restaurant_Roleplay + 06_Partitive_Articles_Negation (${catCount("05_Ordering_Restaurant_Roleplay", "06_Partitive_Articles_Negation")} new cards).`,
      duolingo: "Practice converting items on your real grocery list into French quantities ('un kilo de…, une bouteille d'…')!",
    },
    {
      day: 4,
      title: "Day 4 — Ordering at a French Restaurant & Bœuf Bourguignon",
      goal: "Understand every waiter cue on Slide 13, master Slide 14's full bistro dialogue, and describe bœuf bourguignon aloud.",
      chapter: "ch4",
      chapterLabel: "Open Chapter 4: Restaurant & Role-Play",
      drill: "Shadow all 7 lines of Slide 14's Restaurant Studio and build 2 complete bistro orders in the Order Builder.",
      anki: `Review due cards + unlock 07_Verb_Prendre_Family + 08_Verb_Boire_Politeness (${catCount("07_Verb_Prendre_Family", "08_Verb_Boire_Politeness")} new cards).`,
      duolingo: "Record a 60s voice memo ordering drinks, a main course, and l'addition at a French bistro!",
    },
    {
      day: 5,
      title: "Day 5 — Partitives, Il y a, Prendre, Boire & Politeness",
      goal: "Automate du/de la/de l'/des → pas de, invariable Il y a, prendre (ils prennent), boire (nous buvons / ils boivent), and je voudrais.",
      chapter: "ch5",
      chapterLabel: "Open Chapter 5: Partitives & Il y a → then Ch. 6",
      drill: "Ace all 3 Part IV tutor exercises (Slides 22–24) + build a 10+ streak on the 24-item Rapid-Fire Grammar Drill!",
      anki: `Unlock final tags: 09_Il_Y_A_Existence_Fridge + 10_French_Food_Culture (${catCount("09_Il_Y_A_Existence_Fridge", "10_French_Food_Culture")} new cards — all ${TOTAL_CARDS} active!).`,
      duolingo: "Open your real fridge and describe 5 things inside ('Il y a du…') and 3 things missing ('Il n'y a pas de…') aloud!",
    },
    {
      day: 6,
      title: "Day 6 — French Food Culture & All 4 Immersion Role-Plays",
      goal: "Internalize French table customs (free carafe d'eau, service compris, course order) and complete all 4 role-plays with text hidden.",
      chapter: "ch7",
      chapterLabel: "Open Chapter 7: Culture & Dress Rehearsal",
      drill: "Run all 4 Role-Plays (French Bistro, Market & Bakery, Dinner Party & Fridge, Tutor Warm-Up) with Hide Text: ON.",
      anki: "Zero new cards — clear 100% of due reviews across Classes 1–4 and shadow any 'Again/Hard' card twice aloud.",
      duolingo: "Rehearse Slide 7's 4 oral questions + Slide 10's meal question smoothly without peeking!",
    },
    {
      day: 7,
      title: "Day 7 — Live Class 4 Dress Rehearsal",
      goal: "Score 90%+ on the 16-question Class 4 Mastery Mock Test and walk into your rescheduled Class 4 session feeling effortless.",
      chapter: "ch7",
      chapterLabel: "Open Chapter 7: Culture & Dress Rehearsal",
      drill: "Take the 16-Question Mock Test (including all 3 ear checks) + 8 fast rounds of the Quantity & Price Ear Trainer (Ch. 3).",
      anki: "Finish all due reviews (~20 min) — partitives, prendre/boire, and restaurant cues should fire automatically!",
      duolingo: "Relaxed Duolingo review before your live Class 4 session. Bravo !",
    },
  ];

  function renderPlan(root) {
    const d = DAYS.find((x) => x.day === state.activeDay) || DAYS[0];
    const isDayDone = state.completedDays.includes(d.day);

    root.innerHTML = `
      <div class="chapter-eyebrow">Guided 7-Day Pre-Session Companion · Cours de français 4 (25 Slides)</div>
      <h2 class="chapter-title">Today's Study Plan</h2>
      <p class="chapter-lead">One calm linear path through all 25 slides of Class 4 so you walk into your live session completely prepared: Class 3 recall, food/drinks &amp; tastes, market quantities + <code>de</code>, French restaurant ordering &amp; <em>bœuf bourguignon</em>, partitives, <code>prendre</code>, <code>boire</code>, <code>je voudrais</code>, <code>il y a</code>, and French dining culture.</p>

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
            <div style="font-weight:700; font-size:15px;">Duolingo &amp; real-world kitchen/café overflow</div>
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
        <summary>🔑 5 Signature Class 4 Pronunciation &amp; Grammar Traps (Watch Everywhere!)</summary>
        <ul style="padding-left:18px; margin:0; font-size:14px; color:var(--ink-muted); display:flex; flex-direction:column; gap:7px;">
          <li><strong style="color:var(--ink);">Silent-<code>f</code> plural trap:</strong> Singular <strong><code>un œuf</code></strong> (<code>/œf/</code>) &amp; <strong><code>du bœuf</code></strong> (<code>/bœf/</code>) pronounce the <code>f</code>; plural <strong><code>des œufs</code></strong> (<code>/de.z‿ø/</code>) &amp; <strong><code>des bœufs</code></strong> (<code>/de bø/</code>) drop BOTH <code>f</code> and <code>s</code>!</li>
          <li><strong style="color:var(--ink);"><code>prendre</code> &amp; <code>boire</code> stem shifts:</strong> <code>il prend</code> (<code>/pʁɑ̃/</code>) → <strong><code>ils prennent</code></strong> (<code>/pʁɛn/</code>, double <code>n</code>, crisp <code>[n]</code>); <code>il boit</code> (<code>/bwa/</code>) → <code>nous buvons</code> → <strong><code>ils boivent</code></strong> (<code>/bwav/</code>, crisp <code>[v]</code>)!</li>
          <li><strong style="color:var(--ink);">ALWAYS <code>de / d'</code> after quantities &amp; negation:</strong> <code>un kilo <strong>de</strong> tomates</code>, <code>beaucoup <strong>de</strong> café</code>, <code>Je ne mange <strong>pas de</strong> pain</code>, <code>Il n'y a <strong>pas d'</strong>eau</code> — NEVER <s>des/du</s>! (Except general tastes: <code>Je n'aime pas <strong>le</strong> café</code>.)</li>
          <li><strong style="color:var(--ink);">Restaurant false friends &amp; politeness:</strong> <strong><code>l'entrée</code></strong> = starter (not main course!), <strong><code>la carte</code></strong> = full menu list, <strong><code>le menu</code></strong> = set meal. Order with <strong><code>Je voudrais</code></strong> (never blunt <s>Je veux</s>) and ask for free <strong><code>une carafe d'eau</code></strong>!</li>
          <li><strong style="color:var(--ink);"><code>Avoir faim/soif</code> &amp; invariable <code>Il y a</code>:</strong> Always <strong><code>J'ai faim / J'ai soif</code></strong> (audible <code>-f</code> in <code>soif</code>!), and <strong><code>Il y a</code></strong> NEVER changes in the plural (<em>Il y a des pommes</em>)!</li>
        </ul>
      </details>

      <details class="clean-details">
        <summary>🗂️ Anki Setup Reminder (${TOTAL_CARDS} Sentences · ${TOTAL_CARDS * 3} Cards · ${TOTAL_CARDS * 2} Embedded Audio Clips)</summary>
        <p style="margin:0; font-size:14px; color:var(--ink-muted);">
          Synced automatically via AnkiConnect (or import <a href="../anki/class-04-french-mastery.apkg" download style="color:var(--accent); font-weight:600;"><code>class-04-french-mastery.apkg</code></a>) under <code>French Tutoring::Class 04</code> alongside Classes 1–3! Each sentence generates <strong>3 cards</strong>: Recognition (FR → EN), Dictation (Audio → Type FR), and Production (EN → Type FR) with a clickable French accent bar. Set <strong>${DAILY_NEW} new cards/day</strong> with <strong>FSRS</strong> (0.90 retention).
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
  // CHAPTER 1: CLASS 3 RECALL WARM-UP (Slides 2–7)
  // =========================================================================
  function renderCh1(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 1 · Slides 2–7 (Exercices de rappel du dernier cours)</div>
      <h2 class="chapter-title">Class 3 Recall Warm-Up</h2>
      <p class="chapter-lead">Class 4 opens with 6 sharp Class 3 recall exercises: <code>aller</code>, <code>futur proche</code>, place &amp; country prepositions, telling time, Emma's reading comprehension text, and 4 live oral warm-up questions.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slides 2–3</div><h3 class="step-title"><code>Aller</code> &amp; <code>Futur Proche</code> (Ex. 1–2)</h3></div>
        </div>
        <div id="ch1Ex1"></div>
        <div id="ch1Ex2"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slides 4–5</div><h3 class="step-title">Prepositions &amp; Telling Time (Ex. 3–4)</h3></div>
        </div>
        <div id="ch1Ex3"></div>
        <div id="ch1Ex4"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Slide 6 · Exercice 5</div>
            <h3 class="step-title">Vrai ou faux — Emma</h3>
            <p class="step-sub">Listen to Emma's passage first, shadow each sentence, then answer the 5 True / False checks (watch the sneaky name catch on #1!).</p>
          </div>
        </div>
        <div id="ch1EmmaStudio"></div>
        <div id="ch1EmmaTF" class="panel"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Slide 7 · Exercice 6 (Expression orale)</div>
            <h3 class="step-title">4 Live Oral Warm-Up Prompts</h3>
            <p class="step-sub">Rehearse the exact 4 questions your tutor will ask aloud to start Class 4!</p>
          </div>
        </div>
        <div id="ch1Situations"></div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: All ${catCount("01_Class3_Recall_Warmup")} Class 3 Recall Sentences</summary>
          <div id="ch1Phrases"></div>
        </details>
      </div>

      ${chapterFooterHtml("ch1", `Class04::01_Class3_Recall_Warmup (${catCount("01_Class3_Recall_Warmup")} cards)`, "ch2", "2. Food, Drinks & Tastes")}
    `;

    mountExercise(document.getElementById("ch1Ex1"), "recall_ex1");
    mountExercise(document.getElementById("ch1Ex2"), "recall_ex2");
    mountExercise(document.getElementById("ch1Ex3"), "recall_ex3");
    mountExercise(document.getElementById("ch1Ex4"), "recall_ex4");
    mountPassageStudio(document.getElementById("ch1EmmaStudio"), DATA.emma);
    mountTrueFalse(document.getElementById("ch1EmmaTF"), DATA.emma.questions, "True or False? (Slide 6 — Emma)");
    mountSituationDrill(
      document.getElementById("ch1Situations"),
      DATA.situations.filter((s) => s.category === "Recall")
    );
    mountPhraseList(document.getElementById("ch1Phrases"), cardsByCat("01_Class3_Recall_Warmup"), {
      title: `Class 3 Recall & Emma Sentences (${catCount("01_Class3_Recall_Warmup")})`,
    });
    bindChapterFooter(root);
  }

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

  // =========================================================================
  // CHAPTER 2: FOOD, DRINKS & TASTES (Slides 8–10)
  // =========================================================================
  function renderCh2(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 2 · Slides 8–10 (Partie I — Les aliments, les boissons &amp; les goûts)</div>
      <h2 class="chapter-title">Food, Drinks, Meals &amp; Tastes</h2>
      <p class="chapter-lead">Master everyday French foods, drinks, the 4 meals, <code>avoir faim / soif</code>, and flavor adjectives — while locking in Class 4's four biggest pronunciation traps (<code>un œuf</code> vs. <code>des œufs</code>, <code>du bœuf</code> vs. <code>des bœufs</code>, <code>prend/prennent</code>, <code>boit/boivent</code>).</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Aliments, Boissons, Meals &amp; Flavors</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">🥖 Les aliments (Slide 8)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>le pain · la baguette</strong></td><td>bread · baguette</td></tr>
                <tr><td><strong>le beurre · le fromage</strong></td><td>butter · cheese (both masc.)</td></tr>
                <tr><td><strong>la viande · le poulet</strong></td><td>meat · chicken (silent <code>-t</code>)</td></tr>
                <tr><td><strong>le poisson · les œufs</strong> ⚠️</td><td>fish (<code>[s]</code>) · eggs (<code>/le.z‿ø/</code>, silent <code>f</code>!)</td></tr>
                <tr><td><strong>les pâtes · le riz</strong></td><td>pasta · rice (<code>/ʁi/</code>, silent <code>-z</code>)</td></tr>
                <tr><td><strong>les légumes · la salade</strong></td><td>vegetables (masc.!) · salad</td></tr>
                <tr><td><strong>les fruits · la pomme · la banane</strong></td><td>fruit (silent <code>-ts</code>) · apple · banana</td></tr>
                <tr><td><strong>le gâteau · le croissant · le pain au chocolat</strong></td><td>cake · croissant · chocolate pastry</td></tr>
              </tbody>
            </table>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">☕ Les boissons &amp; Goûts (Slides 9–10)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>l'eau (f.) plate / gazeuse</strong></td><td>still / sparkling water</td></tr>
                <tr><td><strong>le café · le thé · le lait</strong></td><td>coffee · tea · milk (silent <code>-t</code>)</td></tr>
                <tr><td><strong>le jus d'orange</strong></td><td>orange juice (silent <code>-s</code> in <code>jus</code>)</td></tr>
                <tr><td><strong>le vin rouge / blanc · la bière</strong></td><td>red / white (silent <code>-c</code>) wine · beer</td></tr>
                <tr><td><strong>un verre de… · une tasse de…</strong></td><td>a glass of… · a cup of…</td></tr>
                <tr><td><strong>Les 4 repas</strong></td><td>petit-déjeuner · déjeuner · <strong>goûter (16 h)</strong> · dîner</td></tr>
                <tr><td><strong>J'ai faim · J'ai soif</strong> ⚠️</td><td>I'm hungry · I'm thirsty (<strong>AVOIR!</strong>)</td></tr>
                <tr><td><strong>sucré · salé · épicé · amer</strong></td><td>sweet · salty · spicy · bitter (<code>/a.mɛʁ/</code>)</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="callout warn" style="margin-top:12px;">
          <strong>False-Friend Alert (Slide 10):</strong> In France, <strong><code>l'entrée</code></strong> is ALWAYS the <strong>starter / appetizer</strong> (never the main course — that's <strong><code>le plat principal</code></strong>!). And after <strong><code>C'est…</code></strong>, adjectives stay invariable masculine: <em>C'est délicieux ! C'est très bon ! C'est chaud / froid.</em>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 1.5 · Ear Spotlight</div>
            <h3 class="step-title">🔊 Class 4 Pronunciation Trap Soundboard (Tap to Compare!)</h3>
            <p class="step-sub">Compare Class 4's 4 biggest singular-vs-plural sound shifts back-to-back until your ear catches every consonant immediately.</p>
          </div>
        </div>
        <div id="ch2Traps" class="trap-grid"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 2 · Listen &amp; Shadow</div><h3 class="step-title">${catCount("02_Food_Drinks_Vocab", "03_Meals_Tastes_Hunger")} Food, Drink, Meal &amp; Flavor Sentences</h3></div>
        </div>
        <details class="clean-details" open>
          <summary>🎧 Les aliments &amp; les boissons (${catCount("02_Food_Drinks_Vocab")} sentences)</summary>
          <div id="ch2FoodPhrases"></div>
        </details>
        <details class="clean-details">
          <summary>🎧 Les 4 repas, avoir faim/soif &amp; exprimer ses goûts (${catCount("03_Meals_Tastes_Hunger")} sentences)</summary>
          <div id="ch2MealPhrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now (Slide 10 Activité)</div>
            <h3 class="step-title">Personal Breakfast &amp; Lunch Builder</h3>
            <p class="step-sub">Build your exact spoken answer to <em>« Qu'est-ce que vous mangez au petit-déjeuner et au déjeuner ? »</em> using automatic partitives and <code>pas de</code>!</p>
          </div>
        </div>
        <div class="panel" id="ch2MealBuilder"></div>
        <div id="ch2Situations"></div>
      </div>

      ${chapterFooterHtml("ch2", `Class04::02_Food_Drinks_Vocab + 03_Meals_Tastes_Hunger (${catCount("02_Food_Drinks_Vocab", "03_Meals_Tastes_Hunger")} cards)`, "ch3", "3. Shopping & Quantities")}
    `;

    mountPronTraps(document.getElementById("ch2Traps"));
    mountPhraseList(document.getElementById("ch2FoodPhrases"), cardsByCat("02_Food_Drinks_Vocab"), {
      title: `Les aliments & les boissons (${catCount("02_Food_Drinks_Vocab")})`,
    });
    mountPhraseList(document.getElementById("ch2MealPhrases"), cardsByCat("03_Meals_Tastes_Hunger"), {
      title: `Repas, faim/soif & goûts (${catCount("03_Meals_Tastes_Hunger")})`,
    });
    mountMealBuilder(document.getElementById("ch2MealBuilder"));
    mountSituationDrill(
      document.getElementById("ch2Situations"),
      DATA.situations.filter((s) => s.category === "Food")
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

  function mountMealBuilder(box) {
    const opts = (arr) => arr.map((x) => `<option value="${esc(x)}">${esc(x)}</option>`).join("");
    box.innerHTML = `
      <div class="form-grid">
        <div class="field"><label for="mbBfFood">Breakfast food</label><select id="mbBfFood" class="select-input">${opts(["du pain avec du beurre", "un croissant", "un pain au chocolat", "des fruits", "du pain avec du fromage"])}</select></div>
        <div class="field"><label for="mbBfExtra">Breakfast extra</label><select id="mbBfExtra" class="select-input">${opts(["des œufs", "une banane", "une pomme", "du fromage", "un peu de gâteau"])}</select></div>
        <div class="field"><label for="mbBfDrink">Breakfast drink</label><select id="mbBfDrink" class="select-input">${opts(["du café", "du thé", "du lait", "un jus d'orange", "de l'eau plate"])}</select></div>
        <div class="field"><label for="mbLnMain">Lunch main</label><select id="mbLnMain" class="select-input">${opts(["du poulet", "du poisson", "de la viande", "des pâtes", "de la soupe"])}</select></div>
        <div class="field"><label for="mbLnSide">Lunch side</label><select id="mbLnSide" class="select-input">${opts(["des légumes", "de la salade", "du riz", "des pâtes", "du pain"])}</select></div>
        <div class="field"><label for="mbLnDrink">Lunch drink</label><select id="mbLnDrink" class="select-input">${opts(["de l'eau plate", "de l'eau gazeuse", "du thé", "du jus d'orange", "un verre de vin rouge"])}</select></div>
        <div class="field"><label for="mbAvoid">Something you skip (pas de…)</label><select id="mbAvoid" class="select-input">${opts(["de sucre", "de viande", "de lait", "de sel", "de café le soir"])}</select></div>
        <div class="field"><label for="mbTaste">Favorite flavor</label><select id="mbTaste" class="select-input">${opts(["salé", "sucré", "épicé"])}</select></div>
      </div>
      <div class="script-output" id="mbOut"></div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center;">
        <button class="btn btn-sm btn-primary" id="btnCopyMeal" type="button">📋 Copy Breakfast &amp; Lunch Script</button>
        <button class="btn btn-sm btn-soft" id="btnHearMealModel" type="button">▶ Hear Tutor Model (c04_044)</button>
        <span id="mbMsg" style="font-size:13px; color:var(--sage); font-weight:600;"></span>
      </div>
    `;

    const els = {
      bfFood: box.querySelector("#mbBfFood"),
      bfExtra: box.querySelector("#mbBfExtra"),
      bfDrink: box.querySelector("#mbBfDrink"),
      lnMain: box.querySelector("#mbLnMain"),
      lnSide: box.querySelector("#mbLnSide"),
      lnDrink: box.querySelector("#mbLnDrink"),
      avoid: box.querySelector("#mbAvoid"),
      tastePref: box.querySelector("#mbTaste"),
    };
    Object.keys(els).forEach((k) => (els[k].value = state.meals[k]));

    function refresh() {
      Object.keys(els).forEach((k) => (state.meals[k] = els[k].value));
      saveState();
      const s1 = `Au petit-déjeuner, je mange ${els.bfFood.value} et ${els.bfExtra.value}, et je bois ${els.bfDrink.value}.`;
      const s2 = `Au déjeuner, je prends ${els.lnMain.value} avec ${els.lnSide.value}, et je bois ${els.lnDrink.value}.`;
      const s3 = `En général, j'aime quand c'est ${els.tastePref.value}, mais je ne prends pas ${els.avoid.value} !`;
      box.querySelector("#mbOut").innerHTML = `« ${esc(s1)}<br/>${esc(s2)}<br/>${esc(s3)} »`;
    }

    Object.values(els).forEach((el) => el.addEventListener("change", refresh));
    box.querySelector("#btnCopyMeal").addEventListener("click", () => {
      navigator.clipboard?.writeText(box.querySelector("#mbOut").innerText).then(() => {
        const msg = box.querySelector("#mbMsg");
        msg.textContent = "✓ Copied!";
        setTimeout(() => (msg.textContent = ""), 2000);
      });
    });
    box.querySelector("#btnHearMealModel").addEventListener("click", (e) => {
      playAudio(cardsById["c04_044"].audioNormal, e.currentTarget);
    });
    refresh();
  }

  // =========================================================================
  // CHAPTER 3: SHOPPING, QUANTITIES & PRICES (Slide 11)
  // =========================================================================
  function renderCh3(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 3 · Slide 11 (Partie I — Faire les courses)</div>
      <h2 class="chapter-title">Shopping, Quantities &amp; Market Prices</h2>
      <p class="chapter-lead">Learn the 4 essential French food shops, master the iron-clad <strong>quantity + <code>de / d'</code></strong> rule (NEVER <s>des</s>!), ask prices across 3 registers, and train your ear on live French market quantities and euro prices.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Shops, Quantities &amp; Asking the Price</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Category</th><th>French Expressions</th><th>Rule / Spoken Cue</th></tr></thead>
            <tbody>
              <tr><td><strong>Les commerces</strong></td><td>la boulangerie (pain) · la boucherie (viande) · le supermarché · le marché</td><td><code>à la boulangerie / boucherie</code> · <code>au marché / supermarché</code></td></tr>
              <tr><td><strong>Les quantités</strong></td><td>un kilo <strong>de</strong> pommes · une bouteille <strong>d'</strong>eau · une boîte <strong>de</strong>… · un morceau <strong>de</strong> fromage</td><td><strong>ALWAYS plain <code>de / d'</code>!</strong></td></tr>
              <tr><td><strong>Adverbes de quantité</strong></td><td>beaucoup <strong>de</strong> café · un peu <strong>de</strong> sucre · pas <strong>de</strong> sel</td><td>Zero, little, or lots → STILL plain <code>de / d'</code>!</td></tr>
              <tr><td><strong>Demander le prix</strong></td><td>C'est combien ? · Ça coûte combien ? · Combien est-ce que cela coûte ?</td><td>Everyday → natural spoken → polite formal</td></tr>
            </tbody>
          </table>
          <div class="callout warn" style="margin-bottom:0;">
            <strong>Attention !! (Slide 11):</strong> Après une quantité, on utilise <strong>TOUJOURS « de »</strong> (ou « d' ») : <strong>un kilo de tomates</strong>, PAS <s>« des »</s> !
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Ear Training</div>
            <h3 class="step-title">🛒 Interactive Quantity &amp; Price Ear Trainer (12 Market Clips)</h3>
            <p class="step-sub">Press Play without reading — catch exact market quantities and euro prices from native French speech alone!</p>
          </div>
        </div>
        <div id="ch3ShopEar" class="panel"></div>
        <details class="clean-details">
          <summary>🎧 Compare All 12 Market &amp; Price Clips Side-by-Side</summary>
          <div id="ch3ShopTable"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 3 · Listen, Shadow &amp; React</div><h3 class="step-title">${catCount("04_Shopping_Quantities_Prices")} Shopping Sentences &amp; 3.5s Market Reflexes</h3></div>
        </div>
        <div id="ch3Phrases"></div>
        <div id="ch3Situations"></div>
      </div>

      ${chapterFooterHtml("ch3", `Class04::04_Shopping_Quantities_Prices (${catCount("04_Shopping_Quantities_Prices")} cards)`, "ch4", "4. Restaurant & Role-Play")}
    `;

    mountShopEarTrainer(document.getElementById("ch3ShopEar"));
    mountShopTable(document.getElementById("ch3ShopTable"));
    mountPhraseList(document.getElementById("ch3Phrases"), cardsByCat("04_Shopping_Quantities_Prices"), {
      title: `Faire les courses : commerces, quantités & prix (${catCount("04_Shopping_Quantities_Prices")})`,
    });
    mountSituationDrill(
      document.getElementById("ch3Situations"),
      DATA.situations.filter((s) => s.category === "Shopping")
    );
    bindChapterFooter(root);
  }

  function mountShopEarTrainer(box) {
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
      return modeFilter === "ALL" ? DATA.shopEarItems : DATA.shopEarItems.filter((x) => x.mode === modeFilter);
    }

    function nextRound(autoPlay) {
      const p = pool();
      let target = p[Math.floor(Math.random() * p.length)];
      if (curr && p.length > 1 && target.id === curr.id) {
        target = p[(p.indexOf(target) + 1) % p.length];
      }
      curr = target;
      const sameMode = DATA.shopEarItems.filter((x) => x.id !== target.id && x.mode === target.mode);
      const distractors = (sameMode.length >= 3 ? sameMode : DATA.shopEarItems.filter((x) => x.id !== target.id))
        .sort(() => Math.random() - 0.5)
        .slice(0, 3);
      choices = [target, ...distractors].sort(() => Math.random() - 0.5);
      answered = false;
      picked = null;
      fb = "";
      draw();
      if (autoPlay) playAudio(curr.audio, box.querySelector(".se-play"));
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
            ${["ALL", "Quantity", "Price"].map((m) => `<button type="button" class="day-pill se-mode ${modeFilter === m ? "active" : ""}" data-m="${m}">${m === "ALL" ? "All Market Clips (12)" : m + " (6)"}</button>`).join("")}
          </div>
          <div style="display:flex; gap:6px;">
            <span class="badge badge-sage">🔥 ${streak}</span>
            <span class="badge badge-soft">${ok}/${total} (${acc}%)</span>
          </div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
          <button class="btn btn-primary se-play" type="button">🔊 Play Mystery Clip</button>
          <button class="btn se-slow" type="button">🐢 Slow (0.75×)</button>
          <button class="btn btn-soft se-next" type="button">Next Clip →</button>
        </div>
        <div class="mc-options">
          ${choices
            .map((ch) => {
              let cls = "";
              if (answered) {
                if (ch.id === curr.id) cls = "correct";
                else if (ch.id === picked) cls = "wrong";
              }
              return `<button type="button" class="mc-btn clock-option se-pick ${cls}" data-id="${ch.id}" ${answered ? "disabled" : ""} style="font-size:17px;">
                ${esc(ch.display)}
                <div style="font-family:var(--font-sans); font-size:11.5px; font-weight:600; color:var(--ink-muted); margin-top:2px;">${esc(ch.mode)}</div>
              </button>`;
            })
            .join("")}
        </div>
        ${fb}
      `;

      box.querySelectorAll(".se-mode").forEach((b) =>
        b.addEventListener("click", () => {
          modeFilter = b.dataset.m;
          nextRound(false);
        })
      );
      box.querySelector(".se-play").addEventListener("click", (e) => playAudio(curr.audio, e.currentTarget));
      box.querySelector(".se-slow").addEventListener("click", (e) => playAudio(curr.audioSlow, e.currentTarget));
      box.querySelector(".se-next").addEventListener("click", () => nextRound(true));
      box.querySelectorAll(".se-pick").forEach((b) =>
        b.addEventListener("click", () => pickChoice(b.dataset.id))
      );
    }

    draw();
  }

  function mountShopTable(container) {
    container.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Item / Price</th><th>French Spoken</th><th>Note</th></tr></thead>
        <tbody>
          ${DATA.shopEarItems
            .map(
              (se) => `
            <tr>
              <td><strong><code>${esc(se.display)}</code></strong> <span class="badge badge-soft">${esc(se.mode)}</span></td>
              <td>
                <button type="button" class="btn btn-sm btn-soft st-btn" data-src="${se.audio}">▶ ${esc(se.french)}</button><br/>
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
    container.querySelectorAll(".st-btn").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
  }

  // =========================================================================
  // CHAPTER 4: ORDERING AT A RESTAURANT & BŒUF BOURGUIGNON (Slides 12–15)
  // =========================================================================
  function renderCh4(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 4 · Slides 12–15 (Commander au restaurant &amp; le bœuf bourguignon)</div>
      <h2 class="chapter-title">Ordering at a Restaurant &amp; <em>Le Bœuf Bourguignon</em></h2>
      <p class="chapter-lead">Know both sides of a French restaurant exchange (Client &amp; Serveur), shadow Slide 14's exact 7-line bistro dialogue, learn Burgundy's iconic <em>bœuf bourguignon</em>, and assemble your own French restaurant order.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn (Slides 12–13)</div><h3 class="step-title">Client vs. Serveur Cheat Sheet</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">🍽️ Le client (Slide 12)</strong>
            <ul style="margin:0; padding-left:18px; font-size:14px; display:flex; flex-direction:column; gap:6px;">
              <li>« Une table pour deux, s'il vous plaît. »</li>
              <li>« La carte, s'il vous plaît. » <em>(the menu)</em></li>
              <li>« Je voudrais un café / du pain. »</li>
              <li>« Je vais prendre / Je prends le poulet avec des pâtes. »</li>
              <li>« Une carafe d'eau, s'il vous plaît. »</li>
              <li>« L'addition, s'il vous plaît ! » <em>(the bill)</em></li>
            </ul>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">🧑‍🍳 Le serveur (Slide 13)</strong>
            <ul style="margin:0; padding-left:18px; font-size:14px; display:flex; flex-direction:column; gap:6px;">
              <li>« Bonjour / Bonsoir ! Vous avez réservé ? »</li>
              <li>« Vous avez choisi ? »</li>
              <li>« Qu'est-ce que vous prenez ? »</li>
              <li>« Et comme boisson ? » / « Vous désirez boire quelque chose ? »</li>
              <li>« Tout s'est bien passé ? »</li>
              <li>« Bon appétit ! » <code>/bɔ.n‿a.pe.ti/</code></li>
            </ul>
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Slide 14 Audio Studio &amp; Slide 15 Dish Spotlight</div>
            <h3 class="step-title">Bistro Dialogue Studio &amp; <em>Le Bœuf Bourguignon</em></h3>
          </div>
        </div>
        <div class="panel" id="ch4RestoStudio"></div>
        <div class="panel">
          <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:8px;">
            <strong style="font-size:16px;">🍷 Dish Spotlight (Slide 15): Le bœuf bourguignon</strong>
            <button type="button" class="btn btn-sm btn-primary" id="btnHearBoeuf">▶ Hear Ingredients (c04_077)</button>
          </div>
          <p style="margin:0 0 10px; font-size:14px; color:var(--ink-muted);">
            Iconic slow-braised specialty from <strong>Bourgogne</strong> (Burgundy, eastern-central France) combining three classic partitives:
            <strong>du bœuf</strong> (beef, audible <code>-f</code> in singular <code>/bœf/</code>!) · <strong>des légumes</strong> (carrots, onions, mushrooms) · <strong>du vin rouge (de Bourgogne)</strong>!
          </p>
          <div class="callout info" style="margin-bottom:0;">
            <strong>Pronunciation tip:</strong> <code>gn</code> in <code>bourguignon</code> &amp; <code>Bourgogne</code> = soft <code>/ɲ/</code> (like "ny" in <em>canyon</em>): <em>boor-gee-NYOHN / boor-GONY</em>!
          </div>
        </div>
        <div class="panel" id="ch4OrderBuilder"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 3 · Listen, Shadow &amp; React</div><h3 class="step-title">${catCount("05_Ordering_Restaurant_Roleplay")} Restaurant Sentences &amp; 3.5s Ordering Reflexes</h3></div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: All ${catCount("05_Ordering_Restaurant_Roleplay")} Restaurant &amp; Bœuf Bourguignon Sentences</summary>
          <div id="ch4Phrases"></div>
        </details>
        <div id="ch4Situations"></div>
      </div>

      ${chapterFooterHtml("ch4", `Class04::05_Ordering_Restaurant_Roleplay (${catCount("05_Ordering_Restaurant_Roleplay")} cards)`, "ch5", "5. Partitives & Il y a")}
    `;

    mountRestoStudio(document.getElementById("ch4RestoStudio"));
    document.getElementById("btnHearBoeuf").addEventListener("click", (e) => {
      playAudio(cardsById["c04_077"].audioNormal, e.currentTarget);
    });
    mountOrderBuilder(document.getElementById("ch4OrderBuilder"));
    mountPhraseList(document.getElementById("ch4Phrases"), cardsByCat("05_Ordering_Restaurant_Roleplay"), {
      title: `Commander au restaurant & bœuf bourguignon (${catCount("05_Ordering_Restaurant_Roleplay")})`,
    });
    mountSituationDrill(
      document.getElementById("ch4Situations"),
      DATA.situations.filter((s) => s.category === "Restaurant")
    );
    bindChapterFooter(root);
  }

  function mountRestoStudio(box) {
    const d = DATA.restaurantDialogue;
    box.innerHTML = `
      <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
        <strong style="font-size:15.5px;">🎭 ${esc(d.title)}</strong>
        <button class="btn btn-sm btn-primary btn-go" data-view="ch7" type="button">Practice Live in Ch. 7 Role-Play →</button>
      </div>
      <div>
        ${d.lines
          .map((ln) => {
            const c = cardsById[ln.card_id];
            return `
              <div class="dialogue-line">
                <div>
                  <span class="badge ${ln.speaker === "Client" ? "badge-blue" : "badge-soft"}" style="margin-right:6px;">${esc(ln.speaker)}</span>
                  <strong style="font-size:15.5px;">« ${esc(c.french)} »</strong>
                  <div style="font-size:13px; color:var(--ink-muted); margin-top:2px;">${esc(c.english)} · <code>${esc(c.ipa)}</code></div>
                </div>
                <div style="display:flex; gap:5px; flex-shrink:0;">
                  <button type="button" class="btn btn-sm btn-primary rd-audio" data-src="${c.audioNormal}">▶</button>
                  <button type="button" class="btn btn-sm rd-audio" data-src="${c.audioSlow}">🐢</button>
                </div>
              </div>
            `;
          })
          .join("")}
      </div>
    `;
    box.querySelectorAll(".rd-audio").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
  }

  function mountOrderBuilder(box) {
    const opts = (arr) => arr.map((x) => `<option value="${esc(x)}">${esc(x)}</option>`).join("");
    box.innerHTML = `
      <strong style="display:block; font-size:15.5px; margin-bottom:4px;">🎙️ Interactive French Bistro Order Builder</strong>
      <div style="font-size:13.5px; color:var(--ink-muted); margin-bottom:12px;">Assemble a complete polite French restaurant order from arrival to <code>l'addition</code>, then speak it aloud!</div>
      <div class="form-grid">
        <div class="field"><label for="obParty">Table size</label><select id="obParty" class="select-input">${opts(["une personne", "deux", "trois", "quatre"])}</select></div>
        <div class="field"><label for="obOpener">Order formula</label><select id="obOpener" class="select-input">${opts(["Je vais prendre", "Je prends", "Je voudrais"])}</select></div>
        <div class="field"><label for="obStarter">Starter (l'entrée)</label><select id="obStarter" class="select-input">${opts(["une salade verte", "de la soupe", "pas d'entrée"])}</select></div>
        <div class="field"><label for="obMain">Main course (le plat)</label><select id="obMain" class="select-input">${opts(["le bœuf bourguignon", "le poulet avec des pâtes", "le poisson avec du riz", "le plat du jour"])}</select></div>
        <div class="field"><label for="obSide">Extra on the side</label><select id="obSide" class="select-input">${opts(["un peu de pain", "des légumes", "du fromage"])}</select></div>
        <div class="field"><label for="obDrink">Drinks (boisson)</label><select id="obDrink" class="select-input">${opts(["une carafe d'eau et un verre de vin rouge", "une carafe d'eau et un jus d'orange", "de l'eau gazeuse et une bière", "un verre de vin blanc"])}</select></div>
        <div class="field"><label for="obDessert">Dessert / Coffee</label><select id="obDessert" class="select-input">${opts(["un gâteau au chocolat", "un café", "des fruits", "pas de dessert, seulement un café"])}</select></div>
      </div>
      <div class="script-output" id="obOut"></div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center;">
        <button class="btn btn-sm btn-primary" id="btnCopyOrder" type="button">📋 Copy Bistro Script</button>
        <button class="btn btn-sm btn-soft" id="btnHearOrderModel" type="button">▶ Hear Slide 14 Main Order (c04_075)</button>
        <span id="obMsg" style="font-size:13px; color:var(--sage); font-weight:600;"></span>
      </div>
    `;

    const els = {
      party: box.querySelector("#obParty"),
      opener: box.querySelector("#obOpener"),
      starter: box.querySelector("#obStarter"),
      main: box.querySelector("#obMain"),
      side: box.querySelector("#obSide"),
      drink: box.querySelector("#obDrink"),
      dessert: box.querySelector("#obDessert"),
    };
    Object.keys(els).forEach((k) => (els[k].value = state.order[k]));

    function refresh() {
      Object.keys(els).forEach((k) => (state.order[k] = els[k].value));
      saveState();
      const s1 = `Bonsoir ! Une table pour ${els.party.value}, s'il vous plaît. Je peux voir la carte ?`;
      const starterPart =
        els.starter.value === "pas d'entrée"
          ? "Je ne prends pas d'entrée."
          : `Comme entrée, je voudrais ${els.starter.value}.`;
      const s2 = `${starterPart} Comme plat, ${els.opener.value.toLowerCase()} ${els.main.value} avec ${els.side.value}, et comme boisson, ${els.drink.value}, s'il vous plaît.`;
      const s3 =
        els.dessert.value === "pas de dessert, seulement un café"
          ? "Pour finir, je ne prends pas de dessert, seulement un café. Et l'addition, s'il vous plaît !"
          : `Pour finir, je voudrais ${els.dessert.value}. Merci beaucoup, et l'addition, s'il vous plaît !`;
      box.querySelector("#obOut").innerHTML = `« ${esc(s1)}<br/>${esc(s2)}<br/>${esc(s3)} »`;
    }

    Object.values(els).forEach((el) => el.addEventListener("change", refresh));
    box.querySelector("#btnCopyOrder").addEventListener("click", () => {
      navigator.clipboard?.writeText(box.querySelector("#obOut").innerText).then(() => {
        const msg = box.querySelector("#obMsg");
        msg.textContent = "✓ Copied!";
        setTimeout(() => (msg.textContent = ""), 2000);
      });
    });
    box.querySelector("#btnHearOrderModel").addEventListener("click", (e) => {
      playAudio(cardsById["c04_075"].audioNormal, e.currentTarget);
    });
    refresh();
  }

  // =========================================================================
  // CHAPTER 5: PARTITIVE ARTICLES & IL Y A / IL N'Y A PAS (Slides 16, 20 & 22)
  // =========================================================================
  function renderCh5(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 5 · Slides 16, 20 &amp; 22 (Grammaire 1 &amp; 5 + Partie IV Ex. 1)</div>
      <h2 class="chapter-title">Partitive Articles &amp; <code>Il y a / Il n'y a pas</code></h2>
      <p class="chapter-lead">Master uncountable quantities with <code>du / de la / de l' / des</code>, their automatic negative collapse to <code>pas de / d'</code>, the contrast with general tastes (<code>le / la / les</code>), and invariable <code>Il y a</code>.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.1 · Slide 16</div><h3 class="step-title">Les articles partitifs (<code>du, de la, de l', des</code>)</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Gender / Number</th><th>Affirmative (<em>some</em>)</th><th>Negative (<em>any / no</em>)</th><th>Examples</th></tr></thead>
            <tbody>
              <tr><td><strong>Masculin sing.</strong></td><td><strong>du</strong> (<code>de + le</code>)</td><td><strong>pas de</strong></td><td>du pain, du fromage, du café, du poulet → <em>pas de pain</em></td></tr>
              <tr><td><strong>Féminin sing.</strong></td><td><strong>de la</strong></td><td><strong>pas de</strong></td><td>de la salade, de la viande, de la soupe → <em>pas de salade</em></td></tr>
              <tr><td><strong>Voyelle / h muet</strong></td><td><strong>de l'</strong></td><td><strong>pas d'</strong></td><td>de l'eau, de l'huile, de l'orange → <em>pas d'eau</em></td></tr>
              <tr><td><strong>Pluriel</strong></td><td><strong>des</strong></td><td><strong>pas de / d'</strong></td><td>des pâtes, des légumes, des fruits → <em>pas de légumes</em></td></tr>
            </tbody>
          </table>
          <div class="callout info" style="margin-bottom:0;">
            <strong>Golden Contrast:</strong>
            Consumption uses partitives → <em>Je mange <strong>du</strong> fromage / Je ne mange <strong>pas de</strong> fromage.</em> ·
            General likes/dislikes keep definite articles → <em>J'aime <strong>le</strong> fromage / Je n'aime <strong>pas le</strong> fromage.</em> ·
            Negated <code>être</code> keeps the article → <em>Ce n'est pas <strong>du</strong> beurre !</em>
          </div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("06_Partitive_Articles_Negation")} Partitive &amp; Negation Sentences</summary>
          <div id="ch5PartPhrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.2 · Slide 20</div><h3 class="step-title"><code>Il y a</code> / <code>Il n'y a pas de (d')</code></h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Form</th><th>Meaning</th><th>Examples</th><th>Rule</th></tr></thead>
            <tbody>
              <tr><td><strong>Il y a</strong></td><td>there is / there are</td><td><em>Il y a du fromage dans le frigo.</em><br/><em>Il y a des pommes sur la table.</em></td><td><strong>NEVER changes in the plural!</strong> (Spoken: <code>/ja/</code>)</td></tr>
              <tr><td><strong>Il n'y a pas de / d'</strong></td><td>there is no / there are no</td><td><em>Il n'y a pas de lait.</em><br/><em>Il n'y a pas d'eau.</em></td><td>Always <code>de</code> (consonant) or <code>d'</code> (vowel)</td></tr>
            </tbody>
          </table>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("09_Il_Y_A_Existence_Fridge")} <code>Il y a / Il n'y a pas de</code> Sentences</summary>
          <div id="ch5IlyaPhrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.3 · Slide 22 (Partie IV Ex. 1) &amp; Trap Drill</div><h3 class="step-title">Self-Grading Partitives &amp; Quantity Drills</h3></div>
        </div>
        <div id="ch5ExPart"></div>
        <div id="ch5ExTraps"></div>
      </div>

      ${chapterFooterHtml("ch5", `Class04::06_Partitive_Articles_Negation + 09_Il_Y_A_Existence_Fridge (${catCount("06_Partitive_Articles_Negation", "09_Il_Y_A_Existence_Fridge")} cards)`, "ch6", "6. Prendre, Boire & Politeness")}
    `;

    mountPhraseList(document.getElementById("ch5PartPhrases"), cardsByCat("06_Partitive_Articles_Negation"), {
      title: `Articles partitifs & négation (${catCount("06_Partitive_Articles_Negation")})`,
    });
    mountPhraseList(document.getElementById("ch5IlyaPhrases"), cardsByCat("09_Il_Y_A_Existence_Fridge"), {
      title: `Il y a / Il n'y a pas de (${catCount("09_Il_Y_A_Existence_Fridge")})`,
    });
    mountExercise(document.getElementById("ch5ExPart"), "p4_ex1_partitifs");
    mountExercise(document.getElementById("ch5ExTraps"), "c4_partitive_traps");
    bindChapterFooter(root);
  }

  // =========================================================================
  // CHAPTER 6: PRENDRE, BOIRE & POLITENESS (Slides 17–19, 23–24)
  // =========================================================================
  function renderCh6(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 6 · Slides 17–19 &amp; 23–24 (Grammaire 2–4 + Partie IV Ex. 2–3)</div>
      <h2 class="chapter-title"><code>Prendre</code>, <code>Boire</code> &amp; Polite Ordering</h2>
      <p class="chapter-lead">Master the stem patterns of <code>prendre</code> (plus <code>apprendre / comprendre</code>) and <code>boire</code>, lock in polite <code>je voudrais</code>, finish Slides 23–24's tutor exercises, and push your streak on the 24-item Rapid-Fire Grammar Drill.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 6.1 · Slides 17–19</div><h3 class="step-title"><code>Prendre</code>, <code>Boire</code> &amp; <code>Je voudrais</code> Reference</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">🍽️ PRENDRE (to take / have — Slide 17)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>je prends</strong></td><td><code>/pʁɑ̃/</code> · silent <code>-ds</code></td></tr>
                <tr><td><strong>tu prends</strong></td><td><code>/pʁɑ̃/</code> · same sound</td></tr>
                <tr><td><strong>il / elle / on prend</strong></td><td><code>/pʁɑ̃/</code> · NO <code>-t</code>!</td></tr>
                <tr><td><strong>nous prenons</strong></td><td><code>/pʁə.nɔ̃/</code> · drops <code>d</code>!</td></tr>
                <tr><td><strong>vous prenez</strong></td><td><code>/pʁə.ne/</code> · drops <code>d</code>!</td></tr>
                <tr><td><strong>ils / elles prennent</strong> ⚠️</td><td><code>/pʁɛn/</code> · double <code>nn</code> + crisp <code>[n]</code>!</td></tr>
              </tbody>
            </table>
            <div class="callout info" style="margin-bottom:0;">
              <strong>2-for-1 Bonus:</strong> <code>apprendre</code> (to learn) &amp; <code>comprendre</code> (to understand) follow <code>prendre</code> 100%!
            </div>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">🥤 BOIRE (to drink — Slide 18)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>je bois</strong></td><td><code>/bwa/</code> · silent <code>-s</code></td></tr>
                <tr><td><strong>tu bois</strong></td><td><code>/bwa/</code> · same sound</td></tr>
                <tr><td><strong>il / elle / on boit</strong></td><td><code>/bwa/</code> · silent <code>-t</code></td></tr>
                <tr><td><strong>nous buvons</strong> ⚠️</td><td><code>/by.vɔ̃/</code> · stem shifts to <code>buv-</code>!</td></tr>
                <tr><td><strong>vous buvez</strong> ⚠️</td><td><code>/by.ve/</code> · stem shifts to <code>buv-</code>!</td></tr>
                <tr><td><strong>ils / elles boivent</strong> ⚠️</td><td><code>/bwav/</code> · crisp audible <code>[v]</code>!</td></tr>
              </tbody>
            </table>
            <div class="callout sage" style="margin-bottom:0;">
              <strong>Politesse (Slide 19):</strong> Never blunt <s>je veux</s> when ordering — use <strong><code>Je voudrais</code></strong>, <strong><code>Nous voudrions</code></strong>, <strong><code>Vous voudriez</code></strong> + <em>s'il vous plaît · merci beaucoup · excusez-moi · pardon</em>!
            </div>
          </div>
        </div>
        <details class="clean-details" style="margin-top:14px;">
          <summary>🎧 Listen &amp; Shadow: ${catCount("07_Verb_Prendre_Family")} <code>Prendre</code> (+ Family) Sentences</summary>
          <div id="ch6PrendrePhrases"></div>
        </details>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("08_Verb_Boire_Politeness")} <code>Boire</code> &amp; Politeness Sentences</summary>
          <div id="ch6BoirePhrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 6.2 · Slides 23–24 (Partie IV Ex. 2–3) &amp; Rapid-Fire</div><h3 class="step-title">Tutor Exercises &amp; 24-Item Rapid-Fire Grammar Drill</h3></div>
        </div>
        <div id="ch6ExVerbs"></div>
        <div id="ch6ExDial"></div>
        <div id="ch6ReflexDrill"></div>
        <div id="ch6Situations"></div>
      </div>

      ${chapterFooterHtml("ch6", `Class04::07_Verb_Prendre_Family + 08_Verb_Boire_Politeness (${catCount("07_Verb_Prendre_Family", "08_Verb_Boire_Politeness")} cards)`, "ch7", "7. Culture & Dress Rehearsal")}
    `;

    mountPhraseList(document.getElementById("ch6PrendrePhrases"), cardsByCat("07_Verb_Prendre_Family"), {
      title: `Le verbe prendre (+ apprendre / comprendre) (${catCount("07_Verb_Prendre_Family")})`,
    });
    mountPhraseList(document.getElementById("ch6BoirePhrases"), cardsByCat("08_Verb_Boire_Politeness"), {
      title: `Le verbe boire & la politesse (${catCount("08_Verb_Boire_Politeness")})`,
    });
    mountExercise(document.getElementById("ch6ExVerbs"), "p4_ex2_verbs");
    mountExercise(document.getElementById("ch6ExDial"), "p4_ex3_dialogue");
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
              <strong style="font-size:15.5px;">⚡ Rapid-Fire Class 4 Grammar Reflex Drill</strong>
              <div style="font-size:12.5px; color:var(--ink-muted);">Partitives &amp; de · Prendre · Boire · Politesse &amp; Il y a</div>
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
  // CHAPTER 7: FRENCH FOOD CULTURE & LIVE CLASS 4 DRESS REHEARSAL (Slides 21 & 25)
  // =========================================================================
  function renderCh7(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 7 · Slides 21 &amp; 25 (Culture française &amp; Bravo !)</div>
      <h2 class="chapter-title">French Food Culture &amp; Live Class 4 Dress Rehearsal</h2>
      <p class="chapter-lead">Absorb everyday French dining culture (bread at every meal, free <code>carafe d'eau</code>, course order, <code>service compris</code>, local markets &amp; festive feasts), run all 4 immersion role-plays with text hidden, and aim for 90%+ on the Class 4 Mastery Mock Test.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Partie III (Slide 21)</div><h3 class="step-title">Culture française — À table &amp; au marché</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:6px;">🥖 Bread, Water &amp; Course Order</strong>
            <ul style="margin:0; padding-left:18px; font-size:13.5px; color:var(--ink-muted); display:flex; flex-direction:column; gap:6px;">
              <li><strong style="color:var(--ink);">Le pain et la baguette:</strong> <em>On en mange à tous les repas.</em></li>
              <li><strong style="color:var(--ink);">Une carafe d'eau:</strong> Tap water in a pitcher is <strong>free and mandatory by law</strong> in France!</li>
              <li><strong style="color:var(--ink);">L'ordre du repas:</strong> <strong>Entrée → Plat → (Fromage) → Dessert → Café</strong> (coffee comes LAST!).</li>
              <li><strong style="color:var(--ink);">False friends:</strong> <code>la carte</code> = full menu; <code>le menu</code> = fixed-price combo; <code>l'entrée</code> = starter!</li>
            </ul>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:6px;">💶 Service, Markets &amp; Festive Meals</strong>
            <ul style="margin:0; padding-left:18px; font-size:13.5px; color:var(--ink-muted); display:flex; flex-direction:column; gap:6px;">
              <li><strong style="color:var(--ink);">Le service et le pourboire:</strong> Service is <strong>always included</strong> (<em>toujours compris</em>); leave a few coins (<em>quelques pièces</em>) if very happy.</li>
              <li><strong style="color:var(--ink);">Le marché local:</strong> Every town has its weekly outdoor market for fresh produce (<em>produits frais</em>).</li>
              <li><strong style="color:var(--ink);">Un moment culturel:</strong> Festive meals (e.g., Christmas / <em>Noël</em>) easily last <strong>several hours</strong> (12 h → 16 h)!</li>
            </ul>
          </div>
        </div>
        <details class="clean-details" style="margin-top:14px;">
          <summary>🎧 Listen &amp; Shadow: ${catCount("10_French_Food_Culture")} French Food Culture Sentences</summary>
          <div id="ch7Phrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Live Simulation</div>
            <h3 class="step-title">4 Interactive French Role-Plays (Immersion Mode)</h3>
            <p class="step-sub">Practice Slide 14's French Bistro, the Local Market &amp; Bakery, a Dinner Party &amp; Fridge Check, and your Live Class 4 Tutor Warm-Up.</p>
          </div>
        </div>
        <div id="ch7Roleplays"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Final Check</div>
            <h3 class="step-title">16-Question Class 4 Mastery Mock Test</h3>
          </div>
        </div>
        <div id="ch7Mock" class="panel"></div>
      </div>

      ${chapterFooterHtml("ch7", `All ${TOTAL_CARDS} Class 4 cards reviewed (0 new cards on Days 6–7!)`, "plan", "Back to Today's Plan")}
    `;

    mountPhraseList(document.getElementById("ch7Phrases"), cardsByCat("10_French_Food_Culture"), {
      title: `Culture française : table & marché (${catCount("10_French_Food_Culture")})`,
    });
    mountRoleplay(document.getElementById("ch7Roleplays"), ["rp4_restaurant", "rp4_market", "rp4_dinner", "rp4_tutor"]);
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
            ? "🎉 Bravo ! You are completely ready to shine in your live Class 4 session — from partitives & prendre/boire to ordering bœuf bourguignon effortlessly!"
            : pct >= 75
            ? "👏 Strong command! Review the missed traps below once more."
            : "💪 Great diagnostic — revisit the missed chapter and retake tomorrow.";

        box.innerHTML = `
          <div style="text-align:center; padding:8px 0 16px;">
            <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:var(--accent);">Class 4 Mastery Score</div>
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
      <div class="chapter-eyebrow">Quick Reference · Companion to Class 4 Anki Deck</div>
      <h2 class="chapter-title">All ${TOTAL_CARDS} Class 4 Phrases</h2>
      <p class="chapter-lead">Search or filter across every sentence in Class 4 without leaving your linear study flow.</p>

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
