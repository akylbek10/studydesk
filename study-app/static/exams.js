/* =====================================================================
   EXAMS (#/exams/<subject>[/<mock id>]): every assessment of a subject (exam dates from Settings, end of semester
   tests, mid-terms, formatives, quizzes, coursework found in the course files) with its files, a practice version
   of each, and the mock tests that used to live in the subject's Exam prep.
   ===================================================================== */
const ASSESS_ROLE = { paper: "Papers", mark_scheme: "Mark schemes and answers", exemplar: "Exemplars", brief: "Instructions and revision", feedback: "Feedback", results: "Results" };
const assessPoll = { timer: 0 };

async function renderExams(subject, mockId) {
  setNav("exams", "Exams");
  if (!S.subjects.length) { view.innerHTML = `<div class="rows empty" style="margin-top:40px"><h3>No subjects yet</h3><p>Set up your programme first.</p></div>`; return; }
  const next = S.exams.filter(e => e.date >= S.today).sort((a, b) => a.date.localeCompare(b.date))[0];
  const s = S.subjects.find(x => x.name === subject) || S.subjects.find(x => x.name === next?.subject) || S.subjects[0];
  const mocks = s.kind === "maths" || s.kind === "science";        // mock tests of chosen topics: maths and science papers
  view.innerHTML = `
    <div class="page-head"><div>
      <h1>Exams</h1>
      <p class="sub">Every test, quiz and coursework from your exam dates and course files, with its papers, mark schemes and feedback. Write a practice version of any test: a new paper like it, with different questions.</p>
    </div></div>
    ${keyNotice()}
    <nav class="tabs" aria-label="Subjects">${S.subjects.map(x =>
      `<a href="#/exams/${encodeURIComponent(x.name)}" ${x === s ? 'aria-current="page"' : ""}><span class="swatch" style="display:inline-block;width:10px;height:10px;border-radius:3px;background:${subjColor(x.name)}"></span>${esc(x.name)}</a>`).join("")}</nav>
    ${mockId ? `<div id="pane"></div>` : `<div id="as-list"><div class="rows empty-note">Looking through your ${esc(s.name)} files</div></div>
      ${mocks ? `<h2 class="exam-h as-mocks-h">Mock tests from all your ${esc(s.name)} papers</h2><div id="pane"></div>` : ""}`}`;
  if (mockId) return renderMock(s, mockId);
  await assessList(s, true);
  if (mocks && $("#pane")) paneExam(s);
}

async function assessList(s, auto) {
  const hash = location.hash, box = $("#as-list");
  if (!box) return;
  let r;
  try { r = await api("/api/assessments/list", { subject: s.name, auto }); }
  catch (err) { box.innerHTML = `<div class="rows empty"><h3>Couldn't load your assessments</h3><p>${esc(err.message)}</p></div>`; return; }
  if (location.hash !== hash) return;
  const running = r.job?.state === "running";
  const note = running ? `<span class="spinner" aria-hidden="true"></span> The AI is grouping your files into assessments and looking for dates. Grouped by file names until then.`
    : !r.ai ? `Grouped by file names. Connect an AI in Settings → AI engine to group them better and find their dates.`
    : r.job?.state === "error" ? `The AI couldn't group them (${esc(r.job.error || "error")}), so they are grouped by file names.`
    : r.sorted_at ? `Grouped by the AI ${esc(relDay(r.sorted_at))}.` : "";
  box.innerHTML = `
    ${note ? `<div class="as-note muted small">${note}${r.ai && !running ? ` <button class="btn sm quiet" type="button" id="as-resort">${icon("refresh")}Group again</button>` : ""}</div>` : ""}
    ${r.assessments.length ? r.assessments.map(a => assessHTML(s, a)).join("")
      : `<div class="rows empty"><h3>No assessments found for ${esc(s.name)}</h3><p>Add your exam dates in Settings. Tests, quizzes and coursework show here once their files are in your course folders.</p></div>`}`;
  box.onclick = async e => {
    const b = e.target.closest("button");
    if (!b) return;
    try {
      if (b.id === "as-resort") { await api("/api/assessments/sort", { subject: s.name }); return assessList(s, false); }
      if (b.dataset.practise) {
        const diff = $(`select[data-diff="${b.dataset.practise}"]`, box)?.value || "real";
        busy(b, true, "Starting");
        await api("/api/assessments/practice", { subject: s.name, id: b.dataset.practise, difficulty: diff });
        toast("Writing your practice version. It shows under the test.");
        return assessList(s, false);
      }
      if (b.dataset.del) {
        if (!confirm("Delete this practice version and its marks?")) return;
        await api("/api/exam/delete", { subject: s.name, id: b.dataset.del });
        return assessList(s, false);
      }
    } catch (err) { toast(err.message); busy(b, false); }
  };
  $$("[data-select-row]", box).forEach(row => row.addEventListener("click", e => { if (!e.target.closest("button, a")) location.hash = row.dataset.selectRow; }));
  const working = r.assessments.some(a => a.practice.some(m => m.status === "writing" || m.status === "marking"));
  clearTimeout(assessPoll.timer);
  if (running || working) assessPoll.timer = setTimeout(() => { if (location.hash === hash) assessList(s, true); }, 5000);
}

