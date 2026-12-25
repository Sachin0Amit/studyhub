/* StudyHub Study Suite v2.2 — flashcards (SRS), quiz, ask-the-notes, notes editor.
   Loaded before app.js; all helpers ($, $$, api, esc, icoSvg, toast …) resolve at call time. */

/* ------------------------------------------------------------------ helpers */
async function stPost(path, body) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
}
const stAgo = ts => {
  const s = Math.max(1, (Date.now() / 1000 - ts));
  if (s < 90) return "just now";
  if (s < 3600) return Math.round(s / 60) + "m ago";
  if (s < 86400) return Math.round(s / 3600) + "h ago";
  return Math.round(s / 86400) + "d ago";
};
const stGradeMeta = [
  { k: "again", label: "Again", hint: "<10m", key: "1", cls: "g0" },
  { k: "hard", label: "Hard", hint: "short", key: "2", cls: "g1" },
  { k: "good", label: "Good", hint: "normal", key: "3", cls: "g2" },
  { k: "easy", label: "Easy", hint: "long", key: "4", cls: "g3" },
];

/* -------------------------------------------------------------- study home */
async function viewStudy(params = {}) {
  const note = params.note || "";
  const mode = params.mode || "";
  if (note && mode) return studySession(note, mode);
  if (note && !mode) return studySession(note, "deck");
  const app = $("#app");
  app.innerHTML = `<div class="loading"><span class="spinner"></span>Loading your study decks…</div>`;
  let d;
  try { d = await api("/api/ai/study"); }
  catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Study Suite unavailable", esc(e.message), '<a class="btn ghost sm" href="#/notes">AI Notes</a>')}</div>`;
    return;
  }
  const s = d.stats;
  const due = s.due || 0;
  app.innerHTML = `<div class="view study-view">
    <div class="study-hero">
      <div>
        <h1 class="page-title">${icoSvg("cards", "ic-md")} Study Suite</h1>
        <p class="page-sub">Turn your AI notebooks into flashcards, quizzes and a tutor you can ask anything — spaced repetition keeps every card coming back at the right time.</p>
      </div>
      <div class="study-hero-actions">
        <a class="btn ghost sm" href="/api/ai/study/export.csv">${icoSvg("download")} Export Anki CSV</a>
        <a class="btn sm" href="#/notes">${icoSvg("bookOpen")} AI Notes</a>
      </div>
    </div>
    <div class="study-stats">
      <div class="study-stat"><span class="n ${due ? "hot" : ""}">${fmtNum(due)}</span><span class="l">${icoSvg("zap", "ic-xs")} due now</span></div>
      <div class="study-stat"><span class="n">${fmtNum(s.new)}</span><span class="l">${icoSvg("sparkles", "ic-xs")} new cards</span></div>
      <div class="study-stat"><span class="n">${fmtNum(s.cards)}</span><span class="l">${icoSvg("cards", "ic-xs")} total cards</span></div>
      <div class="study-stat"><span class="n">${fmtNum(s.reviews_24h)}</span><span class="l">${icoSvg("history", "ic-xs")} reviews / 24h</span></div>
      <div class="study-stat"><span class="n">${s.streak || 0}</span><span class="l">${icoSvg("flame", "ic-xs")} day streak</span></div>
    </div>
    <section class="study-sec">
      <div class="study-sec-head"><h2>${icoSvg("cards", "ic-sm")} Your decks</h2>${due ? `<a class="btn sm" href="#/study?note=${esc(d.decks.find(x => x.due > 0)?.note_id || d.decks[0]?.note_id || "")}&mode=deck">Study due cards</a>` : ""}</div>
      ${d.decks.length ? `<div class="study-decks">${d.decks.map(x => `
        <article class="study-deck${x.due ? " has-due" : ""}">
          <div class="study-deck-top">${platChip(x.platform)}${x.due ? `<span class="study-due-pill">${icoSvg("zap", "ic-xs")} ${x.due} due</span>` : `<span class="study-ok-pill">${icoSvg("check", "ic-xs")} on schedule</span>`}</div>
          <a class="study-deck-title" href="#/note/${esc(x.note_id)}">${esc(trunc(x.title, 60))}</a>
          <p class="study-deck-sub">${esc(trunc(x.one_liner || x.course || "", 90))}</p>
          <div class="study-deck-meta">
            <span>${icoSvg("cards", "ic-xs")} ${x.cards} cards</span>
            <span>${icoSvg("sparkles", "ic-xs")} ${x.fresh} new</span>
            ${x.quiz_best != null ? `<span>${icoSvg("target", "ic-xs")} best ${x.quiz_best}%</span>` : ""}
          </div>
          <div class="study-deck-actions">
            <a class="btn sm" href="#/study?note=${esc(x.note_id)}&mode=deck">${icoSvg("cards")} Flashcards</a>
            <a class="btn ghost sm" href="#/study?note=${esc(x.note_id)}&mode=quiz">${icoSvg("target")} Quiz</a>
            <a class="btn ghost sm" href="#/study?note=${esc(x.note_id)}&mode=ask">${icoSvg("chat")} Ask</a>
          </div>
        </article>`).join("")}</div>`
      : emptyState("cards", "No decks yet", "Generate a deck from any AI notebook — flashcards, formulas and exam questions become study cards in one click.",
          d.no_deck.length ? "" : '<a class="btn sm" href="#/notes">Open AI Notes</a>')}
      ${(d.no_deck || []).length ? `<div class="study-gen-row">
        <span class="mut small">Create a deck:</span>
        ${d.no_deck.map(x => `<button class="study-gen-chip" data-gen="${esc(x.note_id)}">${icoSvg("plus", "ic-xs")} ${esc(trunc(x.title, 44))}</button>`).join("")}
      </div>` : ""}
    </section>
    <div class="study-cols">
      <section class="study-sec">
        <div class="study-sec-head"><h2>${icoSvg("history", "ic-sm")} Recent reviews</h2></div>
        ${d.recent.length ? `<ul class="study-feed">${d.recent.map(r => `
          <li><span class="study-grade-dot ${esc(r.grade)}"></span>
            <div><b>${esc(trunc(r.front, 70))}</b><span class="mut small">${icoSvg("bookOpen", "ic-xs")} ${esc(trunc(r.title || "", 34))} · ${stAgo(r.reviewed_at)}</span></div>
          </li>`).join("")}</ul>` : `<p class="mut small study-empty-line">No reviews yet — open a deck and grade a few cards.</p>`}
      </section>
      <section class="study-sec">
        <div class="study-sec-head"><h2>${icoSvg("target", "ic-sm")} Recent quizzes</h2></div>
        ${d.quizzes.length ? `<ul class="study-feed">${d.quizzes.map(q => {
          const pct = Math.round(q.score * 100 / Math.max(1, q.total));
          return `<li><span class="study-quiz-score ${pct >= 80 ? "hi" : pct >= 50 ? "mid" : "lo"}">${pct}%</span>
            <div><b>${esc(trunc(q.title || "Quiz", 56))}</b><span class="mut small">${q.score}/${q.total} · ${stAgo(q.created_at)}</span></div>
            <a class="btn ghost sm" href="#/study?note=${esc(q.note_id)}&mode=quiz">Retry</a></li>`;
        }).join("")}</ul>` : `<p class="mut small study-empty-line">No quiz attempts yet — try a 10-question round.</p>`}
      </section>
    </div>
  </div>`;
  $$(".study-gen-chip").forEach(b => b.onclick = async () => {
    b.disabled = true; b.innerHTML = `<span class="spinner"></span>`;
    try {
      await stPost(`/api/ai/study/deck/${b.dataset.gen}/generate`, {});
      toast("Deck created");
      viewStudy({});
    } catch (e) { toast(esc(e.message), true); b.disabled = false; b.innerHTML = `${icoSvg("plus", "ic-xs")} retry`; }
  });
}
window.viewStudy = viewStudy;

