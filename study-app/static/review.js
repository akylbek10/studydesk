"use strict";
/* Review: spaced repetition of topics and subtopics, plus the flashcards (Today, Plan, Topics, Mistakes, Cards,
   Settings). The model and the plan live on the server (repetition.py); this page shows them and runs a session.
   #/review/<topicId> still opens that topic's due flashcards. */

const RV_TABS = [["today", "Today", "flame"], ["plan", "Plan", "target"], ["topics", "Topics", "layers"],
  ["mistakes", "Mistakes", "pen"], ["cards", "Cards", "cards"], ["settings", "Settings", "sliders"]];
const RV_GRADES = [["again", "Again", "1", "Comes back tomorrow with another question"], ["hard", "Hard", "2", "A shorter gap"],
  ["good", "Good", "3", "The normal gap"], ["easy", "Easy", "4", "A longer gap"]];
const RV_STATE = { not_started: "Not started", learning: "Learning", diagnostic: "Needs a diagnostic", review: "In review",
  needs_relearning: "Learn it again", suspended: "Paused", orphaned: "No longer in the programme" };
const pctTxt = x => x == null ? "–" : `${Math.round(x * 100)}%`;
const rvTabs = active => `<nav class="tabs" aria-label="Review sections">${RV_TABS.map(([k, l, ic]) =>
  `<a href="#/review/${k}" ${k === active ? 'aria-current="page"' : ""}>${icon(ic)}${l}</a>`).join("")}</nav>`;

async function renderRepetition(a, b) {
  if (a && a !== "session" && !RV_TABS.some(([k]) => k === a)) return renderReview(a);   // an old link to a topic's cards
  if (a === "cards") {
    await renderReview();
    setNav("review", "Review");
    $(".page-head", view)?.insertAdjacentHTML("afterend", rvTabs("cards"));
    return;
  }
  setNav("review", "Review");
  const tab = a === "session" ? "today" : (a || "today");
  view.innerHTML = `<div class="page-head"><div><h1>Review</h1><p class="sub">Spaced repetition of your topics, planned back from your exam dates, with your flashcards in the same queue.</p></div></div>
    ${rvTabs(tab)}<div id="rv"><div class="rows empty-note">Loading</div></div>`;
  const me = current;
  try {
    if (a === "session") await rvSession(b, me);
    else if (tab === "today") await rvToday(me);
    else if (tab === "plan") await rvPlan(b, me);
    else if (tab === "topics") await rvTopics(me);
    else if (tab === "mistakes") await rvMistakes(me);
    else if (tab === "settings") await rvSettings(me);
  } catch (e) {
    if (current === me) $("#rv").innerHTML = `<div class="rows empty"><h3>Couldn't load this</h3><p>${esc(e.message)}</p><button class="btn" type="button" onclick="route()">Try again</button></div>`;
  }
}

