"use strict";
/* ============================================================================
   StudyHub — AI Notes frontend
   Loaded BEFORE app.js. Only definitions live here; app.js globals ($, api,
   esc, store, icoSvg, toast, fmtClock, onCleanup, ...) are read at call time.
   ========================================================================== */

const AI_ROLES = ["analyst", "writer", "reviewer", "editor"];
const AI_ROLE_META = {
  analyst: { letter: "A", label: "Analyst", blurb: "studies the lecture" },
  writer: { letter: "W", label: "Writer", blurb: "drafts the notes" },
  reviewer: { letter: "R", label: "Reviewer", blurb: "fact-checks the draft" },
  editor: { letter: "E", label: "Editor", blurb: "finalises the notes" }
};
const AI_THEME_NAMES = { blue: "Grid page · black / blue / red pen" };
const AI_LANG_OPTIONS = ["English", "Hinglish", "Hindi"];
const AI_WHISPER_OPTIONS = [
  ["tiny", "tiny — fastest, rough"],
  ["base", "base — recommended"],
  ["small", "small — slower, more accurate"],
  ["medium", "medium — slowest"]
];
const AI_PLAT_FULL = { pw: "Physics Wallah", una: "Unacademy", apna: "Apna College" };

/* ------------------------------------------------------------------ helpers */
async function aiPost(path, body) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
}
async function aiDelete(path) {
  return api(path, { method: "DELETE" });
}
function aiFmtDate(iso) {
  if (!iso) return "";
  const d = new Date(String(iso).replace(" ", "T"));
  if (isNaN(d)) return String(iso).slice(0, 16);
  const mon = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][d.getMonth()];
  return `${d.getDate()} ${mon}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
function aiAgo(iso) {
  if (!iso) return "";
  const d = new Date(String(iso).replace(" ", "T"));
  if (isNaN(d)) return "";
  const s = Math.max(0, (Date.now() - d.getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return Math.floor(s / 60) + "m ago";
  if (s < 86400) return Math.floor(s / 3600) + "h ago";
  return Math.floor(s / 86400) + "d ago";
}
function aiProvColor(pid) {
  const h = hue(pid || "ai");
  return `--pc:hsl(${h} 88% 76%);--pb:hsla(${h},86%,62%,.14);--pl:hsla(${h},86%,62%,.38)`;
}
function aiShortProvider(label) {
  const s = String(label || "AI").split("·")[0].trim();
  if (/API$/.test(s)) return s;
  const w = s.split(/\s+/).filter(Boolean);
  return w.length > 2 ? w.slice(0, 2).join(" ") : s;
}
function aiRoleRecords(panelLike) {
  if (!panelLike) return {};
  return panelLike.roles ? panelLike.roles : panelLike;
}
function aiPanelChips(panelLike) {
  const roles = aiRoleRecords(panelLike);
  const list = AI_ROLES.filter(r => roles[r]);
  if (!list.length) return "";
  return `<div class="aipanel-chips">` + list.map(r => {
    const rec = roles[r] || {};
    const label = aiShortProvider(rec.label || rec.provider_id || "AI");
    const style = aiProvColor(rec.provider_id || rec.label || r);
    const extra = rec.verdict ? ` · ${rec.verdict}${rec.score != null ? " " + rec.score : ""}` : "";
    const tip = `${AI_ROLE_META[r].label}: ${rec.label || rec.provider_id || "AI"}${rec.model ? " (" + rec.model + ")" : ""}${rec.ok === false ? " — failed" : ""}${extra}`;
    return `<span class="aichip${rec.ok === false ? " failed" : ""}" style="${style}" title="${esc(tip)}"><i>${AI_ROLE_META[r].letter}</i><b>${esc(trunc(label, 16))}</b></span>`;
  }).join("") + `</div>`;
}
function aiVerdictPill(panelLike) {
  const rv = aiRoleRecords(panelLike).reviewer;
  if (!rv || !rv.verdict) return "";
  const v = String(rv.verdict).toLowerCase();
  const cls = v === "approve" || v === "approved" || v === "pass" ? "ok" : v === "reject" || v === "rejected" ? "bad" : "warn";
  return `<span class="ai-verdict ${cls}" title="Reviewer verdict">${icoSvg("shield", "ic-xs")} ${esc(rv.verdict)}${rv.score != null ? " · " + esc(rv.score) : ""}</span>`;
}
function aiStepIcon(status) {
  if (status === "running") return '<span class="spinner sm"></span>';
  if (status === "done") return icoSvg("check-circle", "ic-xs");
  if (status === "error") return icoSvg("alert", "ic-xs");
  return icoSvg("clock", "ic-xs");
}
function aiJobCard(j, opts = {}) {
  const isMerge = j.kind === "merge";
  const meta = j.meta || {};
  const title = isMerge ? (meta.title || "Combined notebook") : (meta.title || meta.lecture_title || "Lecture notes");
  const sub = [meta.course, meta.platform_label || AI_PLAT_FULL[meta.platform] || meta.platform].filter(Boolean).join(" · ");
  const pct = Math.max(0, Math.min(100, Number(j.progress) || 0));
  const active = j.status === "queued" || j.status === "running";
  const steps = j.steps || [], events = j.events || [];
  const done = steps.filter(s => s.status === "done").length;
  return `<div class="aijob ${esc(j.status)}" data-job-id="${esc(j.id)}">
    <div class="aijob-top">
      <div class="aijob-ico">${icoSvg(isMerge ? "layers" : "sparkles")}</div>
      <div class="aijob-head">
        <div class="aijob-title">${esc(trunc(title, 70))} <span class="tbadge">${isMerge ? "Merge · " + (meta.note_count || 0) + " notes" : "Handwritten notes"}</span></div>
        <div class="aijob-sub">${sub ? esc(sub) + " · " : ""}<span class="aijob-msg">${esc(j.message || j.stage || "")}</span></div>
      </div>
      <div class="aijob-pct">${Math.round(pct)}%</div>
      ${active ? `<button class="icon-act sm" data-ai-act="cancel" data-job="${esc(j.id)}">${icoSvg("x", "ic-xs")} Cancel</button>` : ""}
    </div>
    <div class="aijob-bar"><i style="width:${pct}%"></i></div>
    <div class="aijob-steps-mini">${steps.map(s => `<span class="aistep-dot ${esc(s.status)}" title="${esc((s.label || "") + " — " + (s.detail || s.status || ""))}"></span>`).join("")}</div>
    <details class="aijob-details" ${opts.open ? "open" : ""}>
      <summary>${done}/${steps.length} steps${events.length ? ` · ${events.length} AI turn${events.length === 1 ? "" : "s"}` : ""}</summary>
      <div class="aisteps">
        ${steps.map(s => `<div class="aistep ${esc(s.status)}">
          <span class="aistep-ico">${aiStepIcon(s.status)}</span>
          <span class="aistep-label">${esc(s.label || s.key || "")}</span>
          <span class="aistep-detail">${esc(s.detail || "")}</span>
        </div>`).join("")}
      </div>
      ${events.length ? `<div class="aievents">${events.map(e => `<div class="aievent ${e.ok ? "" : "bad"}" style="${aiProvColor(e.provider_id || e.label || "")}">
        <span class="aievent-role">${esc(e.role_label || e.role || "")}</span>
        <span class="aievent-label">${esc(aiShortProvider(e.label || "AI"))}</span>
        <span class="aievent-meta">${e.ok ? `${((e.duration_ms || 0) / 1000).toFixed(1)}s · ${fmtNum(e.chars || 0)} chars` : esc(trunc(e.error || "failed", 60))}</span>
      </div>`).join("")}</div>` : ""}
    </details>
  </div>`;
}

/* ------------------------------------------------------- global job poller */
const aiGlobal = { status: null, active: [], booted: false, busy: false };
function aiPaintChrome(s, active) {
  const badge = $("#ai-badge");
  if (badge) {
    if (active.length) { badge.textContent = active.length; badge.classList.remove("hidden"); }
    else { badge.textContent = ""; badge.classList.add("hidden"); }
  }
  const dot = $("#ai-nav-dot");
  if (dot) {
    const n = (s?.config?.connected || []).length;
    dot.className = "ai-nav-dot " + (n >= 2 ? "ok" : n === 1 ? "warn" : "bad");
    dot.title = n ? `${n} AI provider${n === 1 ? "" : "s"} connected` : "No AI provider connected";
  }
  const fab = $("#ai-fab");
  if (fab) {
    if (!active.length) fab.classList.add("hidden");
    else {
      fab.classList.remove("hidden");
      const j = active[active.length - 1], pct = Math.round(j.progress || 0);
      const avg = Math.round(active.reduce((a, x) => a + (x.progress || 0), 0) / active.length);
      fab.innerHTML = `<span class="ai-fab-spin"><span class="spinner sm"></span></span>
        <span class="ai-fab-txt"><b>${active.length === 1 ? "AI Notes · " + pct + "%" : active.length + " AI jobs running"}</b>
        <small>${esc(trunc(j.message || "Working…", 52))}</small></span>
        <span class="ai-fab-bar"><i style="width:${active.length === 1 ? pct : avg}%"></i></span>`;
    }
  }
}
async function aiAnnounce(job) {
  if (!job) return;
  if (job.status === "error") { toast(`<b>AI Notes failed</b> — ${esc(trunc(job.error || job.message || "unknown error", 140))}`, true); return; }
  if (job.status === "cancelled") { toast("AI Notes job cancelled"); return; }
  if (job.kind === "merge") {
    toast(`✨ Combined notebook ready — <a href="#/merged/${esc(job.merge_id || "")}">open it</a>`);
  } else {
    toast(`✨ Handwritten notes ready${job.meta?.title ? " — " + esc(trunc(job.meta.title, 42)) : ""} — <a href="#/note/${esc(job.note_id || "")}">open notebook</a>`);
  }
}
async function aiRefreshStatus() {
  if (aiGlobal.busy) return;
  aiGlobal.busy = true;
  try {
    const s = await api("/api/ai/status");
    const prev = aiGlobal.active || [];
    const active = s.active_jobs || [];
    const activeIds = new Set(active.map(j => j.id));
    const finished = prev.filter(j => !activeIds.has(j.id));
    aiGlobal.status = s;
    aiGlobal.active = active;
    const first = !aiGlobal.booted;
    aiGlobal.booted = true;
    aiPaintChrome(s, active);
    if (!first && finished.length) {
      for (const old of finished) {
        let now = null;
        try { now = await api(`/api/ai/jobs/${encodeURIComponent(old.id)}`); } catch {}
        await aiAnnounce(now || { ...old, status: "done" });
      }
      document.dispatchEvent(new CustomEvent("sh-ai-finished", { detail: { jobs: finished, status: s } }));
    }
    document.dispatchEvent(new CustomEvent("sh-ai-status", { detail: s }));
  } catch {}
  finally { aiGlobal.busy = false; }
}

/* ============================================================================
   AI NOTES LIBRARY  (#/notes)
   ========================================================================== */
const aiLib = {
  q: "", platform: "", goal: "", teacher: "", subject: "", course: "",
  group: "course", tab: "notes", sel: new Set(),
  data: null, merged: null, token: 0, destroyed: false, groups: []
};

function aiGroupLabel(n, g) {
  if (g === "platform") return n.platform_label || AI_PLAT_FULL[n.platform] || n.platform || "Other";
  if (g === "course") return n.course || "Uncategorised course";
  if (g === "subject") return n.subject || "General";
  if (g === "teacher") return n.teacher || "Unknown teacher";
  if (g === "goal") return n.goal || "Other goals";
  return "";
}
function aiNoteCard(n) {
  const sel = aiLib.sel.has(n.id);
  return `<article class="ai-card${sel ? " sel" : ""}" data-card="${esc(n.id)}">
    <label class="selbox" title="Select for merge">
      <input type="checkbox" data-ai-sel="${esc(n.id)}" ${sel ? "checked" : ""} aria-label="Select ${esc(n.title)}">
      <span class="selbox-ui">${icoSvg("check", "ic-xs")}</span>
    </label>
    <a class="ai-thumb" href="#/note/${esc(n.id)}" aria-label="Open ${esc(n.title)}">
      <img src="${esc(n.preview_url)}" alt="" loading="lazy" onerror="this.style.display='none'">
      <span class="ai-thumb-pages">${icoSvg("file", "ic-xs")} ${n.pages || "?"} pages</span>
      ${(n.frames_used || n.images_used) ? `<span class="ai-thumb-media">${icoSvg("image", "ic-xs")} ${(n.frames_used || 0) + (n.images_used || 0)}</span>` : ""}
    </a>
    <div class="ai-card-body">
      <div class="ai-card-top">${platChip(n.platform)}${n.goal ? `<span class="ai-tag">${esc(trunc(n.goal, 18))}</span>` : ""}${n.subject ? `<span class="ai-tag">${esc(trunc(n.subject, 22))}</span>` : ""}<span class="ai-card-when">${esc(aiFmtDate(n.generated_at || n.created_at))}</span></div>
      <a class="ai-card-title" href="#/note/${esc(n.id)}">${esc(n.title)}</a>
      <p class="ai-card-line">${esc(n.one_liner || n.lecture_title || "")}</p>
      <div class="ai-card-meta">
        <span>${icoSvg("book", "ic-xs")} ${esc(trunc(n.course || "—", 30))}</span>
        <span>${icoSvg("user", "ic-xs")} ${esc(trunc(n.teacher || "—", 20))}</span>
        <span>${icoSvg("clock", "ic-xs")} ${esc(n.duration_label || fmtClock(n.duration_sec))}</span>
      </div>
      <div class="ai-card-panel">${aiPanelChips(n.panel)}${aiVerdictPill(n.panel)}</div>
      <div class="ai-card-actions">
        <a class="btn sm" href="#/note/${esc(n.id)}">${icoSvg("bookOpen")} Open</a>
        <a class="btn ghost sm" href="#/study?note=${esc(n.id)}&mode=deck">${icoSvg("cards")} Study</a>
        <a class="icon-act" href="${esc(n.download_url)}" title="Download handwritten PDF">${icoSvg("download")} PDF</a>
        <button class="icobtn" data-ai-act="regen" data-lecture="${n.lecture_id}" title="Regenerate with the AI panel">${icoSvg("refresh")}</button>
        <button class="icobtn danger" data-ai-act="del" data-id="${esc(n.id)}" title="Delete note">${icoSvg("trash")}</button>
      </div>
    </div>
  </article>`;
}
function aiPaintNotesList() {
  const box = $("#ai-notes-list");
  if (!box || !aiLib.data) return;
  const notes = aiLib.data.notes || [];
  const ids = new Set(notes.map(n => n.id));
  for (const id of [...aiLib.sel]) if (!ids.has(id)) aiLib.sel.delete(id);
  if (!notes.length) {
    box.innerHTML = emptyState("sparkles", "No AI notes yet",
      "Open any lecture, press <b>AI Notes</b> in the side panel (or finish watching it) and the AI panel will write a handwritten notebook from the video, slides and your own notes.",
      '<a class="btn sm" href="#/browse">Browse courses</a>');
    aiLib.groups = [];
    aiPaintSelbar();
    return;
  }
  const g = aiLib.group;
  if (g === "flat") {
    aiLib.groups = [{ label: "", notes }];
    box.innerHTML = `<div class="ai-cards">${notes.map(aiNoteCard).join("")}</div>`;
  } else {
    const map = new Map();
    for (const n of notes) {
      const k = aiGroupLabel(n, g) || "Other";
      if (!map.has(k)) map.set(k, []);
      map.get(k).push(n);
    }
    const groups = [...map.entries()].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
    aiLib.groups = groups.map(([label, ns]) => ({ label, notes: ns }));
    box.innerHTML = groups.map(([label, ns], gi) => `
      <section class="ai-group">
        <div class="ai-group-head">
          <h3>${esc(label)} <span class="ai-group-count">${ns.length} note${ns.length === 1 ? "" : "s"}</span></h3>
          <button class="icon-act sm" data-ai-act="sel-group" data-group="${gi}">${icoSvg("check", "ic-xs")} Select group</button>
        </div>
        <div class="ai-cards">${ns.map(aiNoteCard).join("")}</div>
      </section>`).join("");
  }
  aiPaintSelbar();
}
function aiPaintSelbar() {
  const n = aiLib.sel.size;
  const cnt = $("#ai-sel-count"), hint = $("#ai-sel-hint"), merge = $("#ai-merge-btn"), clear = $("#ai-sel-clear");
  if (cnt) cnt.textContent = `${n} selected`;
  if (hint) hint.textContent = n < 2 ? "Pick at least 2 notes to merge" : "Ready to merge into one revision notebook";
  if (merge) merge.disabled = n < 2;
  if (clear) clear.classList.toggle("hidden", n === 0);
}
function aiPaintCounts() {
  const d = aiLib.data;
  const tn = $("#ai-tab-n"), tm = $("#ai-tab-m");
  if (tn) tn.textContent = d ? (d.total || 0) : 0;
  if (tm) tm.textContent = d ? (d.merged_count || 0) : 0;
}
function aiPaintFacets() {
  const f = aiLib.data?.facets || {};
  const set = (id, items, cur, allLabel) => {
    const el = $(id);
    if (!el) return;
    el.innerHTML = `<option value="">${allLabel}</option>` +
      (items || []).map(it => `<option value="${esc(it.value)}">${esc(it.label || it.value)} (${it.count})</option>`).join("");
    el.value = cur || "";
  };
  set("#ai-f-platform", f.platforms, aiLib.platform, "All platforms");
  set("#ai-f-goal", f.goals, aiLib.goal, "All goals");
  set("#ai-f-teacher", f.teachers, aiLib.teacher, "All teachers");
  set("#ai-f-subject", f.subjects, aiLib.subject, "All subjects");
  set("#ai-f-course", f.courses, aiLib.course, "All courses");
}
async function aiLoadNotes() {
  const token = ++aiLib.token;
  const p = new URLSearchParams();
  for (const k of ["platform", "goal", "teacher", "subject", "course"]) if (aiLib[k]) p.set(k, aiLib[k]);
  if (aiLib.q.trim()) p.set("search", aiLib.q.trim());
  try {
    const data = await api("/api/ai/notes" + (p.toString() ? "?" + p : ""));
    if (token !== aiLib.token || aiLib.destroyed) return;
    aiLib.data = data;
    aiPaintFacets();
    aiPaintNotesList();
    aiPaintCounts();
    aiPaintActive(data.jobs || []);
  } catch (e) {
    const box = $("#ai-notes-list");
    if (box) box.innerHTML = emptyState("alert", "Could not load AI notes", esc(e.message));
  }
}
function aiPaintActive(jobs) {
  const wrap = $("#ai-active-wrap");
  if (!wrap) return;
  const active = (jobs || []).filter(j => j.status === "queued" || j.status === "running");
  wrap.innerHTML = active.length ? `<div class="ai-active"><div class="ai-active-head">${icoSvg("sparkles")} <b>${active.length} job${active.length === 1 ? "" : "s"} running</b><span class="mut small">— you can keep browsing, notes will appear here when ready</span></div>${active.map(j => aiJobCard(j, { open: true })).join("")}</div>` : "";
}
async function aiLoadMerged() {
  try {
    const m = await api("/api/ai/merged");
    if (aiLib.destroyed) return;
    aiLib.merged = m;
    aiPaintMerged();
  } catch (e) {
    const box = $("#ai-merged-pane");
    if (box) box.innerHTML = emptyState("alert", "Could not load combined notebooks", esc(e.message));
  }
}
function aiMergedCard(m) {
  return `<article class="ai-mcard">
    <a class="ai-thumb" href="#/merged/${esc(m.id)}">
      <img src="${esc(m.preview_url)}" alt="" loading="lazy" onerror="this.style.display='none'">
      <span class="ai-thumb-pages">${icoSvg("file", "ic-xs")} ${m.pages || "?"} pages</span>
    </a>
    <div class="ai-card-body">
      <div class="ai-card-top"><span class="ai-tag">${icoSvg("layers", "ic-xs")} ${m.note_count} notes</span><span class="ai-card-when">${esc(aiFmtDate(m.generated_at || m.created_at))}</span></div>
      <a class="ai-card-title" href="#/merged/${esc(m.id)}">${esc(m.title)}</a>
      <p class="ai-card-line">${esc(m.subtitle || (m.chapter_titles || []).slice(0, 3).join(" · "))}</p>
      <div class="ai-card-meta">
        <span>${icoSvg("book", "ic-xs")} ${esc(trunc(m.course || "—", 34))}</span>
        <span>${icoSvg("layers", "ic-xs")} ${m.chapters || 0} chapters</span>
      </div>
      <div class="ai-card-panel">${aiPanelChips(m.panel)}</div>
      <div class="ai-card-actions">
        <a class="btn sm" href="#/merged/${esc(m.id)}">${icoSvg("bookOpen")} Open</a>
        <a class="icon-act" href="${esc(m.download_url)}">${icoSvg("download")} PDF</a>
        <button class="icobtn danger" data-ai-act="del-merged" data-id="${esc(m.id)}" title="Delete notebook">${icoSvg("trash")}</button>
      </div>
    </div>
  </article>`;
}
function aiPaintMerged() {
  const box = $("#ai-merged-pane");
  if (!box) return;
  const m = aiLib.merged;
  if (!m) { box.innerHTML = `<div class="loading"><span class="spinner"></span>Loading…</div>`; return; }
  const active = m.active || [], failed = m.failed || [];
  const done = m.merged || [];
  box.innerHTML = `
    ${active.length ? `<div class="ai-active"><div class="ai-active-head">${icoSvg("sparkles")} <b>${active.length} merge${active.length === 1 ? "" : "s"} in progress</b></div>
      ${active.map(x => `<div class="ai-mrow"><div class="ai-mrow-ico">${icoSvg("layers")}</div><div><b>${esc(x.title)}</b><div class="mut small">${x.note_count} notes · ${esc(x.status)}</div></div></div>`).join("")}</div>` : ""}
    ${failed.length ? `<div class="ai-failed"><b>${failed.length} failed</b>${failed.map(x => `<div class="mut small">${esc(x.title)} — ${esc(x.error || "failed")}</div>`).join("")}</div>` : ""}
    ${done.length ? `<div class="ai-cards ai-cards-wide">${done.map(aiMergedCard).join("")}</div>`
      : emptyState("layers", "No combined notebooks yet",
        "In <b>Lecture notes</b>, tick two or more notebooks and press <b>Merge selected</b> — the AI panel will write one continuous revision notebook with chapters, in lecture order.",
        '<button class="btn sm" data-ai-act="tab-notes">' + icoSvg("bookOpen") + " Go to lecture notes</button>")}`;
}

async function viewNotes(params = {}) {
  aiLib.destroyed = false;
  aiLib.q = ""; aiLib.platform = aiLib.goal = aiLib.teacher = aiLib.subject = aiLib.course = "";
  aiLib.sel = new Set(); aiLib.data = null; aiLib.merged = null; aiLib.groups = [];
  aiLib.group = localStorage.getItem("sh_ai_group") || "course";
  aiLib.tab = params.tab === "merged" ? "merged" : "notes";
  const app = $("#app");
  app.innerHTML = `<div class="view ai-lib">
    <div class="page-head">
      <div>
        <div class="eyebrow">AI Notebook Studio</div>
        <h1 class="page-title">AI Notes</h1>
        <p class="page-sub">Every completed lecture becomes a handwritten notebook — written by your AI panel from the video, slides and your own notes.</p>
      </div>
      <div class="section-actions">
        <button class="icon-act" id="ai-lib-refresh">${icoSvg("refresh")} Refresh</button>
        <a class="btn ghost sm" href="#/ai-settings">${icoSvg("gear")} AI Settings</a>
      </div>
    </div>
    <div id="ai-active-wrap"></div>
    <div class="ai-lib-tabs">
      <div class="seg-tabs" id="ai-lib-tabs">
        <button data-ai-tab="notes" class="${aiLib.tab === "notes" ? "on" : ""}">${icoSvg("bookOpen")} Lecture notes <span class="cnt" id="ai-tab-n">0</span></button>
        <button data-ai-tab="merged" class="${aiLib.tab === "merged" ? "on" : ""}">${icoSvg("layers")} Combined notebooks <span class="cnt" id="ai-tab-m">0</span></button>
      </div>
      <div class="ai-lib-hint">${icoSvg("sparkles", "ic-xs")} Tick notes to merge them into one revision notebook.</div>
    </div>
    <div id="ai-notes-pane" class="${aiLib.tab === "notes" ? "" : "hidden"}">
      <div class="ai-toolbar">
        <div class="input-wrap ai-search">${icoSvg("search")}<input id="ai-q" type="search" placeholder="Search notes by title, course, teacher…" autocomplete="off" spellcheck="false"></div>
        <select id="ai-f-platform" class="ai-sel" title="Platform"><option value="">All platforms</option></select>
        <select id="ai-f-goal" class="ai-sel" title="Goal / exam"><option value="">All goals</option></select>
        <select id="ai-f-teacher" class="ai-sel" title="Teacher"><option value="">All teachers</option></select>
        <select id="ai-f-subject" class="ai-sel" title="Subject"><option value="">All subjects</option></select>
        <select id="ai-f-course" class="ai-sel" title="Course"><option value="">All courses</option></select>
        <select id="ai-group" class="ai-sel" title="Group notes by">
          <option value="course">Group: Course</option><option value="subject">Group: Subject</option>
          <option value="teacher">Group: Teacher</option><option value="goal">Group: Goal</option>
          <option value="platform">Group: Platform</option><option value="flat">No grouping</option>
        </select>
        <button class="icon-act sm" id="ai-clear-filters" title="Clear filters">${icoSvg("x", "ic-xs")} Clear</button>
      </div>
      <div class="selbar" id="ai-selbar">
        <div class="selbar-info"><b id="ai-sel-count">0 selected</b><span class="mut small" id="ai-sel-hint">Pick at least 2 notes to merge</span></div>
        <div class="selbar-acts">
          <button class="btn ghost sm" id="ai-sel-all">${icoSvg("check")} Select all</button>
          <button class="btn ghost sm hidden" id="ai-sel-clear">Clear</button>
          <button class="btn sm" id="ai-merge-btn" disabled>${icoSvg("layers")} Merge selected</button>
        </div>
      </div>
      <div id="ai-notes-list"><div class="loading"><span class="spinner"></span>Loading your notebooks…</div></div>
    </div>
    <div id="ai-merged-pane" class="${aiLib.tab === "merged" ? "" : "hidden"}"></div>
  </div>`;

  const groupSel = $("#ai-group");
  if (groupSel) groupSel.value = aiLib.group;

  const setTab = t => {
    aiLib.tab = t;
    $$("#ai-lib-tabs button").forEach(b => b.classList.toggle("on", b.dataset.aiTab === t));
    $("#ai-notes-pane")?.classList.toggle("hidden", t !== "notes");
    $("#ai-merged-pane")?.classList.toggle("hidden", t !== "merged");
    if (t === "merged") aiLoadMerged();
  };
  $$("#ai-lib-tabs button").forEach(b => b.onclick = () => setTab(b.dataset.aiTab));

  const onFilter = debounce(() => aiLoadNotes(), 250);
  const bindFilter = (id, key) => {
    const el = $(id);
    if (!el) return;
    el.onchange = () => { aiLib[key] = el.value; aiLib.sel = new Set(); onFilter(); };
  };
  bindFilter("#ai-f-platform", "platform");
  bindFilter("#ai-f-goal", "goal");
  bindFilter("#ai-f-teacher", "teacher");
  bindFilter("#ai-f-subject", "subject");
  bindFilter("#ai-f-course", "course");
  const qEl = $("#ai-q");
  if (qEl) qEl.oninput = debounce(() => { aiLib.q = qEl.value; onFilter(); }, 250);
  if (groupSel) groupSel.onchange = () => {
    aiLib.group = groupSel.value;
    localStorage.setItem("sh_ai_group", aiLib.group);
    aiPaintNotesList();
  };
  $("#ai-clear-filters").onclick = () => {
    aiLib.q = aiLib.platform = aiLib.goal = aiLib.teacher = aiLib.subject = aiLib.course = "";
    if (qEl) qEl.value = "";
    for (const id of ["#ai-f-platform", "#ai-f-goal", "#ai-f-teacher", "#ai-f-subject", "#ai-f-course"]) { const el = $(id); if (el) el.value = ""; }
    aiLib.sel = new Set();
    aiLoadNotes();
  };
  $("#ai-lib-refresh").onclick = () => { aiRefreshStatus(); aiLoadNotes(); if (aiLib.tab === "merged") aiLoadMerged(); };
  $("#ai-sel-all").onclick = () => {
    (aiLib.data?.notes || []).forEach(n => aiLib.sel.add(n.id));
    aiPaintNotesList();
  };
  $("#ai-sel-clear").onclick = () => { aiLib.sel = new Set(); aiPaintNotesList(); };
  $("#ai-merge-btn").onclick = async () => {
    if (aiLib.sel.size < 2) return;
    try {
      const r = await aiPost("/api/ai/notes/merge", { note_ids: [...aiLib.sel] });
      toast(`✨ Merging ${aiLib.sel.size} notebooks — <a href="#/notes?tab=merged">track progress</a>`);
      aiLib.sel = new Set();
      aiPaintNotesList();
      aiRefreshStatus();
      aiLoadMerged();
    } catch (e) { toast(esc(e.message), true); }
  };

  /* delegated: checkboxes + card actions */
  const onListChange = e => {
    const cb = e.target.closest("[data-ai-sel]");
    if (!cb) return;
    const id = cb.dataset.aiSel;
    if (cb.checked) aiLib.sel.add(id); else aiLib.sel.delete(id);
    const card = cb.closest(".ai-card");
    if (card) card.classList.toggle("sel", cb.checked);
    aiPaintSelbar();
  };
  $("#ai-notes-list").addEventListener("change", onListChange);
  onCleanup(() => { aiLib.destroyed = true; $("#ai-notes-list")?.removeEventListener("change", onListChange); });

  const onStatus = e => {
    const s = e.detail;
    if (!s) return;
    if (aiLib.tab === "notes") aiPaintActive(s.recent_jobs || []);
  };
  const onFinished = () => { if (!aiLib.destroyed) { aiLoadNotes(); if (aiLib.tab === "merged") aiLoadMerged(); } };
  document.addEventListener("sh-ai-status", onStatus);
  document.addEventListener("sh-ai-finished", onFinished);
  onCleanup(() => {
    document.removeEventListener("sh-ai-status", onStatus);
    document.removeEventListener("sh-ai-finished", onFinished);
  });

  await aiLoadNotes();
  if (aiLib.tab === "merged") await aiLoadMerged();
}

/* ============================================================================
   NOTE VIEWER  (#/note/<id>)
   ========================================================================== */
function aiRoleFailures(roles) {
  return AI_ROLES.filter(r => roles && roles[r] && roles[r].ok === false);
}
function aiPanelBlurb(roles, panelFull) {
  const failed = aiRoleFailures(roles).length;
  const total = AI_ROLES.filter(r => roles && roles[r]).length;
  if (!total) return "";
  if (failed) return `${total - failed} of ${total} AI roles completed. The failed role${failed === 1 ? "" : "s"} were skipped — the notebook is still usable, but that pass did not run.`;
  if (panelFull?.cross_review) return "Four AI roles on your panel — two different providers cross-check each other.";
  return "Four AI roles on your panel wrote this notebook.";
}
function aiPanelWarn(roles) {
  const failed = aiRoleFailures(roles);
  if (!failed.length) return "";
  const names = failed.map(r => AI_ROLE_META[r].label).join(" and ");
  const err = (roles[failed[0]] || {}).error || "";
  return `<div class="ai-panel-warn">${icoSvg("alert", "ic-xs")} <div><b>${esc(names)} did not run.</b>${err ? `<div class="mut small">${esc(trunc(err, 160))}</div>` : ""}</div></div>`;
}
function aiCrossNote(roles, panelFull) {
  if (!panelFull) return "";
  if (aiRoleFailures(roles).length) return " · cross-review incomplete";
  return " · cross-review " + (panelFull.cross_review ? "on" : "off");
}
function aiRoleDetail(roles) {
  const list = AI_ROLES.filter(r => roles && roles[r]);
  if (!list.length) return "";
  return `<div class="ai-roles">` + list.map(r => {
    const rec = roles[r] || {};
    const style = aiProvColor(rec.provider_id || rec.label || r);
    const meta = [rec.model, rec.duration_ms ? ((rec.duration_ms / 1000).toFixed(1) + "s") : ""].filter(Boolean).join(" · ");
    const extra = rec.verdict ? `<span class="ai-verdict ${String(rec.verdict).toLowerCase() === "approve" ? "ok" : String(rec.verdict).toLowerCase() === "reject" ? "bad" : "warn"}">${esc(rec.verdict)}${rec.score != null ? " · " + esc(rec.score) : ""}</span>` : "";
    return `<div class="ai-role" style="${style}">
      <span class="ai-role-letter">${AI_ROLE_META[r].letter}</span>
      <div class="ai-role-body">
        <div class="ai-role-name">${esc(AI_ROLE_META[r].label)} <span class="mut small">${esc(AI_ROLE_META[r].blurb)}</span>${extra}</div>
        <div class="ai-role-prov">${esc(rec.label || rec.provider_id || "AI")}${rec.ok === false ? ' <span class="ai-bad">failed</span>' : ""}</div>
        ${meta ? `<div class="ai-role-meta">${esc(meta)}</div>` : ""}
      </div>
    </div>`;
  }).join("") + `</div>`;
}
function aiAssetList(assets) {
  const list = (assets || []).filter(a => a && (a.title || a.caption || a.credit));
  if (!list.length) return "";
  return `<div class="ai-assets">` + list.map(a => `<div class="ai-asset">
    <div class="ai-asset-kind">${icoSvg(a.kind === "snapshot" ? "camera" : "image", "ic-xs")} ${a.kind === "snapshot" ? (a.ts_label || "frame") : "illustration"}</div>
    <div class="ai-asset-body">
      <div class="ai-asset-title">${esc(a.title || a.caption || "Lecture frame")}</div>
      ${a.caption && a.title ? `<div class="ai-asset-cap">${esc(a.caption)}</div>` : ""}
      ${a.credit ? `<div class="ai-asset-credit">${esc(a.credit)}</div>` : ""}
    </div>
  </div>`).join("") + `</div>`;
}
function aiEvidenceRow(ev) {
  if (!ev) return "";
  const parts = [];
  if (ev.mode === "stream") parts.push(`<span class="ai-ev mode-online">${icoSvg("zap", "ic-xs")} created online — no video download</span>`);
  if (ev.transcript_segments) parts.push(`${fmtNum(ev.transcript_segments)} transcript segments`);
  if (ev.transcript_chars) parts.push(`${fmtNum(ev.transcript_chars)} chars`);
  if (ev.transcript_model) parts.push(`Whisper ${esc(ev.transcript_model)}`);
  if (ev.frames_read) parts.push(`${fmtNum(ev.frames_read)} frames read`);
  if (ev.user_notes) parts.push(`${fmtNum(ev.user_notes)} of your notes`);
  return parts.length ? `<div class="ai-evidence">${parts.map(p => `<span class="ai-ev">${p}</span>`).join("")}</div>` : "";
}

async function viewNote(noteId) {
  const app = $("#app");
  app.innerHTML = `<div class="loading"><span class="spinner"></span>Opening notebook…</div>`;
  let d;
  try { d = await api(`/api/ai/notes/${encodeURIComponent(noteId)}`); }
  catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Notebook not found", esc(e.message), '<a class="btn ghost sm" href="#/notes">All AI notes</a>')}</div>`;
    return;
  }
  const n = d.note;
  const roles = n.panel_full?.roles || n.panel || {};
  const meta = n.meta || {};
  app.innerHTML = `<div class="view ai-note-view">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="#/notes">${icoSvg("arrow-left", "ic-sm")} AI Notes</a>
      ${icoSvg("chevron-right", "ic-sm")}
      <span class="cur">${esc(n.title)}</span>
    </nav>
    <div class="ai-note-head">
      <div>
        <div class="ai-note-tags">${platChip(n.platform)}${n.goal ? `<span class="ai-tag">${esc(n.goal)}</span>` : ""}${n.subject ? `<span class="ai-tag">${esc(n.subject)}</span>` : ""}${n.theme ? `<span class="ai-tag">${esc(AI_THEME_NAMES[n.theme] || n.theme)}</span>` : ""}${n.language ? `<span class="ai-tag">${esc(n.language)}</span>` : ""}</div>
        <h1 class="page-title">${esc(n.title)}</h1>
        ${n.one_liner ? `<p class="page-sub">${esc(n.one_liner)}</p>` : ""}
        <div class="ai-note-meta">
          <span>${icoSvg("book", "ic-xs")} ${esc(n.course || "—")}</span>
          <span>${icoSvg("user", "ic-xs")} ${esc(n.teacher || "—")}</span>
          <span>${icoSvg("clock", "ic-xs")} ${esc(n.duration_label || fmtClock(n.duration_sec))}</span>
          <span>${icoSvg("file", "ic-xs")} ${n.pages || "?"} pages</span>
          <span>${icoSvg("calendar", "ic-xs")} ${esc(aiFmtDate(n.generated_at || n.created_at))}</span>
        </div>
      </div>
      <div class="ai-note-actions">
        <a class="btn" href="${esc(n.download_url)}">${icoSvg("download")} Download PDF</a>
        <a class="btn ghost sm" href="#/study?note=${esc(n.id)}&mode=deck" title="Flashcards with spaced repetition">${icoSvg("cards")} Flashcards</a>
        <a class="btn ghost sm" href="#/study?note=${esc(n.id)}&mode=quiz" title="Practice quiz from this note">${icoSvg("target")} Quiz</a>
        <a class="btn ghost sm" href="#/study?note=${esc(n.id)}&mode=ask" title="Chat with this notebook">${icoSvg("chat")} Ask</a>
        <a class="icon-act" href="#/study?note=${esc(n.id)}&mode=edit" title="Edit this notebook">${icoSvg("pen")} Edit</a>
        <a class="icon-act" href="${esc(n.pdf_url)}" target="_blank" rel="noopener">${icoSvg("external")} Open PDF</a>
        <a class="icon-act" href="${esc(n.watch_url || ("#/watch/" + n.lecture_id))}">${icoSvg("play")} Watch lecture</a>
        <button class="icon-act" data-ai-act="regen" data-lecture="${n.lecture_id}">${icoSvg("refresh")} Regenerate</button>
        <button class="icobtn danger" data-ai-act="del" data-id="${esc(n.id)}" title="Delete notebook">${icoSvg("trash")}</button>
      </div>
    </div>
    <div class="ai-note-grid">
      <div class="ai-note-main">
        <div class="ai-viewer">
          <div class="ai-viewer-bar">
            <div class="seg" id="ai-viewer-seg">
              <button data-ai-view="pages" class="on">${icoSvg("bookOpen")} Pages</button>
              <button data-ai-view="pdf">${icoSvg("file")} Full PDF</button>
            </div>
            <span class="mut small">Handwritten notebook · ${n.pages || "?"} pages · ${esc(AI_THEME_NAMES[n.theme] || n.theme || "ink")}</span>
          </div>
          <div class="ai-viewer-body" id="ai-viewer-body">
            <a class="ai-page-shot" href="${esc(n.pdf_url)}" target="_blank" rel="noopener" title="Open the full PDF">
              <img src="${esc(n.preview_url)}" alt="First page of ${esc(n.title)}" onerror="this.parentElement.classList.add('noimg')">
            </a>
          </div>
        </div>
        ${n.content?.summary ? `<div class="ai-summary"><div class="ai-summary-head">${icoSvg("sparkles", "ic-xs")} In one paragraph</div><p>${esc(n.content.summary)}</p></div>` : ""}
        ${(n.content?.learning_objectives || []).length ? `<div class="ai-block-card"><h3>${icoSvg("target", "ic-sm")} What you'll learn</h3><ul class="ai-obj">${n.content.learning_objectives.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>` : ""}
        ${(n.content?.sections || []).length ? `<div class="ai-block-card"><h3>${icoSvg("list", "ic-sm")} Inside this notebook</h3><ol class="ai-sections">${n.content.sections.map(s => `<li><b>${esc(s.title || "Section")}</b>${(s.blocks || []).length ? ` <span class="mut small">· ${(s.blocks || []).length} block${(s.blocks || []).length === 1 ? "" : "s"}</span>` : ""}</li>`).join("")}</ol></div>` : ""}
        ${(n.content?.key_terms || []).length ? `<div class="ai-block-card"><h3>${icoSvg("book", "ic-sm")} Key terms</h3><div class="ai-terms">${n.content.key_terms.slice(0, 14).map(t => `<div class="ai-term"><b>${esc(t.term)}</b><span>${esc(t.definition)}</span></div>`).join("")}</div></div>` : ""}
      </div>
      <aside class="ai-note-side">
        <div class="ai-side-card">
          <h3>${icoSvg("sparkles", "ic-sm")} How it was made</h3>
          <p class="mut small">${aiPanelBlurb(roles, n.panel_full)}</p>
          ${aiPanelWarn(roles)}
          ${aiRoleDetail(roles)}
          ${n.panel_full?.distinct_providers ? `<div class="ai-side-note">${icoSvg("shield", "ic-xs")} ${n.panel_full.distinct_providers} distinct providers${aiCrossNote(roles, n.panel_full)}</div>` : ""}
        </div>
        ${aiEvidenceRow(n.evidence) ? `<div class="ai-side-card"><h3>${icoSvg("layers", "ic-sm")} Source evidence</h3>${aiEvidenceRow(n.evidence)}</div>` : ""}
        ${aiAssetList(n.assets) ? `<div class="ai-side-card"><h3>${icoSvg("image", "ic-sm")} Frames & illustrations</h3>${aiAssetList(n.assets)}</div>` : ""}
        ${(n.user_notes || []).length ? `<div class="ai-side-card"><h3>${icoSvg("pen", "ic-sm")} Your notes that went in</h3>${n.user_notes.map(u => `<div class="ai-unote"><button class="t" data-ai-seek="${u.t}">${fmtClock(u.t)}</button><span>${esc(u.text)}</span></div>`).join("")}</div>` : ""}
        <div class="ai-side-card">
          <h3>${icoSvg("info", "ic-sm")} Details</h3>
          <dl class="kv">
            <dt>Lecture</dt><dd>${esc(n.lecture_title || "—")}</dd>
            <dt>Course</dt><dd>${esc(n.course || "—")}</dd>
            <dt>Teacher</dt><dd>${esc(n.teacher || "—")}</dd>
            <dt>Subject</dt><dd>${esc(n.subject || "—")}</dd>
            <dt>Platform</dt><dd>${esc(n.platform_label || AI_PLAT_FULL[n.platform] || n.platform || "—")}</dd>
            <dt>Duration</dt><dd>${esc(n.duration_label || fmtClock(n.duration_sec))}</dd>
            <dt>Generated</dt><dd>${esc(aiFmtDate(n.generated_at || n.created_at))}</dd>
            <dt>Source</dt><dd>${esc(n.source || "manual")}</dd>
            <dt>Note ID</dt><dd><code>${esc(n.id)}</code></dd>
          </dl>
        </div>
      </aside>
    </div>
  </div>`;

  $$("#ai-viewer-seg button").forEach(b => b.onclick = () => {
    $$("#ai-viewer-seg button").forEach(x => x.classList.toggle("on", x === b));
    const body = $("#ai-viewer-body");
    if (b.dataset.aiView === "pdf") {
      body.innerHTML = `<iframe class="ai-pdf-frame" src="${esc(n.pdf_url)}" title="Notebook PDF"></iframe>`;
    } else {
      body.innerHTML = `<a class="ai-page-shot" href="${esc(n.pdf_url)}" target="_blank" rel="noopener" title="Open the full PDF"><img src="${esc(n.preview_url)}" alt="First page of ${esc(n.title)}"></a>`;
    }
  });
}

/* ============================================================================
   MERGED NOTEBOOK VIEWER  (#/merged/<id>)
   ========================================================================== */
async function viewMerged(mergeId) {
  const app = $("#app");
  app.innerHTML = `<div class="loading"><span class="spinner"></span>Opening combined notebook…</div>`;
  let d;
  try { d = await api(`/api/ai/merged/${encodeURIComponent(mergeId)}`); }
  catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Combined notebook not found", esc(e.message), '<a class="btn ghost sm" href="#/notes?tab=merged">All combined notebooks</a>')}</div>`;
    return;
  }
  const m = d.merged;
  const roles = m.panel_full?.roles || m.panel || {};
  app.innerHTML = `<div class="view ai-note-view">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="#/notes?tab=merged">${icoSvg("arrow-left", "ic-sm")} Combined notebooks</a>
      ${icoSvg("chevron-right", "ic-sm")}
      <span class="cur">${esc(m.title)}</span>
    </nav>
    <div class="ai-note-head">
      <div>
        <div class="ai-note-tags"><span class="ai-tag">${icoSvg("layers", "ic-xs")} ${m.note_count} lecture notes</span>${m.theme ? `<span class="ai-tag">${esc(AI_THEME_NAMES[m.theme] || m.theme)}</span>` : ""}</div>
        <h1 class="page-title">${esc(m.title)}</h1>
        ${m.subtitle ? `<p class="page-sub">${esc(m.subtitle)}</p>` : ""}
        <div class="ai-note-meta">
          <span>${icoSvg("book", "ic-xs")} ${esc(m.course || "—")}</span>
          <span>${icoSvg("file", "ic-xs")} ${m.pages || "?"} pages</span>
          <span>${icoSvg("layers", "ic-xs")} ${m.chapters || 0} chapters</span>
          <span>${icoSvg("calendar", "ic-xs")} ${esc(aiFmtDate(m.generated_at || m.created_at))}</span>
        </div>
      </div>
      <div class="ai-note-actions">
        <a class="btn" href="${esc(m.download_url)}">${icoSvg("download")} Download PDF</a>
        <a class="icon-act" href="${esc(m.pdf_url)}" target="_blank" rel="noopener">${icoSvg("external")} Open PDF</a>
        <button class="icobtn danger" data-ai-act="del-merged" data-id="${esc(m.id)}" title="Delete notebook">${icoSvg("trash")}</button>
      </div>
    </div>
    <div class="ai-note-grid">
      <div class="ai-note-main">
        <div class="ai-viewer">
          <div class="ai-viewer-bar">
            <div class="seg" id="ai-viewer-seg">
              <button data-ai-view="pages" class="on">${icoSvg("bookOpen")} Pages</button>
              <button data-ai-view="pdf">${icoSvg("file")} Full PDF</button>
            </div>
            <span class="mut small">Combined handwritten notebook · ${m.pages || "?"} pages</span>
          </div>
          <div class="ai-viewer-body" id="ai-viewer-body">
            <a class="ai-page-shot" href="${esc(m.pdf_url)}" target="_blank" rel="noopener"><img src="${esc(m.preview_url)}" alt="First page of ${esc(m.title)}"></a>
          </div>
        </div>
        ${(m.chapter_titles || []).length ? `<div class="ai-block-card"><h3>${icoSvg("list", "ic-sm")} Chapters</h3><ol class="ai-sections">${m.chapter_titles.map(t => `<li><b>${esc(t)}</b></li>`).join("")}</ol></div>` : ""}
      </div>
      <aside class="ai-note-side">
        <div class="ai-side-card">
          <h3>${icoSvg("sparkles", "ic-sm")} How it was made</h3>
          <p class="mut small">${aiPanelBlurb(roles, m.panel_full)}</p>
          ${aiPanelWarn(roles)}
          ${aiRoleDetail(roles)}
          ${m.panel_full?.distinct_providers ? `<div class="ai-side-note">${icoSvg("shield", "ic-xs")} ${m.panel_full.distinct_providers} distinct providers${aiCrossNote(roles, m.panel_full)}</div>` : ""}
        </div>
        ${(m.notes || []).length ? `<div class="ai-side-card"><h3>${icoSvg("bookOpen", "ic-sm")} Merged from</h3>${m.notes.map(x => `<a class="ai-mnote" href="#/note/${esc(x.id)}"><span class="ai-mnote-title">${esc(x.title || x.lecture_title || x.id)}</span><span class="mut small">${esc(x.course || "")}</span></a>`).join("")}</div>` : ""}
        ${aiAssetList(m.assets) ? `<div class="ai-side-card"><h3>${icoSvg("image", "ic-sm")} Frames & illustrations</h3>${aiAssetList(m.assets)}</div>` : ""}
      </aside>
    </div>
  </div>`;
  $$("#ai-viewer-seg button").forEach(b => b.onclick = () => {
    $$("#ai-viewer-seg button").forEach(x => x.classList.toggle("on", x === b));
    const body = $("#ai-viewer-body");
    body.innerHTML = b.dataset.aiView === "pdf"
      ? `<iframe class="ai-pdf-frame" src="${esc(m.pdf_url)}" title="Combined notebook PDF"></iframe>`
      : `<a class="ai-page-shot" href="${esc(m.pdf_url)}" target="_blank" rel="noopener"><img src="${esc(m.preview_url)}" alt="First page"></a>`;
  });
}

