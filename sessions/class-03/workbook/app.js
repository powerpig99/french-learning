/* ==========================================================================
   Class 3 French Guided Workbook — Chapter Content
   (Cours de français 3 — 25 Slides: Class 2 Recall, Days/Months/Dates,
    Telling Time 12h/24h, Daily Routine & Frequency, Aller & Futur Proche,
    Places/Countries, Reflexive Verbs, Time Prepositions & French Culture)
   ========================================================================== */

window.FrenchWorkbook.start({
  classNumber: 3,
  storageKey: "french_class03_guided_v1",
  defaults: {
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
  },
  grammarDrillSubtitle: "Aller &amp; Futur Proche · Places &amp; Countries · Reflexive Verbs · Time Prepositions",
  mock: {
    label: "Class 4 Readiness Score",
    messages: [
      "🎉 Bravo ! You are completely ready to talk about dates, time, routines, aller, futur proche & French culture in Class 4!",
      "👏 Strong command! Review the missed traps below once more.",
      "💪 Great diagnostic — revisit the missed chapter and retake tomorrow.",
    ],
  },
  setup(engine) {
  "use strict";
  const {
    DATA, state, saveState, cardsById, cardsByCat, catCount,
    TOTAL_CARDS, DAILY_NEW, esc, playAudio, mountPhraseList, mountSituationDrill,
    mountExercise, mountPassageStudio, mountRoleplay, chapterFooterHtml, bindChapterFooter, mountTrueFalse,
    mountPronTraps, mountChoiceEarTrainer, mountEarTable, mountDialogueStudio, mountGrammarReflexDrill, mountMockTest,
  } = engine;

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
      <div class="script-output" lang="fr" id="dbOut"></div>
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

    mountChoiceEarTrainer(document.getElementById("ch3TimeEar"), {
      items: DATA.timeEarItems,
      allLabel: "All Clocks (12)",
      modeLabel: (m) => m + " Style",
      playLabel: "🔊 Play Mystery Time",
      nextLabel: "Next Time →",
    });
    mountEarTable(document.getElementById("ch3TimeTable"), DATA.timeEarItems, "Clock");
    mountPhraseList(document.getElementById("ch3Phrases"), cardsByCat("03_Telling_Time_12h_24h"), {
      title: `L'heure : 12 h & 24 h (${catCount("03_Telling_Time_12h_24h")})`,
    });
    mountSituationDrill(
      document.getElementById("ch3Situations"),
      DATA.situations.filter((s) => s.category === "Time")
    );
    bindChapterFooter(root);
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
    mountDialogueStudio(document.getElementById("ch4DentistStudio"), DATA.dentistDialogue, {
      icon: "📞",
      isLearner: (sp) => sp.startsWith("Patient"),
      practiceView: "ch7",
      practiceLabel: "Practice Live in Ch. 7 Role-Play →",
    });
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
      <div class="script-output" lang="fr" id="rbOut"></div>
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

  return {
    days: DAYS,
    views: { ch1: renderCh1, ch2: renderCh2, ch3: renderCh3, ch4: renderCh4, ch5: renderCh5, ch6: renderCh6, ch7: renderCh7 },
    plan: {
      eyebrow: `Guided 7-Day Companion · Cours de français 3 (25 Slides)`,
      lead: `One calm linear path through all 25 slides of Class 3: Class 2 recall, dates &amp; calendar, 12h/24h time, daily routine &amp; appointments, <code>aller</code> + <code>futur proche</code>, places/countries, reflexive verbs, time prepositions, and French culture.`,
      step3: `Duolingo &amp; real-world overflow`,
      extra: `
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
      `,
    },
  };
  },
});