/* ---------- Today ---------- */
async function rvToday(me) {
  const [q, st] = await Promise.all([api("/api/repetition/due"), api("/api/repetition/state")]);
  if (current !== me) return;
  const box = $("#rv");
  const near = q.nearest;
  const plan = near && st.exams.find(e => e.id === near.id);
  const kinds = { overdue: "Overdue", review: "Review", diagnostic: "First check", card: "Flashcard" };
  const rows = q.items.map(it => `<div class="row-link" style="cursor:default">
      <div class="row-title">${subjPill(it.subject)}<span>${esc(it.name)}</span></div>
      <div class="row-meta"><span>${kinds[it.kind] || it.kind}</span><span>${esc(it.why || "")}</span>${it.recall != null ? `<span>recall now ${pctTxt(it.recall)}</span>` : ""}</div>
      <div class="row-side"><span class="tag">${it.minutes < 1 ? "<1" : Math.round(it.minutes)} min</span></div></div>`).join("");
  box.innerHTML = `
    ${st.ai ? "" : keyNotice()}
    <div class="kpis">
      <div class="kpi"><div class="v">${Math.round(q.minutes)}<small>min</small></div><div class="k">${icon("clock")}Planned today, of ${q.budget}</div></div>
      <div class="kpi"><div class="v">${q.items.length}</div><div class="k">${icon("layers")}Questions and cards</div></div>
      <div class="kpi"><div class="v">${near ? near.days : "–"}<small>${near ? "days" : ""}</small></div><div class="k">${icon("target")}${near ? esc(near.name) : "No exam dates yet"}</div></div>
      <div class="kpi"><div class="v">${plan && plan.forecast != null ? pctTxt(plan.forecast) : "–"}</div><div class="k">${icon("flame")}${plan ? (plan.forecast != null ? "Memory forecast on exam day" : "Not enough data yet") : "Memory forecast"}</div></div>
    </div>
    ${q.light ? `<div class="notice">${icon("info")}<div><b>The last days before ${esc(near?.name || "the exam")}.</b> Lighter review today: quick questions and cards, half the usual time. Rest well.</div></div>`
      : q.phase === "final" ? `<div class="notice">${icon("info")}<div><b>Final phase.</b> Past-paper and exam-style questions come first now. Sit a paper kept for the final, timed, in <a href="#/review/plan">Plan</a>.</div></div>` : ""}
    ${q.rest_day ? `<div class="notice">${icon("info")}<div><b>A rest day.</b> Nothing is planned today. You can still practise if you want.</div></div>` : ""}
    ${q.moved_to_later ? `<div class="notice">${icon("info")}<div><b>${plural(q.moved_to_later, "item")} moved to the next days.</b> Today's minutes are full, so the most important and weakest come first. Nothing piles up.</div></div>` : ""}
    ${plan && plan.realistic === false ? `<div class="notice">${icon("info")}<div><b>${esc(plan.name)}: the plan doesn't fit.</b> About ${plan.short_minutes} minutes don't fit before the exam${plan.extra_per_day ? ` (about ${plan.extra_per_day} more minutes a day would)` : ""}. <a href="#/review/plan/${plan.id}">See the plan</a></div></div>` : ""}
    ${q.relearn.length ? `<section class="section"><div class="section-head"><h2>Learn these again</h2><p>Three wrong answers in a row: go back to the lesson first, then a short check brings it back into review.</p></div>
      <div class="rows">${q.relearn.map(u => `<div class="row-link" style="cursor:default"><div class="row-title"><span>${esc(u.name)}</span></div><div class="row-meta"><span>${esc(u.reason || "")}</span></div>
        <div class="row-side"><a class="btn sm" href="${u.sid ? `#/learn/${u.tid}/${u.sid}` : `#/learn/${u.tid}`}">Learn it</a> <a class="btn sm" href="#/topic/${u.tid}/review">Notes</a> <a class="btn sm" href="#/topic/${u.tid}/tutor">Tutor</a> <button class="btn sm primary" type="button" data-relearned="${esc(u.key)}">I've learnt it again</button></div></div>`).join("")}</div></section>` : ""}
    <section class="section"><div class="section-head"><h2>Today's queue</h2><p>${q.items.length ? "Mixed subjects. Each question is new for that topic, not the one you saw last time." : "Nothing is due right now."}</p></div>
      ${q.items.length ? `<div class="rows">${rows}</div><div class="step-actions" style="margin-top:14px"><button class="btn primary" type="button" id="rv-start">${icon("flame")}Start today's review</button></div>`
        : `<div class="rows empty-note"><b>Done for today</b>${q.learn_next.length ? `Next to learn: ${esc(q.learn_next[0].name)}.` : "Add exam dates in Settings to get a plan."}</div>`}
    </section>
    ${q.learn_next.length ? `<section class="section"><div class="section-head"><h2>Learn first</h2><p>Not studied yet and in an exam. After you learn it, a short check starts its reviews.</p></div>
      <div class="rows">${q.learn_next.map(u => `<div class="row-link" style="cursor:default"><div class="row-title"><span>${esc(u.name)}</span></div>
        <div class="row-side"><a class="btn sm" href="${u.sid ? `#/learn/${u.tid}/${u.sid}` : `#/learn/${u.tid}`}">Learn it</a></div></div>`).join("")}</div></section>` : ""}`;
  box.onclick = async e => {
    const b = e.target.closest("[data-relearned]"); if (!b) return;
    try { await api("/api/repetition/unit/status", { key: b.dataset.relearned, action: "relearned" }); toast("A short check is in today's queue"); route(); } catch (err) { toast(err.message); }
  };
  const go = $("#rv-start");
  if (go) go.onclick = async () => {
    busy(go, true, "Preparing");
    try {
      const s = await api("/api/repetition/session/start", {});
      if (s.need_questions && !s.items.length) { toast("Study Desk is writing questions for these topics. Try again in a few minutes."); busy(go, false); return; }
      location.hash = `#/review/session/${s.id}`;
    } catch (e) { toast(e.message); busy(go, false); }
  };
}

