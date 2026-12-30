/* ==========================================================================
   Class 1 French Guided Workbook — Linear Chapter Engine
   ========================================================================== */

(function () {
  "use strict";

  const DATA = window.CLASS_01_DATA;
  if (!DATA) {
    document.body.innerHTML =
      "<div style='padding:40px;font-family:sans-serif;'><h2>Missing data.js</h2><p>Run <code>scripts/build_class_01.py</code> first.</p></div>";
    return;
  }

  const STORAGE_KEY = "french_class01_guided_v2";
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
    bio: {
      name: "Alex",
      gender: "M",
      nat: "chinois|chinoise",
      origin: "de Chine",
      city: "Helsinki",
      age: 30,
      job: "ingénieur|ingénieure",
      langs: "chinois, anglais et un peu français",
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
        bio: { ...DEFAULT_STATE.bio, ...(parsed.bio || {}) },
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
        <span>Insert French accent:</span>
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
            « ${esc(item.prompt_fr)} »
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
            <button class="btn btn-sm btn-soft quiz-audio" data-src="${esc(item.audio)}" type="button" title="Hear exact sentence (Natural)">▶</button>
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
  // Reusable Component 4: Interactive Role-Play Simulator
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
  // Reusable Chapter Footer (Anki Pairing + Complete + Next Chapter)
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
      title: "Day 1 — Survival Reflexes & Greetings",
      goal: "Stop switching back to English when greeted or when your tutor speaks fast.",
      chapter: "ch1",
      chapterLabel: "Open Chapter 1: Survival & Greetings",
      drill: `Shadow the ${catCount("01_Survival_Phrases", "02_Greetings_Farewells")} survival & greeting phrases, then complete all 8 Situational Reflex prompts inside Chapter 1.`,
      anki: `Study tags Class01::01_Survival_Phrases + Class01::02_Greetings_Farewells (${catCount("01_Survival_Phrases", "02_Greetings_Farewells")} cards). Speak every sentence aloud!`,
      duolingo: "Read every Duolingo prompt aloud — focus on silent final letters (-s, -t, -e).",
    },
    {
      day: 2,
      title: "Day 2 — Self-Introduction & Nationalities",
      goal: "Deliver your full 7-sentence French introduction smoothly in under 25 seconds.",
      chapter: "ch2",
      chapterLabel: "Open Chapter 2: Self-Intro & Countries",
      drill: "Shadow Emma's read-aloud passage ×5, review de/d'/du/des for countries, and craft + recite YOUR Personal Bio.",
      anki: `Review Day 1 due cards + unlock Class01::03_Self_Introduction + 04_Nationalities_Professions_Gender (${catCount("03_Self_Introduction", "04_Nationalities_Professions_Gender")} cards).`,
      duolingo: "Say every nationality or country sentence aloud twice (masc. vs fem.).",
    },
    {
      day: 3,
      title: "Day 3 — Numbers 0–60 & Ear Training for 70–99",
      goal: "Recognize spoken ages, times, and prices 0–99 without translating digit by digit.",
      chapter: "ch3",
      chapterLabel: "Open Chapter 3: Numbers (0–99)",
      drill: "Run the Ear-Training Number Drill inside Chapter 3: hit 100% on 0–20, 90%+ on 21–60, and 85%+ on 60–99 Hard Mode.",
      anki: `Review due cards + unlock Class01::05_Numbers_in_Context + 06_Questions_QA_Reflexes (${catCount("05_Numbers_in_Context", "06_Questions_QA_Reflexes")} cards).`,
      duolingo: "Any time you see a number today (clock, prices), say it aloud in French!",
    },
    {
      day: 4,
      title: "Day 4 — Spoken Questions & Core Verbs",
      goal: "Ask questions naturally with rising intonation and lock in être, avoir & -er endings.",
      chapter: "ch4",
      chapterLabel: "Open Chapter 4: Spoken Questions → then Chapter 5",
      drill: "Do the Rapid Audio Q&A Reversal in Chapter 4, then Part IV Ex. 1 & 2 + Conjugation Drill in Chapter 5.",
      anki: `Review due cards + unlock Class01::07_Grammar_Etre_Avoir + Class01::08_Grammar_ER_Verbs (${catCount("07_Grammar_Etre_Avoir", "08_Grammar_ER_Verbs")} cards).`,
      duolingo: "Watch out for 'ils ont' [z] vs 'ils sont' [s] and silent '-ent' on plural verbs.",
    },
    {
      day: 5,
      title: "Day 5 — Negation (ne…pas) & Gender Mastery",
      goal: "Negate any Class 1 sentence cleanly (including n' before vowels/mute h) and nail all Masc/Fem endings.",
      chapter: "ch5",
      chapterLabel: "Open Chapter 5: Grammar & Part IV",
      drill: "Complete Part IV Ex. 3 (Negation) + the 10-item Expanded Micro-Gaps Drill inside Chapter 5.",
      anki: `Unlock final tags: Class01::09_Grammar_Negation + 10_Culture_Etiquette (${catCount("09_Grammar_Negation", "10_Culture_Etiquette")} new cards — all ${TOTAL_CARDS} active!).`,
      duolingo: "Try mentally negating affirmative Duolingo sentences with 'ne/n'...pas'!",
    },
    {
      day: 6,
      title: "Day 6 — Culture, Etiquette & Real-Life Conversations",
      goal: "Sustain multi-turn spoken French dialogues and discuss France vs. China etiquette comfortably.",
      chapter: "ch6",
      chapterLabel: "Open Chapter 6: Culture & Conversations",
      drill: "Complete all 3 real-life Role-Plays (Café, Office 'On se tutoie ?', Dinner & China Chat) with transcripts hidden!",
      anki: "Zero new cards — complete 100% of due reviews and shadow any 'Again / Hard' cards aloud.",
      duolingo: "Use remaining study energy for Duolingo listening lessons.",
    },
    {
      day: 7,
      title: "Day 7 — Class 2 Dress Rehearsal",
      goal: "Walk into Class 2 ready to answer your tutor 100% in French from the very first 'Bonjour !'.",
      chapter: "ch7",
      chapterLabel: "Open Chapter 7: Class 2 Dress Rehearsal",
      drill: "Run the Tutor Warm-Up Role-Play + score 90%+ on the 16-Question Class 2 Readiness Mock Test.",
      anki: "Finish all due reviews (~20 min) — you should feel fast and automatic now!",
      duolingo: "Relaxed Duolingo review + recite your Personal Bio aloud once before your session.",
    },
  ];

  function renderPlan(root) {
    const d = DAYS.find((x) => x.day === state.activeDay) || DAYS[0];
    const isDayDone = state.completedDays.includes(d.day);

    root.innerHTML = `
      <div class="chapter-eyebrow">Guided 7-Day Companion · ~1.5–2 hrs/day</div>
      <h2 class="chapter-title">Today's Study Plan</h2>
      <p class="chapter-lead">One clear path from your Class 1 handwritten notes to fluent Class 2 reflexes. Pick your day below, follow the 4 steps in order, and ignore everything else until tomorrow.</p>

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
        <summary>🔑 4 Golden Pronunciation &amp; Liaison Rules (Keep in Mind Everywhere)</summary>
        <ul style="padding-left:18px; margin:0; font-size:14px; color:var(--ink-muted); display:flex; flex-direction:column; gap:7px;">
          <li><strong style="color:var(--ink);">Silent endings:</strong> Final <code>-s, -t, -d, -x, -z, -p, -e</code> and plural verb <code>-ent</code> are silent (<em>parle / parles / parlent</em> all sound like <code>PARL</code>). Adding <code>-e</code> to adjectives wakes the consonant (<em>français</em> → <em>française</em>).</li>
          <li><strong style="color:var(--ink);">Liaison (<code>‿</code>):</strong> Silent consonants link forward into vowels/mute <code>h</code>: <em>vous‿êtes</em> (voo-ZET), <em>ils‿ont</em> (eel-ZOHN), <em>vingt-huit‿ans</em> (van-twee-TAHN).</li>
          <li><strong style="color:var(--ink);">Elision (<code>'</code>):</strong> Short words drop vowels before vowels/mute <code>h</code>: <em>j'ai, j'habite, n'est, n'habite, d'Italie</em>.</li>
          <li><strong style="color:var(--ink);"><code>u</code> vs. <code>ou</code>:</strong> <code>ou</code> (<em>vous, où</em>) = English "oo"; <code>u</code> (<em>tu, salut, étudier</em>) = say "ee" with tightly rounded lips.</li>
        </ul>
      </details>

      <details class="clean-details">
        <summary>🗂️ Anki Setup Reminder (${TOTAL_CARDS} Sentences · ${TOTAL_CARDS * 3} Cards · ${TOTAL_CARDS * 2} Embedded Audio Clips)</summary>
        <p style="margin:0; font-size:14px; color:var(--ink-muted);">
          Synced automatically via AnkiConnect (or import <a href="../anki/class-01-french-mastery.apkg" download style="color:var(--accent); font-weight:600;"><code>class-01-french-mastery.apkg</code></a>) into Anki Desktop/Mobile. Each sentence generates <strong>3 cards</strong>: Recognition (FR → EN), Dictation (Audio → Type FR), and Production (EN → Type FR) with a clickable French accent bar. Set <strong>${DAILY_NEW} new cards/day</strong> with <strong>FSRS</strong> (0.90 retention).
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
  // CHAPTER 1: SURVIVAL PHRASES & GREETINGS (Page 1)
  // =========================================================================
  function renderCh1(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 1 · Page 1 of Tutor Notes</div>
      <h2 class="chapter-title">Survival Phrases &amp; Greetings</h2>
      <p class="chapter-lead">Your Class 1 warm-up goal was replying in French instead of English. Master these 5 survival phrases and time-of-day greetings first so you stay in French effortlessly.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Core Patterns at a Glance</h3></div>
        </div>
        <div class="grid-2">
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">Arriving vs. Leaving</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>Bonjour</strong></td><td>Hello (daytime until ~18h)</td></tr>
                <tr><td><strong>Bonsoir</strong></td><td>Good evening (~18h onward)</td></tr>
                <tr><td><strong>Salut</strong></td><td>Hi / Bye (friends &amp; family)</td></tr>
                <tr><td><strong>Au revoir</strong></td><td>Goodbye (standard)</td></tr>
                <tr><td><strong>À bientôt / À demain</strong></td><td>See you soon / tomorrow</td></tr>
                <tr><td><strong>Bonne journée / soirée</strong></td><td>Have a good day / evening <em>(leaving only!)</em></td></tr>
              </tbody>
            </table>
          </div>
          <div class="panel" style="margin-bottom:0;">
            <strong style="display:block; margin-bottom:8px;">How are you? &amp; Politeness</strong>
            <table class="data-table">
              <tbody>
                <tr><td><strong>Comment allez-vous ?</strong></td><td>Formal → <em>Je vais bien, merci. Et vous ?</em></td></tr>
                <tr><td><strong>Ça va ?</strong></td><td>Casual → <em>Ça va bien / pas mal / comme ci, comme ça</em></td></tr>
                <tr><td><strong>S'il vous plaît (svp)</strong></td><td>Please (formal) · <em>s'il te plaît</em> (casual)</td></tr>
                <tr><td><strong>Merci / De rien</strong></td><td>Thank you / You're welcome</td></tr>
                <tr><td><strong>Excusez-moi / Pardon</strong></td><td>Excuse me / Sorry</td></tr>
                <tr><td><strong>Enchanté(e)</strong></td><td>Nice to meet you</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Listen &amp; Shadow</div>
            <h3 class="step-title">Real Sentences (Click any row for IPA &amp; Notes)</h3>
          </div>
        </div>
        <div id="ch1Survival"></div>
        <div id="ch1Greetings"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now</div>
            <h3 class="step-title">Tutor's Situational Reflex Drill (Page 1 Activité)</h3>
            <p class="step-sub">Your tutor announces a time or place — respond aloud in French before the 3.5s timer fills!</p>
          </div>
        </div>
        <div id="ch1Situations"></div>
      </div>

      ${chapterFooterHtml("ch1", `Class01::01_Survival_Phrases + 02_Greetings_Farewells (${catCount("01_Survival_Phrases", "02_Greetings_Farewells")} cards)`, "ch2", "2. Self-Intro & Countries")}
    `;

    mountPhraseList(document.getElementById("ch1Survival"), cardsByCat("01_Survival_Phrases"), { title: `Phrases de survie (${catCount("01_Survival_Phrases")})` });
    mountPhraseList(document.getElementById("ch1Greetings"), cardsByCat("02_Greetings_Farewells"), { title: `Saluer & Politesse (${catCount("02_Greetings_Farewells")})` });
    mountSituationDrill(
      document.getElementById("ch1Situations"),
      DATA.situations.filter((s) => ["Greetings", "Farewells", "Survival"].includes(s.category))
    );
    bindChapterFooter(root);
  }

  // =========================================================================
  // CHAPTER 2: SELF-INTRODUCTION, COUNTRIES & NATIONALITIES (Page 2)
  // =========================================================================
  function renderCh2(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 2 · Page 2 of Tutor Notes</div>
      <h2 class="chapter-title">Self-Introduction &amp; Countries</h2>
      <p class="chapter-lead">Introduce yourself smoothly using the 7 core templates, master country prepositions (<code>de / d' / du / des</code>), shadow Emma's passage, and build your own French bio.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">The 7 Templates &amp; Country Prepositions</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Template</th><th>Example</th><th>Key Rule</th></tr></thead>
            <tbody>
              <tr><td><strong>Je m'appelle</strong> + prénom</td><td><em>Je m'appelle Emma.</em></td><td>Elision: <code>me + appelle</code></td></tr>
              <tr><td><strong>Je suis</strong> + nationalité</td><td><em>Je suis chinois / chinoise.</em></td><td>Lowercase, no article <em>un/une</em></td></tr>
              <tr><td><strong>Je viens de/d'/du/des</strong> + lieu</td><td><em>Je viens de Chine / du Liban.</em></td><td>See country rule below!</td></tr>
              <tr><td><strong>J'habite à</strong> + ville</td><td><em>J'habite à Paris.</em></td><td>Mute <code>h</code> → <code>j'habite</code></td></tr>
              <tr><td><strong>J'ai</strong> + âge + <strong>ans</strong></td><td><em>J'ai vingt-huit ans.</em></td><td>ALWAYS <strong>avoir</strong>, never être!</td></tr>
              <tr><td><strong>Je suis</strong> + métier</td><td><em>Je suis journaliste.</em></td><td>No article <em>un/une</em> before job</td></tr>
              <tr><td><strong>Je parle</strong> + langue</td><td><em>Je parle français et anglais.</em></td><td>No <em>le</em> directly after <em>parler</em></td></tr>
            </tbody>
          </table>
          <div class="callout info" style="margin-bottom:0;">
            <strong>Country Preposition Micro-Gap (<code>Je viens …</code>):</strong>
            Cities &amp; feminine countries (<em>-e</em>) → <strong>de</strong> (<em>de Chine, de France, de Finlande, de Tunisie, de Bordeaux</em>) ·
            Vowel-start countries → <strong>d'</strong> (<em>d'Italie, d'Espagne, d'Inde</em>) ·
            Masculine countries → <strong>du</strong> (<em>du Liban</em>) ·
            Plural countries → <strong>des</strong> (<em>des États-Unis</em>).
          </div>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Shadow Reading</div>
            <h3 class="step-title">Emma's Read-Aloud Passage (Page 2 Activité)</h3>
            <p class="step-sub">Play the full passage or click any single sentence to hear it and see its IPA &amp; liaison breakdown.</p>
          </div>
        </div>
        <div class="panel">
          <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
            <button class="btn btn-primary" id="btnEmmaNorm" type="button">▶ Full Passage (Natural)</button>
            <button class="btn" id="btnEmmaSlow" type="button">🐢 Full Passage (0.75× Slow)</button>
            <button class="btn btn-soft" id="btnEmmaEn" type="button">Show / Hide English</button>
          </div>
          <div class="emma-quote" id="emmaBox"></div>
          <div id="emmaEnBox" style="display:none; font-size:14px; color:var(--ink-muted); margin-top:6px;"></div>
          <div id="emmaCueBox" style="font-size:13.5px; color:var(--accent); font-weight:600; margin-top:8px;"></div>
        </div>
        <div id="ch2Phrases"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now</div>
            <h3 class="step-title">Build &amp; Recite YOUR Personal Bio</h3>
            <p class="step-sub">Automatically adjusts masculine/feminine agreement, country prepositions, and spelled-out French age.</p>
          </div>
        </div>
        <div class="panel" id="ch2BioBox"></div>
      </div>

      ${chapterFooterHtml("ch2", `Class01::03_Self_Introduction (${catCount("03_Self_Introduction")} cards)`, "ch3", "3. Numbers (0–99)")}
    `;

    // Emma studio
    const emmaBox = document.getElementById("emmaBox");
    const emmaEn = document.getElementById("emmaEnBox");
    const emmaCue = document.getElementById("emmaCueBox");
    emmaEn.textContent = DATA.emma.english;
    emmaBox.innerHTML =
      "« " +
      DATA.emma.sentences
        .map((cid) => `<span class="emma-sent" data-cid="${cid}">${esc(cardsById[cid].french)}</span>`)
        .join(" ") +
      " »";
    emmaBox.querySelectorAll(".emma-sent").forEach((sp) => {
      sp.addEventListener("click", () => {
        const c = cardsById[sp.dataset.cid];
        emmaBox.querySelectorAll(".emma-sent").forEach((s) => s.classList.remove("active-sent"));
        sp.classList.add("active-sent");
        playAudio(state.defaultSpeed === "slow" ? c.audioSlow : c.audioNormal, null);
        emmaCue.innerHTML = `<code>${esc(c.ipa)}</code> — ${esc(c.sound_cue)}`;
      });
    });
    document.getElementById("btnEmmaNorm").addEventListener("click", (e) => playAudio(DATA.emma.audioNormal, e.currentTarget));
    document.getElementById("btnEmmaSlow").addEventListener("click", (e) => playAudio(DATA.emma.audioSlow, e.currentTarget));
    document.getElementById("btnEmmaEn").addEventListener("click", () => {
      emmaEn.style.display = emmaEn.style.display === "none" ? "block" : "none";
    });

    mountPhraseList(document.getElementById("ch2Phrases"), cardsByCat("03_Self_Introduction"), {
      title: `Self-Introduction & Country Prepositions (${catCount("03_Self_Introduction")})`,
    });

    // Bio Builder
    mountBioBuilder(document.getElementById("ch2BioBox"));
    bindChapterFooter(root);
  }

  function mountBioBuilder(box) {
    box.innerHTML = `
      <div class="form-grid">
        <div class="field"><label for="bioName">First Name</label><input id="bioName" class="text-input" type="text" /></div>
        <div class="field">
          <label for="bioGender">Agreement</label>
          <select id="bioGender" class="select-input">
            <option value="M">Masculine</option>
            <option value="F">Feminine</option>
          </select>
        </div>
        <div class="field">
          <label for="bioNat">Nationality</label>
          <select id="bioNat" class="select-input">
            <option value="chinois|chinoise">chinois / chinoise</option>
            <option value="américain|américaine">américain / américaine</option>
            <option value="finlandais|finlandaise">finlandais / finlandaise</option>
            <option value="français|française">français / française</option>
            <option value="tunisien|tunisienne">tunisien / tunisienne</option>
            <option value="libanais|libanaise">libanais / libanaise</option>
            <option value="italien|italienne">italien / italienne</option>
            <option value="espagnol|espagnole">espagnol / espagnole</option>
            <option value="indien|indienne">indien / indienne</option>
          </select>
        </div>
        <div class="field">
          <label for="bioOrigin">Origin (auto de/d'/du/des)</label>
          <select id="bioOrigin" class="select-input">
            <option value="de Chine">de Chine</option>
            <option value="de Finlande">de Finlande</option>
            <option value="de France">de France</option>
            <option value="des États-Unis">des États-Unis</option>
            <option value="de Tunisie">de Tunisie</option>
            <option value="du Liban">du Liban</option>
            <option value="d'Italie">d'Italie</option>
            <option value="d'Espagne">d'Espagne</option>
            <option value="d'Inde">d'Inde</option>
          </select>
        </div>
        <div class="field"><label for="bioCity">Current City</label><input id="bioCity" class="text-input" type="text" /></div>
        <div class="field"><label for="bioAge">Age (1–99)</label><input id="bioAge" class="text-input" type="number" min="1" max="99" /></div>
        <div class="field">
          <label for="bioJob">Profession</label>
          <select id="bioJob" class="select-input">
            <option value="ingénieur|ingénieure">ingénieur / ingénieure</option>
            <option value="développeur|développeuse">développeur / développeuse</option>
            <option value="étudiant|étudiante">étudiant / étudiante</option>
            <option value="journaliste|journaliste">journaliste</option>
            <option value="médecin|médecin">médecin</option>
            <option value="banquier|banquière">banquier / banquière</option>
            <option value="avocat|avocate">avocat / avocate</option>
            <option value="serveur|serveuse">serveur / serveuse</option>
            <option value="professeur|professeure">professeur / professeure</option>
          </select>
        </div>
        <div class="field"><label for="bioLangs">Languages Spoken</label><input id="bioLangs" class="text-input" type="text" /></div>
      </div>
      <div class="bio-output" id="bioPreview"></div>
      <div style="display:flex; flex-wrap:wrap; gap:8px; margin-top:12px; align-items:center;">
        <button class="btn btn-sm btn-primary" id="btnCopyBio" type="button">📋 Copy Bio</button>
        <span id="bioAgeAudio"></span>
        <span id="bioCopyMsg" style="font-size:13px; color:var(--sage); font-weight:600;"></span>
      </div>
    `;

    const els = {
      name: box.querySelector("#bioName"),
      gender: box.querySelector("#bioGender"),
      nat: box.querySelector("#bioNat"),
      origin: box.querySelector("#bioOrigin"),
      city: box.querySelector("#bioCity"),
      age: box.querySelector("#bioAge"),
      job: box.querySelector("#bioJob"),
      langs: box.querySelector("#bioLangs"),
    };
    Object.keys(els).forEach((k) => {
      if (state.bio[k] !== undefined) els[k].value = state.bio[k];
    });

    function refresh() {
      const name = (els.name.value || "[Prénom]").trim();
      const fem = els.gender.value === "F";
      const [nM, nF] = els.nat.value.split("|");
      const [jM, jF] = els.job.value.split("|");
      const rawAge = Math.max(1, Math.min(99, parseInt(els.age.value, 10) || 30));
      const ageObj = DATA.numbers[rawAge];
      const ageWord = ageObj ? ageObj.word : String(rawAge);
      const city = (els.city.value || "[Ville]").trim();
      const langs = (els.langs.value || "anglais et un peu français").trim();

      state.bio = {
        name: els.name.value,
        gender: els.gender.value,
        nat: els.nat.value,
        origin: els.origin.value,
        city: els.city.value,
        age: rawAge,
        job: els.job.value,
        langs: els.langs.value,
      };
      saveState();

      box.querySelector("#bioPreview").textContent =
        `« Bonjour ! Je m'appelle ${name}. Je suis ${fem ? nF : nM}. Je viens ${els.origin.value}, mais j'habite à ${city}. J'ai ${ageWord} ans. Je suis ${fem ? jF : jM}. Je parle ${langs}. »`;

      const wrap = box.querySelector("#bioAgeAudio");
      if (ageObj) {
        wrap.innerHTML = `<button class="btn btn-sm" id="btnPlayAge" type="button">🔊 Hear Age (« ${esc(ageWord)} »)</button>`;
        wrap.querySelector("#btnPlayAge").addEventListener("click", (e) => playAudio(ageObj.audio, e.currentTarget));
      }
    }

    Object.values(els).forEach((el) => {
      el.addEventListener("input", refresh);
      el.addEventListener("change", refresh);
    });
    box.querySelector("#btnCopyBio").addEventListener("click", () => {
      navigator.clipboard?.writeText(box.querySelector("#bioPreview").textContent).then(() => {
        const msg = box.querySelector("#bioCopyMsg");
        msg.textContent = "✓ Copied!";
        setTimeout(() => (msg.textContent = ""), 2000);
      });
    });

    refresh();
  }

  // =========================================================================
  // CHAPTER 3: NUMBERS (0–99) (Page 2)
  // =========================================================================
  function renderCh3(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 3 · Page 2 of Tutor Notes</div>
      <h2 class="chapter-title">French Numbers (0–99)</h2>
      <p class="chapter-lead">Master 0–60 cold and train your ear to decode France's <code>60 + 10</code> (70s) and <code>4 × 20</code> (80s/90s) blocks automatically.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">The 3 Mental Blocks</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Range</th><th>Rule</th><th>Watch Out For</th></tr></thead>
            <tbody>
              <tr><td><strong>0 – 20</strong></td><td>Core words + <code>-ze</code> teens (11–16) + <code>dix-7/8/9</code></td><td>Silent <code>p</code> in <em>sept</em>; <code>dix-huit</code> links with [z].</td></tr>
              <tr><td><strong>21 – 69</strong></td><td><code>vingt, trente, quarante, cinquante, soixante</code></td><td>Add <code>-et-un</code> on 21/31/41/51/61. The <code>t</code> of <em>vingt</em> IS heard in 21–29!</td></tr>
              <tr><td><strong>70 – 79</strong></td><td><code>soixante</code> + 10..19</td><td>Wait 1 beat after hearing <em>soixante</em> before writing 6 vs 7!</td></tr>
              <tr><td><strong>80 – 99</strong></td><td><code>quatre-vingt(s)</code> + 0..19</td><td>Exact <strong>80</strong> = <em>quatre-vingts</em> (with -s). <strong>81 / 91</strong> drop <code>et</code>!</td></tr>
            </tbody>
          </table>
        </div>

        <details class="clean-details">
          <summary>🔢 Open Clickable 0–99 Native Audio Chart (Tap any number to hear it)</summary>
          <div id="numGridBanner" class="badge badge-blue" style="margin-bottom:10px; font-size:13px; padding:5px 11px;">Tap any tile below to hear its France French pronunciation</div>
          <div id="ch3Grid" class="number-grid"></div>
        </details>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 2 · Listen &amp; Shadow</div><h3 class="step-title">Numbers in Real Sentences (Ages, Times, Prices)</h3></div>
        </div>
        <div id="ch3Phrases"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 3 · Practice Now</div><h3 class="step-title">Ear-Training Number Listening Drill</h3></div>
        </div>
        <div id="ch3Drill" class="panel"></div>
      </div>

      ${chapterFooterHtml("ch3", `Class01::05_Numbers_in_Context (${catCount("05_Numbers_in_Context")} cards)`, "ch4", "4. Spoken Questions (Q&A)")}
    `;

    // Clickable 0-99 grid
    const grid = document.getElementById("ch3Grid");
    const banner = document.getElementById("numGridBanner");
    grid.innerHTML = DATA.numbers
      .map((x) => {
        const cls = x.n <= 20 ? "band-core" : x.n <= 60 ? "band-mid" : "band-hard";
        return `<button type="button" class="num-tile ${cls}" data-n="${x.n}"><div class="num-digit">${x.n}</div><div class="num-word">${esc(x.word)}</div></button>`;
      })
      .join("");
    grid.querySelectorAll(".num-tile").forEach((t) => {
      t.addEventListener("click", () => {
        const x = DATA.numbers[Number(t.dataset.n)];
        playAudio(x.audio, t);
        banner.textContent = `${x.n} = « ${x.word} » · ${x.formula}`;
      });
    });

    mountPhraseList(document.getElementById("ch3Phrases"), cardsByCat("05_Numbers_in_Context"), {
      title: `Numbers in Real Spoken Context (${catCount("05_Numbers_in_Context")})`,
    });

    // Ear-training drill
    mountNumberDrill(document.getElementById("ch3Drill"));
    bindChapterFooter(root);
  }

  function mountNumberDrill(box) {
    let band = "0-99";
    let mode = "type";
    let curr = null;
    let streak = 0;
    let ok = 0;
    let total = 0;
    let answered = false;
    let fb = "";
    let choices = [];

    function pool() {
      if (band === "0-20") return DATA.numbers.filter((x) => x.n <= 20);
      if (band === "21-60") return DATA.numbers.filter((x) => x.n >= 21 && x.n <= 60);
      if (band === "60-99") return DATA.numbers.filter((x) => x.n >= 60);
      return DATA.numbers;
    }

    function nextNum(autoPlay) {
      const p = pool();
      let n = p[Math.floor(Math.random() * p.length)];
      if (curr && p.length > 1 && n.n === curr.n) n = p[(p.indexOf(n) + 1) % p.length];
      curr = n;
      answered = false;
      fb = "";
      const set = new Set([n.n]);
      [n.n + 10, n.n - 10, n.n + 20, n.n - 20, n.n + 1, n.n - 1]
        .filter((v) => v >= 0 && v <= 99)
        .sort(() => Math.random() - 0.5)
        .forEach((t) => {
          if (set.size < 4) set.add(t);
        });
      while (set.size < 4) set.add(p[Math.floor(Math.random() * p.length)].n);
      choices = [...set].sort(() => Math.random() - 0.5);
      draw();
      if (autoPlay) playAudio(curr.audio, box.querySelector(".nd-play"));
    }

    function check(val) {
      if (answered) return;
      const parsed = parseInt(String(val).trim(), 10);
      if (Number.isNaN(parsed)) return;
      answered = true;
      total += 1;
      if (parsed === curr.n) {
        ok += 1;
        streak += 1;
        fb = `<div class="callout sage" style="margin-top:12px;"><strong>✓ Correct!</strong> ${curr.n} = « ${esc(curr.word)} » (${esc(curr.formula)})</div>`;
      } else {
        streak = 0;
        fb = `<div class="callout" style="margin-top:12px; border-left-color:var(--terracotta); background:var(--terracotta-soft);"><strong>✗ Heard ${curr.n}</strong> (« ${esc(curr.word)} » · ${esc(curr.formula)}) — replay to lock it in!</div>`;
      }
      draw();
    }

    function draw() {
      if (!curr) return nextNum(false);
      const acc = total ? Math.round((ok / total) * 100) : 0;
      box.innerHTML = `
        <div style="display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:8px; margin-bottom:12px;">
          <div style="display:flex; flex-wrap:wrap; gap:6px;">
            ${["0-20", "21-60", "60-99", "0-99"]
              .map((b) => `<button type="button" class="day-pill nd-band ${band === b ? "active" : ""}" data-band="${b}">${b === "60-99" ? "60–99 Hard" : b}</button>`)
              .join("")}
          </div>
          <div style="display:flex; gap:6px;">
            <span class="badge badge-sage">🔥 ${streak}</span>
            <span class="badge badge-soft">${ok}/${total} (${acc}%)</span>
          </div>
        </div>

        <div style="display:flex; flex-wrap:wrap; gap:8px; margin-bottom:14px;">
          <button class="btn btn-primary nd-play" type="button">🔊 Play Number</button>
          <button class="btn btn-soft nd-mode" type="button">${mode === "type" ? "Switch to 4-Choice" : "Switch to Type Digits"}</button>
          <button class="btn nd-next" type="button">Next →</button>
        </div>

        ${
          mode === "type"
            ? `<form class="nd-form" style="display:flex; gap:8px; flex-wrap:wrap;">
                 <input class="text-input nd-inp" id="ndInput" name="ndInput" type="number" min="0" max="99" placeholder="Type digits (0–99)..." style="width:210px; font-weight:700; font-size:17px;" ${answered ? "disabled" : ""} />
                 <button class="btn btn-sage" type="submit" ${answered ? "disabled" : ""}>Check</button>
               </form>`
            : `<div class="mc-options">
                 ${choices
                   .map((c) => `<button type="button" class="mc-btn nd-mc ${answered && c === curr.n ? "correct" : ""}" data-v="${c}" ${answered ? "disabled" : ""} style="text-align:center; font-size:20px;">${c}</button>`)
                   .join("")}
               </div>`
        }
        ${fb}
      `;

      box.querySelectorAll(".nd-band").forEach((b) =>
        b.addEventListener("click", () => {
          band = b.dataset.band;
          nextNum(true);
        })
      );
      box.querySelector(".nd-play").addEventListener("click", (e) => playAudio(curr.audio, e.currentTarget));
      box.querySelector(".nd-mode").addEventListener("click", () => {
        mode = mode === "type" ? "choice" : "type";
        draw();
      });
      box.querySelector(".nd-next").addEventListener("click", () => nextNum(true));
      if (mode === "type") {
        const inp = box.querySelector(".nd-inp");
        if (!answered && inp) inp.focus();
        box.querySelector(".nd-form").addEventListener("submit", (e) => {
          e.preventDefault();
          check(inp.value);
        });
      } else {
        box.querySelectorAll(".nd-mc").forEach((b) => b.addEventListener("click", () => check(b.dataset.v)));
      }
    }

    draw();
  }

  // =========================================================================
  // CHAPTER 4: SPOKEN QUESTIONS & Q&A REFLEXES (Page 3)
  // =========================================================================
  function renderCh4(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 4 · Page 3 of Tutor Notes</div>
      <h2 class="chapter-title">Spoken Questions &amp; Q&amp;A Reversal</h2>
      <p class="chapter-lead">In everyday French, asking a question is effortless: keep normal statement word order, place the question word at the end, and raise your pitch (↗).</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">Formal (vous) vs. Casual (tu) Questions</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Formal (<code>vous</code>)</th><th>Casual (<code>tu</code>)</th><th>Meaning</th></tr></thead>
            <tbody>
              <tr><td><strong>Vous vous appelez comment ?</strong> ↗</td><td><strong>Tu t'appelles comment ?</strong> ↗</td><td>What is your name?</td></tr>
              <tr><td><strong>Vous avez quel âge ?</strong> ↗</td><td><strong>Tu as quel âge ?</strong> ↗</td><td>How old are you?</td></tr>
              <tr><td><strong>Vous habitez où ?</strong> ↗</td><td><strong>Tu habites où ?</strong> ↗</td><td>Where do you live?</td></tr>
              <tr><td><strong>Vous venez d'où ?</strong> ↗</td><td><strong>Tu viens d'où ?</strong> ↗</td><td>Where are you from?</td></tr>
              <tr><td><strong>Vous parlez anglais ?</strong> ↗</td><td><strong>Tu parles anglais ?</strong> ↗</td><td>Do you speak English?</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 2 · Listen &amp; Shadow</div><h3 class="step-title">All ${catCount("06_Questions_QA_Reflexes")} Q&amp;A Sentences (Including Page 6 Bilan)</h3></div>
        </div>
        <div id="ch4Phrases"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now</div>
            <h3 class="step-title">Rapid Audio-Only Q&amp;A Reflex</h3>
            <p class="step-sub">Press Play without reading, answer aloud in French during the 3.5s timer, then reveal the question to verify.</p>
          </div>
        </div>
        <div id="ch4QaDrill" class="panel"></div>
      </div>

      ${chapterFooterHtml("ch4", `Class01::06_Questions_QA_Reflexes (${catCount("06_Questions_QA_Reflexes")} cards)`, "ch5", "5. Grammar & Part IV")}
    `;

    mountPhraseList(document.getElementById("ch4Phrases"), cardsByCat("06_Questions_QA_Reflexes"), {
      title: `Spoken Questions & Q&A Reflexes (${catCount("06_Questions_QA_Reflexes")})`,
    });

    // Audio-only Q&A drill
    const qaCards = cardsByCat("06_Questions_QA_Reflexes");
    let qi = 0;
    let rev = false;
    const qaBox = document.getElementById("ch4QaDrill");

    function drawQa() {
      const c = qaCards[qi];
      qaBox.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
          <div style="display:flex; gap:6px;">
            <span class="badge badge-blue">Audio Question ${qi + 1} / ${qaCards.length}</span>
            <span class="badge badge-soft">${esc(c.register)}</span>
          </div>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-sm btn-soft qa-prev" type="button">←</button>
            <button class="btn btn-sm btn-soft qa-next" type="button">→</button>
          </div>
        </div>
        <div style="display:flex; flex-wrap:wrap; gap:8px;">
          <button class="btn btn-primary qa-play" type="button">▶ Hear Question &amp; Start 3.5s Timer</button>
          <button class="btn qa-slow" type="button">🐢 Slow</button>
          <button class="btn btn-soft qa-rev" type="button">${rev ? "Hide" : "👁 Reveal Question"}</button>
        </div>
        <div class="timer-bar-wrap"><div class="timer-bar qa-bar"></div></div>
        <div class="qa-lbl" style="font-size:13px; color:var(--ink-muted); font-weight:600;">Press Play and respond aloud in French!</div>
        ${
          rev
            ? `<div class="reveal-box">
                 <div style="font-size:20px; font-weight:700;">${c.french_html}</div>
                 <div style="color:var(--sage); font-weight:600; margin:3px 0 6px;">${esc(c.english)}</div>
                 <div><span class="p-ipa">${esc(c.ipa)}</span><span class="p-cue">— ${esc(c.sound_cue)}</span></div>
                 <div class="p-speak" style="margin-top:8px;">🎙️ ${esc(c.speaking_cue)}</div>
               </div>`
            : ""
        }
      `;
      qaBox.querySelector(".qa-play").addEventListener("click", (e) => {
        playAudio(c.audioNormal, e.currentTarget, () =>
          startReflexTimer(qaBox.querySelector(".qa-bar"), qaBox.querySelector(".qa-lbl"))
        );
      });
      qaBox.querySelector(".qa-slow").addEventListener("click", (e) => playAudio(c.audioSlow, e.currentTarget));
      qaBox.querySelector(".qa-rev").addEventListener("click", () => {
        rev = !rev;
        drawQa();
      });
      qaBox.querySelector(".qa-prev").addEventListener("click", () => {
        qi = (qi - 1 + qaCards.length) % qaCards.length;
        rev = false;
        drawQa();
      });
      qaBox.querySelector(".qa-next").addEventListener("click", () => {
        qi = (qi + 1) % qaCards.length;
        rev = false;
        drawQa();
      });
    }
    drawQa();
    bindChapterFooter(root);
  }

  // =========================================================================
  // CHAPTER 5: CORE GRAMMAR & PART IV EXERCISES (Pages 3–5)
  // =========================================================================
  function renderCh5(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 5 · Pages 3–5 (Part II Grammar + Part IV Exercises)</div>
      <h2 class="chapter-title">Core Grammar &amp; Written Exercises</h2>
      <p class="chapter-lead">Each grammar rule flows straight into its matching audio examples and your tutor's original Part IV exercise — learn one piece, practice it right away, then move down.</p>

      <!-- 5.1 être vs avoir -->
      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.1</div><h3 class="step-title">Subject Pronouns · <em>être</em> vs. <em>avoir</em></h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Subject</th><th>être (nationality, job, desc.)</th><th>avoir (age, possession)</th></tr></thead>
            <tbody>
              <tr><td><strong>je / j'</strong></td><td>je <strong>suis</strong> <em>(swee)</em></td><td><strong>j'ai</strong> <em>(zhay)</em></td></tr>
              <tr><td><strong>tu</strong></td><td>tu <strong>es</strong> <em>(eh)</em></td><td>tu <strong>as</strong> <em>(ah)</em></td></tr>
              <tr><td><strong>il / elle / on</strong></td><td>il/elle/on <strong>est</strong> <em>(eh)</em></td><td>il/elle/on <strong>a</strong> <em>(ah)</em></td></tr>
              <tr><td><strong>nous</strong></td><td>nous <strong>sommes</strong> <em>(sum)</em></td><td>nous‿<strong>avons</strong> <em>(zah-vohn)</em></td></tr>
              <tr><td><strong>vous</strong></td><td>vous‿<strong>êtes</strong> <em>(zet)</em></td><td>vous‿<strong>avez</strong> <em>(zah-vay)</em></td></tr>
              <tr><td><strong>ils / elles</strong></td><td>ils <strong>sont</strong> <em>(<strong>S</strong>ohn)</em></td><td>ils‿<strong>ont</strong> <em>(<strong>Z</strong>ohn)</em></td></tr>
            </tbody>
          </table>
          <div class="callout" style="margin-bottom:0;">
            <strong>Classic Trap:</strong> Age ALWAYS takes <strong>avoir</strong> → <code>J'ai 30 ans</code> (NEVER <s>je suis 30 ans</s>). Listen closely for <strong>S</strong> in <code>ils sont</code> vs. <strong>Z</strong> in <code>ils ont</code>!
          </div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("07_Grammar_Etre_Avoir")} <em>être / avoir</em> Real Sentences</summary>
          <div id="ch5EtrePhrases"></div>
        </details>
        <div id="ch5Ex1"></div>
      </div>

      <!-- 5.2 -er verbs -->
      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.2</div><h3 class="step-title">Regular <code>-er</code> Verbs (~80% of French Verbs)</h3></div>
        </div>
        <div class="panel">
          <p style="margin-top:0; font-size:14px; color:var(--ink-muted);">Drop <code>-er</code>, add <strong>-e, -es, -e, -ons, -ez, -ent</strong>. Remember: <strong>-e, -es, -e, -ent are 100% silent!</strong></p>
          <table class="data-table">
            <thead><tr><th>Subject</th><th>parler</th><th>étudier</th><th>voyager ⚠️</th></tr></thead>
            <tbody>
              <tr><td><strong>je / j'</strong></td><td>parl<strong>e</strong></td><td>j'étudi<strong>e</strong></td><td>voyag<strong>e</strong></td></tr>
              <tr><td><strong>tu</strong></td><td>parl<strong>es</strong></td><td>étudi<strong>es</strong></td><td>voyag<strong>es</strong></td></tr>
              <tr><td><strong>il / elle / on</strong></td><td>parl<strong>e</strong></td><td>étudi<strong>e</strong></td><td>voyag<strong>e</strong></td></tr>
              <tr><td><strong>nous</strong></td><td>parl<strong>ons</strong></td><td>étudi<strong>ons</strong></td><td>voyag<strong>eons</strong></td></tr>
              <tr><td><strong>vous</strong></td><td>parl<strong>ez</strong></td><td>étudi<strong>ez</strong></td><td>voyag<strong>ez</strong></td></tr>
              <tr><td><strong>ils / elles</strong></td><td>parl<strong>ent</strong></td><td>étudi<strong>ent</strong></td><td>voyag<strong>ent</strong></td></tr>
            </tbody>
          </table>
          <div class="callout info" style="margin-bottom:0;">
            <strong>Micro-Gap:</strong> <code>-ger</code> verbs keep an extra <code>e</code> before <code>-ons</code> (<strong>nous voyageons</strong>) so <code>g</code> stays soft (<em>zh</em>).
          </div>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("08_Grammar_ER_Verbs")} Regular <code>-er</code> Verb Sentences</summary>
          <div id="ch5ErPhrases"></div>
        </details>
        <div id="ch5Ex2"></div>
        <div id="ch5ConjDrill"></div>
      </div>

      <!-- 5.3 Negation -->
      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.3</div><h3 class="step-title">La négation (<code>ne / n' … pas</code>)</h3></div>
        </div>
        <div class="panel">
          <p style="margin:0 0 8px; font-size:14.5px;">Wrap the conjugated verb: <strong>sujet + <code>ne</code> (<code>n'</code>) + VERBE + <code>pas</code></strong>.</p>
          <ul style="margin:0; padding-left:18px; font-size:14px; color:var(--ink-muted); display:flex; flex-direction:column; gap:5px;">
            <li>Je parle allemand → Je <strong>ne</strong> parle <strong>pas</strong> allemand.</li>
            <li>Elle est française → Elle <strong>n'</strong>est <strong>pas</strong> française. <em>(vowel → n')</em></li>
            <li>Elle habite à Marseille → Elle <strong>n'</strong>habite <strong>pas</strong> à Marseille. <em>(mute h → n')</em></li>
            <li>J'ai trente ans → <strong>Je n'ai pas</strong> trente ans. <em>(j' returns to je!)</em></li>
          </ul>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("09_Grammar_Negation")} Negation Sentences</summary>
          <div id="ch5NegPhrases"></div>
        </details>
        <div id="ch5Ex3"></div>
      </div>

      <!-- 5.4 Masculin / Féminin -->
      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Part 5.4</div><h3 class="step-title">Masculin / Féminin (Nationalities &amp; Professions)</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Rule</th><th>Masculine → Feminine</th><th>Sound Shift</th></tr></thead>
            <tbody>
              <tr><td><strong>+ -e</strong></td><td>étudiant → étudiant<strong>e</strong> · avocat → avocat<strong>e</strong> · français → français<strong>e</strong> · chinois → chinois<strong>e</strong></td><td>Final consonant becomes audible</td></tr>
              <tr><td><strong>-ien → -ienne</strong></td><td>italien → itali<strong>enne</strong> · tunisien → tunisi<strong>enne</strong> · indien → indi<strong>enne</strong></td><td>Nasal <em>-yan</em> → crisp <em>-yen</em></td></tr>
              <tr><td><strong>-ier → -ière</strong></td><td>banquier → banqu<strong>ière</strong></td><td><em>-kyay</em> → <em>-kyehr</em></td></tr>
              <tr><td><strong>-eur → -euse</strong></td><td>serveur → serv<strong>euse</strong></td><td><em>-vuhr</em> → <em>-vuhz</em></td></tr>
              <tr><td><strong>Invariable</strong></td><td>médecin · journaliste</td><td>Identical!</td></tr>
            </tbody>
          </table>
        </div>
        <details class="clean-details">
          <summary>🎧 Listen &amp; Shadow: ${catCount("04_Nationalities_Professions_Gender")} Nationality &amp; Profession Sentences</summary>
          <div id="ch5GenderPhrases"></div>
        </details>
        <div id="ch5ExExpanded"></div>
      </div>

      ${chapterFooterHtml("ch5", `Class01::04, 07, 08, 09 (${catCount("04_Nationalities_Professions_Gender", "07_Grammar_Etre_Avoir", "08_Grammar_ER_Verbs", "09_Grammar_Negation")} cards across Days 4–5)`, "ch6", "6. Culture & Conversations")}
    `;

    mountPhraseList(document.getElementById("ch5EtrePhrases"), cardsByCat("07_Grammar_Etre_Avoir"), { title: `Être & Avoir (${catCount("07_Grammar_Etre_Avoir")})` });
    mountExercise(document.getElementById("ch5Ex1"), "part4_ex1");

    mountPhraseList(document.getElementById("ch5ErPhrases"), cardsByCat("08_Grammar_ER_Verbs"), { title: `Verbes en -er (${catCount("08_Grammar_ER_Verbs")})` });
    mountExercise(document.getElementById("ch5Ex2"), "part4_ex2");
    mountConjDrill(document.getElementById("ch5ConjDrill"));

    mountPhraseList(document.getElementById("ch5NegPhrases"), cardsByCat("09_Grammar_Negation"), { title: `La négation (${catCount("09_Grammar_Negation")})` });
    mountExercise(document.getElementById("ch5Ex3"), "part4_ex3");

    mountPhraseList(document.getElementById("ch5GenderPhrases"), cardsByCat("04_Nationalities_Professions_Gender"), {
      title: `Nationalities & Professions (${catCount("04_Nationalities_Professions_Gender")})`,
    });
    mountExercise(document.getElementById("ch5ExExpanded"), "expanded_gaps");

    bindChapterFooter(root);
  }

  function mountConjDrill(container) {
    const verbs = Object.keys(DATA.verbDrills);
    let picked = new Set(verbs);
    let curr = null;
    let streak = 0;
    let solved = false;
    let fb = "";

    function nextC() {
      const list = [...picked];
      const verb = list[Math.floor(Math.random() * list.length)];
      const subs = Object.keys(DATA.verbDrills[verb].forms);
      const subject = subs[Math.floor(Math.random() * subs.length)];
      curr = { verb, subject, expected: DATA.verbDrills[verb].forms[subject], meaning: DATA.verbDrills[verb].meaning };
      solved = false;
      fb = "";
      draw();
    }

    function draw() {
      if (!curr) return nextC();
      container.innerHTML = `
        <div class="panel">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:10px;">
            <strong style="font-size:15.5px;">⚡ Quick Conjugation Speed Drill</strong>
            <span class="badge badge-sage">🔥 Streak: ${streak}</span>
          </div>
          <div style="display:flex; flex-wrap:wrap; gap:5px; margin-bottom:12px;">
            ${verbs.map((v) => `<button type="button" class="day-pill cj-v ${picked.has(v) ? "active" : ""}" data-v="${v}">${v}</button>`).join("")}
          </div>
          ${accentBarHtml()}
          <div style="font-size:21px; font-weight:800; margin-bottom:10px;">
            <span style="color:var(--accent);">${esc(curr.subject)}</span> + <span style="color:var(--terracotta);">${esc(curr.verb)}</span>
            <span style="font-size:13px; font-weight:500; color:var(--ink-muted);"> (${esc(curr.meaning)})</span>
          </div>
          <form class="cj-form" style="display:flex; flex-wrap:wrap; gap:8px;">
            <input class="text-input cj-inp" id="conjSpeedInput" name="conjSpeedInput" type="text" placeholder="Type verb form only..." autocomplete="off" style="width:230px; font-weight:600;" />
            <button class="btn btn-sm btn-primary" type="submit">${solved ? "Next →" : "Check"}</button>
            <button class="btn btn-sm btn-soft cj-skip" type="button">Reveal</button>
          </form>
          ${fb}
        </div>
      `;

      bindAccentBars(container);
      container.querySelectorAll(".cj-v").forEach((b) =>
        b.addEventListener("click", () => {
          const v = b.dataset.v;
          if (picked.has(v) && picked.size > 1) picked.delete(v);
          else picked.add(v);
          nextC();
        })
      );
      const inp = container.querySelector(".cj-inp");
      container.querySelector(".cj-form").addEventListener("submit", (e) => {
        e.preventDefault();
        if (solved) return nextC();
        const u = normFr(inp.value);
        const ex = normFr(curr.expected);
        const strip = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
        if (u === ex) {
          streak += 1;
          solved = true;
          fb = `<div class="callout sage" style="margin-top:10px;"><strong>✓ Exact!</strong> ${esc(curr.subject)} <strong>${esc(curr.expected)}</strong> — Press Enter for next!</div>`;
        } else if (strip(u) === strip(ex)) {
          fb = `<div class="callout" style="margin-top:10px;"><strong>Check the French accent!</strong> Exact spelling: <strong>${esc(curr.expected)}</strong>.</div>`;
        } else {
          streak = 0;
          solved = true;
          fb = `<div class="callout" style="margin-top:10px; border-left-color:var(--terracotta); background:var(--terracotta-soft);"><strong>✗ Answer:</strong> ${esc(curr.subject)} <strong>${esc(curr.expected)}</strong> — Press Enter for next!</div>`;
        }
        draw();
        container.querySelector(".cj-inp")?.focus();
      });
      container.querySelector(".cj-skip").addEventListener("click", () => {
        streak = 0;
        solved = true;
        fb = `<div class="callout info" style="margin-top:10px;">Answer: ${esc(curr.subject)} <strong>${esc(curr.expected)}</strong></div>`;
        draw();
      });
    }

    draw();
  }

  // =========================================================================
  // CHAPTER 6: CULTURE, ETIQUETTE & CONVERSATIONS (Pages 4–5)
  // =========================================================================
  function renderCh6(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 6 · Pages 4–5 (Part III Culture)</div>
      <h2 class="chapter-title">French Culture &amp; Real-Life Conversations</h2>
      <p class="chapter-lead">Master the social reflexes that matter immediately in France — <em>tu/vous</em>, <em>la bise</em>, meal toasts — and practice your France–China cultural discussion in live dialogues.</p>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 1 · Learn</div><h3 class="step-title">France vs. China Cultural Discussion Cheat Sheet</h3></div>
        </div>
        <div class="panel">
          <table class="data-table">
            <thead><tr><th>Topic</th><th>In France</th><th>Ready-to-Speak Comparison</th></tr></thead>
            <tbody>
              <tr>
                <td><strong>Tu vs. Vous</strong></td>
                <td>Default to <em>vous</em> when unsure. Wait for <em>« On se tutoie ? »</em></td>
                <td><em>« En Chine aussi, il y a « tu » et « vous » pour les personnes plus âgées. »</em></td>
              </tr>
              <tr>
                <td><strong>Bise / Handshake</strong></td>
                <td>Friends/family: <em>la bise</em> (2/3/4 by region). Work/first meeting: <em>poignée de main</em>.</td>
                <td><em>« En Chine, on ne fait pas la bise pour saluer. »</em></td>
              </tr>
              <tr>
                <td><strong>Before Eating</strong></td>
                <td>Say <em>« Bon appétit ! »</em> (liaison: <em>bun-ah-pay-TEE</em>)</td>
                <td><em>« Bon appétit ! — Merci, bon appétit à vous aussi ! »</em></td>
              </tr>
              <tr>
                <td><strong>Toasting</strong></td>
                <td>Say <em>« Santé ! »</em> while <strong>looking in the eyes</strong> (<em>en regardant dans les yeux</em>).</td>
                <td><em>« Pour trinquer, on dit « Santé ! » en regardant dans les yeux. »</em></td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div><div class="step-kicker">Step 2 · Listen &amp; Shadow</div><h3 class="step-title">${catCount("10_Culture_Etiquette")} Culture &amp; Etiquette Sentences</h3></div>
        </div>
        <div id="ch6Phrases"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 3 · Practice Now</div>
            <h3 class="step-title">Etiquette Reflexes &amp; 3 Real-Life Role-Plays</h3>
            <p class="step-sub">Practice instant etiquette responses, then run the Café, Office, and Dinner dialogues in Immersion Mode!</p>
          </div>
        </div>
        <div id="ch6Situations"></div>
        <div id="ch6Roleplays" style="margin-top:16px;"></div>
      </div>

      ${chapterFooterHtml("ch6", `Class01::10_Culture_Etiquette (${catCount("10_Culture_Etiquette")} cards)`, "ch7", "7. Class 2 Dress Rehearsal")}
    `;

    mountPhraseList(document.getElementById("ch6Phrases"), cardsByCat("10_Culture_Etiquette"), {
      title: `Culture, Etiquette & China Discussion (${catCount("10_Culture_Etiquette")})`,
    });
    mountSituationDrill(
      document.getElementById("ch6Situations"),
      DATA.situations.filter((s) => ["Culture", "Q&A"].includes(s.category))
    );
    mountRoleplay(document.getElementById("ch6Roleplays"), ["rp_cafe", "rp_office", "rp_dinner"]);
    bindChapterFooter(root);
  }

  // =========================================================================
  // CHAPTER 7: CLASS 2 DRESS REHEARSAL (Page 6 Bilan + Mock Test)
  // =========================================================================
  function renderCh7(root) {
    root.innerHTML = `
      <div class="chapter-eyebrow">Chapter 7 · Page 6 Bilan &amp; Readiness Check</div>
      <h2 class="chapter-title">Class 2 Dress Rehearsal</h2>
      <p class="chapter-lead">Before your next tutoring session, run through the simulated Class 2 warm-up entirely in French and aim for 90%+ on the 16-question comprehensive readiness test.</p>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 1 · Live Simulation</div>
            <h3 class="step-title">Simulated Class 2 Warm-Up with Your Tutor</h3>
            <p class="step-sub">Covers greeting, reciting your 3+ key phrases, swapping roles to ask questions back, and answering spontaneously.</p>
          </div>
        </div>
        <div id="ch7Roleplay"></div>
      </div>

      <div class="step-section">
        <div class="step-header">
          <div>
            <div class="step-kicker">Step 2 · Final Check</div>
            <h3 class="step-title">16-Question Class 2 Readiness Mock Test</h3>
          </div>
        </div>
        <div id="ch7Mock" class="panel"></div>
      </div>

      ${chapterFooterHtml("ch7", `All ${TOTAL_CARDS} cards reviewed (0 new cards on Days 6–7!)`, "plan", "Back to Today's Plan")}
    `;

    mountRoleplay(document.getElementById("ch7Roleplay"), ["rp_class2"]);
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
            ? "🎉 Outstanding — you are completely ready to speak French from minute one of Class 2!"
            : pct >= 75
            ? "👏 Solid foundation! Review the missed explanations below once more."
            : "💪 Great diagnostic — revisit the missed chapter and try again tomorrow.";

        box.innerHTML = `
          <div style="text-align:center; padding:8px 0 16px;">
            <div style="font-size:12px; font-weight:700; text-transform:uppercase; color:var(--accent);">Readiness Score</div>
            <div style="font-family:var(--font-display); font-size:38px; font-weight:800; margin:4px 0;">${score} / ${total} (${pct}%)</div>
            <p style="font-size:14.5px; color:var(--ink-muted); max-width:500px; margin:0 auto 14px;">${msg}</p>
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
  // REFERENCE VIEW: FULL PHRASE INDEX (DYNAMICALLY SIZED)
  // =========================================================================
  function renderIndex(root) {
    let q = "";
    let cat = "ALL";

    root.innerHTML = `
      <div class="chapter-eyebrow">Quick Reference · Companion to Anki Deck</div>
      <h2 class="chapter-title">All ${TOTAL_CARDS} Class 1 Phrases</h2>
      <p class="chapter-lead">Search or filter across every real sentence in Class 1 without leaving your linear study flow.</p>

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
