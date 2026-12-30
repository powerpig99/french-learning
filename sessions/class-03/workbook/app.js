/* ==========================================================================
   Class 3 French Guided Workbook — Linear Chapter Engine
   (Cours de français 3 — 25 Slides: Class 2 Recall, Days/Months/Dates,
    Telling Time 12h/24h, Daily Routine & Frequency, Aller & Futur Proche,
    Places/Countries, Reflexive Verbs, Time Prepositions & French Culture)
   ========================================================================== */

(function () {
  "use strict";

  const DATA = window.CLASS_03_DATA;
  if (!DATA) {
    document.body.innerHTML =
      "<div style='padding:40px;font-family:sans-serif;'><h2>Missing data.js</h2><p>Run <code>uv run --with edge-tts --with genanki python3 scripts/build_class_03.py</code> first.</p></div>";
    return;
  }

  const STORAGE_KEY = "french_class03_guided_v1";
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
    dates: {
      todayDow: "mardi",
      todayDay: 27,
      todayMonth: "décembre",
      myDay: 12,
      myMonth: "mars",
      fam1Label: "ma mère",
      fam1Day: 1,
      fam1Month: "mai",
      fam2Label: "mon père",
      fam2Day: 14,
      fam2Month: "juillet",
    },
    routine: {
      wake: "sept heures",
      breakfast: "sept heures et demie",
      work: "huit heures et demie",
      lunch: "midi et demi",
      home: "dix-huit heures",
      dinner: "vingt heures",
      bed: "vingt-trois heures",
      tvFreq: "jamais",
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
        dates: { ...DEFAULT_STATE.dates, ...(parsed.dates || {}) },
        routine: { ...DEFAULT_STATE.routine, ...(parsed.routine || {}) },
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

  function frenchDayWord(n) {
    const num = Math.max(1, Math.min(31, parseInt(n, 10) || 1));
    if (num === 1) return "premier (1er)";
    const map = {
      2: "deux", 3: "trois", 4: "quatre", 5: "cinq", 6: "six", 7: "sept", 8: "huit", 9: "neuf",
      10: "dix", 11: "onze", 12: "douze", 13: "treize", 14: "quatorze", 15: "quinze", 16: "seize",
      17: "dix-sept", 18: "dix-huit", 19: "dix-neuf", 20: "vingt", 21: "vingt-et-un", 22: "vingt-deux",
      23: "vingt-trois", 24: "vingt-quatre", 25: "vingt-cinq", 26: "vingt-six", 27: "vingt-sept",
      28: "vingt-huit", 29: "vingt-neuf", 30: "trente", 31: "trente-et-un",
    };
    return `${map[num] || num} (${num})`;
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
  // Reusable Component 4: Read-Aloud Audio Passage Studio (Sophie & Routine)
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
      title: "Day 1 — Class 2 Recall & Calendar Mastery",
      goal: "Clear all 8 Class 2 recall exercises (Slides 2–9) and nail French days, months, seasons, and dates ('le premier', 'mars', 'août').",
      chapter: "ch1",
      chapterLabel: "Open Chapter 1: Class 2 Recall → then Chapter 2",
      drill: "Complete Recall Ex. 1–7 + Sophie True/False, then build today's date & family birthdays in Chapter 2.",
      anki: `Keep Class 1 & 2 due reviews green + unlock Class03::01_Class2_Recall_Warmup + 02_Days_Months_Seasons_Dates (${catCount("01_Class2_Recall_Warmup", "02_Days_Months_Seasons_Dates")} new cards).`,
      duolingo: "Say every Duolingo date, day, and season aloud without capitalizing days or months!",
    },
    {
      day: 2,
      title: "Day 2 — Telling Time by Ear (12h & 24h)",
      goal: "Understand and speak both 12h conversational times (et quart / et demie / moins le quart / midi / minuit) and 24h official schedules.",
      chapter: "ch3",
      chapterLabel: "Open Chapter 3: Telling Time (12h & 24h)",
      drill: `Shadow all ${catCount("03_Telling_Time_12h_24h")} time sentences (watch neuf‿heures [v]!) and hit 90%+ on the Interactive Clock & Time Ear Trainer.`,
      anki: `Review due cards + unlock 03_Telling_Time_12h_24h + 04_Daily_Routine_Frequency (${catCount("03_Telling_Time_12h_24h", "04_Daily_Routine_Frequency")} new cards).`,
      duolingo: "Every time you glance at a clock today, say the time aloud in both 12h and 24h French!",
    },
    {
      day: 3,
      title: "Day 3 — Daily Routine, Frequency & Dentist Appointment",
      goal: "Narrate your full 7-sentence daily routine aloud (se lever, prendre, ne… jamais) and book an appointment on the phone.",
      chapter: "ch4",
      chapterLabel: "Open Chapter 4: Routine & Schedules",
      drill: "Shadow Slide 15's routine passage ×5, craft your real schedule in the Routine Builder, and rehearse Slide 17's Dentist Dialogue.",
      anki: `Review due cards + unlock 05_Schedule_QA_Appointments + 06_Aller_Futur_Proche (${catCount("05_Schedule_QA_Appointments", "06_Aller_Futur_Proche")} new cards).`,
      duolingo: "Narrate each morning/evening action you actually do in French ('Je prends le petit-déjeuner…')!",
    },
    {
      day: 4,
      title: "Day 4 — Aller, Futur Proche & Places/Countries",
      goal: "Conjugate 'aller' automatically, form affirmative & negative futur proche, and nail au / à la / à l' / en / aux / du / des.",
      chapter: "ch5",
      chapterLabel: "Open Chapter 5: Aller, Future & Places",
      drill: "Complete the Aller & Futur Proche Drill and Places & Countries Drill, then speak 5 real weekend plans aloud.",
      anki: `Review due cards + unlock 07_Places_Countries_Prepositions + 08_Reflexive_Verbs_Pronominaux (${catCount("07_Places_Countries_Prepositions", "08_Reflexive_Verbs_Pronominaux")} new cards).`,
      duolingo: "Whenever you see a city or country, practice BOTH going there (au/en/aux) AND coming from there (du/de/des)!",
    },
    {
      day: 5,
      title: "Day 5 — Reflexive Verbs & Time Prepositions",
      goal: "Place reflexive pronouns cleanly in negative & futur proche ('je ne me lève pas', 'je vais me lever') and lock in 'au printemps' & 'le lundi' vs 'lundi'.",
      chapter: "ch6",
      chapterLabel: "Open Chapter 6: Reflexives & Time Prep.",
      drill: "Complete both Chapter 6 written drills + build a 10+ streak on the Rapid-Fire Grammar Reflex Drill across all 4 tabs!",
      anki: `Unlock final tags: 09_Time_Prepositions_Habits + 10_French_Culture_Real_Life (${catCount("09_Time_Prepositions_Habits", "10_French_Culture_Real_Life")} new cards — all ${TOTAL_CARDS} active!).`,
      duolingo: "Try transforming positive reflexive sentences aloud into negative ones ('ne' before pronoun!).",
    },
    {
      day: 6,
      title: "Day 6 — French Culture & Immersion Role-Plays",
      goal: "Navigate French work/shop/meal hours, l'apéro, 'métro, boulot, dodo', and hold all 4 live multi-turn role-plays with text hidden.",
      chapter: "ch7",
      chapterLabel: "Open Chapter 7: Culture & Dress Rehearsal",
      drill: "Complete all 4 Role-Plays (Dentist Call, Tutor Warm-Up, Weekend & L'Apéro, French Hours & Trains) with Hide Text: ON.",
      anki: "Zero new cards — clear 100% of due reviews across Classes 1, 2 & 3 and shadow any 'Again/Hard' cards aloud.",
      duolingo: "Record a 60-second voice memo narrating your daily routine + your weekend plans!",
    },
    {
      day: 7,
      title: "Day 7 — Class 4 Dress Rehearsal",
      goal: "Score 90%+ on the 16-question Class 4 Readiness Mock Test and walk into Class 4 speaking automatically.",
      chapter: "ch7",
      chapterLabel: "Open Chapter 7: Culture & Dress Rehearsal",
      drill: "Take the 16-Question Mock Test (including audio ear checks) + 10 fast rounds of the Clock Ear Trainer (Ch. 3).",
      anki: "Finish all due reviews (~20 min) — every time liaison, reflexive, and preposition should feel automatic now!",
      duolingo: "Relaxed Duolingo review before Class 4. Bravo !",
    },
  ];

  function renderPlan(root) {
    const d = DAYS.find((x) => x.day === state.activeDay) || DAYS[0];
    const isDayDone = state.completedDays.includes(d.day);

    root.innerHTML = `
      <div class="chapter-eyebrow">Guided 7-Day Companion · Cours de français 3 (25 Slides)</div>
      <h2 class="chapter-title">Today's Study Plan</h2>
      <p class="chapter-lead">One calm linear path through all 25 slides of Class 3: Class 2 recall, dates &amp; calendar, 12h/24h time, daily routine &amp; appointments, <code>aller</code> + <code>futur proche</code>, places/countries, reflexive verbs, time prepositions, and French culture.</p>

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
            <div style="font-weight:700; font-size:15px;">Duolingo &amp; real-world overflow</div>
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
        <summary>🔑 5 Signature Class 3 Pronunciation &amp; Grammar Traps (Watch Everywhere!)</summary>
        <ul style="padding-left:18px; margin:0; font-size:14px; color:var(--ink-muted); display:flex; flex-direction:column; gap:7px;">
          <li><strong style="color:var(--ink);">Calendar traps:</strong> No capitals for days/months! Always <strong><code>le premier</code></strong> for the 1st; audible <code>s</code> in <strong><code>mars</code></strong> (<code>/maʁs/</code>); <strong><code>août</code></strong> = <code>/ut/</code>; silent <code>m</code> in <strong><code>automne</code></strong> (<code>/o.tɔn/</code>).</li>
          <li><strong style="color:var(--ink);">Time liaisons &amp; 12h vs. 24h:</strong> <strong><code>neuf‿heures</code></strong> voices to <code>[v]</code> (<em>nuh-VUHR</em>); never add <code>heures</code> after <code>midi / minuit</code>; use exact minutes in 24h (<em>quatorze heures quarante-cinq</em>).</li>
          <li><strong style="color:var(--ink);"><code>ne … jamais</code> &amp; reflexive negation:</strong> <code>ne … jamais</code> REPLACES <code>pas</code> (<em>Je ne regarde jamais la télé</em>); in reflexives, <code>ne</code> goes BEFORE the pronoun (<em>Je <strong>ne</strong> me lève <strong>pas</strong> tôt</em>).</li>
          <li><strong style="color:var(--ink);"><code>ils vont</code> vs. <code>ils ont</code> &amp; place contractions:</strong> Crisp <code>[v]</code> in <code>ils vont</code> (they go)! Contract <code>à + le → au</code>, <code>à + les → aux</code>, and <code>de + le → du</code>, <code>de + les → des</code>.</li>
          <li><strong style="color:var(--ink);"><code>le lundi</code> vs. <code>lundi</code> &amp; <code>au printemps</code>:</strong> <code>le lundi</code> = every Monday (habit); bare <code>lundi</code> = this coming Monday. Seasons take <code>en</code> EXCEPT <strong><code>au printemps</code></strong>!</li>
        </ul>
      </details>

      <details class="clean-details">
        <summary>🗂️ Anki Setup Reminder (${TOTAL_CARDS} Sentences · ${TOTAL_CARDS * 3} Cards · ${TOTAL_CARDS * 2} Embedded Audio Clips)</summary>
        <p style="margin:0; font-size:14px; color:var(--ink-muted);">
          Synced automatically via AnkiConnect (or import <a href="../anki/class-03-french-mastery.apkg" download style="color:var(--accent); font-weight:600;"><code>class-03-french-mastery.apkg</code></a>) under <code>French Tutoring::Class 03</code> right alongside Classes 1 &amp; 2! Each sentence generates <strong>3 cards</strong>: Recognition (FR → EN), Dictation (Audio → Type FR), and Production (EN → Type FR) with a clickable French accent bar. Set <strong>${DAILY_NEW} new cards/day</strong> with <strong>FSRS</strong> (0.90 retention).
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
  // CHAPTER 1: CLASS 2 RECALL WARM-UP (Slides 2–9)
  // =========================================================================
  function renderCh1(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 1 · Slides 2–9 (Exercices de rappel du second cours)</div>
      <h2 class="chapter-title">Class 2 Recall Warm-Up</h2>
      <p class="chapter-lead">Your tutor opened Class 3 with 8 focused Class 2 recall exercises: articles, plurals, possessives, <code>pas de</code> negation, numbers 61–100, family riddles, and Sophie's reading comprehension text.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slides 2–4</div><h3 class="step-title">Articles &amp; Plurals (Ex. 1–3)</h3></div>
        </div>
        <div id="ch1Ex1"></div>
        <div id="ch1Ex2"></div>
        <div id="ch1Ex3"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slides 5–6</div><h3 class="step-title">Possessives &amp; <code>pas de</code> Negation (Ex. 4–5)</h3></div>
        </div>
        <div id="ch1Ex4"></div>
        <div id="ch1Ex5"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Slides 7–8</div><h3 class="step-title">Numbers 61–100 &amp; Family Riddles (Ex. 6–7)</h3></div>
        </div>
        <div id="ch1Ex6"></div>
        <div id="ch1Ex7"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Slide 9 · Exercice 8</div>
            <h3 class="step-title">Vrai ou faux — Sophie</h3>
            <p class="step-sub">Listen to Sophie first, shadow each sentence (watch new adjective <code>drôle</code> = funny!), then answer the 5 True / False checks.</p>
          </div>
        </div>
        <div id="ch1SophieStudio"></div>
        <div id="ch1SophieTF" class="panel"></div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: All ${catCount("01_Class2_Recall_Warmup")} Class 2 Recall Sentences</summary>
          <div id="ch1Phrases"></div>
        </details>
      </div>

      ${chapterFooterHtml("ch1", `Class03::01_Class2_Recall_Warmup (${catCount("01_Class2_Recall_Warmup")} cards)`, "ch2", "2. Days, Months & Dates")}
    `;

    mountExercise(document.getElementById("ch1Ex1"), "recall_ex1");
    mountExercise(document.getElementById("ch1Ex2"), "recall_ex2");
    mountExercise(document.getElementById("ch1Ex3"), "recall_ex3");
    mountExercise(document.getElementById("ch1Ex4"), "recall_ex4");
    mountExercise(document.getElementById("ch1Ex5"), "recall_ex5");
    mountExercise(document.getElementById("ch1Ex6"), "recall_ex6");
    mountExercise(document.getElementById("ch1Ex7"), "recall_ex7");
    mountPassageStudio(document.getElementById("ch1SophieStudio"), DATA.sophie);
    mountTrueFalse(document.getElementById("ch1SophieTF"), DATA.sophie.questions, "True or False? (Slide 9 — Sophie)");
    mountPhraseList(document.getElementById("ch1Phrases"), cardsByCat("01_Class2_Recall_Warmup"), {
      title: `Class 2 Recall & Sophie Sentences (${catCount("01_Class2_Recall_Warmup")})`,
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
  // CHAPTER 2: DAYS, MONTHS, SEASONS & DATES (Slides 10–11)
  // =========================================================================
  function renderCh2(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 2 · Slides 10–11 (Partie I — Les jours, les mois et la date)</div>
      <h2 class="chapter-title">Days, Months, Seasons &amp; Dates</h2>
      <p class="chapter-lead">Master the French calendar with zero capitalization slips, lock in the critical pronunciations of <code>mars</code>, <code>août</code>, and <code>automne</code>, and practice giving today's date and family birthdays aloud.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Calendar Reference &amp; Date Questions</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Group</th><th>French (Pas de majuscule !)</th><th>Key Spoken Cues</th></tr></thead>
            <tbody>
              <tr>
                <td><strong>Les jours</strong></td>
                <td>lundi · mardi · mercredi · jeudi · vendredi · samedi · dimanche</td>
                <td>All masculine · <code>le week-end</code> = samedi et dimanche</td>
              </tr>
              <tr>
                <td><strong>Les mois</strong></td>
                <td>janvier · février · <strong>mars</strong> ⚠️ · avril · mai · juin · juillet · <strong>août</strong> ⚠️ · septembre · octobre · novembre · décembre</td>
                <td><code>mars</code> = <code>/maʁs/</code> (audible <code>s</code>!) · <code>juillet</code> = <code>/ʒɥi.jɛ/</code> · <code>août</code> = <code>/ut/</code></td>
              </tr>
              <tr>
                <td><strong>Les saisons</strong></td>
                <td><strong>le printemps</strong> · <strong>l'été</strong> · <strong>l'automne</strong> ⚠️ · <strong>l'hiver</strong> ⚠️</td>
                <td>All masculine! <code>automne</code> = <code>/o.tɔn/</code> (silent <code>m</code>), <code>hiver</code> = <code>/i.vɛʁ/</code> (audible <code>r</code>)</td>
              </tr>
            </tbody>
          </table>
          <div class="callout warn">
            <strong>Pièges (Slide 11):</strong>
            For the 1st of ANY month, say <strong><code>le premier</code></strong> (<em>le 1er janvier = « le premier janvier »</em>), then <em>« le deux, le trois… »</em> for days 2–31. In <strong>« mars »</strong>, the final <strong>« s » IS pronounced</strong>!
          </div>
          <div class="callout info" style="margin-bottom:0;">
            <strong>3 Core Questions:</strong>
            <code>Quel jour sommes-nous ?</code> → <em>Nous sommes / On est mardi.</em> ·
            <code>Quelle est la date ?</code> → <em>C'est / On est le 25 décembre.</em> ·
            <code>Quand est votre anniversaire ?</code> → <em>Mon anniversaire est le 12 mars.</em>
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 1.5 · Ear Spotlight</div>
            <h3 class="step-title">🔊 Class 3 Pronunciation Trap Soundboard (Tap to Compare!)</h3>
            <p class="step-sub">Compare Class 3's 4 biggest sound traps back-to-back until every consonant and liaison clicks by ear.</p>
          </div>
        </div>
        <div id="ch2Traps" class="trap-grid"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 2 · Listen &amp; Shadow</div><h3 class="step-title">${catCount("02_Days_Months_Seasons_Dates")} Calendar, Season &amp; Date Sentences</h3></div>
        </div>
        <div id="ch2Phrases"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now (Slide 11 Activité)</div>
            <h3 class="step-title">Today's Date &amp; Family Birthdays Builder</h3>
            <p class="step-sub">Automatically applies the <strong><code>le premier (1er)</code></strong> rule — build your script, then say all 3 answers aloud!</p>
          </div>
        </div>
        <div class="panel" id="ch2DateBuilder"></div>
        <div id="ch2Situations"></div>
      </div>

      ${chapterFooterHtml("ch2", `Class03::02_Days_Months_Seasons_Dates (${catCount("02_Days_Months_Seasons_Dates")} cards)`, "ch3", "3. Telling Time (12h & 24h)")}
    `;

    mountPronTraps(document.getElementById("ch2Traps"));
    mountPhraseList(document.getElementById("ch2Phrases"), cardsByCat("02_Days_Months_Seasons_Dates"), {
      title: `Jours, mois, saisons & dates (${catCount("02_Days_Months_Seasons_Dates")})`,
    });
    mountDateBuilder(document.getElementById("ch2DateBuilder"));
    mountSituationDrill(
      document.getElementById("ch2Situations"),
      DATA.situations.filter((s) => s.category === "Dates")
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

  function mountDateBuilder(box) {
    const days = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"];
    const months = [
      "janvier", "février", "mars", "avril", "mai", "juin",
      "juillet", "août", "septembre", "octobre", "novembre", "décembre",
    ];
    const dayOpts = days.map((x) => `<option value="${x}">${x}</option>`).join("");
    const monthOpts = months.map((x) => `<option value="${x}">${x}</option>`).join("");
    const numOpts = Array.from({ length: 31 }, (_, i) => i + 1)
      .map((n) => `<option value="${n}">${n === 1 ? "1 (1er · premier)" : n}</option>`)
      .join("");
    const famOpts = ["ma mère", "mon père", "ma sœur", "mon frère", "ma femme", "mon mari", "mon fils", "ma fille"]
      .map((x) => `<option value="${x}">${x}</option>`)
      .join("");

    box.innerHTML = `
      <div class="form-grid">
        <div class="field"><label for="dbDow">Today's Day</label><select id="dbDow" class="select-input">${dayOpts}</select></div>
        <div class="field"><label for="dbTDay">Today's Date</label><select id="dbTDay" class="select-input">${numOpts}</select></div>
        <div class="field"><label for="dbTMon">Today's Month</label><select id="dbTMon" class="select-input">${monthOpts}</select></div>
        <div class="field"><label for="dbMDay">Your Birthday (Day)</label><select id="dbMDay" class="select-input">${numOpts}</select></div>
        <div class="field"><label for="dbMMon">Your Birthday (Month)</label><select id="dbMMon" class="select-input">${monthOpts}</select></div>
        <div class="field"><label for="dbF1L">Family Member 1</label><select id="dbF1L" class="select-input">${famOpts}</select></div>
        <div class="field"><label for="dbF1D">Member 1 Day</label><select id="dbF1D" class="select-input">${numOpts}</select></div>
        <div class="field"><label for="dbF1M">Member 1 Month</label><select id="dbF1M" class="select-input">${monthOpts}</select></div>
        <div class="field"><label for="dbF2L">Family Member 2</label><select id="dbF2L" class="select-input">${famOpts}</select></div>
        <div class="field"><label for="dbF2D">Member 2 Day</label><select id="dbF2D" class="select-input">${numOpts}</select></div>
        <div class="field"><label for="dbF2M">Member 2 Month</label><select id="dbF2M" class="select-input">${monthOpts}</select></div>
      </div>
      <div class="script-output" id="dbOut"></div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center;">
        <button class="btn btn-sm btn-primary" id="btnCopyDates" type="button">📋 Copy Birthday Script</button>
        <button class="btn btn-sm btn-soft" id="btnHearDateModel" type="button">▶ Hear Tutor Date Model (c03_022)</button>
        <span id="dbMsg" style="font-size:13px; color:var(--sage); font-weight:600;"></span>
      </div>
    `;

    const els = {
      todayDow: box.querySelector("#dbDow"),
      todayDay: box.querySelector("#dbTDay"),
      todayMonth: box.querySelector("#dbTMon"),
      myDay: box.querySelector("#dbMDay"),
      myMonth: box.querySelector("#dbMMon"),
      fam1Label: box.querySelector("#dbF1L"),
      fam1Day: box.querySelector("#dbF1D"),
      fam1Month: box.querySelector("#dbF1M"),
      fam2Label: box.querySelector("#dbF2L"),
      fam2Day: box.querySelector("#dbF2D"),
      fam2Month: box.querySelector("#dbF2M"),
    };
    Object.keys(els).forEach((k) => (els[k].value = String(state.dates[k])));

    let plainOut = "";
    function refresh() {
      Object.keys(els).forEach((k) => {
        state.dates[k] = k.endsWith("Day") ? Number(els[k].value) : els[k].value;
      });
      saveState();
      const s1 = `Aujourd'hui, on est ${els.todayDow.value}, le ${frenchDayWord(els.todayDay.value)} ${els.todayMonth.value}.`;
      const s2 = `Mon anniversaire est le ${frenchDayWord(els.myDay.value)} ${els.myMonth.value}.`;
      const s3 = `L'anniversaire de ${els.fam1Label.value} est le ${frenchDayWord(els.fam1Day.value)} ${els.fam1Month.value}, et l'anniversaire de ${els.fam2Label.value} est le ${frenchDayWord(els.fam2Day.value)} ${els.fam2Month.value}.`;
      plainOut = `« ${s1}\n${s2}\n${s3} »`;
      box.querySelector("#dbOut").innerHTML = `« ${esc(s1)}<br/>${esc(s2)}<br/>${esc(s3)} »`;
    }

    Object.values(els).forEach((el) => el.addEventListener("change", refresh));
    box.querySelector("#btnCopyDates").addEventListener("click", () => {
      navigator.clipboard?.writeText(plainOut).then(() => {
        const msg = box.querySelector("#dbMsg");
        msg.textContent = "✓ Copied!";
        setTimeout(() => (msg.textContent = ""), 2000);
      });
    });
    box.querySelector("#btnHearDateModel").addEventListener("click", (e) => {
      playAudio(cardsById["c03_022"].audioNormal, e.currentTarget);
    });
    refresh();
  }

  // =========================================================================
  // CHAPTER 3: TELLING TIME (12h & 24h) (Slides 12–13)
  // =========================================================================
  function renderCh3(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 3 · Slides 12–13 (Partie I — L'heure)</div>
      <h2 class="chapter-title">Telling Time (12h Speech &amp; 24h Schedules)</h2>
      <p class="chapter-lead">Master <code>Quelle heure est-il ?</code>, quarter/half/minus expressions, <code>midi / minuit</code>, mandatory time liaisons (<code>neuf‿heures</code> <code>[v]</code>!), and official 24-hour schedules — then train your ear on the Clock Ear Trainer.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">12h Spoken vs. 24h Official Clock</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Clock</th><th>12h Everyday Speech</th><th>24h Official / Train</th><th>Rule / Liaison</th></tr></thead>
            <tbody>
              <tr><td><strong>01:00 / 13:00</strong></td><td>Il est <strong>une heure</strong>.</td><td>treize heures</td><td>Feminine singular (no <code>-s</code>)</td></tr>
              <tr><td><strong>08:15 / 20:15</strong></td><td>huit heures <strong>et quart</strong></td><td>vingt heures quinze</td><td>Never use <code>et quart</code> in 24h!</td></tr>
              <tr><td><strong>08:30 / 20:30</strong></td><td>huit heures <strong>et demie</strong></td><td>vingt heures trente</td><td>Fem. <code>demie</code> (but masc. <code>midi et demi</code>!)</td></tr>
              <tr><td><strong>08:45 / 14:45</strong></td><td>neuf heures <strong>moins le quart</strong></td><td>quatorze heures quarante-cinq</td><td>Next hour + <code>moins le quart</code> · <code>neuf‿heures</code> <code>[v]</code>!</td></tr>
              <tr><td><strong>08:50 / 20:50</strong></td><td>neuf heures <strong>moins dix</strong></td><td>vingt heures cinquante</td><td>Next hour + <code>moins + minutes</code></td></tr>
              <tr><td><strong>12:00 / 00:00</strong></td><td>Il est <strong>midi</strong> / <strong>minuit</strong></td><td>douze heures / zéro heure</td><td>Never add <code>heures</code> after <code>midi / minuit</code>!</td></tr>
            </tbody>
          </table>
          <div class="callout info" style="margin-bottom:0;">
            <strong>Clarify time of day (12h):</strong> <code>7 heures du matin</code> · <code>3 heures de l'après-midi</code> · <code>9 heures du soir</code>. ·
            <strong>Scheduling:</strong> <code>À quelle heure ?</code> → <strong><code>À</code></strong> <em>huit heures</em> (<em>Le cours commence à dix heures</em>).
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Ear Training</div>
            <h3 class="step-title">⏰ Interactive Clock &amp; Time Ear Trainer (12h &amp; 24h)</h3>
            <p class="step-sub">Press Play without reading — catch the exact digital clock time from native French speech alone!</p>
          </div>
        </div>
        <div id="ch3TimeEar" class="panel"></div>
        <details class="clean-details">
          <summary>🎧 Compare All 12 Clock Clips Side-by-Side (12h &amp; 24h)</summary>
          <div id="ch3TimeTable"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 3 · Listen, Shadow &amp; React</div><h3 class="step-title">${catCount("03_Telling_Time_12h_24h")} Time Sentences &amp; 3.5s Time Reflexes</h3></div>
        </div>
        <div id="ch3Phrases"></div>
        <div id="ch3Situations"></div>
      </div>

      ${chapterFooterHtml("ch3", `Class03::03_Telling_Time_12h_24h (${catCount("03_Telling_Time_12h_24h")} cards)`, "ch4", "4. Routine & Schedules")}
    `;

    mountTimeEarTrainer(document.getElementById("ch3TimeEar"));
    mountTimeTable(document.getElementById("ch3TimeTable"));
    mountPhraseList(document.getElementById("ch3Phrases"), cardsByCat("03_Telling_Time_12h_24h"), {
      title: `L'heure : 12 h & 24 h (${catCount("03_Telling_Time_12h_24h")})`,
    });
    mountSituationDrill(
      document.getElementById("ch3Situations"),
      DATA.situations.filter((s) => s.category === "Time")
    );
    bindChapterFooter(root);
  }

  function mountTimeEarTrainer(box) {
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
      return modeFilter === "ALL" ? DATA.timeEarItems : DATA.timeEarItems.filter((x) => x.mode === modeFilter);
    }

    function nextRound(autoPlay) {
      const p = pool();
      let target = p[Math.floor(Math.random() * p.length)];
      if (curr && p.length > 1 && target.id === curr.id) {
        target = p[(p.indexOf(target) + 1) % p.length];
      }
      curr = target;
      const distractors = DATA.timeEarItems
        .filter((x) => x.id !== target.id)
        .sort(() => Math.random() - 0.5)
        .slice(0, 3);
      choices = [target, ...distractors].sort(() => Math.random() - 0.5);
      answered = false;
      picked = null;
      fb = "";
      draw();
      if (autoPlay) playAudio(curr.audio, box.querySelector(".te-play"));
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
            ${["ALL", "12h", "24h"].map((m) => `<button type="button" class="day-pill te-mode ${modeFilter === m ? "active" : ""}" data-m="${m}">${m === "ALL" ? "All Clocks (12)" : m + " Style"}</button>`).join("")}
          </div>
          <div style="display:flex; gap:6px;">
            <span class="badge badge-sage">🔥 ${streak}</span>
            <span class="badge badge-soft">${ok}/${total} (${acc}%)</span>
          </div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px;">
          <button class="btn btn-primary te-play" type="button">🔊 Play Mystery Time</button>
          <button class="btn te-slow" type="button">🐢 Slow (0.75×)</button>
          <button class="btn btn-soft te-next" type="button">Next Time →</button>
        </div>
        <div class="mc-options">
          ${choices
            .map((ch) => {
              let cls = "";
              if (answered) {
                if (ch.id === curr.id) cls = "correct";
                else if (ch.id === picked) cls = "wrong";
              }
              return `<button type="button" class="mc-btn clock-option te-pick ${cls}" data-id="${ch.id}" ${answered ? "disabled" : ""}>
                ${esc(ch.display)}
                <div style="font-family:var(--font-sans); font-size:11.5px; font-weight:600; color:var(--ink-muted); margin-top:2px;">${esc(ch.mode)}</div>
              </button>`;
            })
            .join("")}
        </div>
        ${fb}
      `;

      box.querySelectorAll(".te-mode").forEach((b) =>
        b.addEventListener("click", () => {
          modeFilter = b.dataset.m;
          nextRound(false);
        })
      );
      box.querySelector(".te-play").addEventListener("click", (e) => playAudio(curr.audio, e.currentTarget));
      box.querySelector(".te-slow").addEventListener("click", (e) => playAudio(curr.audioSlow, e.currentTarget));
      box.querySelector(".te-next").addEventListener("click", () => nextRound(true));
      box.querySelectorAll(".te-pick").forEach((b) =>
        b.addEventListener("click", () => pickChoice(b.dataset.id))
      );
    }

    draw();
  }

  function mountTimeTable(container) {
    container.innerHTML = `
      <table class="data-table">
        <thead><tr><th>Clock</th><th>French Spoken</th><th>Note</th></tr></thead>
        <tbody>
          ${DATA.timeEarItems
            .map(
              (te) => `
            <tr>
              <td><strong><code>${esc(te.display)}</code></strong> <span class="badge badge-soft">${esc(te.mode)}</span></td>
              <td>
                <button type="button" class="btn btn-sm btn-soft tt-btn" data-src="${te.audio}">▶ ${esc(te.french)}</button><br/>
                <span class="p-ipa">${esc(te.ipa)}</span>
              </td>
              <td style="font-size:13px; color:var(--ink-muted);">${esc(te.cue)}</td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    `;
    container.querySelectorAll(".tt-btn").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
  }

  // =========================================================================
  // CHAPTER 4: DAILY ROUTINE, FREQUENCY & SCHEDULES (Slides 14–17)
  // =========================================================================
  function renderCh4(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 4 · Slides 14–17 (La routine, la fréquence &amp; rendez-vous)</div>
      <h2 class="chapter-title">Daily Routine, Frequency &amp; Appointments</h2>
      <p class="chapter-lead">Shadow Slide 15's full daily routine, build and memorize YOUR own schedule, master the frequency ladder (<code>toujours → ne… jamais</code>), and rehearse Slide 17's dentist appointment phone call.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Routine Verbs, <code>tôt ≠ tard</code> &amp; Frequency Ladder</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">Core Routine Verbs (Slide 14)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>se lever</strong> / <strong>se coucher</strong></td><td>to get up / to go to bed</td></tr>
                <tr><td><strong>prendre le petit-déjeuner</strong></td><td>to have breakfast (<em>je prends, nous prenons</em>)</td></tr>
                <tr><td><strong>aller au travail</strong> · <strong>travailler</strong></td><td>to go to work · to work</td></tr>
                <tr><td><strong>déjeuner</strong> · <strong>dîner</strong></td><td>to have lunch · to have dinner</td></tr>
                <tr><td><strong>rentrer à la maison</strong></td><td>to go/return home</td></tr>
                <tr><td><strong>regarder la télé</strong></td><td>to watch TV</td></tr>
              </tbody>
            </table>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">Frequency Ladder &amp; Moments (Slides 14–15)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>toujours</strong> (100%)</td><td>always</td></tr>
                <tr><td><strong>souvent</strong> (~75%)</td><td>often</td></tr>
                <tr><td><strong>parfois</strong> (~40%)</td><td>sometimes</td></tr>
                <tr><td><strong>rarement</strong> (~15%)</td><td>rarely</td></tr>
                <tr><td><strong>ne … jamais</strong> (0%) ⚠️</td><td>never (<strong>NO <code>pas</code>!</strong>)</td></tr>
              </tbody>
            </table>
            <div class="callout warn" style="margin-bottom:0;">
              <strong><code>tôt</code> ≠ <code>tard</code>:</strong> <em>Je me lève <strong>tôt</strong></em> (early). <em>Je me couche <strong>tard</strong></em> (late). ·
              <strong>Never:</strong> <em>Je <strong>ne</strong> regarde <strong>jamais</strong> la télé.</em>
            </div>
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Shadow Model (Slide 15 Activité)</div>
            <h3 class="step-title">Daily Routine Audio Passage Studio</h3>
          </div>
        </div>
        <div id="ch4RoutineStudio"></div>
        <div class="panel" id="ch4RoutineBuilder"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Slide 17 Mini-Dialogue &amp; Phrases</div>
            <h3 class="step-title">Dentist Appointment Audio Studio &amp; ${catCount("04_Daily_Routine_Frequency", "05_Schedule_QA_Appointments")} Routine/Schedule Phrases</h3>
          </div>
        </div>
        <div class="panel" id="ch4DentistStudio"></div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("04_Daily_Routine_Frequency")} Daily Routine &amp; Frequency Sentences</summary>
          <div id="ch4RoutinePhrases"></div>
        </details>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("05_Schedule_QA_Appointments")} Schedule Q&amp;A &amp; Appointment Sentences</summary>
          <div id="ch4SchedPhrases"></div>
        </details>
        <div id="ch4Situations"></div>
      </div>

      ${chapterFooterHtml("ch4", `Class03::04_Daily_Routine_Frequency + 05_Schedule_QA_Appointments (${catCount("04_Daily_Routine_Frequency", "05_Schedule_QA_Appointments")} cards)`, "ch5", "5. Aller, Future & Places")}
    `;

    mountPassageStudio(document.getElementById("ch4RoutineStudio"), DATA.routinePassage);
    mountRoutineBuilder(document.getElementById("ch4RoutineBuilder"));
    mountDentistStudio(document.getElementById("ch4DentistStudio"));
    mountPhraseList(document.getElementById("ch4RoutinePhrases"), cardsByCat("04_Daily_Routine_Frequency"), {
      title: `La routine & la fréquence (${catCount("04_Daily_Routine_Frequency")})`,
    });
    mountPhraseList(document.getElementById("ch4SchedPhrases"), cardsByCat("05_Schedule_QA_Appointments"), {
      title: `Emploi du temps & rendez-vous (${catCount("05_Schedule_QA_Appointments")})`,
    });
    mountSituationDrill(
      document.getElementById("ch4Situations"),
      DATA.situations.filter((s) => s.category === "Routine")
    );
    bindChapterFooter(root);
  }

  function mountRoutineBuilder(box) {
    const wakeOpts = ["six heures", "six heures et demie", "sept heures", "sept heures et demie", "huit heures", "huit heures et demie"];
    const bfastOpts = ["sept heures", "sept heures et demie", "huit heures", "huit heures et quart", "neuf heures"];
    const workOpts = ["huit heures", "huit heures et demie", "neuf heures", "neuf heures et demie", "dix heures"];
    const lunchOpts = ["midi", "midi et demi", "treize heures", "treize heures trente"];
    const homeOpts = ["dix-sept heures", "dix-sept heures trente", "dix-huit heures", "dix-huit heures trente", "dix-neuf heures"];
    const dinOpts = ["dix-neuf heures", "dix-neuf heures trente", "vingt heures", "vingt heures trente", "vingt-et-une heures"];
    const bedOpts = ["vingt-deux heures", "vingt-deux heures trente", "vingt-trois heures", "vingt-trois heures trente", "minuit"];

    const opts = (arr) => arr.map((x) => `<option value="${esc(x)}">${esc(x)}</option>`).join("");

    box.innerHTML = `
      <strong style="display:block; font-size:15.5px; margin-bottom:4px;">🎙️ Build Your Own Daily Routine Script (Slide 15 &amp; 16)</strong>
      <div style="font-size:13.5px; color:var(--ink-muted); margin-bottom:12px;">Pick your real times and TV habit — then recite your personalized routine aloud without peeking!</div>
      <div class="form-grid">
        <div class="field"><label for="rbWake">Wake up (se lever)</label><select id="rbWake" class="select-input">${opts(wakeOpts)}</select></div>
        <div class="field"><label for="rbBfast">Breakfast</label><select id="rbBfast" class="select-input">${opts(bfastOpts)}</select></div>
        <div class="field"><label for="rbWork">Start work</label><select id="rbWork" class="select-input">${opts(workOpts)}</select></div>
        <div class="field"><label for="rbLunch">Lunch (déjeuner)</label><select id="rbLunch" class="select-input">${opts(lunchOpts)}</select></div>
        <div class="field"><label for="rbHome">Go home (rentrer)</label><select id="rbHome" class="select-input">${opts(homeOpts)}</select></div>
        <div class="field"><label for="rbDin">Dinner (dîner)</label><select id="rbDin" class="select-input">${opts(dinOpts)}</select></div>
        <div class="field"><label for="rbBed">Bedtime (se coucher)</label><select id="rbBed" class="select-input">${opts(bedOpts)}</select></div>
        <div class="field">
          <label for="rbTv">Watch TV frequency</label>
          <select id="rbTv" class="select-input">
            <option value="jamais">ne … jamais (never)</option>
            <option value="rarement">rarement (rarely)</option>
            <option value="parfois">parfois (sometimes)</option>
            <option value="souvent">souvent (often)</option>
            <option value="toujours">toujours (always)</option>
          </select>
        </div>
      </div>
      <div class="script-output" id="rbOut"></div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center;">
        <button class="btn btn-sm btn-primary" id="btnCopyRoutine" type="button">📋 Copy Routine Script</button>
        <button class="btn btn-sm btn-soft" id="btnHearRoutineModel" type="button">▶ Hear Slide 15 Model Rhythm</button>
        <span id="rbMsg" style="font-size:13px; color:var(--sage); font-weight:600;"></span>
      </div>
    `;

    const els = {
      wake: box.querySelector("#rbWake"),
      breakfast: box.querySelector("#rbBfast"),
      work: box.querySelector("#rbWork"),
      lunch: box.querySelector("#rbLunch"),
      home: box.querySelector("#rbHome"),
      dinner: box.querySelector("#rbDin"),
      bed: box.querySelector("#rbBed"),
      tvFreq: box.querySelector("#rbTv"),
    };
    Object.keys(els).forEach((k) => (els[k].value = state.routine[k]));

    function refresh() {
      Object.keys(els).forEach((k) => (state.routine[k] = els[k].value));
      saveState();
      const tvSentence =
        els.tvFreq.value === "jamais"
          ? "Le soir, je ne regarde jamais la télé."
          : `Le soir, je regarde ${els.tvFreq.value} la télé.`;
      box.querySelector("#rbOut").textContent =
        `« En semaine, je me lève à ${els.wake.value}. Je prends le petit-déjeuner à ${els.breakfast.value} et je vais au travail à ${els.work.value}. Je déjeune à ${els.lunch.value}. Je rentre à la maison à ${els.home.value} et je dîne à ${els.dinner.value}. ${tvSentence} Enfin, je me couche à ${els.bed.value}. »`;
    }

    Object.values(els).forEach((el) => el.addEventListener("change", refresh));
    box.querySelector("#btnCopyRoutine").addEventListener("click", () => {
      navigator.clipboard?.writeText(box.querySelector("#rbOut").textContent).then(() => {
        const msg = box.querySelector("#rbMsg");
        msg.textContent = "✓ Copied!";
        setTimeout(() => (msg.textContent = ""), 2000);
      });
    });
    box.querySelector("#btnHearRoutineModel").addEventListener("click", (e) => {
      playAudio(DATA.routinePassage.audioNormal, e.currentTarget);
    });
    refresh();
  }

  function mountDentistStudio(box) {
    const d = DATA.dentistDialogue;
    box.innerHTML = `
      <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
        <strong style="font-size:15.5px;">📞 ${esc(d.title)}</strong>
        <button class="btn btn-sm btn-primary btn-go" data-view="ch7" type="button">Practice Live in Ch. 7 Role-Play →</button>
      </div>
      <div>
        ${d.lines
          .map((ln) => {
            const c = cardsById[ln.card_id];
            return `
              <div class="dialogue-line">
                <div>
                  <span class="badge ${ln.speaker.startsWith("Patient") ? "badge-blue" : "badge-soft"}" style="margin-right:6px;">${esc(ln.speaker)}</span>
                  <strong style="font-size:15.5px;">« ${esc(c.french)} »</strong>
                  <div style="font-size:13px; color:var(--ink-muted); margin-top:2px;">${esc(c.english)} · <code>${esc(c.ipa)}</code></div>
                </div>
                <div style="display:flex; gap:5px; flex-shrink:0;">
                  <button type="button" class="btn btn-sm btn-primary dd-audio" data-src="${c.audioNormal}">▶</button>
                  <button type="button" class="btn btn-sm dd-audio" data-src="${c.audioSlow}">🐢</button>
                </div>
              </div>
            `;
          })
          .join("")}
      </div>
    `;
    box.querySelectorAll(".dd-audio").forEach((b) =>
      b.addEventListener("click", () => playAudio(b.dataset.src, b))
    );
  }

  // =========================================================================
  // CHAPTER 5: ALLER, FUTUR PROCHE & PLACES/COUNTRIES (Slides 18–20)
  // =========================================================================
  function renderCh5(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 5 · Slides 18–20 (Grammaire 1–3)</div>
      <h2 class="chapter-title"><code>Aller</code>, <code>Futur Proche</code> &amp; Places/Countries</h2>
      <p class="chapter-lead">Learn irregular <code>aller</code> by heart, talk effortlessly about immediate plans with <code>aller + infinitive</code>, and lock in French contractions for places, cities, and countries (<code>au / à la / à l' / en / aux</code> &amp; <code>de / d' / du / des</code>).</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.1 · Slides 18–19</div><h3 class="step-title">Le verbe <code>aller</code> &amp; Le futur proche</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">Le verbe <code>aller</code> (learn by heart!)</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>je vais</strong></td><td><code>/ʒə vɛ/</code> · <em>zhuh VEH</em></td></tr>
                <tr><td><strong>tu vas</strong></td><td><code>/ty va/</code> · <em>tü VAH</em></td></tr>
                <tr><td><strong>il / elle / on va</strong></td><td><code>/il va/</code> · <em>same sound as vas!</em></td></tr>
                <tr><td><strong>nous allons</strong></td><td><code>/nu.z‿a.lɔ̃/</code> · <code>[z]</code> liaison!</td></tr>
                <tr><td><strong>vous allez</strong></td><td><code>/vu.z‿a.le/</code> · <code>[z]</code> liaison!</td></tr>
                <tr><td><strong>ils / elles vont</strong></td><td><code>/il vɔ̃/</code> · crisp <code>[v]</code>!</td></tr>
              </tbody>
            </table>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">Le futur proche (<code>aller</code> + infinitive)</strong>
            <ul style="margin:0 0 10px; padding-left:18px; font-size:14px; display:flex; flex-direction:column; gap:5px;">
              <li><em>Je <strong>vais</strong> manger.</em> · <em>Nous <strong>allons</strong> travailler demain.</em></li>
              <li><em>Elle <strong>va</strong> parler à Jean.</em></li>
              <li><strong>Négation:</strong> <em>Je <strong>ne vais pas</strong> travailler ce week-end.</em> (<code>ne… pas</code> wraps <code>aller</code>!)</li>
            </ul>
            <div class="callout info" style="margin-bottom:0;">
              <strong>Future time markers:</strong> <code>demain</code> · <code>ce soir</code> · <code>ce week-end</code> · <code>la semaine prochaine</code> · <code>bientôt</code>.
            </div>
          </div>
        </div>
        <details class="clean-details" style="margin-top:14px;">
          <summary>🎧 Listen &amp; Shadow: ${catCount("06_Aller_Futur_Proche")} <code>Aller</code> &amp; <code>Futur Proche</code> Sentences</summary>
          <div id="ch5AllerPhrases"></div>
        </details>
        <div id="ch5ExAller"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.2 · Slide 20</div><h3 class="step-title"><code>À</code> + article, villes, pays &amp; <code>venir de</code></h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Category</th><th>Going / In</th><th>Coming From (<code>venir</code>)</th><th>Examples</th></tr></thead>
            <tbody>
              <tr><td><strong>Masc. sing. place</strong></td><td><strong>au</strong> (<code>à + le</code>)</td><td><strong>du</strong> (<code>de + le</code>)</td><td>au cinéma, au travail, au supermarché, au café</td></tr>
              <tr><td><strong>Fem. sing. place</strong></td><td><strong>à la</strong></td><td><strong>de la</strong></td><td>à la banque, à la gare, à la maison</td></tr>
              <tr><td><strong>Vowel / mute <code>h</code> place</strong></td><td><strong>à l'</strong></td><td><strong>de l'</strong></td><td>à l'école, à l'université</td></tr>
              <tr><td><strong>Cities</strong></td><td><strong>à</strong> (no article)</td><td><strong>de / d'</strong></td><td>à Paris, à Londres</td></tr>
              <tr><td><strong>Fem. or vowel country</strong></td><td><strong>en</strong></td><td><strong>de / d'</strong></td><td>en France, en Italie, en Espagne · de France, d'Italie</td></tr>
              <tr><td><strong>Masc. country</strong></td><td><strong>au</strong></td><td><strong>du</strong></td><td>au Canada, au Japon, au Brésil · du Canada</td></tr>
              <tr><td><strong>Plural country</strong></td><td><strong>aux</strong> (<code>à + les</code>)</td><td><strong>des</strong> (<code>de + les</code>)</td><td>aux États-Unis, aux Pays-Bas · des États-Unis</td></tr>
            </tbody>
          </table>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("07_Places_Countries_Prepositions")} Places, Cities &amp; Countries Sentences</summary>
          <div id="ch5PlacesPhrases"></div>
        </details>
        <div id="ch5ExPlaces"></div>
      </div>

      ${chapterFooterHtml("ch5", `Class03::06_Aller_Futur_Proche + 07_Places_Countries_Prepositions (${catCount("06_Aller_Futur_Proche", "07_Places_Countries_Prepositions")} cards)`, "ch6", "6. Reflexives & Time Prep.")}
    `;

    mountPhraseList(document.getElementById("ch5AllerPhrases"), cardsByCat("06_Aller_Futur_Proche"), {
      title: `Le verbe aller & le futur proche (${catCount("06_Aller_Futur_Proche")})`,
    });
    mountExercise(document.getElementById("ch5ExAller"), "c3_aller_fp");
    mountPhraseList(document.getElementById("ch5PlacesPhrases"), cardsByCat("07_Places_Countries_Prepositions"), {
      title: `À + article, villes, pays & venir de (${catCount("07_Places_Countries_Prepositions")})`,
    });
    mountExercise(document.getElementById("ch5ExPlaces"), "c3_places_countries");
    bindChapterFooter(root);
  }

  // =========================================================================
  // CHAPTER 6: REFLEXIVE VERBS & TIME PREPOSITIONS (Slides 21–22)
  // =========================================================================
  function renderCh6(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 6 · Slides 21–22 (Grammaire 4–5)</div>
      <h2 class="chapter-title">Reflexive Verbs &amp; Time Prepositions</h2>
      <p class="chapter-lead">Master French pronominal verbs (<code>se lever</code>, <code>se coucher</code>, <code>s'appeler</code>, <code>se reposer</code>), lock in time prepositions (especially <code>le lundi</code> vs. <code>lundi</code> and <code>au printemps</code>!), and push your streak on the 24-item Rapid-Fire Grammar Reflex Drill.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 6.1 · Slide 21</div><h3 class="step-title">Les verbes pronominaux (<code>se lever</code>)</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Subject</th><th><code>se lever</code></th><th>Negative (<code>ne … pas</code>)</th><th>Notes</th></tr></thead>
            <tbody>
              <tr><td><strong>je</strong></td><td>je <strong>me</strong> lève</td><td>je <strong>ne</strong> me lève <strong>pas</strong></td><td>Grave accent <code>è</code>!</td></tr>
              <tr><td><strong>tu</strong></td><td>tu <strong>te</strong> lèves</td><td>tu <strong>ne</strong> te lèves <strong>pas</strong></td><td>Vowel elision: <code>tu t'appelles</code></td></tr>
              <tr><td><strong>il / elle / on</strong></td><td>il <strong>se</strong> lève</td><td>il <strong>ne</strong> se lève <strong>pas</strong></td><td>Vowel elision: <code>il s'appelle</code></td></tr>
              <tr><td><strong>nous</strong></td><td>nous <strong>nous</strong> levons</td><td>nous <strong>ne</strong> nous levons <strong>pas</strong></td><td>Double <code>nous</code> · no accent!</td></tr>
              <tr><td><strong>vous</strong></td><td>vous <strong>vous</strong> levez</td><td>vous <strong>ne</strong> vous levez <strong>pas</strong></td><td>Double <code>vous</code> · no accent!</td></tr>
              <tr><td><strong>ils / elles</strong></td><td>ils <strong>se</strong> lèvent</td><td>ils <strong>ne</strong> se lèvent <strong>pas</strong></td><td>Silent <code>-ent</code> · back to <code>è</code>!</td></tr>
            </tbody>
          </table>
          <div class="callout warn" style="margin-bottom:0;">
            <strong>2 Golden Reflexive Rules:</strong>
            1) In negation, <strong><code>ne</code></strong> ALWAYS goes BEFORE the reflexive pronoun (<em>Je <strong>ne</strong> me lève <strong>pas</strong> tôt</em> — NEVER <s>Je me ne lève pas</s>). ·
            2) In futur proche, match the pronoun to the subject before the infinitive (<em>Je vais <strong>me</strong> lever tôt</em>).
          </div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("08_Reflexive_Verbs_Pronominaux")} Reflexive Verb Sentences</summary>
          <div id="ch6ReflPhrases"></div>
        </details>
        <div id="ch6ExRefl"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 6.2 · Slide 22</div><h3 class="step-title">Les prépositions de temps</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Preposition</th><th>Usage</th><th>Examples</th></tr></thead>
            <tbody>
              <tr><td><strong>à</strong> + heure</td><td>at a clock time</td><td>à huit heures · à midi · à onze heures et quart</td></tr>
              <tr><td><strong>le</strong> + jour vs. bare jour</td><td>every week vs. this coming day</td><td><strong>le lundi</strong> (every Mon.) ≠ <strong>lundi</strong> (this Mon.)</td></tr>
              <tr><td><strong>en</strong> + mois / saison</td><td>in a month / vowel season</td><td>en janvier · en été · en hiver · en automne</td></tr>
              <tr><td><strong>au</strong> + printemps ⚠️</td><td>ONLY season with <code>au</code>!</td><td><strong>au printemps</strong> (NEVER <s>en printemps</s>!)</td></tr>
              <tr><td><strong>le</strong> soir vs. <strong>ce</strong> soir</td><td>habit vs. tonight once</td><td><em>le matin / le soir</em> (habit) ≠ <em>ce soir</em> (tonight)</td></tr>
              <tr><td><strong>de … à …</strong></td><td>time range</td><td>de neuf heures à dix-sept heures</td></tr>
              <tr><td><strong>tous les …</strong></td><td>every [day / Monday]</td><td>tous les jours (<code>/tu le ʒuʁ/</code>) · tous les lundis</td></tr>
            </tbody>
          </table>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("09_Time_Prepositions_Habits")} Time Preposition Sentences</summary>
          <div id="ch6TimePhrases"></div>
        </details>
        <div id="ch6ExTraps"></div>
        <div id="ch6ReflexDrill"></div>
        <div id="ch6Situations"></div>
      </div>

      ${chapterFooterHtml("ch6", `Class03::08_Reflexive_Verbs_Pronominaux + 09_Time_Prepositions_Habits (${catCount("08_Reflexive_Verbs_Pronominaux", "09_Time_Prepositions_Habits")} cards)`, "ch7", "7. Culture & Dress Rehearsal")}
    `;

    mountPhraseList(document.getElementById("ch6ReflPhrases"), cardsByCat("08_Reflexive_Verbs_Pronominaux"), {
      title: `Les verbes pronominaux (${catCount("08_Reflexive_Verbs_Pronominaux")})`,
    });
    mountExercise(document.getElementById("ch6ExRefl"), "c3_reflexives");
    mountPhraseList(document.getElementById("ch6TimePhrases"), cardsByCat("09_Time_Prepositions_Habits"), {
      title: `Les prépositions de temps (${catCount("09_Time_Prepositions_Habits")})`,
    });
    mountExercise(document.getElementById("ch6ExTraps"), "c3_time_traps");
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
              <strong style="font-size:15.5px;">⚡ Rapid-Fire Class 3 Grammar Reflex Drill</strong>
              <div style="font-size:12.5px; color:var(--ink-muted);">Aller &amp; Futur Proche · Places &amp; Countries · Reflexive Verbs · Time Prepositions</div>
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
  // CHAPTER 7: FRENCH CULTURE & CLASS 4 DRESS REHEARSAL (Slides 23–25)
  // =========================================================================
  function renderCh7(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 7 · Slides 23–25 (Culture française &amp; Bravo !)</div>
      <h2 class="chapter-title">French Culture &amp; Class 4 Dress Rehearsal</h2>
      <p class="chapter-lead">Absorb everyday rhythms of life in France (35h week, Sunday closures, <code>l'apéro</code>, <em>métro, boulot, dodo</em>, 11 holidays), run all 4 immersion role-plays with text hidden, and aim for 90%+ on the Class 4 Readiness Mock Test.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Partie III (Slides 23–24)</div><h3 class="step-title">Culture française — Daily Rhythm &amp; Customs</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:6px;">💼 Work, Shops &amp; Museums (Slide 23)</strong>
            <ul style="margin:0; padding-left:18px; font-size:13.5px; color:var(--ink-muted); display:flex; flex-direction:column; gap:6px;">
              <li><strong style="color:var(--ink);">Horaires de travail:</strong> Offices typically 9 h–18 h · legal week = <strong>35 heures</strong> · <strong>5 semaines de congés payés</strong>/year.</li>
              <li><strong style="color:var(--ink);">Magasins:</strong> Open ~9 h–10 h, close ~19 h. Many <strong>closed Sundays</strong>, except <em>boulangeries</em> (morning), markets (weekends), and tourist zones.</li>
              <li><strong style="color:var(--ink);">Musées &amp; restaurants:</strong> Many museums close <strong>Monday or Tuesday</strong>; restaurants often close <strong>Monday</strong> (open Sunday!).</li>
            </ul>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:6px;">🍷 Meals, L'Apéro &amp; Public Holidays (Slide 24)</strong>
            <ul style="margin:0; padding-left:18px; font-size:13.5px; color:var(--ink-muted); display:flex; flex-direction:column; gap:6px;">
              <li><strong style="color:var(--ink);">Repas:</strong> <em>Déjeuner</em> 12 h–14 h · <em>Dîner</em> from 19 h 30 or 20 h.</li>
              <li><strong style="color:var(--ink);">L'apéro (18 h–19 h):</strong> Pre-dinner drink &amp; snacks (<em>grignoter</em>) with friends.</li>
              <li><strong style="color:var(--ink);">« Métro, boulot, dodo »:</strong> Commute, work (familiar), sleep (kids' word) = the daily grind!</li>
              <li><strong style="color:var(--ink);">11 jours fériés:</strong> <code>1er janvier</code>, <code>1er mai</code>, <code>14 juillet</code> (fête nationale), <code>25 décembre</code>, etc.</li>
            </ul>
          </div>
        </div>
        <details class="clean-details" style="margin-top:14px;">
          <summary>🎧 Listen &amp; Shadow: ${catCount("10_French_Culture_Real_Life")} French Culture &amp; Daily Life Sentences</summary>
          <div id="ch7Phrases"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Live Simulation</div>
            <h3 class="step-title">4 Interactive French Role-Plays (Immersion Mode)</h3>
            <p class="step-sub">Practice Slide 17's dentist call, your Class 4 tutor warm-up, weekend plans &amp; l'apéro, and French hours &amp; train schedules.</p>
          </div>
        </div>
        <div id="ch7Roleplays"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Final Check</div>
            <h3 class="step-title">16-Question Class 4 Readiness Mock Test</h3>
          </div>
        </div>
        <div id="ch7Mock" class="panel"></div>
      </div>

      ${chapterFooterHtml("ch7", `All ${TOTAL_CARDS} Class 3 cards reviewed (0 new cards on Days 6–7!)`, "plan", "Back to Today's Plan")}
    `;

    mountPhraseList(document.getElementById("ch7Phrases"), cardsByCat("10_French_Culture_Real_Life"), {
      title: `Culture française & vie quotidienne (${catCount("10_French_Culture_Real_Life")})`,
    });
    mountRoleplay(document.getElementById("ch7Roleplays"), ["rp3_dentist", "rp3_tutor", "rp3_weekend", "rp3_schedule"]);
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
            ? "🎉 Bravo ! You are completely ready to talk about dates, time, routines, aller, futur proche & French culture in Class 4!"
            : pct >= 75
            ? "👏 Strong command! Review the missed traps below once more."
            : "💪 Great diagnostic — revisit the missed chapter and retake tomorrow.";

        box.innerHTML = `
          <div style="text-align:center; padding:8px 0 16px;">
            <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:var(--accent);">Class 4 Readiness Score</div>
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
      <div class="chapter-eyebrow">Quick Reference · Companion to Class 3 Anki Deck</div>
      <h2 class="chapter-title">All ${TOTAL_CARDS} Class 3 Phrases</h2>
      <p class="chapter-lead">Search or filter across every sentence in Class 3 without leaving your linear study flow.</p>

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