/* ---------- a session: one item at a time, saved after every answer ---------- */
async function rvSession(id, me) {
  let s = await api("/api/repetition/session/get", { id });
  if (current !== me) return;
  const box = $("#rv");
  let i = s.items.findIndex(x => !x.done);
  let shownCard = false, started = Date.now(), conf = "ok", sending = false;
  const done = () => s.items.filter(x => x.done).length;
  const draw = () => {
    if (i < 0 || i >= s.items.length) {
      const graded = s.items.filter(x => x.attempt?.status === "checked" || x.done);
      box.innerHTML = `<section class="result-hero good"><div class="big">${done()}</div><div><h2>Done for today</h2>
        <p>${plural(done(), "item")} reviewed${s.need_questions ? `; ${plural(s.need_questions, "topic")} had no fresh question yet and will be in a later session` : ""}. Each one comes back when your memory of it needs it.</p>
        <div class="step-actions"><a class="btn primary" href="#/review/today">Back to Review</a><a class="btn" href="#/review/mistakes">See mistakes</a></div></div></section>`;
      api("/api/repetition/session/finish", { session: s.id }).then(refresh).catch(() => {});
      current.keys = null;
      return;
    }
    const it = s.items[i], a = it.attempt, q = it.question;
    const head = `<div class="progress-track" role="progressbar" aria-valuemin="0" aria-valuemax="${s.items.length}" aria-valuenow="${done()}" aria-label="Session progress"><i style="width:${done() / s.items.length * 100}%"></i></div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin:10px 0" class="muted small"><span>${subjPill(it.subject || "")} ${esc(it.name || "")} · ${esc(it.why || "")}</span><span>${done()} of ${s.items.length} done · <a href="#/review/today">Stop for now</a></span></div>`;
    if (it.kind === "card") {
      box.innerHTML = head + `<div class="flash" id="flip" tabindex="0" role="button"><span class="side-label">${shownCard ? "Answer" : "Question"}</span><div class="md">${md(it.front)}</div>
        ${shownCard ? `<div class="answer md">${md(it.back)}</div>` : `<div class="hint">Click or press Space to see the answer</div>`}</div>
        ${shownCard ? `<div class="grades">${[[0, "Again", "1"], [3, "Hard", "2"], [4, "Good", "3"], [5, "Easy", "4"]].map(([g, l, k]) => `<button class="btn ${g === 4 ? "primary" : ""}" data-cg="${g}">${l}<small>Key ${k}</small></button>`).join("")}</div>` : ""}`;
      if (!shownCard) $("#flip").focus({ preventScroll: true });
      return;
    }
    const opts = q.type === "mcq" ? `<div class="options" role="radiogroup" aria-label="Answer options">${q.options.map((o, j) =>
        `<button type="button" role="radio" aria-checked="${it._pick === j}" class="option ${it._pick === j ? "picked" : ""} ${a && q.answer_index === j ? "right" : ""}" data-opt="${j}" ${a ? "disabled" : ""}><span class="opt-key">${"ABCDE"[j]}</span><span class="md">${md(o)}</span></button>`).join("")}</div>` : "";
    const input = q.type === "mcq" ? "" : q.type === "written"
      ? `<label class="field"><span>Your answer <span class="hint">${plural(q.marks, "mark")}</span></span><textarea id="rv-ans" rows="7" ${a ? "disabled" : ""}>${esc(it._ans || a?.answer || "")}</textarea></label>`
      : `<label class="field"><span>Your answer${q.type === "numeric" ? " (a number)" : ""}</span><input type="text" id="rv-ans" value="${esc(it._ans || "")}" ${a ? "disabled" : ""} autocomplete="off"></label>`;
    const result = !a ? "" : a.status === "pending_marking"
      ? `<div class="notice">${icon("info")}<div><b>Couldn't mark it now.</b> ${esc(a.error || "")} Your answer is saved and your memory isn't changed until it's marked.<div class="step-actions"><button class="btn sm" id="rv-remark" type="button">Try again</button><button class="btn sm quiet" id="rv-skip" type="button">Next question</button></div></div></div>`
      : `<div class="mark-result ${a.pct >= 0.75 ? "good" : a.pct >= 0.5 ? "mid" : "bad"}"><div class="score">${a.score}<span class="of"> / ${a.max}</span></div>
          ${a.feedback ? `<div class="md">${md(a.feedback)}</div>` : ""}
          ${q.type !== "mcq" && (a.model_answer || q.answer) ? `<details ${a.pct < 1 ? "open" : ""}><summary>Model answer</summary><div class="md">${md(a.model_answer || q.answer || "")}</div></details>` : ""}
          ${q.mark_scheme ? `<details><summary>Mark scheme</summary><div class="md">${md(q.mark_scheme)}</div></details>` : ""}
        </div>
        ${it.done ? "" : `<p class="small muted" style="margin:12px 0 6px">How well did you know it? Study Desk suggests <b>${esc(a.suggested)}</b>; change it if that's wrong.</p>
        <div class="grades">${RV_GRADES.map(([g, l, k, d]) => `<button class="btn ${g === a.suggested ? "primary" : ""}" data-grade="${g}" title="${d}">${l}<small>Key ${k}</small></button>`).join("")}</div>`}`;
    box.innerHTML = head + `<article class="question">
        <div class="q-top"><span class="q-num">${q.origin === "pastpaper" ? "Past paper question" : "Question"}</span><span class="marks">${plural(q.marks || 1, "mark")}</span></div>
        <div class="md">${md(q.question)}</div>${figureHTML(q.figure)}${opts}${input}
        ${q.source ? `<p class="small muted">From: ${esc(q.source)}</p>` : ""}
        <div id="rv-hint" class="small" ${it._hint ? "" : "hidden"}>${it._hint ? `${icon("info")} <span class="md">${md(it._hint)}</span>` : ""}</div>
      </article>
      ${a ? result : `<div class="step-actions">
        <div class="seg" role="group" aria-label="How sure are you?"><button type="button" data-conf="low" aria-pressed="${conf === "low"}">Not sure</button><button type="button" data-conf="ok" aria-pressed="${conf === "ok"}">Fairly sure</button><button type="button" data-conf="high" aria-pressed="${conf === "high"}">Sure</button></div>
        <button class="btn" type="button" id="rv-hint-btn" ${q.has_hint ? "" : "disabled"}>Hint${it.hints ? ` (${it.hints})` : ""}</button>
        <button class="btn quiet" type="button" id="rv-show">Show the answer</button>
        <button class="btn primary" type="button" id="rv-check" style="margin-left:auto">Check</button></div>`}`;
  };
  const send = async body => {
    if (sending) return;
    sending = true;
    const b = $("#rv-check") || $("#rv-remark");
    if (b) busy(b, true, s.items[i].question?.type === "written" ? "Marking" : "Checking");
    try {
      const it = await api("/api/repetition/session/answer", { session: s.id, index: i, seconds: Math.round((Date.now() - started) / 1000), confidence: conf, ...body });
      s.items[i] = { ...s.items[i], ...it };
    } catch (e) { toast(e.message); }
    sending = false;
    if (box.isConnected) draw();
  };
  const grade = async g => {
    if (sending) return;
    sending = true;
    try {
      const it = await api("/api/repetition/session/grade", { session: s.id, index: i, grade: g });
      s.items[i] = { ...s.items[i], ...it, done: true };
      if (it.next_due) toast(`Next time: ${relDay(it.next_due)}${it.state === "needs_relearning" ? ". Learn it again first." : ""}`);
      i = s.items.findIndex(x => !x.done); started = Date.now(); conf = "ok";
    } catch (e) { toast(e.message); }
    sending = false;
    if (box.isConnected) draw();
  };
  const cardGrade = async g => {
    if (sending) return;
    sending = true;
    try { await api("/api/repetition/session/answer", { session: s.id, index: i, grade: g }); s.items[i].done = true; }
    catch (e) { toast(e.message); }
    sending = false; shownCard = false;
    i = s.items.findIndex(x => !x.done); started = Date.now();
    if (box.isConnected) draw();
  };
  box.onclick = async e => {
    const it = s.items[i];
    if (!it) return;
    if (e.target.closest("#flip") && !shownCard) { shownCard = true; draw(); return; }
    const cg = e.target.closest("[data-cg]"); if (cg) return cardGrade(+cg.dataset.cg);
    const o = e.target.closest(".option"); if (o && !it.attempt) { it._pick = +o.dataset.opt; draw(); return; }
    const c = e.target.closest("[data-conf]"); if (c) { conf = c.dataset.conf; it._ans = $("#rv-ans")?.value; draw(); return; }
    const gr = e.target.closest("[data-grade]"); if (gr) return grade(gr.dataset.grade);
    if (e.target.closest("#rv-hint-btn")) {
      it._ans = $("#rv-ans")?.value;
      try { const h = await api("/api/repetition/session/hint", { session: s.id, index: i }); it._hint = h.hint; it.hints = h.hints; draw(); } catch (err) { toast(err.message); }
      return;
    }
    if (e.target.closest("#rv-show")) { if (confirm("Show the answer? It counts as Again: this topic comes back tomorrow with another question.")) send({ shown_first: true }); return; }
    if (e.target.closest("#rv-check")) {
      const ans = it.question.type === "mcq" ? it._pick : $("#rv-ans")?.value;
      if (ans == null || ans === "") { toast("Answer first, or press Show the answer."); return; }
      it._ans = ans; send({ answer: ans });
      return;
    }
    if (e.target.closest("#rv-remark")) { sending = true; try { const r = await api("/api/repetition/mark", { session: s.id, index: i }); s.items[i] = { ...it, ...r }; } catch (err) { toast(err.message); } sending = false; draw(); return; }
    if (e.target.closest("#rv-skip")) { const j = s.items.findIndex((x, k) => k > i && !x.done); i = j; draw(); }
  };
  current.keys = e => {
    if (e.target.matches("input, textarea, select")) return;
    const it = s.items[i]; if (!it) return;
    if (it.kind === "card") {
      if ((e.key === " " || e.key === "Enter") && !shownCard) { e.preventDefault(); shownCard = true; draw(); }
      else if (shownCard && ["1", "2", "3", "4"].includes(e.key)) cardGrade([0, 3, 4, 5][+e.key - 1]);
      return;
    }
    if (it.attempt?.status === "checked" && !it.done && ["1", "2", "3", "4"].includes(e.key)) grade(RV_GRADES[+e.key - 1][0]);
    else if (!it.attempt && it.question.type === "mcq") {
      const n = parseInt(e.key, 10);
      if (n >= 1 && n <= it.question.options.length) { it._pick = n - 1; draw(); }
      else if (e.key === "Enter" && it._pick != null) { e.preventDefault(); $("#rv-check")?.click(); }
    }
  };
  draw();
}