/* --------------------------------------------------------- session (modes) */
async function studySession(noteId, mode) {
  const app = $("#app");
  app.innerHTML = `<div class="loading"><span class="spinner"></span>Preparing your study session…</div>`;
  if (mode === "quiz") return studyQuiz(noteId);
  if (mode === "ask") return studyAsk(noteId);
  if (mode === "edit") return studyEdit(noteId);
  return studyDeck(noteId);
}

function studyBackBar(n) {
  return `<nav class="crumbs">
    <a href="#/study">${icoSvg("arrow-left", "ic-sm")} Study</a>${icoSvg("chevron-right", "ic-sm")}
    <a href="#/note/${esc(n.note_id)}">Notebook</a>${icoSvg("chevron-right", "ic-sm")}
    <span class="cur">${esc(trunc(n.title, 44))}</span></nav>`;
}

/* ------------------------------------------------------------- flashcards */
async function studyDeck(noteId) {
  const app = $("#app");
  let d;
  try {
    d = await api(`/api/ai/study/deck/${encodeURIComponent(noteId)}`);
    if (!d.note.cards || !d.note.cards.length) {
      try { await stPost(`/api/ai/study/deck/${encodeURIComponent(noteId)}/generate`, {}); d = await api(`/api/ai/study/deck/${encodeURIComponent(noteId)}`); } catch {}
    }
  } catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Deck unavailable", esc(e.message), '<a class="btn ghost sm" href="#/study">Back to Study</a>')}</div>`;
    return;
  }
  const n = d.note;
  if (!n.cards || !n.cards.length) {
    app.innerHTML = `<div class="view">${studyBackBar(n)}${emptyState("cards", "Nothing to study yet", "This notebook has no derivable material (key terms, formulas, exam questions or sections).", '<a class="btn sm" href="#/note/' + esc(noteId) + '">Open notebook</a>')}</div>`;
    return;
  }
  const queue = n.cards.filter(c => c.state !== "later").slice(0, 20);
  const later = n.cards.length - queue.length;
  let i = 0, flipped = false, done = 0, againCt = 0, goodCt = 0;

  function paint() {
    if (i >= queue.length) {
      app.innerHTML = `<div class="view study-view">${studyBackBar(n)}
        <div class="study-done">
          <div class="study-done-emoji">${done ? "🎯" : "📚"}</div>
          <h2>Session complete</h2>
          <p>${done} card${done === 1 ? "" : "s"} graded · ${goodCt} remembered · ${againCt} to revisit${later ? ` · ${later} later card${later === 1 ? "" : "s"} skipped` : ""}</p>
          <div class="study-done-actions">
            <a class="btn sm" href="#/study?note=${esc(noteId)}&mode=deck">${icoSvg("refresh")} Study again</a>
            <a class="btn ghost sm" href="#/study?note=${esc(noteId)}&mode=quiz">${icoSvg("target")} Take the quiz</a>
            <a class="btn ghost sm" href="#/study">${icoSvg("cards")} Study home</a>
          </div>
        </div></div>`;
      return;
    }
    const c = queue[i];
    const pct = Math.round(i * 100 / queue.length);
    app.innerHTML = `<div class="view study-view">${studyBackBar(n)}
      <div class="study-bar">
        <span class="study-count">${i + 1} / ${queue.length}${later ? ` <span class="mut small">(+${later} later)</span>` : ""}</span>
        <div class="study-progress"><i style="width:${pct}%"></i></div>
        <span class="study-kind tbadge">${esc(c.kind)}</span>
      </div>
      <div class="study-stage">
        <button class="study-card${flipped ? " flipped" : ""}" id="st-card" aria-label="Flip card">
          <span class="study-card-inner">
            <span class="study-face front">
              <span class="study-face-tag">${icoSvg("cards", "ic-xs")} Question · tap to flip</span>
              <b class="study-face-text">${esc(c.front)}</b>
            </span>
            <span class="study-face back">
              <span class="study-face-tag">${icoSvg("check", "ic-xs")} Answer</span>
              <b class="study-face-text">${esc(c.back)}</b>
            </span>
          </span>
        </button>
        ${flipped ? `<div class="study-grades">${stGradeMeta.map((g, gi) => `
          <button class="study-grade ${g.cls}" data-g="${g.k}"><b>${g.label}</b><span>${g.hint}</span><i>${gi + 1}</i></button>`).join("")}</div>`
        : `<button class="btn study-flip-hint" id="st-flip">${icoSvg("refresh")} Flip card <kbd>space</kbd></button>`}
      </div>
      <p class="study-kbd-hint mut small">${icoSvg("keyboard", "ic-xs")} <kbd>space</kbd> flip · <kbd>1</kbd>–<kbd>4</kbd> grade · <kbd>s</kbd> skip</p>
    </div>`;
    const cardEl = $("#st-card");
    cardEl.onclick = () => { if (!flipped) { flipped = true; paint(); } };
    $("#st-flip")?.addEventListener("click", () => { flipped = true; paint(); });
    $$(".study-grade").forEach(b => b.onclick = () => grade(b.dataset.g));
  }

  async function grade(g) {
    const c = queue[i];
    const meta = stGradeMeta.find(x => x.k === g);
    done += 1; if (meta.cls === "g0") againCt++; else goodCt++;
    i += 1; flipped = false; paint();
    try { await stPost("/api/ai/study/review", { card_id: c.id, grade: g }); } catch {}
  }
  function onKey(e) {
    if (e.repeat) return;
    const k = e.key.toLowerCase();
    if (k === " ") { e.preventDefault(); if (!flipped && $("#st-card")) { flipped = true; paint(); } return; }
    if (k === "s" && i < queue.length) { i += 1; flipped = false; paint(); return; }
    if (["1", "2", "3", "4"].includes(k) && flipped) { grade(stGradeMeta[+k - 1].k); }
  }
  window.addEventListener("keydown", onKey);
  onCleanup(() => window.removeEventListener("keydown", onKey));
  paint();
}