function assessHTML(s, a) {
  const by = {};
  a.files.forEach(f => (by[f.role] ||= []).push(f));
  const when = a.date ? `<span>${esc(fmtDay(a.date, { weekday: "short", day: "numeric", month: "short", year: "numeric" }))}, ${esc(relDay(a.date))}</span>` : `<span class="faint">No date found</span>`;
  return `<section class="panel assess" id="${esc(a.id)}">
    <h2 class="exam-h">${esc(a.name)}</h2>
    <div class="row-meta"><span class="tag">${esc(a.kind)}</span>${when}${a.settings ? `<span class="faint">From your exam dates</span>` : ""}</div>
    ${a.files.length ? Object.keys(ASSESS_ROLE).filter(k => by[k]).map(k => `<div class="file-group"><h3>${ASSESS_ROLE[k]}</h3><div class="rows">${by[k].map(assessFileHTML).join("")}</div></div>`).join("")
      : `<p class="muted small">No files for it in your course folders yet.${a.can_practise ? " A practice version follows your other papers and the topics taught before it." : ""}</p>`}
    ${a.practice.length ? `<div class="file-group"><h3>Your practice versions</h3><div class="rows">${a.practice.map(m => mockRowHTML(s, m)).join("")}</div></div>` : ""}
    ${a.can_practise ? `<div class="exam-row">
        <label class="exam-field"><span class="lbl">Difficulty</span><select data-diff="${esc(a.id)}">${Object.entries(MOCK_DIFF).map(([k, l]) => `<option value="${k}" ${k === "real" ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <button class="btn primary" type="button" data-practise="${esc(a.id)}">${icon("sparkles")}Write a practice version</button>
      </div>
      <p class="faint small">Same format, marks, difficulty and topics as ${a.files.some(f => f.role === "paper" && !f.kept) ? "this test's papers" : "your real papers"}, with different questions. Takes 5 to 15 minutes; you can leave this page.${a.files.some(f => f.kept) ? " Papers kept for your final practice are not shown to the AI." : ""}</p>` : ""}
  </section>`;
}

function assessFileHTML(f) {
  const ext = (f.name.split(".").pop() || "").toUpperCase();
  const inner = `<span class="ext">${esc(ext)}</span><span class="name">${esc(f.name.replace(/\.[^.]+$/, ""))}<span class="file-hit">${esc(f.folder)}</span></span>${
    f.kept ? `<span class="tag soon" title="The Review plan keeps this paper for a timed practice just before the exam">Kept for your final</span>` : ""}${f.original ? icon("chevronRight") : ""}`;
  return f.original ? `<a class="file" href="${fileHref(f.path)}">${inner}</a>` : `<div class="file">${inner}</div>`;
}
