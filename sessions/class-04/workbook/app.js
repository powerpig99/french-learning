/* ==========================================================================
   Class 4 French Guided Workbook — Chapter Content
   (Cours de français 4 — 25 Slides: Class 3 Recall, Food/Drinks/Tastes,
    Shopping/Quantities/Prices, Restaurant Ordering & Bœuf Bourguignon,
    Partitives & Il y a, Prendre/Boire/Politeness & French Dining Culture)
   ========================================================================== */

window.FrenchWorkbook.start({
  classNumber: 4,
  storageKey: "french_class04_guided_v1",
  defaults: {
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
  },
  grammarDrillSubtitle: "Partitives &amp; de · Prendre · Boire · Politesse &amp; Il y a",
  mock: {
    label: "Class 4 Mastery Score",
    messages: [
      "🎉 Bravo ! You are completely ready to shine in your live Class 4 session — from partitives & prendre/boire to ordering bœuf bourguignon effortlessly!",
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
      <div class="script-output" lang="fr" id="mbOut"></div>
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

    mountChoiceEarTrainer(document.getElementById("ch3ShopEar"), {
      items: DATA.shopEarItems,
      allLabel: `All Market Clips (${DATA.shopEarItems.length})`,
      modeLabel: (m, n) => `${m} (${n})`,
      optionSize: "17px",
    });
    mountEarTable(document.getElementById("ch3ShopTable"), DATA.shopEarItems, "Item / Price");
    mountPhraseList(document.getElementById("ch3Phrases"), cardsByCat("04_Shopping_Quantities_Prices"), {
      title: `Faire les courses : commerces, quantités & prix (${catCount("04_Shopping_Quantities_Prices")})`,
    });
    mountSituationDrill(
      document.getElementById("ch3Situations"),
      DATA.situations.filter((s) => s.category === "Shopping")
    );
    bindChapterFooter(root);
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

    mountDialogueStudio(document.getElementById("ch4RestoStudio"), DATA.restaurantDialogue, {
      icon: "🎭",
      isLearner: (sp) => sp === "Client",
      practiceView: "ch7",
      practiceLabel: "Practice Live in Ch. 7 Role-Play →",
    });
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
      <div class="script-output" lang="fr" id="obOut"></div>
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

  return {
    days: DAYS,
    views: { ch1: renderCh1, ch2: renderCh2, ch3: renderCh3, ch4: renderCh4, ch5: renderCh5, ch6: renderCh6, ch7: renderCh7 },
    plan: {
      eyebrow: `Guided 7-Day Pre-Session Companion · Cours de français 4 (25 Slides)`,
      lead: `One calm linear path through all 25 slides of Class 4 so you walk into your live session completely prepared: Class 3 recall, food/drinks &amp; tastes, market quantities + <code>de</code>, French restaurant ordering &amp; <em>bœuf bourguignon</em>, partitives, <code>prendre</code>, <code>boire</code>, <code>je voudrais</code>, <code>il y a</code>, and French dining culture.`,
      step3: `Duolingo &amp; real-world kitchen/café overflow`,
      extra: `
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
      `,
    },
  };
  },
});