/* ------------------------------------------------------------------ quiz */
async function studyQuiz(noteId) {
  const app = $("#app");
  let d;
  try { d = await api(`/api/ai/study/quiz/${encodeURIComponent(noteId)}`); }
  catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Quiz unavailable", esc(e.message), '<a class="btn ghost sm" href="#/study">Back to Study</a>')}</div>`;
    return;
  }
  const n = d.note, qs = d.mcq || [];
  if (!qs.length) {
    app.innerHTML = `<div class="view">${studyBackBar(n)}${emptyState("target", "No quiz material", "This notebook has fewer than four key terms — not enough to build distractors.", `<a class="btn sm" href="#/study?note=${esc(noteId)}&mode=deck">Try flashcards</a>`)}</div>`;
    return;
  }
  let i = 0, score = 0, picked = -1;
  const detail = [];

  function paint() {
    if (i >= qs.length) return paintDone();
    const q = qs[i], pct = Math.round(i * 100 / qs.length);
    app.innerHTML = `<div class="view study-view">${studyBackBar(n)}
      <div class="study-bar">
        <span class="study-count">Q ${i + 1} / ${qs.length}</span>
        <div class="study-progress"><i style="width:${pct}%"></i></div>
        <span class="study-kind tbadge">${score} correct</span>
      </div>
      <div class="study-stage">
        <div class="study-quiz-card">
          <b class="study-q-text">${esc(q.q)}</b>
          <div class="study-opts">${q.options.map((o, oi) => `
            <button class="study-opt${picked < 0 ? "" : oi === q.answer ? " right" : oi === picked ? " wrong" : " dim"}" data-oi="${oi}">
              <i>${String.fromCharCode(65 + oi)}</i><span>${esc(trunc(o, 130))}</span>
              ${picked >= 0 && oi === q.answer ? icoSvg("check", "ic-xs") : ""}
              ${picked === oi && oi !== q.answer ? icoSvg("x", "ic-xs") : ""}
            </button>`).join("")}</div>
          ${picked >= 0 ? `<div class="study-why">${icoSvg("info", "ic-xs")} ${esc(q.why || "")}</div>
            <div class="study-next"><button class="btn sm" id="st-next">${i + 1 === qs.length ? "See score" : "Next question"} <kbd>${i + 1 === qs.length ? "enter" : "→"}</kbd></button></div>` : ""}
        </div>
      </div>
      ${(d.selfcheck || []).length && i === qs.length - 1 ? "" : ""}
      <p class="study-kbd-hint mut small">${icoSvg("keyboard", "ic-xs")} <kbd>1</kbd>–<kbd>${Math.min(9, qs[i].options.length)}</kbd> choose</p>
    </div>`;
    $$(".study-opt").forEach(b => b.onclick = () => {
      if (picked >= 0) return;
      picked = +b.dataset.oi;
      if (picked === q.answer) { score += 1; }
      detail.push({ q: q.q, ok: picked === q.answer });
      paint();
    });
    $("#st-next")?.addEventListener("click", next);
  }
  function next() { i += 1; picked = -1; paint(); }

  async function paintDone() {
    const pct = Math.round(score * 100 / qs.length);
    const verdict = pct >= 80 ? "Excellent — you own this topic." : pct >= 50 ? "Solid — the misses tell you what to re-learn." : "Rough round — review the deck, then come back.";
    app.innerHTML = `<div class="view study-view">${studyBackBar(n)}
      <div class="study-done">
        <div class="study-done-emoji">${pct >= 80 ? "🏆" : pct >= 50 ? "💪" : "📚"}</div>
        <h2>${score} / ${qs.length} correct</h2>
        <p>${verdict}</p>
        <div class="study-done-actions">
          <a class="btn sm" href="#/study?note=${esc(noteId)}&mode=deck">${icoSvg("cards")} Drill the deck</a>
          <a class="btn ghost sm" href="#/study">${icoSvg("arrow-left")} Study home</a>
        </div>
      </div>
      ${(d.selfcheck || []).length ? `<div class="study-sec">
        <div class="study-sec-head"><h2>${icoSvg("bookOpen", "ic-sm")} Self-check — written practice</h2></div>
        <div class="study-selfchecks">${d.selfcheck.map((x, xi) => `
          <details class="study-selfcheck"><summary><b>Q${xi + 1}. ${esc(x.q)}</b><span class="btn ghost sm">Reveal</span></summary>
          <p>${esc(x.a)}</p></details>`).join("")}</div>
      </div>` : ""}
    </div>`;
    try { await stPost(`/api/ai/study/quiz/${encodeURIComponent(noteId)}/attempt`, { note_id: noteId, score, total: qs.length, detail }); } catch {}
  }

  function onKey(e) {
    if (e.repeat || i >= qs.length) return;
    const q = qs[i];
    if (picked < 0 && /^[1-9]$/.test(e.key) && +e.key <= q.options.length) {
      const oi = +e.key - 1;
      if (picked < 0) { picked = oi; if (oi === q.answer) score += 1; detail.push({ q: q.q, ok: oi === q.answer }); paint(); }
    } else if (picked >= 0 && (e.key === "Enter" || e.key === "ArrowRight")) next();
  }
  window.addEventListener("keydown", onKey);
  onCleanup(() => window.removeEventListener("keydown", onKey));
  paint();
}