/* ---------- Plan ---------- */
async function rvPlan(examId, me) {
  const st = await api("/api/repetition/state");
  if (current !== me) return;
  const box = $("#rv");
  if (!st.exams.length) {
    box.innerHTML = `<div class="rows empty"><h3>No exams with a date and subject yet</h3><p>Add your exam dates in Settings (with the subject). Each exam gets a plan right away.${st.no_subject.length ? ` These have no subject: ${esc(st.no_subject.join(", "))}.` : ""}</p><a class="btn" href="#/settings">Open Settings</a></div>`;
    return;
  }
  const ex = st.exams.find(e => e.id === examId) || st.exams[0];
  const p = await api("/api/repetition/plan", { exam: ex.id });
  if (current !== me) return;
  const ev = p.evidence || {};
  const evTxt = ev.quality === "none" ? "Topic weights are equal: no past papers analysed for this subject yet."
    : `Weighted by ${plural(ev.papers, "analysed past paper")} (average marks per paper)${ev.quality === "low" ? ": low reliability, fewer than 3 papers" : ""}.${ev.subtopics_approx ? " Subtopics share their topic's weight evenly (approximate)." : ""}`;
  const names = p.unit_names || {};
  const cal = p.calendar.slice(0, 21);
  const maxMin = Math.max(st.settings.minutes, ...cal.map(c => c.minutes));
  const phases = { base: "Base: first learning and growing gaps", consolidation: "Consolidation: mixed exam questions", final: "Final: weak spots, mixed blocks and timed papers" };
  box.innerHTML = `
    <div class="seg" role="group" aria-label="Exam" style="margin-bottom:16px">${st.exams.map(e => `<button type="button" data-ex="${e.id}" aria-pressed="${e.id === ex.id}">${esc(e.name)}</button>`).join("")}</div>
    <div class="kpis">
      <div class="kpi"><div class="v">${p.days_left}<small>days</small></div><div class="k">${icon("clock")}${esc(phases[p.phase])}</div></div>
      <div class="kpi"><div class="v">${pctTxt(p.coverage)}</div><div class="k">${icon("layers")}Learning coverage (by weight)</div></div>
      <div class="kpi"><div class="v">${p.forecast == null ? "–" : pctTxt(p.forecast)}</div><div class="k">${icon("flame")}${p.forecast == null ? "Memory forecast: not enough data" : `Memory forecast on exam day (${p.initialized} of ${p.units})`}</div></div>
      <div class="kpi"><div class="v">${p.no_data}</div><div class="k">${icon("info")}Parts without data yet</div></div>
    </div>
    <p class="small muted">${esc(evTxt)} The forecast is how much you are likely to remember, not an exam mark.</p>
    ${p.capacity?.actual != null && p.capacity.actual < p.capacity.setting ? `<div class="notice">${icon("info")}<div><b>You usually manage about ${Math.round(p.capacity.actual)} minutes a day, not ${p.capacity.setting}.</b> The plan uses what you really do. Change the minutes in Review → Settings if that's wrong.</div></div>` : ""}
    ${p.realistic ? "" : `<div class="notice">${icon("info")}<div><b>The plan doesn't fit.</b> You need about ${p.need_minutes} minutes before the exam and have ${p.have_minutes} at ${st.settings.minutes} a day. About ${p.short_minutes} don't fit${p.extra_per_day ? `: about ${p.extra_per_day} more minutes a day would make it fit` : ""}. The most important and weakest topics are planned first; nothing is dropped without telling you. You can also take topics out of this exam below.</div></div>`}
    <section class="section"><div class="section-head"><h2>Next three weeks</h2><p>Minutes planned each day${st.settings.rest_days.length ? ", rest days empty" : ""}.</p></div>
      <div class="panel pad"><div style="display:grid;grid-template-columns:repeat(${cal.length},1fr);gap:4px;align-items:end;height:120px" role="img" aria-label="Planned minutes for the next ${cal.length} days">
        ${cal.map(c => `<div title="${fmtDay(c.date, { weekday: "short", day: "numeric", month: "short" })}: ${Math.round(c.minutes)} min${c.rest ? " (rest day)" : ""}" style="height:${Math.max(3, c.minutes / maxMin * 100)}%;background:${c.rest ? "var(--surface-3)" : "var(--pen)"};border-radius:3px"></div>`).join("")}
      </div><div class="small muted" style="display:flex;justify-content:space-between;margin-top:6px"><span>${fmtDay(cal[0]?.date || S.today)}</span><span>${cal.length ? fmtDay(cal[cal.length - 1].date) : ""}</span></div></div>
    </section>
    <section class="section"><div class="section-head"><h2>Topics in this exam</h2><p>By default every ${esc(ex.subject)} topic that starts before the exam. Tick to add or remove one; your choice stays.</p></div>
      <div class="panel pad" style="display:grid;gap:6px">${p.topics.map(t => `<label class="small"><input type="checkbox" data-scope="${t.id}" ${t.in ? "checked" : ""}> ${esc(t.name)} <span class="muted">· starts ${fmtDay(t.start)}${p.weights[t.id] != null ? ` · weight ${pctTxt(p.weights[t.id])}` : ""}</span></label>`).join("")}
      <div><button class="btn sm" type="button" id="rv-scope">Save topics</button></div></div>
    </section>
    ${p.deficit.length ? `<section class="section"><div class="section-head"><h2>What doesn't fit</h2></div><div class="rows">${[...new Set(p.deficit.map(x => x.unit))].slice(0, 12).map(k => {
      const kinds = p.deficit.filter(x => x.unit === k).map(x => ({ learn: "first learning", diagnostic: "first check", review: "a review", late_learning: "learnt late (after the final phase starts)", few_contacts: "fewer than 2 reviews before the exam" }[x.kind] || x.kind));
      return `<div class="row-link" style="cursor:default"><div class="row-title"><span>${esc(names[k] || k)}</span></div><div class="row-meta"><span>${esc([...new Set(kinds)].join(", "))}</span></div></div>`; }).join("")}</div></section>` : ""}
    <section class="section" id="rv-papers"><div class="section-head"><h2>Past papers</h2><p>Analysed to weigh topics by marks. The newest complete papers with a mark scheme are kept for your final practice: they never feed questions or new mocks.</p></div><div class="rows empty-note">Loading</div></section>`;
  box.onclick = async e => {
    const b = e.target.closest("[data-ex]"); if (b) { location.hash = `#/review/plan/${b.dataset.ex}`; return; }
    if (e.target.closest("#rv-scope")) {
      const on = new Set($$("[data-scope]", box).filter(x => x.checked).map(x => x.dataset.scope));
      const base = new Set(p.topics.filter(t => t.start <= ex.date).map(t => t.id));
      try { await api("/api/repetition/plan", { exam: ex.id, include: [...on].filter(t => !base.has(t)), exclude: [...base].filter(t => !on.has(t)) }); toast("Topics saved"); route(); } catch (err) { toast(err.message); }
    }
  };
  rvPapers(ex, st, me);
}