/* ============================================================================
   AI SETTINGS  (#/ai-settings)
   ========================================================================== */
const aiSet = { status: null, busy: false, codexTimer: null };

async function viewAISettings() {
  const app = $("#app");
  app.innerHTML = `<div class="loading"><span class="spinner"></span>Loading AI settings…</div>`;
  let st;
  try { st = await api("/api/ai/status"); }
  catch (e) {
    app.innerHTML = `<div class="view">${emptyState("alert", "Could not load AI settings", esc(e.message))}</div>`;
    return;
  }
  aiSet.status = st;
  const cfg = st.config;
  const provs = cfg.providers || [];
  const connected = cfg.connected || [];
  const panel = cfg.panel || {};
  const settings = cfg.settings || {};
  const preview = st.panel_preview || {};

  const provCard = p => {
    const isCodex = p.type === "codex";
    const isCli = p.type === "zaicli";
    const ok = p.available, conn = p.connected;
    return `<div class="ai-prov ${ok ? "ok" : conn ? "warn" : ""}" data-prov="${esc(p.id)}">
      <div class="ai-prov-head">
        <div class="ai-prov-id">
          <span class="ai-prov-dot ${ok ? "ok" : conn ? "warn" : "bad"}"></span>
          <b>${esc(p.label || p.id)}</b>
          <span class="ai-prov-type">${esc(p.type)}</span>
          ${ok ? `<span class="ai-tag ok">${icoSvg("check", "ic-xs")} ready</span>` : conn ? `<span class="ai-tag warn">configured</span>` : `<span class="ai-tag">not connected</span>`}
        </div>
        <label class="toggle-check" title="Enable this provider">
          <input type="checkbox" data-prov-field="enabled" ${p.enabled ? "checked" : ""}><span class="tk"></span>Enabled
        </label>
      </div>
      <p class="ai-prov-hint">${esc(p.hint || "")}</p>
      ${isCodex ? `
        <div class="ai-codex">
          <div class="ai-codex-status">${esc(p.codex?.detail || (p.codex?.logged_in ? "Logged in" : "Not logged in"))}</div>
          <div class="ai-codex-actions">
            ${p.codex?.logged_in
              ? `<button class="icon-act sm" data-ai-act="codex-cancel">${icoSvg("x", "ic-xs")} Sign out</button>`
              : `<button class="btn sm" data-ai-act="codex-login">${icoSvg("external")} Login with ChatGPT</button>`}
            <button class="icon-act sm" data-ai-act="prov-test" data-prov="${esc(p.id)}">${icoSvg("zap", "ic-xs")} Test</button>
          </div>
          <div class="ai-codex-log hidden" data-codex-log></div>
        </div>` : isCli ? `
        <div class="ai-prov-actions">
          <button class="icon-act sm" data-ai-act="prov-test" data-prov="${esc(p.id)}">${icoSvg("zap", "ic-xs")} Test connection</button>
          <span class="ai-prov-result mut small" data-prov-result="${esc(p.id)}"></span>
        </div>` : `
        <div class="ai-prov-fields">
          <label class="ai-field"><span>Model</span><input data-prov-field="model" value="${esc(p.model || "")}" placeholder="model name" spellcheck="false"></label>
          <label class="ai-field"><span>Base URL</span><input data-prov-field="base_url" value="${esc(p.base_url || "")}" placeholder="https://…" spellcheck="false"></label>
          <label class="ai-field"><span>API key ${p.has_key ? `<em class="mut">stored ${esc(p.key_hint || "")}</em>` : ""}</span><input data-prov-field="api_key" type="password" value="" placeholder="${p.has_key ? "leave blank to keep the stored key" : "paste your key"}" autocomplete="off"></label>
        </div>
        <div class="ai-prov-actions">
          <button class="btn sm" data-ai-act="prov-save" data-prov="${esc(p.id)}">${icoSvg("check")} Save</button>
          <button class="icon-act sm" data-ai-act="prov-test" data-prov="${esc(p.id)}">${icoSvg("zap", "ic-xs")} Test connection</button>
          ${p.has_key ? `<button class="icon-act sm" data-ai-act="prov-clear" data-prov="${esc(p.id)}">${icoSvg("x", "ic-xs")} Clear key</button>` : ""}
          <span class="ai-prov-result mut small" data-prov-result="${esc(p.id)}"></span>
        </div>`}
    </div>`;
  };

  app.innerHTML = `<div class="view ai-settings">
    <div class="page-head">
      <div>
        <div class="eyebrow">AI Notes</div>
        <h1 class="page-title">AI Settings</h1>
        <p class="page-sub">Choose which AI writes your notebooks. Four roles — analyst, writer, reviewer, editor — can each use a different provider, so two models cross-check each other.</p>
      </div>
      <div class="section-actions"><a class="btn ghost sm" href="#/notes">${icoSvg("bookOpen")} Back to AI Notes</a></div>
    </div>

    <section class="ai-set-section">
      <div class="section-head" style="margin-top:6px">
        <div><h2 class="section-title">${icoSvg("users")} The panel</h2><div class="section-sub">${connected.length} provider${connected.length === 1 ? "" : "s"} ready. “Auto” picks the best available for each role.</div></div>
      </div>
      <div class="ai-panel-grid">
        ${AI_ROLES.map(r => {
          const cur = panel[r] || "auto";
          const pv = preview[r];
          return `<div class="ai-panel-role">
            <div class="ai-panel-role-head"><span class="ai-role-letter">${AI_ROLE_META[r].letter}</span><div><b>${AI_ROLE_META[r].label}</b><div class="mut small">${AI_ROLE_META[r].blurb}</div></div></div>
            <select data-panel-role="${r}" class="ai-sel">
              <option value="auto">Auto — best available</option>
              ${provs.filter(p => p.enabled).map(p => `<option value="${esc(p.id)}" ${cur === p.id ? "selected" : ""}>${esc(p.label || p.id)}${p.available ? "" : " (not ready)"}</option>`).join("")}
            </select>
            <div class="ai-panel-role-now">${pv ? `${icoSvg("sparkles", "ic-xs")} <b>${esc(aiShortProvider(pv.label))}</b>${pv.model ? ` <span class="mut small">${esc(pv.model)}</span>` : ""}` : `<span class="mut small">No provider ready</span>`}</div>
          </div>`;
        }).join("")}
      </div>
      <div class="ai-set-actions"><button class="btn sm" id="ai-save-panel">${icoSvg("check")} Save panel</button><span class="mut small" id="ai-panel-result"></span></div>
    </section>

    <section class="ai-set-section">
      <div class="section-head">
        <div><h2 class="section-title">${icoSvg("sliders")} Generation</h2><div class="section-sub">How each notebook is built from the lecture.</div></div>
      </div>
      <div class="ai-gen-grid">
        <label class="ai-gen-item"><span class="ai-gen-label">Auto-generate when a lecture is completed</span><input type="checkbox" data-gen="auto_generate" ${settings.auto_generate ? "checked" : ""}><span class="tk"></span></label>
        <label class="ai-gen-item"><span class="ai-gen-label">Read lecture frames as evidence (the AI studies what was on screen — frames are never printed in the notes)</span><input type="checkbox" data-gen="include_frames" ${settings.include_frames ? "checked" : ""}><span class="tk"></span></label>
        <label class="ai-gen-item"><span class="ai-gen-label">Include illustrations in notes (AI-drawn figures, or watermark-free web images)</span><input type="checkbox" data-gen="include_images" ${settings.include_images ? "checked" : ""}><span class="tk"></span></label>
        <label class="ai-gen-item"><span class="ai-gen-label">Draw illustrations with AI when a provider supports it (falls back to watermark-free web images)</span><input type="checkbox" data-gen="ai_images" ${settings.ai_images ? "checked" : ""}><span class="tk"></span></label>
        <label class="ai-field ai-field-wide"><span>Evidence source</span><select data-gen="evidence_mode" class="ai-sel>
          <option value="stream" ${(settings.evidence_mode ?? "stream") !== "download" ? "selected" : ""}>Online streaming — audio + frames read straight from the stream, video is never downloaded</option>
          <option value="download" ${settings.evidence_mode === "download" ? "selected" : ""}>Full download — download the whole lecture video first (legacy)</option>
        </select><em class="mut small" style="font-style:normal">Online mode captures only the voice track (~10 MB per hour) and grabs frames one by one, so notebooks are created without downloading the video.</em></label>
        <label class="ai-field"><span>Notes language</span><select data-gen="language" class="ai-sel">${AI_LANG_OPTIONS.map(l => `<option ${settings.language === l ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>
        <label class="ai-field"><span>Page &amp; pen style</span><select data-gen="ink_style" class="ai-sel">${Object.entries(AI_THEME_NAMES).map(([k, v]) => `<option value="${k}" ${settings.ink_style === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
        <label class="ai-field"><span>Transcription model</span><select data-gen="whisper_model" class="ai-sel">${AI_WHISPER_OPTIONS.map(([k, v]) => `<option value="${k}" ${settings.whisper_model === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></label>
        <label class="ai-field"><span>Max frames sampled</span><input type="number" min="0" max="48" data-gen="max_frames" value="${settings.max_frames ?? 36}"></label>
        <label class="ai-field"><span>Max illustrations</span><input type="number" min="0" max="48" data-gen="max_images" value="${settings.max_images ?? 3}"></label>
      </div>
      <div class="ai-set-actions"><button class="btn sm" id="ai-save-gen">${icoSvg("check")} Save generation settings</button><span class="mut small" id="ai-gen-result"></span></div>
    </section>

    <section class="ai-set-section">
      <div class="section-head">
        <div><h2 class="section-title">${icoSvg("puzzle")} Providers</h2><div class="section-sub">Connect a CLI account (Codex, OpenCode) or paste an API key. Keys are stored locally in <code>ai_config.json</code>.</div></div>
      </div>
      <div class="ai-prov-list">${provs.map(provCard).join("")}</div>
    </section>
  </div>`;

  /* ---- panel save ---- */
  $("#ai-save-panel").onclick = async () => {
    const body = { panel: {} };
    $$("[data-panel-role]").forEach(s => { body.panel[s.dataset.panelRole] = s.value; });
    try {
      const r = await aiPost("/api/ai/settings", body);
      $("#ai-panel-result").textContent = "Saved ✓";
      toast("Panel saved");
      aiRefreshStatus();
      setTimeout(() => viewAISettings(), 400);
    } catch (e) { toast(esc(e.message), true); }
  };
  /* ---- generation save ---- */
  $("#ai-save-gen").onclick = async () => {
    const body = { settings: {} };
    $$("[data-gen]").forEach(el => {
      const k = el.dataset.gen;
      body.settings[k] = el.type === "checkbox" ? el.checked : (el.type === "number" ? +el.value : el.value);
    });
    try {
      await aiPost("/api/ai/settings", body);
      $("#ai-gen-result").textContent = "Saved ✓";
      toast("Generation settings saved");
    } catch (e) { toast(esc(e.message), true); }
  };
  /* ---- provider actions (delegated) ---- */
  const onSetClick = async e => {
    const el = e.target.closest("[data-ai-act]");
    if (!el) return;
    const act = el.dataset.aiAct, pid = el.dataset.prov;
    const card = el.closest(".ai-prov");
    const val = f => card?.querySelector(`[data-prov-field="${f}"]`)?.value ?? "";
    const res = card?.querySelector(`[data-prov-result]`);
    try {
      if (act === "prov-save") {
        const body = { id: pid, model: val("model"), base_url: val("base_url") };
        const key = val("api_key");
        if (key.trim()) body.api_key = key.trim();
        const en = card?.querySelector('[data-prov-field="enabled"]');
        if (en) body.enabled = en.checked;
        await aiPost("/api/ai/providers", body);
        toast("Provider saved");
        viewAISettings();
      } else if (act === "prov-clear") {
        await aiPost("/api/ai/providers", { id: pid, clear_key: true });
        toast("API key cleared");
        viewAISettings();
      } else if (act === "prov-test") {
        if (res) res.textContent = "Testing…";
        const r = await aiPost("/api/ai/providers/test", { id: pid });
        if (res) res.textContent = `✓ ${r.reply || "OK"} · ${((r.duration_ms || 0) / 1000).toFixed(1)}s`;
        toast(`✓ ${esc(r.label || pid)} responded`);
      } else if (act === "codex-login") {
        const r = await aiPost("/api/ai/codex-login/start", {});
        const log = card?.querySelector("[data-codex-log]");
        if (log) {
          log.classList.remove("hidden");
          log.innerHTML = `<div class="ai-codex-url">${esc(r.login?.url || "")}</div><div class="mut small">${esc(r.login?.detail || "Waiting for the browser login…")}</div>`;
        }
        aiPollCodexLogin();
      } else if (act === "codex-cancel") {
        await aiPost("/api/ai/codex-login/cancel", {});
        toast("Codex login cancelled");
        viewAISettings();
      }
    } catch (err) { toast(esc(err.message), true); if (res) res.textContent = err.message; }
  };
  app.addEventListener("click", onSetClick);
  onCleanup(() => { app.removeEventListener("click", onSetClick); clearInterval(aiSet.codexTimer); });
}

async function aiPollCodexLogin() {
  clearInterval(aiSet.codexTimer);
  aiSet.codexTimer = setInterval(async () => {
    try {
      const r = await api("/api/ai/codex-login/status");
      const log = $("[data-codex-log]");
      if (log && r.login) {
        log.innerHTML = `<div class="ai-codex-url">${esc(r.login.url || "")}</div><div class="mut small">${esc(r.login.detail || r.login.status || "")}</div>`;
      }
      if (r.login?.status === "success" || r.config?.codex?.logged_in) {
        clearInterval(aiSet.codexTimer);
        toast("✓ ChatGPT / Codex connected");
        if (location.hash.startsWith("#/ai-settings")) viewAISettings();
      } else if (r.login?.status === "error" || r.login?.status === "cancelled") {
        clearInterval(aiSet.codexTimer);
        toast("Codex login " + r.login.status, true);
      }
    } catch {}
  }, 2500);
}

/* ============================================================================
   GLOBAL AI ACTIONS (delegated, works from any view)
   ========================================================================== */
document.addEventListener("click", async e => {
  const el = e.target.closest("[data-ai-act]");
  if (!el) return;
  const act = el.dataset.aiAct;
  if (["cancel", "regen", "del", "del-merged", "sel-group", "tab-notes", "regen-all"].includes(act)) e.stopPropagation();
  try {
    if (act === "cancel") {
      await aiPost(`/api/ai/jobs/${encodeURIComponent(el.dataset.job)}/cancel`, {});
      toast("Job cancelled");
      aiRefreshStatus();
      if (location.hash.startsWith("#/notes")) aiLoadNotes();
    } else if (act === "regen") {
      const r = await aiPost("/api/ai/notes/generate", { lecture_id: +el.dataset.lecture, regenerate: true });
      toast("✨ Regenerating notes…");
      aiRefreshStatus();
      if (r.job_id) setTimeout(aiRefreshStatus, 800);
    } else if (act === "del") {
      if (!confirm("Delete this notebook? The PDF and its assets are removed.")) return;
      await aiDelete(`/api/ai/notes/${encodeURIComponent(el.dataset.id)}`);
      toast("Notebook deleted");
      if (location.hash.startsWith("#/note/")) location.hash = "#/notes";
      else if (location.hash.startsWith("#/notes")) aiLoadNotes();
    } else if (act === "del-merged") {
      if (!confirm("Delete this combined notebook?")) return;
      await aiDelete(`/api/ai/merged/${encodeURIComponent(el.dataset.id)}`);
      toast("Combined notebook deleted");
      if (location.hash.startsWith("#/merged/")) location.hash = "#/notes?tab=merged";
      else if (location.hash.startsWith("#/notes")) aiLoadMerged();
    } else if (act === "sel-group") {
      const g = aiLib.groups[+el.dataset.group];
      if (g) { g.notes.forEach(n => aiLib.sel.add(n.id)); aiPaintNotesList(); }
    } else if (act === "tab-notes") {
      const b = $('[data-ai-tab="notes"]');
      if (b) b.click();
    }
  } catch (err) { toast(esc(err.message), true); }
});

/* ------------------------------------------------- lecture completion hook */
async function aiCompleteLecture(lec) {
  if (!lec || !lec.id) return;
  try {
    const un = (store.get(NOTES, {})[lec.id] || []).map(x => ({
      t: Math.max(0, Number(x.t) || 0),
      text: String(x.text || "").slice(0, 2000),
      kind: x.kind === "bookmark" ? "bookmark" : "note"
    }));
    const r = await aiPost("/api/ai/complete", { lecture_id: lec.id, source: "watched", user_notes: un });
    if (r.job_id) {
      toast(`✨ Writing AI notes for this lecture — <a href="#/notes">track progress</a>`);
      aiRefreshStatus();
    } else if (r.note_id && r.existing) {
      toast(`✨ AI notes for this lecture are ready — <a href="#/note/${esc(r.note_id)}">open notebook</a>`);
    }
  } catch (e) { /* silent: completion should never break playback */ }
}

/* ---------------------------------------------------------------- boot */
document.addEventListener("DOMContentLoaded", () => {
  aiRefreshStatus();
  setInterval(aiRefreshStatus, 3500);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) aiRefreshStatus(); });
});