/* ------------------------------------------------------------------- ask */
async function studyAsk(noteId) {
  const app = $("#app");
  app.innerHTML = `<div class="loading"><span class="spinner"></span>Opening the tutor…</div>`;
  let d, hist;
  try {
    d = await api(`/api/ai/study/deck/${encodeURIComponent(noteId)}`);
    hist = await api(`/api/ai/study/ask/${encodeURIComponent(noteId)}`);
  } catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Tutor unavailable", esc(e.message), '<a class="btn ghost sm" href="#/study">Back to Study</a>')}</div>`;
    return;
  }
  const n = d.note;
  const sugg = (n.cards || []).slice(0, 3).map(c => c.front.replace(/^(Define|Recall the key idea of): /, ""));
  app.innerHTML = `<div class="view study-view">${studyBackBar(n)}
    <div class="study-ask-head">
      <h1 class="page-title">${icoSvg("chat", "ic-md")} Ask this notebook</h1>
      <p class="page-sub">Every answer is grounded in ${esc(n.title)} — passages are retrieved from the notebook first, then ${""}your connected AI (if any) phrases the answer.</p>
    </div>
    <div class="study-chat" id="st-chat">
      ${(hist.history || []).length ? hist.history.map(h => `
        <div class="study-msg user"><span>${esc(h.question)}</span></div>
        <div class="study-msg bot"><span>${esc(trunc(h.answer, 700))}</span><i class="mut small">${h.provider === "local" ? "local retrieval" : "AI · " + esc(h.provider)} · ${stAgo(h.created_at)}</i></div>`).join("").slice(0, 4000)
      : `<div class="study-msg bot first"><span>Ask me anything about this lecture — concepts, formulas, code, "explain X like I'm new", you name it.</span></div>`}
    </div>
    <form class="study-ask-form" id="st-ask-form">
      <input id="st-q" type="text" placeholder="e.g. ${esc(trunc(sugg[0] || "Explain the core idea in simple words", 60))}" autocomplete="off" maxlength="300">
      <button class="btn sm" type="submit" id="st-ask-btn">${icoSvg("chat")} Ask</button>
    </form>
    ${sugg.length ? `<div class="study-suggs"><span class="mut small">Try:</span>${sugg.map(x => `<button class="study-gen-chip" data-q="${esc(x)}">${esc(trunc(x, 52))}</button>`).join("")}</div>` : ""}
  </div>`;
  const chat = $("#st-chat");
  const form = $("#st-ask-form");
  const input = $("#st-q");
  form.onsubmit = async e => {
    e.preventDefault();
    const q = input.value.trim();
    if (!q) return;
    input.value = "";
    chat.insertAdjacentHTML("beforeend", `<div class="study-msg user"><span>${esc(q)}</span></div><div class="study-msg bot thinking" id="st-thinking"><span><span class="spinner"></span> searching the notebook…</span></div>`);
    chat.scrollTop = chat.scrollHeight;
    try {
      const r = await stPost(`/api/ai/study/ask/${encodeURIComponent(noteId)}`, { question: q });
      $("#st-thinking")?.remove();
      chat.insertAdjacentHTML("beforeend", `
        <div class="study-msg bot"><span>${esc(r.answer).replace(/\n/g, "<br>")}</span>
          <div class="study-srcs">${r.sources.map(s2 => `<span class="study-src">${icoSvg("bookOpen", "ic-xs")} ${esc(s2.title)}</span>`).join("")}</div>
          <i class="mut small">${r.provider === "local" ? "local retrieval — connect an AI provider for tutor phrasing" : "AI answer · grounded in " + r.sources.length + " passages"} · just now</i>
        </div>`);
    } catch (err) {
      $("#st-thinking")?.remove();
      chat.insertAdjacentHTML("beforeend", `<div class="study-msg bot err"><span>${esc(err.message)}</span></div>`);
    }
    chat.scrollTop = chat.scrollHeight;
  };
  $$(".study-suggs .study-gen-chip").forEach(b => b.onclick = () => { input.value = b.dataset.q; form.requestSubmit(); });
}