async function rvPapers(ex, st, me) {
  const r = await api("/api/repetition/papers", { subject: ex.subject });
  if (current !== me) return;
  const sec = $("#rv-papers");
  const job = r.job;
  const kind = (S.subjects.find(s => s.name === ex.subject) || {}).kind;
  sec.innerHTML = `<div class="section-head"><h2>Past papers</h2><p>Analysed to weigh topics by marks. The newest complete papers with a mark scheme are kept for your final practice: they never feed questions or new mocks.</p></div>
    ${job?.state === "running" ? `<div class="notice">${icon("info")}<div><b><span class="spinner" aria-hidden="true"></span> ${esc(job.step || "Reading past papers")}</b></div></div>` : ""}
    <div class="rows">${r.papers.map(p => `<div class="row-link" style="cursor:default">
      <div class="row-title"><span>${esc(p.title)}</span>${p.year ? `<span class="tag">${esc(p.year)}</span>` : ""}${p.reserved ? `<span class="tag soon">kept for the final</span>` : ""}${p.used ? `<span class="tag">sat ${fmtDay(p.used)}</span>` : ""}</div>
      <div class="row-meta"><span>${p.status === "ready" ? plural(p.questions, "question") : esc(p.status)}${p.needs_review ? `, ${p.needs_review} to check` : ""}</span>${p.paper_type === "topic_questions" ? "<span>topic questions: in your question bank, not in the weights</span>" : ""}<span>${p.has_mark_scheme ? "with mark scheme" : "no mark scheme found"}</span>${p.seen ? "<span>you've seen it</span>" : ""}</div>
      <div class="row-side">${p.reserved && ["maths", "science"].includes(kind) ? `<button class="btn sm primary" data-final="${p.id}">Sit it timed</button>` : ""}
        <button class="btn sm" data-res="${p.id}" data-v="${p.reserved ? 0 : 1}">${p.reserved ? "Release" : "Keep for final"}</button>
        ${p.seen ? "" : `<button class="btn sm quiet" data-seen="${p.id}">I've seen it</button>`}</div></div>`).join("") || `<div class="rows empty-note"><b>No analysed papers yet</b>${r.not_analysed.length ? `${plural(r.not_analysed.length, "paper")} found in your ${esc(ex.subject)} files.` : `No past papers found in your ${esc(ex.subject)} files.`}</div>`}</div>
    ${r.not_analysed.length ? `<div class="step-actions" style="margin-top:10px"><button class="btn" id="rv-analyse" ${st.ai && job?.state !== "running" ? "" : "disabled"}>Analyse ${plural(r.not_analysed.length, "paper")}</button>${st.ai ? "" : `<span class="small muted">Needs an AI (Settings → AI engine).</span>`}</div>` : ""}`;
  sec.onclick = async e => {
    const t = e.target.closest("button"); if (!t) return;
    try {
      if (t.id === "rv-analyse") { await api("/api/repetition/papers/analyse", { subject: ex.subject }); toast("Analysing in the background. This page updates when you come back."); busy(t, true, "Analysing"); return; }
      if (t.dataset.res) { await api("/api/repetition/papers/mark", { id: t.dataset.res, reserved: t.dataset.v === "1" }); }
      if (t.dataset.seen) { await api("/api/repetition/papers/mark", { id: t.dataset.seen, seen: true }); }
      if (t.dataset.final) {
        if (!confirm("Sit this paper now, timed, in Exam prep? After that it is no longer kept for the final.")) return;
        const m = await api("/api/repetition/papers/final", { id: t.dataset.final });
        location.hash = `#/subject/${encodeURIComponent(m.subject)}/exam/${m.mock}`; return;
      }
      rvPapers(ex, st, me);
    } catch (err) { toast(err.message); }
  };
}