/* ---------------------------------------------------------------- editor */
async function studyEdit(noteId) {
  const app = $("#app");
  let d, revs;
  try {
    d = await api(`/api/ai/notes/${encodeURIComponent(noteId)}`);
    revs = await api(`/api/ai/notes/${encodeURIComponent(noteId)}/revisions`);
  } catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Editor unavailable", esc(e.message), '<a class="btn ghost sm" href="#/study">Back to Study</a>')}</div>`;
    return;
  }
  const n = d.note, content = n.content || {};
  const sections = content.sections || [];
  app.innerHTML = `<div class="view study-view">${studyBackBar({ ...n, note_id: n.id })}
    <div class="study-edit-head">
      <h1 class="page-title">${icoSvg("pen", "ic-md")} Edit notebook</h1>
      <p class="page-sub">Fix wording, tighten explanations, rename sections — every save is versioned and you can restore any earlier revision. (The handwritten PDF keeps its original render; edits flow into the structured view, flashcards and the tutor.)</p>
    </div>
    <div class="study-edit-grid">
      <div class="study-edit-form">
        <label class="study-field"><span>Notebook title</span><input id="se-title" value="${esc(content.title || n.title || "")}" maxlength="120"></label>
        <label class="study-field"><span>One-liner</span><input id="se-liner" value="${esc(content.one_liner || n.one_liner || "")}" maxlength="200"></label>
        ${sections.map((s, i) => {
          const text = (s.blocks || []).filter(b => b.type === "text").map(b => b.text || "").join("\n\n");
          return `<label class="study-field"><span>Section ${i + 1} — title</span><input class="se-sec-title" data-i="${i}" value="${esc(s.title || "")}" maxlength="120">
            <span>Section ${i + 1} — body text</span><textarea class="se-sec-text" data-i="${i}" rows="4">${esc(text)}</textarea></label>`;
        }).join("")}
        <div class="study-edit-actions">
          <button class="btn sm" id="se-save">${icoSvg("check")} Save changes</button>
          <a class="btn ghost sm" href="#/note/${esc(n.id)}">${icoSvg("arrow-left")} Back to notebook</a>
        </div>
        <p class="mut small" id="se-msg"></p>
      </div>
      <div class="study-revisions">
        <div class="study-sec-head"><h2>${icoSvg("history", "ic-sm")} Revisions</h2></div>
        ${(revs.revisions || []).length ? revs.revisions.map(r => `
          <div class="study-rev"><div><b>${esc(r.label || "snapshot")}</b><span class="mut small">${stAgo(r.created_at)}</span></div>
          <button class="btn ghost sm" data-restore="${r.id}">${icoSvg("refresh")} Restore</button></div>`).join("")
        : `<p class="mut small study-empty-line">No edits yet — your first save creates revision 1.</p>`}
      </div>
    </div>
  </div>`;
  $("#se-save").onclick = async () => {
    const btn = $("#se-save"); btn.disabled = true; btn.innerHTML = `<span class="spinner"></span> Saving…`;
    const edits = {
      note_id: n.id,
      edits: {
        title: $("#se-title").value.trim(),
        one_liner: $("#se-liner").value.trim(),
        sections: $$(".se-sec-title").map(t => ({ i: +t.dataset.i, title: t.value.trim(), text: $$(`.se-sec-text[data-i="${t.dataset.i}"]`)[0].value }))
      }
    };
    try {
      await stPost(`/api/ai/notes/${encodeURIComponent(n.id)}/edit`, edits);
      toast("Notebook updated — revision saved");
      studyEdit(noteId);
    } catch (e) { toast(esc(e.message), true); btn.disabled = false; btn.innerHTML = `${icoSvg("check")} Save changes`; }
  };
  $$("[data-restore]").forEach(b => b.onclick = async () => {
    b.disabled = true;
    try {
      await stPost(`/api/ai/notes/${encodeURIComponent(n.id)}/revisions/restore`, { note_id: n.id, revision_id: +b.dataset.restore });
      toast("Revision restored");
      studyEdit(noteId);
    } catch (e) { toast(esc(e.message), true); b.disabled = false; }
  });
}