/* ---------- Topics ---------- */
async function rvTopics(me) {
  const r = await api("/api/repetition/topics");
  if (current !== me) return;
  const box = $("#rv");
  const bySubj = {};
  r.units.forEach(u => (bySubj[u.subject || "Other"] = bySubj[u.subject || "Other"] || []).push(u));
  const live = r.units.filter(u => u.state !== "orphaned");
  const strength = u => u.state === "orphaned" ? esc(u.why || "") : u.recall == null ? (u.state === "diagnostic" ? "Needs a diagnostic" : "Not enough data") : `recall now ${pctTxt(u.recall)}`;
  box.innerHTML = Object.entries(bySubj).map(([s, us]) => `<section class="section"><div class="section-head"><h2>${esc(s)}</h2><p>${plural(us.filter(u => u.recall != null).length, "part")} with memory data of ${us.length}</p></div>
    <div class="rows">${us.map(u => `<div class="row-link" style="cursor:default">
      <div class="row-title"><span>${esc(u.names?.topic || u.tid)}${u.names?.sub ? ` <span class="muted">· ${esc(u.names.sub)}</span>` : ""}</span></div>
      <div class="row-meta"><span>${esc(RV_STATE[u.state] || u.state)}</span><span>${strength(u)}</span>${u.next_due ? `<span>next ${relDay(u.next_due)}</span>` : ""}${u.lapses ? `<span class="warn">${plural(u.lapses, "mistake")}</span>` : ""}${u.weight ? `<span>weight ${pctTxt(u.weight)}</span>` : ""}</div>
      <div class="row-side">${u.state === "orphaned" ? (u.rebound_to ? `<span class="tag">moved</span>` : `<select data-rebind="${esc(u.key)}" aria-label="Move its history to"><option value="">Move history to…</option>${live.filter(x => x.tid === u.tid).map(x => `<option value="${esc(x.key)}">${esc(x.names?.sub || x.names?.topic)}</option>`).join("")}</select>`)
        : u.state === "suspended" ? `<button class="btn sm" data-act="restore" data-key="${esc(u.key)}">Resume</button>` : `<button class="btn sm quiet" data-act="suspend" data-key="${esc(u.key)}">Pause</button>`}</div></div>`).join("")}</div></section>`).join("")
    || `<div class="rows empty"><h3>No topics yet</h3><p>Build your programme first.</p></div>`;
  box.onclick = async e => {
    const b = e.target.closest("[data-act]"); if (!b) return;
    try { await api("/api/repetition/unit/status", { key: b.dataset.key, action: b.dataset.act }); rvTopics(me); } catch (err) { toast(err.message); }
  };
  box.onchange = async e => {
    const sel = e.target.closest("[data-rebind]"); if (!sel || !sel.value) return;
    try { await api("/api/repetition/unit/status", { key: sel.dataset.rebind, action: "rebind", to: sel.value }); toast("History moved"); rvTopics(me); } catch (err) { toast(err.message); }
  };
}

/* ---------- Mistakes ---------- */
async function rvMistakes(me) {
  const r = await api("/api/repetition/mistakes", {});
  if (current !== me) return;
  const box = $("#rv");
  const subjects = [...new Set(r.mistakes.map(m => m.subject).filter(Boolean))];
  const topicsUnits = await api("/api/repetition/topics");
  const unitName = Object.fromEntries(topicsUnits.units.map(u => [u.key, (u.names?.topic || "") + (u.names?.sub ? `: ${u.names.sub}` : "")]));
  const draw = subj => {
    const list = r.mistakes.filter(m => !subj || m.subject === subj);
    box.innerHTML = `${subjects.length > 1 ? `<div class="seg" role="group" aria-label="Subject" style="margin-bottom:14px"><button type="button" data-s="" aria-pressed="${!subj}">All</button>${subjects.map(s => `<button type="button" data-s="${esc(s)}" aria-pressed="${s === subj}">${esc(SHORT[s] || s)}</button>`).join("")}</div>` : ""}
      ${r.unassigned.length ? `<section class="section"><div class="section-head"><h2>Results to place</h2><p>Mock questions on a topic with subtopics: say which subtopic each one tested, so it counts for the right part.</p></div>
        <div class="rows">${r.unassigned.map(x => `<div class="row-link" style="cursor:default"><div class="row-title"><span class="md">${md(x.question)}</span></div>
          <div class="row-meta"><span>${x.score} / ${x.max}</span><span>${fmtDay(x.at)}</span></div>
          <div class="row-side"><select data-assign="${x.id}" aria-label="Subtopic"><option value="">Subtopic…</option>${x.subs.map(k => `<option value="${esc(k)}">${esc(unitName[k] || k)}</option>`).join("")}</select></div></div>`).join("")}</div></section>` : ""}
      ${list.length ? `<div class="rows">${list.map(m => `<article class="question" style="margin-bottom:12px">
          <div class="q-top"><span class="q-num">${subjPill(m.subject || "")} ${esc(m.name)}</span><span class="marks">${m.score != null ? `${m.score} / ${m.max}` : ""} · ${esc(m.grade)}</span></div>
          ${m.question ? `<div class="md">${md(m.question)}</div>` : `<p class="small muted">From ${esc(m.source || "a test")}.</p>`}
          ${m.feedback ? `<div class="md small" style="margin-top:8px">${md(m.feedback)}</div>` : ""}
          <p class="small muted" style="margin-top:8px">${fmtDay(m.at.slice(0, 10))}${m.file ? ` · ${esc(m.file)}` : ""} · ${m.next_due ? `a new question on it ${relDay(m.next_due)}` : esc(RV_STATE[m.state] || "")}</p>
        </article>`).join("")}</div>` : `<div class="rows empty-note"><b>No mistakes saved</b>Wrong or hard answers in Review, Learn tests, Practice and mocks show here.</div>`}`;
  };
  draw("");
  box.onclick = e => { const b = e.target.closest("[data-s]"); if (b) draw(b.dataset.s); };
  box.onchange = async e => {
    const sel = e.target.closest("[data-assign]"); if (!sel || !sel.value) return;
    try { await api("/api/repetition/unit/status", { action: "assign", id: sel.dataset.assign, to: sel.value }); toast("Placed"); rvMistakes(me); } catch (err) { toast(err.message); }
  };
}

/* ---------- Settings ---------- */
async function rvSettings(me) {
  const [st, m] = await Promise.all([api("/api/repetition/state"), api("/api/repetition/metrics")]);
  if (current !== me) return;
  const s = st.settings;
  $("#rv").innerHTML = `<section class="panel pad" style="display:grid;gap:16px;max-width:640px">
    <label class="field"><span>Minutes a day <span class="hint">Review time you can give most days (30–45 works well)</span></span><input type="number" id="rv-min" min="5" max="300" value="${s.minutes}" style="width:120px"></label>
    <fieldset class="field"><legend>Rest days <span class="hint">Nothing is planned on these days</span></legend><div style="display:flex;gap:10px;flex-wrap:wrap">${st.days.map((d, i) => `<label class="small"><input type="checkbox" data-rest="${i}" ${s.rest_days.includes(i) ? "checked" : ""}> ${d}</label>`).join("")}</div></fieldset>
    <label class="field"><span>How much to remember between reviews <span class="hint">Higher means more frequent reviews (85–90%)</span></span><input type="range" id="rv-target" min="0.85" max="0.90" step="0.01" value="${s.target}"><span class="small" id="rv-target-v">${Math.round(s.target * 100)}%</span></label>
    <label class="field"><span>Past papers kept for the final <span class="hint">The newest complete papers with a mark scheme (1–3)</span></span><input type="number" id="rv-res" min="1" max="3" value="${s.reserve}" style="width:120px"></label>
    <p class="small muted">Exam dates are set in <a href="#/settings">Settings</a>. Before the exam Study Desk aims for ${Math.round(s.exam_target * 100)}% recall. Model ${esc(st.model)}${st.personal.version ? `, personal speed ${st.personal.factor} (calibrated ${fmtDay(st.personal.checked)})` : ", personal speed not calibrated yet (after about 200 answers)"}.</p>
    <div><button class="btn primary" type="button" id="rv-save">Save</button></div></section>
    <section class="section"><div class="section-head"><h2>How it's working</h2><p>Saved data only. For checking the system, not a score.</p></div>
      <div class="panel pad small" style="display:grid;gap:6px">
        <div>Sessions: <b>${m.sessions}</b> (${m.complete} finished) on ${plural(m.days, "day")}, ${Math.round(m.minutes_done)} min in total. Planned ${m.planned_minutes} min a day${m.actual_capacity != null ? `, you manage about ${Math.round(m.actual_capacity)}` : ""}.</div>
        <div>Remembered next time after: ${RV_GRADES.map(([g, l]) => `${l} ${m.by_grade[g].next_recalled != null ? pctTxt(m.by_grade[g].next_recalled) : "–"} (${m.by_grade[g].answers})`).join(" · ")}</div>
        <div>Checked without AI: ${m.auto_vs_ai.auto || 0} · by AI: ${m.auto_vs_ai.ai || 0}${m.forecast_error != null ? ` · forecast error ${pctTxt(m.forecast_error)}` : ""}</div>
        <div>Questions: ${m.questions} (${m.questions_unverified} written without a second check, ${m.questions_needing_review} waiting to be checked) · past-paper questions ${m.paper_questions}, ${m.paper_questions_corrected} corrected by you</div>
        <div>Back to learning after three misses: ${m.relearned} · answers waiting for marking: ${m.pending_marking}</div>
      </div></section>`;
  $("#rv-target").oninput = e => { $("#rv-target-v").textContent = `${Math.round(e.target.value * 100)}%`; };
  $("#rv-save").onclick = async () => {
    try {
      await api("/api/repetition/settings", { minutes: +$("#rv-min").value, target: +$("#rv-target").value, reserve: +$("#rv-res").value,
        rest_days: $$("[data-rest]").filter(x => x.checked).map(x => +x.dataset.rest) });
      toast("Saved. Your plans are rebuilt."); refresh();
    } catch (err) { toast(err.message); }
  };
}
