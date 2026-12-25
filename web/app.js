"use strict";
/* StudyHub SPA — PW (HLS via :8765 proxy + YouTube), Unacademy (WebM + synced whiteboard) & Apna College (Wistia HLS) */
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { localStorage.setItem(k, JSON.stringify(v)); }
};
const FAV_L = "sh_fav_lectures", FAV_C = "sh_fav_courses", PROG = "sh_progress", NOTES = "sh_notes", SETT = "sh_settings";
const settings = Object.assign({ autoplayNext: true, defaultSpeed: 1 }, store.get(SETT, {}));
const saveSettings = () => store.set(SETT, settings);

/* ---------------------------------------------------------------- icons */
const ICONS = {
  home: '<path d="M3.5 10.8 12 3.5l8.5 7.3"/><path d="M5.5 9.6V20.5h13V9.6"/><path d="M9.8 20.5v-6h4.4v6"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="m15.6 8.4-2.1 5.1-5.1 2.1 2.1-5.1 5.1-2.1z"/>',
  search: '<circle cx="11" cy="11" r="6.8"/><path d="m20 20-3.5-3.5"/>',
  play: '<path d="M7.5 4.8v14.4L19.6 12 7.5 4.8z"/>',
  pause: '<rect x="6.5" y="4.8" width="3.8" height="14.4" rx="1"/><rect x="13.7" y="4.8" width="3.8" height="14.4" rx="1"/>',
  star: '<path d="m12 3.2 2.75 5.6 6.15.9-4.45 4.35 1.05 6.15L12 17.3l-5.5 2.9 1.05-6.15L3.1 9.7l6.15-.9L12 3.2z"/>',
  download: '<path d="M12 3.5v11.5"/><path d="m7.4 10.6 4.6 4.6 4.6-4.6"/><path d="M4.5 19.8h15"/>',
  keyboard: '<rect x="2.5" y="6" width="19" height="12" rx="2.6"/><path d="M6.2 10.2h.01M9.6 10.2h.01M13 10.2h.01M16.4 10.2h.01M8 14h8"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  "circle-help": '<circle cx="12" cy="12" r="8.8"/><path d="M9.4 9.3a2.7 2.7 0 1 1 4.2 2.2c-.9.6-1.6 1.1-1.6 2.2"/><path d="M12 17.2h.01"/>',
  alert: '<path d="M12 3.6 21.4 20H2.6L12 3.6z"/><path d="M12 10v4.4"/><path d="M12 17.4h.01"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  check: '<path d="m4.8 12.6 4.7 4.7L19.2 6.8"/>',
  "check-circle": '<circle cx="12" cy="12" r="8.8"/><path d="m8.2 12.3 2.6 2.6 5-5.4"/>',
  "arrow-left": '<path d="M19 12H5"/><path d="m11 6-6 6 6 6"/>',
  "arrow-right": '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
  "arrow-up-right": '<path d="M7 17 17 7"/><path d="M8 7h9v9"/>',
  "chevron-right": '<path d="m9 5.5 6.5 6.5L9 18.5"/>',
  "chevron-left": '<path d="M15 5.5 8.5 12 15 18.5"/>',
  "chevron-down": '<path d="m5.5 9 6.5 6.5L18.5 9"/>',
  columns: '<rect x="3" y="4.5" width="18" height="15" rx="2.4"/><path d="M12 4.5v15"/>',
  clock: '<circle cx="12" cy="12" r="8.8"/><path d="M12 7.2V12l3.2 2"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M3.5 9.8h17M8 3v4M16 3v4"/>',
  user: '<circle cx="12" cy="8" r="3.8"/><path d="M4.8 20c.8-3.6 3.6-5.5 7.2-5.5s6.4 1.9 7.2 5.5"/>',
  users: '<circle cx="9" cy="8.5" r="3.4"/><path d="M2.8 19.6c.7-3.2 3.1-5 6.2-5s5.5 1.8 6.2 5"/><path d="M16 5.4a3.4 3.4 0 0 1 0 6.2"/><path d="M17.6 14.9c2 .5 3.3 2 3.8 4.4"/>',
  target: '<circle cx="12" cy="12" r="8.8"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/>',
  film: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><path d="M7.5 4.5v15M16.5 4.5v15M3 9.5h4.5M16.5 9.5H21M3 14.5h4.5M16.5 14.5H21"/>',
  layers: '<path d="m12 3.5 9 4.7-9 4.7-9-4.7 9-4.7z"/><path d="m3 12.2 9 4.7 9-4.7"/><path d="m3 16.2 9 4.7 9-4.7"/>',
  book: '<path d="M4 5.5c2.8-.8 5.5-.5 8 1 2.5-1.5 5.2-1.8 8-1v13c-2.8-.8-5.5-.5-8 1-2.5-1.5-5.2-1.8-8-1v-13z"/><path d="M12 6.5v13"/>',
  bookOpen: '<path d="M3.5 5.5c2.9-.8 5.8-.5 8.5 1 2.7-1.5 5.6-1.8 8.5-1v13c-2.9-.8-5.8-.5-8.5 1-2.7-1.5-5.6-1.8-8.5-1v-13z"/><path d="M12 6.5v13"/>',
  sparkles: '<path d="m12 3 1.7 4.6L18.3 9.3l-4.6 1.7L12 15.6l-1.7-4.6L5.7 9.3l4.6-1.7L12 3z"/><path d="m18.5 14 .9 2.3 2.3.9-2.3.9-.9 2.3-.9-2.3-2.3-.9 2.3-.9.9-2.3z"/><path d="m5.5 15.5.6 1.6 1.6.6-1.6.6-.6 1.6-.6-1.6-1.6-.6 1.6-.6.6-1.6z"/>',
  shield: '<path d="M12 3.2 19.5 6v5.6c0 4.5-3 7.9-7.5 9.2-4.5-1.3-7.5-4.7-7.5-9.2V6L12 3.2z"/><path d="m8.8 12 2.2 2.2 4.2-4.5"/>',
  zap: '<path d="M13 2.8 5 13.5h5.6L11 21.2l8-10.7h-5.6L13 2.8z"/>',
  folder: '<path d="M3.5 6.8A2.3 2.3 0 0 1 5.8 4.5h3.7l2 2.3h6.7a2.3 2.3 0 0 1 2.3 2.3v8a2.3 2.3 0 0 1-2.3 2.3H5.8a2.3 2.3 0 0 1-2.3-2.3V6.8z"/>',
  grid: '<rect x="3.8" y="3.8" width="7" height="7" rx="1.8"/><rect x="13.2" y="3.8" width="7" height="7" rx="1.8"/><rect x="3.8" y="13.2" width="7" height="7" rx="1.8"/><rect x="13.2" y="13.2" width="7" height="7" rx="1.8"/>',
  list: '<path d="M8.5 6.5h12M8.5 12h12M8.5 17.5h12"/><path d="M4 6.5h.01M4 12h.01M4 17.5h.01"/>',
  sliders: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2.2"/><circle cx="9" cy="17" r="2.2"/>',
  trash: '<path d="M4.5 7h15"/><path d="M9.5 7V4.5h5V7"/><path d="m6.5 7 .8 12.5h9.4L17.5 7"/><path d="M10 11v5M14 11v5"/>',
  refresh: '<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4.5V10h-5.5"/>',
  external: '<path d="M14 4.5h5.5V10"/><path d="M19.5 4.5 11 13"/><path d="M18 14v4.5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 18.5v-11A1.5 1.5 0 0 1 5.5 6H10"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1.3 1.3"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.3-1.3"/>',
  file: '<path d="M6.5 3.5h7l4.5 4.5v11a1.5 1.5 0 0 1-1.5 1.5h-10A1.5 1.5 0 0 1 5 19V5a1.5 1.5 0 0 1 1.5-1.5z"/><path d="M13.5 3.5V8H18"/><path d="M8.5 12.5h7M8.5 16h5"/>',
  pen: '<path d="M4 20l1-4.2L16.2 4.6a1.8 1.8 0 0 1 2.6 0l.6.6a1.8 1.8 0 0 1 0 2.6L8.2 19 4 20z"/><path d="m14.5 6.3 3.2 3.2"/>',
  bookmark: '<path d="M6.5 4h11v16.5L12 16.8l-5.5 3.7V4z"/>',
  camera: '<path d="M4 8.2A2.2 2.2 0 0 1 6.2 6h1.9l1.3-2h5.2l1.3 2h1.9A2.2 2.2 0 0 1 20 8.2v9.1a2.2 2.2 0 0 1-2.2 2.2H6.2A2.2 2.2 0 0 1 4 17.3V8.2z"/><circle cx="12" cy="12.6" r="3.4"/>',
  pip: '<rect x="3" y="5" width="18" height="14" rx="2.4"/><rect x="12" y="11.5" width="6.5" height="4.8" rx="1.2" fill="currentColor" stroke="none"/>',
  theater: '<rect x="2.8" y="5" width="18.4" height="14" rx="2.4"/><path d="M2.8 8.5h18.4M2.8 15.5h18.4"/>',
  fullscreen: '<path d="M4 9V4.5h4.5M20 9V4.5h-4.5M4 15v4.5h4.5M20 15v4.5h-4.5"/>',
  volume: '<path d="M4 9.5h3.5l4.5-4v13l-4.5-4H4v-5z"/><path d="M15.5 9a4.2 4.2 0 0 1 0 6"/><path d="M18 6.5a7.5 7.5 0 0 1 0 11"/>',
  headphones: '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="13.6" width="4.6" height="6.4" rx="2.1"/><rect x="16.4" y="13.6" width="4.6" height="6.4" rx="2.1"/>',
  "volume-x": '<path d="M4 9.5h3.5l4.5-4v13l-4.5-4H4v-5z"/><path d="m16 9.5 4.5 5M20.5 9.5l-4.5 5"/>',
  "skip-back": '<path d="M6 5v14"/><path d="M19 5.5 9 12l10 6.5v-13z"/>',
  "skip-forward": '<path d="M18 5v14"/><path d="M5 5.5 15 12 5 18.5v-13z"/>',
  rewind: '<path d="M11.5 6.5 4 12l7.5 5.5v-11z"/><path d="M20 6.5 12.5 12 20 17.5v-11z"/>',
  forward: '<path d="M12.5 6.5 20 12l-7.5 5.5v-11z"/><path d="M4 6.5 11.5 12 4 17.5v-11z"/>',
  info: '<circle cx="12" cy="12" r="8.8"/><path d="M12 11v5.5"/><path d="M12 7.6h.01"/>',
  cards: '<rect x="8.8" y="3.2" width="11.4" height="11.4" rx="2.2"/><path d="M15.2 17.6H6.2a1.8 1.8 0 0 1-1.8-1.8V6.8"/>',
  chat: '<path d="M20.5 11.7a8 8 0 0 1-11.7 7.1L4 20.5l1.7-4.8A8 8 0 1 1 20.5 11.7z"/><path d="M8.8 12.6h.01M12 12.6h.01M15.2 12.6h.01"/>',
  graduation: '<path d="m2.5 9.5 9.5-4.5 9.5 4.5-9.5 4.5-9.5-4.5z"/><path d="M6.5 11.6v4.4c3.6 2.4 7.4 2.4 11 0v-4.4"/><path d="M21.5 9.5v5"/>',
  rocket: '<path d="M12 3c3.4 1.4 5.4 4.6 5.4 8.4L15.6 14H8.4l-1.8-2.6C6.6 7.6 8.6 4.4 12 3z"/><circle cx="12" cy="9.2" r="1.7"/><path d="M8.4 14c-1.7.8-2.6 2.2-2.6 4.2 2-.1 3.5-.8 4.4-2.2M15.6 14c1.7.8 2.6 2.2 2.6 4.2-2-.1-3.5-.8-4.4-2.2"/>',
  flame: '<path d="M12 21c3.7 0 6.3-2.4 6.3-5.8 0-4.2-4.4-5.7-4.4-10.2-2.6 1.2-4.2 3.5-4.2 6 0-1.2-.7-2.2-1.6-2.8-.8 1.4-2.4 3.4-2.4 6.6C5.7 18.4 8.3 21 12 21z"/>',
  history: '<path d="M4 12a8 8 0 1 0 2.4-5.7"/><path d="M4 4.5V10h5.5"/><path d="M12 8v4.3l3 1.8"/>',
  atom: '<circle cx="12" cy="12" r="1.6" fill="currentColor" stroke="none"/><ellipse cx="12" cy="12" rx="9" ry="3.8"/><ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="3.8" transform="rotate(120 12 12)"/>',
  flask: '<path d="M9 3.5h6"/><path d="M10 3.5v5.2L4.8 18a2 2 0 0 0 1.8 3h10.8a2 2 0 0 0 1.8-3L14 8.7V3.5"/><path d="M7.2 14.5h9.6"/>',
  sigma: '<path d="M18 5.5H6l6 6.5-6 6.5h12"/>',
  dna: '<path d="M7 3.5c0 4 10 5 10 9s-10 4-10 8"/><path d="M17 3.5c0 4-10 5-10 9s10 4 10 8"/><path d="M8.5 7h7M8.5 17h7M9.5 11.5h5"/>',
  globe: '<circle cx="12" cy="12" r="8.8"/><path d="M3.2 12h17.6"/><path d="M12 3.2c2.6 2.5 3.9 5.5 3.9 8.8s-1.3 6.3-3.9 8.8c-2.6-2.5-3.9-5.5-3.9-8.8s1.3-6.3 3.9-8.8z"/>',
  landmark: '<path d="m3 9.5 9-5.5 9 5.5"/><path d="M5 9.5V18M9.5 9.5V18M14.5 9.5V18M19 9.5V18"/><path d="M3 20.5h18M4 18h16"/>',
  banknote: '<rect x="2.8" y="6.5" width="18.4" height="11" rx="2.2"/><circle cx="12" cy="12" r="2.6"/><path d="M6.5 9.5h.01M17.5 14.5h.01"/>',
  cpu: '<rect x="6" y="6" width="12" height="12" rx="2.2"/><rect x="9.5" y="9.5" width="5" height="5" rx="1"/><path d="M9 2.8V6M15 2.8V6M9 18v3.2M15 18v3.2M2.8 9H6M2.8 15H6M18 9h3.2M18 15h3.2"/>',
  scales: '<path d="M12 3.5v17M7 20.5h10"/><path d="M4.5 7.5h15"/><path d="m4.5 7.5-2.5 6a3 3 0 0 0 5 0l-2.5-6zM19.5 7.5l-2.5 6a3 3 0 0 0 5 0l-2.5-6z"/>',
  gear: '<circle cx="12" cy="12" r="3.2"/><path d="M12 2.8v2.6M12 18.6v2.6M2.8 12h2.6M18.6 12h2.6M5.5 5.5l1.8 1.8M16.7 16.7l1.8 1.8M18.5 5.5l-1.8 1.8M7.3 16.7l-1.8 1.8"/>',
  puzzle: '<path d="M9.5 4.5a2 2 0 1 1 4 0V6h3.2a1.3 1.3 0 0 1 1.3 1.3V10h1.5a2 2 0 1 1 0 4H18v3.2a1.3 1.3 0 0 1-1.3 1.3H14v-1.5a2 2 0 1 0-4 0V18.5H6.8a1.3 1.3 0 0 1-1.3-1.3V14H7a2 2 0 1 0 0-4H5.5V7.3A1.3 1.3 0 0 1 6.8 6h2.7V4.5z"/>',
  newspaper: '<path d="M4.5 5.5h13v13a2 2 0 0 0 2 2h-13a2 2 0 0 1-2-2v-13z"/><path d="M17.5 8.5H20a1 1 0 0 1 1 1v9a2 2 0 0 1-2 2"/><path d="M7.5 9h7M7.5 12.5h7M7.5 16h4"/>',
  image: '<rect x="3" y="4.5" width="18" height="15" rx="2.5"/><circle cx="8.5" cy="9.5" r="1.6"/><path d="m4 17 5-4.6 3.5 3.2 3-2.8 4.5 4.2"/>',
  sun: '<circle cx="12" cy="12" r="4.2"/><path d="M12 3v2.2M12 18.8V21M3 12h2.2M18.8 12H21M5.4 5.4l1.6 1.6M17 17l1.6 1.6M18.6 5.4 17 7M7 17l-1.6 1.6"/>',
  moon: '<path d="M20.4 14A8.4 8.4 0 1 1 10 3.6a6.8 6.8 0 0 0 10.4 10.4z"/>',
  command: '<rect x="3" y="4.5" width="18" height="15" rx="3"/><path d="m7.2 9.5 2.8 2.5-2.8 2.5"/><path d="M12.5 14.5h4.3"/>',
  activity: '<path d="M3.5 12.5h3.5l2.5-7 3.5 13 2.5-8h5"/>'
};
function icoSvg(name, cls = "") {
  return `<svg class="ic ${cls}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ICONS.book}</svg>`;
}
function hydrateIcons(root = document) {
  root.querySelectorAll("[data-ico]").forEach(el => {
    if (el.dataset.icoDone) return;
    el.innerHTML = icoSvg(el.dataset.ico, el.dataset.icoCls || "");
    el.dataset.icoDone = "1";
  });
}
const SUBJ_RULES = [
  [/physic/i, "atom"], [/chem/i, "flask"], [/math|calculus|algebra|trigono|geometry|statistic/i, "sigma"],
  [/bio|botan|zool|life science|medical|nursing|anatomy/i, "dna"], [/geograph|environment|earth/i, "globe"],
  [/history|polity|political|constitution|social/i, "landmark"], [/econom|commerce|account|business|finance|bank/i, "banknote"],
  [/comput|program|algorithm|data|coding|software|it\b|cs\b/i, "cpu"], [/english|hindi|language|grammar|literature|kannada|telugu|tamil|malayalam|marathi|bengali/i, "bookOpen"],
  [/law|legal|judiciary|llb/i, "scales"], [/reason|aptitude|logic|mental/i, "puzzle"], [/current|gk|general knowledge/i, "newspaper"],
  [/electr|mechanic|civil|engineering|gate/i, "gear"]
];
const subjectIcon = s => (SUBJ_RULES.find(([re]) => re.test(s || "")) || [null, "bookOpen"])[1];
const GOAL_RULES = [
  [/neet|medical|nursing|biology/i, "dna"], [/jee|iit|engineering|physics|math/i, "atom"], [/gate|cs|computer|data/i, "cpu"],
  [/upsc|ias|psc|polity|civil/i, "landmark"], [/bank|ssc|rrb|rail|ca|commerce|account/i, "banknote"], [/defen|nda|army|navy|air/i, "shield"], [/teacher|tet|ctet/i, "book"]
];
const goalIcon = g => (GOAL_RULES.find(([re]) => re.test(g || "")) || [null, "graduation"])[1];

/* ---------------------------------------------------------------- utils */
async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).error || m; } catch {} throw new Error(m); }
  return r.json();
}
function toast(msg, err = false) {
  const t = document.createElement("div"); t.className = "toast" + (err ? " err" : ""); t.innerHTML = msg;
  $("#toasts").appendChild(t); setTimeout(() => t.remove(), 4200);
}
const fmtClock = sec => { sec = Math.max(0, Math.floor(sec || 0)); const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60;
  return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`; };
const fmtDur = sec => { sec = Math.round(sec || 0); const h = Math.floor(sec / 3600);
  return h ? `${h}h ${Math.round(sec % 3600 / 60)}m` : `${Math.max(1, Math.round(sec / 60))}m`; };
const fmtNum = n => (n || 0).toLocaleString("en-US");
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const PLAT_NAMES = { pw: "PW", una: "Unacademy", apna: "Apna College" };
const PLAT_FULL = { pw: "Physics Wallah", una: "Unacademy", apna: "Apna College" };
const platChip = p => p === "apna" ? `<span class="pchip apna">Apna College</span>` : p === "pw" ? `<span class="pchip pw">PW</span>` : `<span class="pchip una">Unacademy</span>`;
const typeBadge = t => `<span class="tbadge ${t === "HLS" ? "hls" : t === "YouTube" ? "yt" : t === "WebM" ? "webm" : t === "MP4" ? "mp4" : t === "Audio" ? "aud" : t === "PDF" ? "pdf" : t === "Text" ? "txt" : ""}">${esc(t)}</span>`;
const hue = s => { let h = 0; for (const c of String(s || "StudyHub")) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
function posterVars(name, platform) {
  let h = hue(name);
  h = platform === "una" ? 128 + (h % 150) : platform === "apna" ? 252 + (h % 62) : h;
  const h2 = (h + 62) % 360;
  return `--p1:hsl(${h} 82% 58%);--p2:hsl(${h2} 78% 46%);--p3:hsl(${(h + 18) % 360} 52% 15%)`;
}
const trunc = (s, n) => { s = String(s ?? ""); return s.length > n ? s.slice(0, n - 1) + "…" : s; };
const isFavL = id => !!store.get(FAV_L, {})[id];
const isFavC = (p, u) => !!store.get(FAV_C, {})[`${p}|${u}`];
const progOf = id => store.get(PROG, {})[id];
const pctOf = id => { const p = progOf(id); return p && p.dur ? Math.min(100, p.pos / p.dur * 100) : 0; };

let cleanups = [];
const onCleanup = fn => cleanups.push(fn);
function runCleanups() { cleanups.forEach(f => { try { f(); } catch {} }); cleanups = []; }

function progRecord(l, pos, dur) {
  return { id: l.id, title: l.title, course: l.course, course_uid: l.course_uid, platform: l.platform,
    goal: l.goal, teacher: l.teacher, subject: l.subject, pos, dur, ts: Date.now() };
}
function courseProgress(c) {
  const all = Object.values(store.get(PROG, {}));
  const mine = all.filter(p => (p.course_uid && p.course_uid === c.course_uid && p.platform === c.platform) ||
    (!p.course_uid && p.course && p.course === c.course));
  const done = mine.filter(p => p.dur && p.pos / p.dur >= 0.92).length;
  let last = null;
  for (const p of mine) if (p.dur && p.pos / p.dur < 0.92 && p.pos > 5 && (!last || p.ts > last.ts)) last = p;
  return { done, inProgress: mine.length - done, pct: c.lectures ? Math.min(100, done / c.lectures * 100) : 0, last };
}
function updateNavCounts() {
  const fc = Object.keys(store.get(FAV_L, {})).length + Object.keys(store.get(FAV_C, {})).length;
  const cc = Object.values(store.get(PROG, {})).filter(p => p.dur && p.pos / p.dur < 0.92).length;
  const fe = $("#fav-count"), ce = $("#cont-count");
  if (fe) fe.textContent = fc || "";
  if (ce) ce.textContent = cc || "";
}
function skeletonCards(n = 8) {
  return Array.from({ length: n }, () => `<div class="sk-card"><div class="sk sk-poster"></div><div class="in">
    <div class="sk sk-line" style="width:84%"></div><div class="sk sk-line" style="width:58%"></div><div class="sk sk-line" style="width:38%;margin-top:16px"></div></div></div>`).join("");
}
const emptyState = (ico, title, text, btn = "") =>
  `<div class="empty"><div class="empty-ico">${icoSvg(ico)}</div><b>${title}</b><p>${text}</p>${btn}</div>`;
function pagesList(cur, pages) {
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1);
  const set = new Set([1, pages, cur - 1, cur, cur + 1]);
  if (cur <= 3) [2, 3, 4].forEach(x => set.add(x));
  if (cur >= pages - 2) [pages - 3, pages - 2, pages - 1].forEach(x => set.add(x));
  const arr = [...set].filter(x => x >= 1 && x <= pages).sort((a, b) => a - b), out = [];
  arr.forEach((x, i) => { if (i && x - arr[i - 1] > 1) out.push("…"); out.push(x); });
  return out;
}
function pagerHtml(page, pages, total = null) {
  if (pages <= 1 && total == null) return "";
  const parts = [];
  if (pages > 1) {
    parts.push(`<button class="btn-page" data-act="page" data-p="${page - 1}" ${page <= 1 ? "disabled" : ""}>${icoSvg("arrow-left", "ic-sm")} Prev</button>`);
    for (const p of pagesList(page, pages))
      parts.push(p === "…" ? `<span class="pg dots">…</span>` : `<button class="pg ${p === page ? "on" : ""}" data-act="page" data-p="${p}">${p}</button>`);
    parts.push(`<button class="btn-page" data-act="page" data-p="${page + 1}" ${page >= pages ? "disabled" : ""}>Next ${icoSvg("arrow-right", "ic-sm")}</button>`);
  }
  if (total != null) parts.push(`<span class="pg-info">Page ${fmtNum(page)} of ${fmtNum(pages)}${pages > 1 || total ? ` · ${fmtNum(total)} total` : ""}</span>`);
  return parts.join("");
}

/* ------------------------------------------------------------- downloads */
async function downloadLecture(id) {
  try {
    await api("/api/downloads", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id }) });
    toast(`Download queued — <a href="#/downloads">view progress</a>`);
    pollBadge();
  } catch (e) { toast("Download failed: " + esc(e.message), true); }
}
async function pollBadge() {
  try {
    const jobs = await api("/api/downloads");
    const active = jobs.filter(j => ["downloading", "queued"].includes(j.status)).length;
    const b = $("#dl-badge"); if (!b) return;
    b.textContent = active; b.classList.toggle("hidden", !active);
  } catch {}
}
setInterval(pollBadge, 15000);

/* ------------------------------------------------------------- favourites */
async function toggleFavLecture(id) {
  const favs = store.get(FAV_L, {});
  let nowOn;
  if (favs[id]) { delete favs[id]; nowOn = false; toast("Removed from favourites"); }
  else {
    const l = await api(`/api/lecture/${id}`);
    favs[id] = { id: l.id, title: l.title, course: l.course, course_uid: l.course_uid, platform: l.platform,
      goal: l.goal, teacher: l.teacher, subject: l.subject, date: l.date, duration_sec: l.duration_sec,
      link_type: l.link_type, play_url: l.play_url, extra_url: l.extra_url, media_id: l.media_id };
    nowOn = true; toast("Lecture added to favourites");
  }
  store.set(FAV_L, favs);
  $$(`[data-fav-lec="${id}"]`).forEach(b => {
    b.classList.toggle("on", nowOn);
    const lbl = b.querySelector(".fav-label"); if (lbl) lbl.textContent = nowOn ? "Favourited" : "Favourite";
  });
  updateNavCounts();
  if (location.hash.startsWith("#/favourites")) render();
}
async function toggleFavCourse(platform, uid) {
  const key = `${platform}|${uid}`, favs = store.get(FAV_C, {});
  let nowOn;
  if (favs[key]) { delete favs[key]; nowOn = false; toast("Course removed from favourites"); }
  else {
    let c;
    try {
      const m = await api(`/api/course-meta?platform=${encodeURIComponent(platform)}&course_uid=${encodeURIComponent(uid)}`);
      c = { platform: m.platform, course: m.course, course_uid: m.course_uid, goal: m.goal, lectures: m.lectures, hours: m.hours,
        start_date: m.start_date, end_date: m.end_date, teacher: m.teacher, subject: m.subject, link_type: m.link_type };
    } catch { c = { platform, course_uid: uid, course: uid, lectures: 0, hours: 0 }; }
    favs[key] = c; nowOn = true; toast("Course added to favourites");
  }
  store.set(FAV_C, favs);
  $$(`[data-fav-course="${key}"]`).forEach(b => {
    b.classList.toggle("on", nowOn);
    const lbl = b.querySelector(".fav-label"); if (lbl) lbl.textContent = nowOn ? "Favourited" : "Favourite";
  });
  updateNavCounts();
  if (location.hash.startsWith("#/favourites")) render();
}

/* ------------------------------------------------------------- shared bits */
function lectureRow(l, idx) {
  const pct = pctOf(l.id), done = pct >= 92, fav = isFavL(l.id);
  const num = done ? icoSvg("check", "ic-sm") : (idx != null ? idx : icoSvg("play", "ic-sm fill"));
  return `<div class="lrow" data-act="watch" data-id="${l.id}" title="Play lecture">
    <div class="lnum ${done ? "done" : ""}">${num}</div>
    <div class="lmain">
      <div class="ltitle">${esc(l.title)}</div>
      <div class="lmeta">
        ${l.date ? `<span class="m">${icoSvg("calendar")} ${esc(l.date)}</span><span class="sep"></span>` : ""}
        <span class="m">${icoSvg("clock")} ${fmtClock(l.duration_sec)}</span>
        ${l.teacher ? `<span class="sep"></span><span class="m">${icoSvg("user")} ${esc(l.teacher)}</span>` : ""}
        ${done ? `<span class="sep"></span><span class="done-tick">${icoSvg("check", "ic-xs")} completed</span>` : ""}
      </div>
      ${pct > 1 && !done ? `<div class="pbar"><i style="width:${pct.toFixed(1)}%"></i></div>` : ""}
    </div>
    <div class="ltags">${typeBadge(l.link_type || "")}${platChip(l.platform)}</div>
    <div class="lacts">
      ${l.extra_url ? `<button class="icobtn" title="Slides PDF" data-act="slides" data-url="${esc(l.extra_url)}">${icoSvg("file")}</button>` : ""}
      <button class="icobtn" title="Download" data-act="dl" data-id="${l.id}">${icoSvg("download")}</button>
      <button class="icobtn ${fav ? "on" : ""}" title="Favourite" data-fav-lec="${l.id}" data-act="fav-lec" data-id="${l.id}">${icoSvg("star")}</button>
    </div>
  </div>`;
}
function courseCard(c) {
  const key = `${c.platform}|${c.course_uid}`, fav = isFavC(c.platform, c.course_uid);
  const cp = courseProgress(c);
  const subj = c.subject || c.teacher || "";
  return `<article class="ccard" data-act="course" data-platform="${esc(c.platform)}" data-uid="${esc(c.course_uid)}">
    <div class="poster" style="${posterVars(c.course, c.platform)}">
      <div class="poster-top">${platChip(c.platform)}</div>
      <span class="subject-ico">${icoSvg(subjectIcon(subj))}</span>
      <div class="poster-bottom">
        <span class="poster-chip">${icoSvg("film")} ${fmtNum(c.lectures)} lectures</span>
        <span class="poster-chip">${icoSvg("clock")} ${fmtDur((c.hours || 0) * 3600)}</span>
      </div>
      <button class="fav-btn ${fav ? "on" : ""}" data-fav-course="${esc(key)}" data-act="fav-course" data-platform="${esc(c.platform)}" data-uid="${esc(c.course_uid)}" title="Favourite course">${icoSvg("star")}</button>
    </div>
    <div class="cbody">
      <h3>${esc(c.course || c.course_uid || "Untitled course")}</h3>
      <div class="cmeta">
        ${c.goal ? `<span>${icoSvg("target")} ${esc(c.goal)}</span>` : ""}
        ${c.teacher ? `<span>${icoSvg("user")} ${esc(c.teacher)}</span>` : ""}
        ${c.subject ? `<span>${icoSvg("book")} ${esc(c.subject)}</span>` : ""}
      </div>
      ${cp.done || cp.inProgress ? `<div class="cprog"><div class="pbar"><i style="width:${Math.max(cp.pct, cp.done ? 2 : 0).toFixed(1)}%"></i></div><span>${cp.done}/${fmtNum(c.lectures)} done</span></div>` : ""}
      <div class="cfoot">
        <span class="dates">${esc(c.start_date || "")}${c.start_date && c.end_date && c.start_date !== c.end_date ? " → " + esc(c.end_date) : ""}</span>
        <span class="go-arrow">${icoSvg("arrow-up-right")}</span>
      </div>
    </div>
  </article>`;
}
function resumeCard(p) {
  const pct = p.dur ? Math.min(100, p.pos / p.dur * 100) : 0;
  return `<div class="resume-card" data-act="watch" data-id="${p.id}">
    <div class="resume-poster" style="${posterVars(p.title, p.platform)}">
      ${platChip(p.platform || "pw")}
      <span class="resume-play">${icoSvg("play", "ic fill")}</span>
      <span class="resume-dur">${fmtClock(p.dur)}</span>
    </div>
    <div class="resume-body">
      <h3>${esc(p.title)}</h3>
      <div class="sub">${esc(p.course || "")}</div>
      <div class="pbar" style="margin-top:10px"><i style="width:${Math.max(pct, 1.5).toFixed(1)}%"></i></div>
      <div class="resume-foot"><span>${fmtClock(p.pos)} / ${fmtClock(p.dur)}</span><b>${Math.round(pct)}%</b></div>
    </div>
  </div>`;
}
async function fillSelect(sel, url, firstLabel) {
  if (!sel) return;
  const cur = sel.value;
  try {
    const rows = await api(url);
    sel.innerHTML = `<option value="">${firstLabel}</option>` + rows.map(r => {
      const v = r.name ?? r.goal ?? "";
      return `<option value="${esc(v)}">${esc(v)}</option>`;
    }).join("");
    if (cur) sel.value = cur;
  } catch { sel.innerHTML = `<option value="">${firstLabel}</option>`; }
}

/* ------------------------------------------------------------- HOME */
function animateCounts(root = document) {
  const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  root.querySelectorAll("[data-count]").forEach(el => {
    const target = +el.dataset.count || 0;
    if (reduce || target < 1000) { el.textContent = fmtNum(target); return; }
    const t0 = performance.now(), dur = 750;
    const step = now => {
      const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
      el.textContent = fmtNum(Math.round(target * e));
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}
const HERO_SUGGESTIONS = ["Thermodynamics", "Organic Chemistry", "Human Physiology", "Electrostatics", "Indian Polity", "Calculus"];

async function viewHome() {
  $("#app").innerHTML = `<div class="loading"><span class="spinner"></span>Loading your library…</div>`;
  const [stats, goalsPw, goalsUna, goalsApna] = await Promise.all([
    api("/api/stats"), api("/api/goals?platform=pw"), api("/api/goals?platform=una"), api("/api/goals?platform=apna")]);
  const pw = stats?.pw || {}, una = stats?.una || {}, apna = stats?.apna || {};
  const totLec = stats?.total?.lectures ?? ((pw.n || 0) + (una.n || 0) + (apna.n || 0));
  const totHrs = (pw.hours || 0) + (una.hours || 0) + (apna.hours || 0);
  const totCourses = (pw.courses || 0) + (una.courses || 0) + (apna.courses || 0);
  const totGoals = (pw.goals || 0) + (una.goals || 0) + (apna.goals || 0);
  const progAll = Object.values(store.get(PROG, {}));
  const cont = progAll.filter(p => p.dur && p.pos > 5 && p.pos / p.dur < 0.92).sort((a, b) => b.ts - a.ts).slice(0, 10);
  const favLecs = Object.values(store.get(FAV_L, {}));

  const PLAT_INFO = {
    pw: { logo: "PW", name: "Physics Wallah", kind: "Batches · HLS & YouTube", unit: "batches", goalLbl: "exam goals",
      feats: [`CloudFront HLS 720p`, `YouTube lectures`, `${fmtNum(pw.teachers || 0)} educators`] },
    una: { logo: "UN", name: "Unacademy", kind: "Courses · WebM streams + slides", unit: "courses", goalLbl: "exam goals",
      feats: [`Direct .webm streams`, `${fmtNum(una.teachers || 0)} educators`, `Synced slides PDF`] },
    apna: { logo: "AC", name: "Apna College", kind: "Batches · Wistia HLS streams", unit: "batches", goalLbl: "learning tracks",
      feats: [`Wistia HLS streams`, `DSA · Web Dev · AI/ML`, `Course-wise playlists`] }
  };
  const platformCard = (p, o) => {
    const info = PLAT_INFO[p] || PLAT_INFO.pw;
    const types = Object.entries(o.types || {});
    return `<article class="platform-card ${p}">
      <div class="plat-top">
        <div class="plat-id">
          <div class="plat-logo">${info.logo}</div>
          <div><div class="plat-name">${info.name}</div>
            <div class="plat-kind">${info.kind}</div></div>
        </div>
        <a class="text-link" href="#/browse?platform=${p}">Explore ${icoSvg("arrow-right", "ic-sm")}</a>
      </div>
      <div class="plat-big"><b>${fmtNum(o.n || 0)}</b><span>lectures across ${fmtNum(o.courses || 0)} ${info.unit}</span></div>
      <div class="plat-feats">${info.feats.map(f => `<span class="plat-feat">${icoSvg("check", "ic-xs")} ${f}</span>`).join("")}
        ${types.map(([t, c]) => `<span class="plat-feat">${icoSvg("play", "ic-xs")} ${esc(t)} · ${fmtNum(c)}</span>`).join("")}</div>
      <div class="plat-foot">
        <div class="plat-nums">
          <div><b>${fmtNum(o.goals || 0)}</b>${info.goalLbl}</div>
          <div><b>${fmtNum(Math.round(o.hours || 0))}h</b>of lectures</div>
          <div><b>${fmtNum(o.subjects || 0)}</b>subjects</div>
        </div>
        <a class="btn ${p} sm" href="#/browse?platform=${p}">Browse ${PLAT_NAMES[p] || info.name} ${icoSvg("arrow-right", "ic-sm")}</a>
      </div>
    </article>`;
  };
  const goalCard = g => {
    const gh = hue(g.goal + g.platform);
    return `<div class="goal-card" data-act="goal" data-platform="${esc(g.platform)}" data-goal="${esc(g.goal)}" role="button" tabindex="0">
      <div class="goal-ico" style="background:linear-gradient(135deg,hsl(${gh} 80% 56%),hsl(${(gh + 45) % 360} 78% 42%))">${icoSvg(goalIcon(g.goal))}</div>
      <div class="goal-body"><div class="goal-name">${esc(g.goal)}</div>
        <div class="goal-meta"><i class="${g.platform === "una" ? "una" : g.platform === "apna" ? "apna" : ""}"></i>${fmtNum(g.lectures)} lectures · ${fmtNum(g.courses)} courses</div></div>
      <span class="goal-go">${icoSvg("arrow-up-right")}</span>
    </div>`;
  };

  $("#app").innerHTML = `<div class="view">
    <section class="hero">
      <div class="hero-copy">
        <span class="eyebrow"><i></i>Local study library · ${fmtNum(totLec)} lectures ready to play</span>
        <h1>PW, Unacademy &amp; Apna College.<br><span class="grad">One beautiful library.</span></h1>
        <p class="hero-sub">Stream <b>${fmtNum(pw.n || 0)} PW lectures</b>, <b>${fmtNum(una.n || 0)} Unacademy lectures</b> and <b>${fmtNum(apna.n || 0)} Apna College lectures</b> course-wise — with a cinema-grade player, speed &amp; quality controls, A–B loop, timestamped notes, slides and offline downloads.</p>
        <form class="hero-search" id="hero-form" autocomplete="off">
          ${icoSvg("search")}
          <input id="hero-q" type="search" placeholder="Search lectures, courses, teachers, subjects…" aria-label="Search the library">
          <button type="submit" class="btn">${icoSvg("search")} Search</button>
        </form>
        <div class="hero-chips"><span>Try</span>${HERO_SUGGESTIONS.map(s => `<button type="button" data-act="go-search" data-q="${esc(s)}">${esc(s)}</button>`).join("")}</div>
        <div class="hero-trust">
          <span>${icoSvg("shield")} Local &amp; private</span>
          <span>${icoSvg("zap")} Resume anywhere</span>
          <span>${icoSvg("download")} Offline downloads</span>
        </div>
      </div>
      <div class="hero-visual" aria-hidden="true">
        <div class="hv-glow"></div>
        <div class="hv-card hv-float hv-a"><span class="dot">PW</span><div><b>${fmtNum(pw.n || 0)}</b><small>PW lectures</small></div></div>
        <div class="hv-card hv-main">
          <div class="hv-top"><span class="hv-live"><i></i>Library indexed · local</span></div>
          <div class="hv-thumb">${icoSvg("atom")}<span class="hv-playbtn">${icoSvg("play", "ic fill")}</span></div>
          <div class="hv-title">Electrostatics — Gauss's Law &amp; Applications</div>
          <div class="hv-sub">Physics Wallah · Class 12 · HLS 720p</div>
          <div class="hv-bar"><i></i></div>
          <div class="hv-times"><span>24:10</span><span>1:02:40</span></div>
          <div class="hv-ctrl"><span>${icoSvg("pen")} Notes &amp; slides</span><span>${icoSvg("download")} Offline</span></div>
        </div>
        <div class="hv-card hv-float hv-b"><span class="dot">UN</span><div><b>${fmtNum(una.n || 0)}</b><small>Unacademy lectures</small></div></div>
      </div>
    </section>

    <div class="stats-grid">
      <div class="stat-card"><div class="stat-ico">${icoSvg("layers")}</div><div><div class="stat-val" data-count="${totLec}">${fmtNum(totLec)}</div><div class="stat-lbl">playable lectures</div></div></div>
      <div class="stat-card"><div class="stat-ico">${icoSvg("clock")}</div><div><div class="stat-val" data-count="${Math.round(totHrs)}">${fmtNum(Math.round(totHrs))}</div><div class="stat-lbl">hours of learning</div></div></div>
      <div class="stat-card"><div class="stat-ico">${icoSvg("book")}</div><div><div class="stat-val" data-count="${totCourses}">${fmtNum(totCourses)}</div><div class="stat-lbl">courses &amp; batches</div></div></div>
      <div class="stat-card"><div class="stat-ico">${icoSvg("target")}</div><div><div class="stat-val" data-count="${totGoals}">${fmtNum(totGoals)}</div><div class="stat-lbl">exam goals &amp; tracks</div></div></div>
    </div>

    ${insightsHtml()}

    ${cont.length ? `
    <div class="section-head">
      <div><h2 class="section-title">${icoSvg("history")} Continue watching</h2><div class="section-sub">Pick up right where you left off — progress is saved automatically.</div></div>
      <div class="section-actions"><a class="text-link" href="#/continue">View all ${icoSvg("arrow-right", "ic-sm")}</a></div>
    </div>
    <div class="hscroll">${cont.map(resumeCard).join("")}</div>` : ""}

    <div class="section-head">
      <div><h2 class="section-title">${icoSvg("layers")} Three platforms, one library</h2><div class="section-sub">Every lecture playable in a single advanced player — no switching tabs, no logins.</div></div>
    </div>
    <div class="platforms">${platformCard("pw", pw)}${platformCard("una", una)}${platformCard("apna", apna)}</div>

    <div class="section-head">
      <div><h2 class="section-title">${icoSvg("target")} Explore by exam goal</h2><div class="section-sub">Pick a goal, browse its courses and start learning in two clicks.</div></div>
      <div class="section-actions">
        <div class="seg" id="goal-seg" role="tablist">
          <button data-goal-tab="pw" class="on"><span class="pdot" style="background:#ff8a3d"></span>PW goals</button>
          <button data-goal-tab="una"><span class="pdot" style="background:#1ad69a"></span>Unacademy goals</button>
          <button data-goal-tab="apna"><span class="pdot" style="background:#b18cff"></span>Apna goals</button>
        </div>
      </div>
    </div>
    <div class="goals-grid" id="goal-grid"></div>
    <div class="goals-more" id="goal-more"></div>

    ${favLecs.length ? `
    <div class="section-head">
      <div><h2 class="section-title">${icoSvg("star")} Favourite lectures</h2><div class="section-sub">${fmtNum(favLecs.length)} saved lecture${favLecs.length === 1 ? "" : "s"} ready when you are.</div></div>
      <div class="section-actions"><a class="text-link" href="#/favourites">All favourites ${icoSvg("arrow-right", "ic-sm")}</a></div>
    </div>
    <div class="rows">${favLecs.slice(0, 5).map(l => lectureRow(l)).join("")}</div>` : ""}
  </div>`;

  animateCounts($("#app"));
  const form = $("#hero-form");
  if (form) form.onsubmit = e => {
    e.preventDefault();
    const v = $("#hero-q").value.trim();
    if (v) location.hash = `#/search?q=${encodeURIComponent(v)}`; else $("#hero-q").focus();
  };

  let goalPlatform = "pw", goalShowAll = false;
  const goalData = { pw: goalsPw, una: goalsUna, apna: goalsApna };
  function paintGoals() {
    const rows = goalData[goalPlatform] || [];
    const grid = $("#goal-grid"), more = $("#goal-more");
    if (!grid) return;
    grid.innerHTML = (goalShowAll ? rows : rows.slice(0, 12)).map(goalCard).join("");
    $$("#goal-seg [data-goal-tab]").forEach(b => b.classList.toggle("on", b.dataset.goalTab === goalPlatform));
    more.innerHTML = rows.length > 12 ? `<button class="btn ghost sm" id="goal-toggle">${goalShowAll ? "Show fewer" : `Show all ${fmtNum(rows.length)} goals`} ${icoSvg("chevron-down", "ic-sm")}</button>` : "";
    const tg = $("#goal-toggle"); if (tg) tg.onclick = () => { goalShowAll = !goalShowAll; paintGoals(); };
  }
  $$("#goal-seg [data-goal-tab]").forEach(b => b.onclick = () => { goalPlatform = b.dataset.goalTab; goalShowAll = false; paintGoals(); });
  paintGoals();
}

/* ------------------------------------------------------------- BROWSE */
const browse = { platform: "", goal: "", teacher: "", subject: "", q: "", sort: "lectures", page: 1, view: store.get("sh_view", "grid") === "list" ? "list" : "grid" };
let onBrowseStateChange = null, browsePageGo = null;

function syncBrowseHash() {
  const q = new URLSearchParams();
  for (const k of ["platform", "goal", "teacher", "subject", "q"]) if (browse[k]) q.set(k, browse[k]);
  if (browse.sort && browse.sort !== "lectures") q.set("sort", browse.sort);
  const s = q.toString();
  history.replaceState(null, "", "#/browse" + (s ? "?" + s : ""));
}
let facetSeq = 0;
async function refreshFacets() {
  const seq = ++facetSeq;
  const p = browse.platform ? `platform=${encodeURIComponent(browse.platform)}` : "";
  const sep = x => (p ? p + "&" : "") + x;
  const [goals, teachers, subjects] = await Promise.all([
    api(`/api/goals?${p}`).catch(() => []),
    api(`/api/teachers?${sep("goal=" + encodeURIComponent(browse.goal))}`).catch(() => []),
    api(`/api/subjects?${sep(`goal=${encodeURIComponent(browse.goal)}&teacher=${encodeURIComponent(browse.teacher)}`)}`).catch(() => [])
  ]);
  if (seq !== facetSeq) return;  // a newer filter change superseded this response
  const setOpts = (sel, rows, firstLabel, curVal) => {
    if (!sel) return;
    sel.innerHTML = `<option value="">${firstLabel}</option>` + rows.map(r => {
      const v = r.name ?? r.goal ?? "";
      return `<option value="${esc(v)}">${esc(v)}</option>`;
    }).join("");
    if (curVal) sel.value = curVal;
  };
  setOpts($("#f-goal"), goals, "All goals", browse.goal);
  setOpts($("#f-teacher"), teachers, "All educators", browse.teacher);
  setOpts($("#f-subject"), subjects, "All subjects", browse.subject);
}

async function viewBrowse(params) {
  Object.assign(browse, { platform: params.platform || "", goal: params.goal || "", teacher: params.teacher || "",
    subject: params.subject || "", q: params.q || "", sort: params.sort || "lectures", page: 1 });
  $("#app").innerHTML = `<div class="view">
    <div class="page-head">
      <div>
        <div class="eyebrow">Course catalogue</div>
        <h1 class="page-title">Browse courses</h1>
        <p class="page-sub">Every PW batch, Unacademy course and Apna College batch, grouped course-wise. Filter by goal, educator and subject to find your next batch.</p>
      </div>
      <a class="btn ghost sm" href="#/search">${icoSvg("search")} Search lectures instead</a>
    </div>
    <div class="filter-panel">
      <div class="filters-row">
        <div class="seg" id="f-platform" role="group" aria-label="Platform">
          <button data-fplatform="" class="${browse.platform === "" ? "on" : ""}">All platforms</button>
          <button data-fplatform="pw" class="${browse.platform === "pw" ? "on" : ""}"><span class="pdot" style="background:#ff8a3d"></span>Physics Wallah</button>
          <button data-fplatform="una" class="${browse.platform === "una" ? "on" : ""}"><span class="pdot" style="background:#1ad69a"></span>Unacademy</button>
          <button data-fplatform="apna" class="${browse.platform === "apna" ? "on" : ""}"><span class="pdot" style="background:#b18cff"></span>Apna College</button>
        </div>
        <div class="select-wrap">${icoSvg("target")}<select id="f-goal" aria-label="Goal"><option value="">All goals</option></select></div>
        <div class="select-wrap">${icoSvg("user")}<select id="f-teacher" aria-label="Teacher"><option value="">All educators</option></select></div>
        <div class="select-wrap">${icoSvg("book")}<select id="f-subject" aria-label="Subject"><option value="">All subjects</option></select></div>
        <div class="select-wrap">${icoSvg("sliders")}<select id="f-sort" aria-label="Sort">
          <option value="lectures">Most lectures</option><option value="new">Newest first</option><option value="old">Oldest first</option>
          <option value="hours">Longest duration</option><option value="title">Title A–Z</option></select></div>
        <div class="input-wrap" style="flex:1;min-width:220px">${icoSvg("search")}<input id="f-q" type="search" placeholder="Search course or lecture title…" value="${esc(browse.q)}" autocomplete="off" spellcheck="false"></div>
      </div>
      <div class="active-filters hidden" id="active-filters"></div>
    </div>
    <div class="results-bar">
      <div class="results-count" id="res-count">Loading courses…</div>
      <div class="view-toggle" role="group" aria-label="Layout">
        <button data-view="grid" class="${browse.view === "grid" ? "on" : ""}" title="Grid view">${icoSvg("grid")}</button>
        <button data-view="list" class="${browse.view === "list" ? "on" : ""}" title="List view">${icoSvg("list")}</button>
      </div>
    </div>
    <div id="course-grid" class="grid${browse.view === "list" ? " list-view" : ""}">${skeletonCards(8)}</div>
    <div id="pager" class="pager"></div>
  </div>`;
  $("#f-sort").value = browse.sort;

  let reqSeq = 0;
  const syncControls = () => {
    $$("#f-platform [data-fplatform]").forEach(b => b.classList.toggle("on", b.dataset.fplatform === browse.platform));
    for (const [id, key] of [["#f-goal", "goal"], ["#f-teacher", "teacher"], ["#f-subject", "subject"], ["#f-sort", "sort"]]) {
      const el = $(id); if (el) el.value = browse[key];
    }
    const qi = $("#f-q"); if (qi && qi.value !== browse.q) qi.value = browse.q;
  };
  const renderActiveFilters = () => {
    const box = $("#active-filters"); if (!box) return;
    const items = [];
    const add = (key, label) => items.push(`<span class="af-chip">${esc(label)}<button data-act="rm-filter" data-key="${key}" title="Remove filter">${icoSvg("x", "ic-xs")}</button></span>`);
    if (browse.platform) add("platform", "Platform: " + (PLAT_NAMES[browse.platform] || browse.platform));
    if (browse.goal) add("goal", "Goal: " + browse.goal);
    if (browse.teacher) add("teacher", "Educator: " + browse.teacher);
    if (browse.subject) add("subject", "Subject: " + browse.subject);
    if (browse.q) add("q", `Search: “${browse.q}”`);
    if (browse.sort && browse.sort !== "lectures") add("sort", "Sort: " + ({ new: "Newest", old: "Oldest", hours: "Longest", title: "A–Z" }[browse.sort] || browse.sort));
    box.classList.toggle("hidden", !items.length);
    box.innerHTML = items.length ? `<span class="lbl">Active</span>${items.join("")}<button class="af-clear" data-act="clear-filters">Clear all</button>` : "";
  };
  async function applyChange(needFacets = true) {
    browse.page = 1;
    syncBrowseHash();
    syncControls();
    renderActiveFilters();
    await Promise.all([needFacets ? refreshFacets() : null, loadCourses()]);
  }
  const rerun = debounce(async () => {
    browse.page = 1;
    syncBrowseHash();
    renderActiveFilters();
    await loadCourses();
  }, 260);
  async function loadCourses() {
    const seq = ++reqSeq;
    const grid = $("#course-grid"); if (!grid) return;
    const q = new URLSearchParams({ page: browse.page, per: 24, sort: browse.sort });
    for (const k of ["platform", "goal", "teacher", "subject", "q"]) if (browse[k]) q.set(k, browse[k]);
    let r;
    try { r = await api(`/api/courses?${q}`); }
    catch (e) {
      if (seq === reqSeq) { grid.innerHTML = `<div style="grid-column:1/-1">${emptyState("alert", "Could not load courses", esc(e.message))}</div>`; $("#res-count").textContent = ""; }
      return;
    }
    if (seq !== reqSeq) return;
    const total = r.total, per = r.per, pages = Math.max(1, Math.ceil(total / per));
    browse.total = total;
    if (browse.page > pages) { browse.page = pages; return loadCourses(); }
    grid.classList.toggle("list-view", browse.view === "list");
    grid.innerHTML = r.items.length ? r.items.map(courseCard).join("") :
      `<div style="grid-column:1/-1">${emptyState("search", "No courses match these filters", "Try removing a filter or searching for a different keyword.", '<button class="btn ghost sm" data-act="clear-filters">Clear all filters</button>')}</div>`;
    const from = total ? (r.page - 1) * per + 1 : 0, to = Math.min(total, r.page * per);
    $("#res-count").innerHTML = total ? `Showing <b>${fmtNum(from)}–${fmtNum(to)}</b> of <b>${fmtNum(total)}</b> courses` : "No courses found";
    $("#pager").innerHTML = pagerHtml(r.page, pages, total);
    updateNavCounts();
  }

  $$("#f-platform [data-fplatform]").forEach(b => b.onclick = async () => {
    if (browse.platform === b.dataset.fplatform) return;
    browse.platform = b.dataset.fplatform; browse.goal = browse.teacher = browse.subject = "";
    await applyChange(true);
  });
  $("#f-goal").onchange = async e => { browse.goal = e.target.value; browse.teacher = browse.subject = ""; await applyChange(true); };
  $("#f-teacher").onchange = async e => { browse.teacher = e.target.value; browse.subject = ""; await applyChange(true); };
  $("#f-subject").onchange = e => { browse.subject = e.target.value; rerun(); };
  $("#f-sort").onchange = async e => { browse.sort = e.target.value; await applyChange(false); };
  $("#f-q").oninput = e => { browse.q = e.target.value.trim(); rerun(); };
  $$(".view-toggle [data-view]").forEach(b => b.onclick = () => {
    browse.view = b.dataset.view === "list" ? "list" : "grid";
    store.set("sh_view", browse.view);
    $$(".view-toggle [data-view]").forEach(x => x.classList.toggle("on", x.dataset.view === browse.view));
    $("#course-grid")?.classList.toggle("list-view", browse.view === "list");
  });

  onBrowseStateChange = async () => { await applyChange(true); };
  browsePageGo = async p => {
    const pages = Math.max(1, Math.ceil((browse.total || 0) / 24));
    browse.page = Math.min(pages, Math.max(1, p));
    syncBrowseHash(); await loadCourses(); window.scrollTo({ top: 0, behavior: "smooth" });
  };
  syncControls();
  renderActiveFilters();
  await Promise.all([refreshFacets(), loadCourses()]);
}

/* ------------------------------------------------------------- COURSE */
const courseSt = { platform: "", uid: "", q: "", sort: "date_asc", page: 1, total: 0, meta: null, subject: "", hideDone: false };

async function viewCourse(platform, uid) {
  Object.assign(courseSt, { platform, uid, q: "", sort: "date_asc", page: 1, total: 0, meta: null, subject: "", hideDone: false });
  $("#app").innerHTML = `<div class="loading"><span class="spinner"></span>Loading course…</div>`;
  let meta;
  try { meta = await api(`/api/course-meta?platform=${encodeURIComponent(platform)}&course_uid=${encodeURIComponent(uid)}`); }
  catch (e) {
    $("#app").innerHTML = `<div class="view">${emptyState("alert", "Course not found", esc(e.message), '<a class="btn ghost sm" href="#/browse">Browse courses</a>')}</div>`;
    return;
  }
  courseSt.meta = meta; courseSt.total = meta.lectures;
  const cp = courseProgress(meta);
  const fav = isFavC(platform, uid);
  const pclass = ["pw", "una", "apna"].includes(platform) ? platform : "pw";
  const pname = PLAT_FULL[platform] || platform;
  const types = (meta.link_types || []).map(t => t.name).join(" · ");
  const subjects = (meta.subjects || []).slice(0, 12);
  const dateRange = meta.start_date && meta.end_date && meta.start_date !== meta.end_date ? `${meta.start_date} → ${meta.end_date}` : (meta.start_date || "Self-paced");
  const resumeId = cp.last ? cp.last.id : meta.first_id;
  const playLabel = cp.last ? `Resume · ${fmtClock(cp.last.pos)}` : (cp.done > 0 ? "Continue course" : "Start course");
  const subj0 = meta.subject || meta.teacher || "";
  const teacherCount = (meta.teachers || []).length;

  $("#app").innerHTML = `<div class="view">
    <nav class="crumbs" aria-label="Breadcrumb">
      <a href="#/browse">${icoSvg("compass", "ic-sm")} Courses</a>${icoSvg("chevron-right", "ic-sm")}
      <a href="#/browse?platform=${encodeURIComponent(platform)}">${pname}</a>${icoSvg("chevron-right", "ic-sm")}
      <span class="cur">${esc(meta.course)}</span>
    </nav>
    <section class="course-hero ${pclass}">
      <div class="ch-poster" style="${posterVars(meta.course, platform)}">
        ${platChip(platform)}
        <span class="subject-ico">${icoSvg(subjectIcon(subj0))}</span>
        <span class="ch-type">${esc(types || "Lectures")}</span>
      </div>
      <div class="course-info">
        <div class="eyebrow">${esc(meta.goal || pname)} · ${esc(pname)}</div>
        <h1 class="course-title">${esc(meta.course)}</h1>
        <div class="course-meta">
          <span class="chip">${icoSvg("film")}<b>${fmtNum(meta.lectures)}</b> lectures</span>
          <span class="chip">${icoSvg("clock")}<b>${fmtDur((meta.hours || 0) * 3600)}</b> total</span>
          <span class="chip">${icoSvg("calendar")}${esc(dateRange)}</span>
          <span class="chip">${icoSvg("users")}<b>${fmtNum(teacherCount)}</b> educator${teacherCount === 1 ? "" : "s"}</span>
          <span class="chip">${icoSvg("zap")}${esc(types || "Lectures")}</span>
        </div>
        <div class="course-prog">
          <div class="cp-top"><span>Your progress</span><b>${cp.done ? `${fmtNum(cp.done)} completed · ${cp.pct.toFixed(1)}%` : (cp.inProgress ? `${fmtNum(cp.inProgress)} in progress` : "Not started yet")}</b></div>
          <div class="pbar"><i style="width:${Math.max(cp.pct, cp.done ? 2 : 0).toFixed(1)}%"></i></div>
        </div>
        <div class="course-actions">
          <button class="btn ${pclass} lg" data-act="watch" data-id="${resumeId}">${icoSvg("play", "ic fill")} ${esc(playLabel)}</button>
          <button class="icon-act ${fav ? "on" : ""}" data-fav-course="${esc(platform)}|${esc(uid)}" data-act="fav-course" data-platform="${esc(platform)}" data-uid="${esc(uid)}">${icoSvg("star")}<span class="fav-label">${fav ? "Favourited" : "Favourite"}</span></button>
          ${meta.first_id && cp.last ? `<button class="icon-act" data-act="watch" data-id="${meta.first_id}">${icoSvg("list")} From lecture 1</button>` : ""}
        </div>
      </div>
    </section>
    <div class="list-panel">
      <div class="list-toolbar">
        <div class="input-wrap" style="flex:1;min-width:220px;max-width:420px">${icoSvg("search")}<input id="cq" type="search" placeholder="Search lectures in this course…" autocomplete="off" spellcheck="false"></div>
        <div class="select-wrap plain"><select id="csort" aria-label="Sort lectures">
          <option value="date_asc">Course order (oldest first)</option><option value="date_desc">Newest first</option>
          <option value="title">Title A–Z</option><option value="duration_desc">Longest first</option><option value="duration_asc">Shortest first</option></select></div>
        <label class="toggle-check"><input type="checkbox" id="hide-done"><span class="tk"></span>Hide completed</label>
        <span class="count" id="c-count">Loading lectures…</span>
      </div>
      ${subjects.length > 1 ? `<div class="pills" id="c-pills">
        <button class="pill on" data-csub="">All subjects <span style="opacity:.55">${fmtNum(meta.lectures)}</span></button>
        ${subjects.map(s => `<button class="pill" data-csub="${esc(s.name)}" title="${esc(s.name)}">${esc(trunc(s.name, 30))} <span style="opacity:.55">${fmtNum(s.count)}</span></button>`).join("")}
      </div>` : ""}
      <div id="course-rows" class="rows"><div class="loading"><span class="spinner"></span>Loading lectures…</div></div>
      <div id="load-more-wrap" class="load-more-wrap"></div>
    </div>
  </div>`;
  $("#csort").value = courseSt.sort;

  let cSeq = 0;
  async function loadCourseLectures(append) {
    const seq = ++cSeq;
    const box = $("#course-rows"); if (!box) return;
    const q = new URLSearchParams({ platform: courseSt.platform, course_uid: courseSt.uid, per: 50, page: courseSt.page, sort: courseSt.sort });
    if (courseSt.q) q.set("q", courseSt.q);
    if (courseSt.subject) q.set("subject", courseSt.subject);
    let r;
    try { r = await api(`/api/lectures?${q}`); }
    catch (e) { if (seq === cSeq) box.innerHTML = emptyState("alert", "Could not load lectures", esc(e.message)); return; }
    if (seq !== cSeq) return;
    courseSt.total = r.total;
    let items = r.items;
    if (courseSt.hideDone) items = items.filter(l => pctOf(l.id) < 92);
    const start = (courseSt.page - 1) * r.per;
    const html = items.map((l, i) => lectureRow(l, courseSt.sort.startsWith("date") ? start + i + 1 : null)).join("");
    if (append) box.insertAdjacentHTML("beforeend", html);
    else box.innerHTML = html || emptyState("search", courseSt.hideDone ? "No unwatched lectures in this batch" : "No lectures found",
      courseSt.hideDone ? "Load more lectures or turn off “Hide completed”." : "Try a different search term or subject filter.");
    $("#c-count").textContent = `${fmtNum(r.total)} lecture${r.total === 1 ? "" : "s"}${courseSt.subject ? " · " + trunc(courseSt.subject, 28) : ""}`;
    const remaining = Math.max(0, r.total - courseSt.page * r.per);
    $("#load-more-wrap").innerHTML = remaining > 0
      ? `<button class="btn ghost" id="load-more">${icoSvg("chevron-down")} Load more lectures <span class="mut">· ${fmtNum(remaining)} remaining</span></button>`
      : (r.total > 0 ? `<div class="rows-end">You've reached the end · ${fmtNum(r.total)} lectures</div>` : "");
    const lm = $("#load-more");
    if (lm) lm.onclick = () => { courseSt.page++; lm.disabled = true; lm.innerHTML = `<span class="spinner"></span> Loading…`; loadCourseLectures(true); };
  }
  await loadCourseLectures(false);

  $("#cq").oninput = debounce(e => { courseSt.q = e.target.value.trim(); courseSt.page = 1; loadCourseLectures(false); }, 280);
  $("#csort").onchange = e => { courseSt.sort = e.target.value; courseSt.page = 1; loadCourseLectures(false); };
  $("#hide-done").onchange = e => { courseSt.hideDone = e.target.checked; courseSt.page = 1; loadCourseLectures(false); };
  $$("#c-pills .pill").forEach(p => p.onclick = () => {
    courseSt.subject = p.dataset.csub || ""; courseSt.page = 1;
    $$("#c-pills .pill").forEach(x => x.classList.toggle("on", x === p));
    loadCourseLectures(false);
  });
}

/* ------------------------------------------------------------- SEARCH */
const SEARCH_SUGG = ["Thermodynamics", "Organic Chemistry", "Human Physiology", "Electrostatics", "Indian Polity", "Data Structures", "Calculus", "Current Affairs"];

async function viewSearch(q0) {
  $("#app").innerHTML = `<div class="view">
    <section class="search-hero">
      <div class="eyebrow">Search the library</div>
      <h1 class="page-title">Find your next lecture</h1>
      <p class="page-sub">Search across 22.9 lakh lecture titles, courses, teachers and subjects from PW, Unacademy &amp; Apna College — press <kbd>/</kbd> anywhere to jump to the search bar.</p>
      <div class="search-big">
        <div class="input-wrap">${icoSvg("search")}<input id="sq" type="search" placeholder="Try “Thermodynamics”, “Organic Chemistry”, a teacher's name…" value="${esc(q0)}" autocomplete="off" spellcheck="false" aria-label="Search lectures"></div>
        <div class="select-wrap plain"><select id="sp" aria-label="Platform"><option value="">All platforms</option><option value="pw">PW</option><option value="una">Unacademy</option><option value="apna">Apna College</option></select></div>
        <div class="select-wrap plain"><select id="stype" aria-label="Lecture type"><option value="">All types</option><option>HLS</option><option>YouTube</option><option>WebM</option></select></div>
        <button class="btn" id="sbtn">${icoSvg("search")} Search</button>
      </div>
      <div class="search-chips"><span>Popular:</span>${SEARCH_SUGG.map(s => `<button type="button" data-act="search-suggest" data-q="${esc(s)}">${esc(s)}</button>`).join("")}</div>
    </section>
    <div id="smeta"></div>
    <div id="srows" class="rows"></div>
    <div id="spager" class="pager"></div>
  </div>`;
  if (q0) { const g = $("#global-q"); if (g) g.value = q0; }
  let page = 1, sSeq = 0;
  const idle = () => {
    const g = $("#global-q"); if (g) g.value = "";
    $("#smeta").innerHTML = ""; $("#spager").innerHTML = "";
    $("#srows").innerHTML = emptyState("search", "Start typing to search", "Look across 22.9 lakh PW, Unacademy &amp; Apna College lectures by title, course, teacher or subject — or pick a popular topic above.");
  };
  const run = async () => {
    const q = $("#sq").value.trim();
    if (!q) { idle(); return; }
    const seq = ++sSeq;
    const qs = new URLSearchParams({ q, page, per: 30 });
    if ($("#sp").value) qs.set("platform", $("#sp").value);
    if ($("#stype").value) qs.set("link_type", $("#stype").value);
    $("#smeta").innerHTML = `<span class="spinner" style="vertical-align:-2px"></span> Searching for “${esc(q)}”…`;
    let r;
    try { r = await api(`/api/search?${qs}`); }
    catch (e) { if (seq === sSeq) { $("#smeta").innerHTML = ""; $("#srows").innerHTML = emptyState("alert", "Search failed", esc(e.message)); } return; }
    if (seq !== sSeq) return;
    const pages = Math.max(1, Math.ceil(r.total / r.per));
    if (page > pages) { page = pages; return run(); }
    $("#smeta").innerHTML = r.total ? `Found <b>${fmtNum(r.total)}</b> lecture${r.total === 1 ? "" : "s"} for “<b>${esc(q)}</b>”` : `No results for “${esc(q)}”`;
    $("#srows").innerHTML = r.items.length ? r.items.map(l => lectureRow(l)).join("") :
      emptyState("search", "No matches found", "Try fewer or shorter words, or remove the platform / type filter.");
    const parts = [];
    if (pages > 1) {
      parts.push(`<button class="btn-page" id="sprev" ${page <= 1 ? "disabled" : ""}>${icoSvg("arrow-left", "ic-sm")} Prev</button>`);
      for (const p of pagesList(page, pages)) parts.push(p === "…" ? `<span class="pg dots">…</span>` : `<button class="pg ${p === page ? "on" : ""}" data-sp="${p}">${p}</button>`);
      parts.push(`<button class="btn-page" id="snext" ${page >= pages ? "disabled" : ""}>Next ${icoSvg("arrow-right", "ic-sm")}</button><span class="pg-info">Page ${fmtNum(page)} of ${fmtNum(pages)}</span>`);
    }
    $("#spager").innerHTML = parts.join("");
    const pv = $("#sprev"), nx = $("#snext");
    if (pv) pv.onclick = () => { page--; run(); window.scrollTo({ top: 0, behavior: "smooth" }); };
    if (nx) nx.onclick = () => { page++; run(); window.scrollTo({ top: 0, behavior: "smooth" }); };
    $$("#spager [data-sp]").forEach(b => b.onclick = () => { page = +b.dataset.sp; run(); window.scrollTo({ top: 0, behavior: "smooth" }); });
  };
  $("#sbtn").onclick = () => { page = 1; run(); };
  $("#sq").onkeydown = e => { if (e.key === "Enter") { page = 1; run(); } };
  $("#sq").oninput = debounce(() => { page = 1; run(); }, 450);
  $("#sp").onchange = () => { if ($("#sq").value.trim()) { page = 1; run(); } };
  $("#stype").onchange = () => { if ($("#sq").value.trim()) { page = 1; run(); } };
  if (q0) await run(); else idle();
}

/* ------------------------------------------------------------- PLAYER */
let pl = null; // active player state
let ytApiPromise = null;
function loadYTApi() {
  if (window.YT && YT.Player) return Promise.resolve();
  if (ytApiPromise) return ytApiPromise;
  ytApiPromise = new Promise(res => {
    window.onYouTubeIframeAPIReady = res;
    const s = document.createElement("script"); s.src = "https://www.youtube.com/iframe_api"; document.head.appendChild(s);
    setTimeout(res, 6000);
  });
  return ytApiPromise;
}
function saveProgress(force) {
  if (!pl || !pl.lec) return;
  const t = pl.time(), d = pl.dur();
  if (!t || !d) return;
  const now = Date.now();
  if (!force && now - (pl.lastSave || 0) < 5000) return;
  pl.lastSave = now;
  const all = store.get(PROG, {});
  const prev = all[pl.lec.id];
  if (prev && t > (prev.pos || 0) && t - (prev.pos || 0) < 90) trackWatch(t - prev.pos);
  all[pl.lec.id] = progRecord(pl.lec, t, d);
  store.set(PROG, all);
  updateNavCounts();
}
function markComplete() {
  if (!pl?.lec) return;
  const d = pl.dur() || pl.lec.duration_sec || 0;
  const all = store.get(PROG, {});
  all[pl.lec.id] = progRecord(pl.lec, d, d);
  store.set(PROG, all);
  updateNavCounts();
}

/* ---------------------------------------------------------------- Unacademy synced whiteboard engine */
const WB_PLUGIN_NAMES = ["dcn", "cw", "pl", "ch"];
const wbIsUrl = u => typeof u === "string" && /^https?:\/\//i.test(u);

function wbParseLesson(data) {
  const events = (data.events || []).map((x, i) => ({ t: (Number(x[0]) || 0) / 1000, seq: i, plugin: WB_PLUGIN_NAMES[x[1]] || "", data: x[2] || {} }));
  const slideChanges = [], polls = [], openPollMap = new Map();
  const allSlides = [{ url: "", bc: "#202022", sid: "init" }];
  let hasDrawOrSlide = false, scIdx = 0;
  const pushSlide = (d, e) => {
    const idx = typeof d.i === "number" && d.i >= 0 ? d.i : allSlides.length;
    while (allSlides.length < idx) allSlides.push({ url: "", bc: "#202022", sid: `ph_${allSlides.length}` });
    allSlides.splice(idx, 0, { url: wbIsUrl(d.u) ? d.u : "", bc: d.bc || "#202022", sid: d.uid || `s_${e.seq}` });
  };
  for (const e of events) {
    if (e.plugin === "dcn") {
      const d = e.data;
      if (d.e === "as") { hasDrawOrSlide = true; pushSlide(d, e); }
      else if (d.e === "sc") {
        hasDrawOrSlide = true;
        if (d.s && typeof d.s === "object" && d.s.e === "as") pushSlide(d.s, e);
        else if (typeof d.s === "number") {
          const sl = allSlides[d.s] || { url: "", bc: "#202022", sid: `idx_${d.s}` };
          slideChanges.push({ t: e.t, idx: d.s, sid: sl.sid, url: sl.url, order: scIdx++ });
        }
      }
    } else if (e.plugin === "cw") {
      const et = e.data?.data?.e;
      if (et === "d" || et === "m" || et === "u") hasDrawOrSlide = true;
    } else if (e.plugin === "pl") {
      const d = e.data, inner = d.data || {};
      if (d.e === "opl" && inner.id) {
        const pObj = { id: inner.id, tStart: e.t, tEnd: e.t + (Number(inner.t) || 60) + 12, timerSec: Number(inner.t) || 0, correct: inner.a || "", options: Array.isArray(inner.data) ? inner.data : [], closed: false, results: null };
        openPollMap.set(inner.id, pObj); polls.push(pObj);
      } else if (d.e === "cpl" && inner.id) {
        const existing = openPollMap.get(inner.id);
        if (existing) { existing.closed = true; existing.tClosed = e.t; existing.tEnd = e.t + 18; existing.results = Array.isArray(inner.data) ? inner.data : []; }
      }
    }
  }
  return { events, hasDrawOrSlide, slideChanges, polls, allSlides };
}

function wbColorLum(val) {
  if (typeof val !== "string") return 1;
  const m = val.trim().match(/^#?([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (!m) return 1;
  let h = m[1];
  if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
  const r = parseInt(h.slice(0, 2), 16) / 255, g = parseInt(h.slice(2, 4), 16) / 255, b = parseInt(h.slice(4, 6), 16) / 255;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function wbEmptyState() {
  return {
    slides: [{ url: "", bc: "#FFFFFF", bcExplicit: false, sid: "init", objects: [], erasedIds: new Set() }],
    curSlideIdx: 0, color: "#EAEAEA", mode: "marker", penSize: 1, eraserSize: 5,
    zoom: 1, panX: 0, panY: 0, activeStroke: null, pointer: null, pointerT: -1,
    objIndex: new Map(), tfSelectedIds: [], dirty: 0
  };
}

function wbApplyEvent(st, ev) {
  const p = ev.plugin, d = ev.data;
  if (p === "dcn") {
    switch (d.e) {
      case "as": {
        const idx = typeof d.i === "number" && d.i >= 0 ? d.i : st.slides.length;
        while (st.slides.length < idx) st.slides.push({ url: "", bc: "#202022", bcExplicit: false, sid: `ph_${st.slides.length}`, objects: [], erasedIds: new Set() });
        st.slides.splice(idx, 0, { url: wbIsUrl(d.u) ? d.u : "", bc: d.bc || "#202022", bcExplicit: Boolean(d.bc), sid: d.uid || `s_${ev.seq}`, objects: [], erasedIds: new Set() });
        st.dirty++;
        break;
      }
      case "sc":
        if (d.s && typeof d.s === "object" && d.s.e === "as") wbApplyEvent(st, { ...ev, data: d.s });
        else if (typeof d.s === "number") {
          while (st.slides.length <= d.s) st.slides.push({ url: "", bc: "#202022", bcExplicit: false, sid: `ph_${st.slides.length}`, objects: [], erasedIds: new Set() });
          st.curSlideIdx = Math.max(0, d.s);
          st.activeStroke = null;
          st.dirty++;
        }
        break;
      case "sbc":
        if (st.slides[st.curSlideIdx] && (d.c || d.bc)) {
          st.slides[st.curSlideIdx].bc = d.c || d.bc;
          st.slides[st.curSlideIdx].bcExplicit = true;
          st.dirty++;
        }
        break;
      case "ea":
        if (st.slides[st.curSlideIdx]) { st.slides[st.curSlideIdx].objects = []; st.slides[st.curSlideIdx].erasedIds.clear(); }
        st.activeStroke = null; st.dirty++; break;
      case "cc":
        if (typeof d.c === "string") {
          st.color = d.c;
          const curSl = st.slides[st.curSlideIdx];
          if (curSl && !curSl.bcExplicit && !curSl.url && !curSl.objects.length) {
            curSl.bc = wbColorLum(st.color) < 0.45 ? "#FFFFFF" : "#202022";
            st.dirty++;
          }
        }
        break;
      case "mc": if (typeof d.m === "string") st.mode = d.m; break;
      case "pstc": if (typeof d.s === "number") st.penSize = d.s; break;
      case "estc": if (typeof d.s === "number") st.eraserSize = d.s; break;
    }
  } else if (p === "cw") {
    const dd = d?.data;
    if (!dd || typeof dd !== "object") return;
    const slideIdx = typeof d.id === "number" && d.id >= 0 ? d.id : st.curSlideIdx;
    while (st.slides.length <= slideIdx) st.slides.push({ url: "", bc: "#202022", sid: `ph_${st.slides.length}`, objects: [], erasedIds: new Set() });
    const sl = st.slides[slideIdx];
    switch (dd.e) {
      case "d": {
        const pt = dd.p;
        if (!pt || typeof pt.x !== "number" || typeof pt.y !== "number") return;
        st.activeStroke = { oid: pt.oid || `o_${ev.seq}`, mode: st.mode, color: st.color, size: st.mode === "eraser" ? st.eraserSize : st.penSize, pts: [{ x: pt.x, y: pt.y }], dx: 0, dy: 0 };
        break;
      }
      case "m": {
        const pt = dd.p;
        if (st.activeStroke && pt && typeof pt.x === "number" && typeof pt.y === "number" && pt.shouldDraw !== false) st.activeStroke.pts.push({ x: pt.x, y: pt.y });
        break;
      }
      case "u": {
        if (st.activeStroke) {
          const pt = dd.p;
          if (pt && typeof pt.x === "number" && typeof pt.y === "number") st.activeStroke.pts.push({ x: pt.x, y: pt.y });
          const obj = st.activeStroke;
          st.activeStroke = null;
          if (obj.mode !== "selection") { sl.objects.push(obj); st.objIndex.set(obj.oid, { slide: sl, obj }); }
          st.dirty++;
        }
        for (const key of ["oids", "eids", "peids"]) {
          const arr = dd[key];
          if (Array.isArray(arr) && arr.length) {
            for (const oid of arr) { sl.erasedIds.add(oid); const ref = st.objIndex.get(oid); if (ref) ref.slide.erasedIds.add(oid); }
            st.dirty++;
          }
        }
        break;
      }
      case "p": if (dd.p && typeof dd.p.x === "number" && typeof dd.p.y === "number") { st.pointer = { x: dd.p.x, y: dd.p.y }; st.pointerT = ev.t; } break;
      case "zm": { const v = Number(dd.v); if (Number.isFinite(v) && v >= 0.5 && v <= 6) { st.zoom = v; if (v === 1) { st.panX = 0; st.panY = 0; } st.dirty++; } break; }
      case "pn": if (dd.v && typeof dd.v.x === "number" && typeof dd.v.y === "number") { st.panX = dd.v.x; st.panY = dd.v.y; st.dirty++; } break;
      case "dlos": if (Array.isArray(dd.ids)) { for (const oid of dd.ids) { sl.erasedIds.add(oid); const ref = st.objIndex.get(oid); if (ref) ref.slide.erasedIds.add(oid); } st.dirty++; } break;
      case "un":
        for (let k = sl.objects.length - 1; k >= 0; k--) {
          if (!sl.erasedIds.has(sl.objects[k].oid)) { sl.erasedIds.add(sl.objects[k].oid); break; }
        }
        st.dirty++;
        break;
      case "tf":
        if (dd.t === "s" && Array.isArray(dd.data?.ids)) st.tfSelectedIds = dd.data.ids;
        else if (dd.t === "ts" && dd.data && (typeof dd.data.dx === "number" || typeof dd.data.dy === "number")) {
          const dx = Number(dd.data.dx) || 0, dy = Number(dd.data.dy) || 0;
          for (const oid of st.tfSelectedIds) { const ref = st.objIndex.get(oid); if (ref) { ref.obj.dx = (ref.obj.dx || 0) + dx; ref.obj.dy = (ref.obj.dy || 0) + dy; } }
          st.dirty++;
        } else if (dd.t === "e") st.tfSelectedIds = [];
        break;
    }
  }
}

function wbContentRect(w, h) {
  const ratio = 16 / 9;
  let cw = w, ch = w / ratio;
  if (ch > h) { ch = h; cw = h * ratio; }
  return { x: (w - cw) / 2, y: (h - ch) / 2, w: cw, h: ch };
}

function createWhiteboard({ lec, stage, video, seekTo, flash, saveMode, onReady }) {
  const q = s => stage.querySelector(s);
  const wbStage = q("#wb-stage"), cBase = q("#wb-base"), cAnno = q("#wb-anno"), cLaser = q("#wb-laser");
  const bar = q("#wb-bar"), countEl = q("#wb-count"), btnPrev = q("#wb-prev"), btnNext = q("#wb-next");
  const pollEl = q("#wb-poll"), loadPill = q("#wb-loading");
  if (!wbStage || !cBase || !cAnno || !cLaser || !bar || !video) return null;
  const ctxB = cBase.getContext("2d"), ctxA = cAnno.getContext("2d"), ctxL = cLaser.getContext("2d");

  let W = 0, H = 0, DPR = 1;
  let events = [], slideChanges = [], polls = [], allSlides = [];
  let st = null, lastIdx = -1, lastKey = "", lastSlideIdx = -1, lastCountTxt = "";
  let active = false, loaded = false, destroyed = false, mode = "slides";
  let rafId = 0, loadAbort = null, slideCb = null;
  let camPos = { fx: 1, fy: 0 };
  let suppressClickUntil = 0;
  const slideImgs = new Map();
  let pollKey = "";

  /* ---- slide images (CORS-clean JPEGs) ---- */
  function slideImg(url) {
    if (!url) return null;
    let e = slideImgs.get(url);
    if (e) return e;
    if (slideImgs.size > 64) {
      const keep = new Set();
      if (st) for (let k = 0; k <= 3; k++) { const s = st.slides[st.curSlideIdx + k]; if (s?.url) keep.add(s.url); }
      for (const k of slideImgs.keys()) {
        if (slideImgs.size <= 48) break;
        if (!keep.has(k)) slideImgs.delete(k);
      }
    }
    e = { status: "loading", img: null };
    slideImgs.set(url, e);
    const img = new Image();
    img.crossOrigin = "anonymous"; img.referrerPolicy = "no-referrer"; img.decoding = "async";
    img.onload = () => { e.status = "loaded"; e.img = img; if (!destroyed && active && mode !== "cam") drawScene(video.currentTime || 0, true); };
    img.onerror = () => { e.status = "error"; if (!destroyed && active && mode !== "cam") drawScene(video.currentTime || 0, true); };
    img.src = url;
    return e;
  }
  function preloadAround(s) {
    for (let k = 1; k <= 2; k++) {
      const nx = s.slides[s.curSlideIdx + k];
      if (nx?.url) slideImg(nx.url);
    }
  }

  /* ---- replay ---- */
  function advanceTo(t) {
    if (!events.length) return null;
    let lo = 0, hi = events.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (events[mid].t <= t) lo = mid + 1; else hi = mid; }
    const target = lo - 1;
    if (!st || target < lastIdx) { st = wbEmptyState(); lastIdx = -1; lastKey = ""; }
    for (let i = lastIdx + 1; i <= target; i++) wbApplyEvent(st, events[i]);
    lastIdx = target;
    return st;
  }

  /* ---- canvas drawing ---- */
  function applyViewport(ctx, s, r) {
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    ctx.translate(r.x, r.y);
    if (s.zoom && Math.abs(s.zoom - 1) > 1e-3) {
      ctx.translate(r.w / 2, r.h / 2);
      ctx.scale(s.zoom, s.zoom);
      ctx.translate((s.panX - 0.5) * r.w, (s.panY - 0.5) * r.h);
      ctx.translate(-r.w / 2, -r.h / 2);
    }
  }
  function strokeWidthPx(obj, w) {
    const base = Math.max(1.5, w / 520);
    const sz = Number(obj.size) || 1;
    if (obj.mode === "highlighter") return Math.max(8, sz * base * 7);
    if (obj.mode === "eraser") return Math.max(14, sz * base * 2.5);
    return Math.max(1.4, sz * base * 1.45);
  }
  function drawObject(ctx, obj, r) {
    const pts = obj.pts;
    if (!pts || !pts.length) return;
    const w = r.w, h = r.h;
    const dx = (obj.dx || 0) * w, dy = (obj.dy || 0) * h;
    ctx.save();
    ctx.lineCap = "round"; ctx.lineJoin = "round";
    const isHl = obj.mode === "highlighter", isEraser = obj.mode === "eraser";
    ctx.strokeStyle = isEraser ? "#000000" : (obj.color || "#EAEAEA");
    ctx.fillStyle = ctx.strokeStyle;
    ctx.lineWidth = strokeWidthPx(obj, w);
    ctx.globalCompositeOperation = isEraser ? "destination-out" : "source-over";
    ctx.globalAlpha = isHl ? 0.34 : 1;
    const x0 = pts[0].x * w + dx, y0 = pts[0].y * h + dy;
    const xN = pts[pts.length - 1].x * w + dx, yN = pts[pts.length - 1].y * h + dy;
    if (obj.mode === "line") {
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(xN, yN); ctx.stroke();
    } else if (obj.mode === "arrow") {
      ctx.beginPath(); ctx.moveTo(x0, y0); ctx.lineTo(xN, yN); ctx.stroke();
      const ang = Math.atan2(yN - y0, xN - x0), head = Math.max(10, ctx.lineWidth * 4);
      ctx.beginPath();
      ctx.moveTo(xN, yN); ctx.lineTo(xN - head * Math.cos(ang - 0.45), yN - head * Math.sin(ang - 0.45));
      ctx.moveTo(xN, yN); ctx.lineTo(xN - head * Math.cos(ang + 0.45), yN - head * Math.sin(ang + 0.45));
      ctx.stroke();
    } else if (obj.mode === "rectangle") {
      ctx.strokeRect(x0, y0, xN - x0, yN - y0);
    } else if (obj.mode === "circle") {
      ctx.beginPath();
      ctx.ellipse((x0 + xN) * 0.5, (y0 + yN) * 0.5, Math.max(1, Math.abs(xN - x0) * 0.5), Math.max(1, Math.abs(yN - y0) * 0.5), 0, 0, Math.PI * 2);
      ctx.stroke();
    } else if (pts.length === 1) {
      ctx.beginPath(); ctx.arc(x0, y0, ctx.lineWidth * 0.55, 0, Math.PI * 2); ctx.fill();
    } else {
      ctx.beginPath(); ctx.moveTo(x0, y0);
      for (let i = 1; i < pts.length - 1; i++) {
        ctx.quadraticCurveTo(pts[i].x * w + dx, pts[i].y * h + dy, (pts[i].x + pts[i + 1].x) * 0.5 * w + dx, (pts[i].y + pts[i + 1].y) * 0.5 * h + dy);
      }
      ctx.lineTo(xN, yN); ctx.stroke();
    }
    ctx.restore();
  }
  function drawImageContained(ctx, src, w, h) {
    const sw = src.naturalWidth || src.width, sh = src.naturalHeight || src.height;
    if (!sw || !sh) return;
    const k = Math.min(w / sw, h / sh), dw = sw * k, dh = sh * k;
    ctx.drawImage(src, (w - dw) * 0.5, (h - dh) * 0.5, dw, dh);
  }

  function paintPoll(targetSec) {
    if (!pollEl) return;
    let activePoll = null;
    for (let i = polls.length - 1; i >= 0; i--) {
      const p = polls[i];
      if (targetSec >= p.tStart && targetSec <= p.tEnd) { activePoll = p; break; }
    }
    if (!activePoll) {
      if (pollKey !== "") { pollKey = ""; pollEl.classList.add("hidden"); pollEl.innerHTML = ""; }
      return;
    }
    const showResults = activePoll.closed && targetSec >= (activePoll.tClosed ?? activePoll.tEnd);
    const timer = showResults ? (activePoll.correct ? `Ans: ${activePoll.correct}` : "Closed") : `${Math.max(0, Math.ceil((activePoll.tStart + activePoll.timerSec) - targetSec))}s`;
    const key = `${activePoll.id}|${showResults ? 1 : 0}|${timer}`;
    if (key === pollKey) return;
    pollKey = key;
    const opts = (showResults && activePoll.results ? activePoll.results : activePoll.options) || [];
    pollEl.innerHTML = `<div class="wb-poll-head"><span class="wb-poll-title">${showResults ? "Poll results" : "Live poll"}</span><span class="wb-poll-timer">${esc(timer)}</span></div>
      ${opts.map(o => {
        const pct = showResults ? Math.max(0, Math.min(100, Number(o.percentage) || 0)) : 0;
        const ok = showResults && (o.isCorrect || (o.answer != null && o.answer === activePoll.correct));
        return `<div class="wb-poll-opt${ok ? " correct" : ""}">${showResults ? `<i style="width:${pct}%"></i>` : ""}<span>${esc(o.answer ?? "")}</span>${showResults ? `<b>${pct}% (${esc(o.count ?? 0)})</b>` : ""}</div>`;
      }).join("")}`;
    pollEl.classList.remove("hidden");
  }

  function drawScene(targetSec, force) {
    if (!active || destroyed || mode === "cam") return;
    if (!W || !H) return;
    const s = advanceTo(targetSec);
    if (!s) return;
    const sl = s.slides[s.curSlideIdx] || s.slides[0];
    const key = [s.curSlideIdx, sl?.url || "", sl?.bc || "", s.dirty, s.zoom, s.panX, s.panY, s.activeStroke ? `${s.activeStroke.oid}:${s.activeStroke.pts.length}` : "", W, H, DPR].join("|");
    const r = wbContentRect(W, H);
    const total = Math.max(0, s.slides.length - 1);
    const cntTxt = total > 0 ? `${s.curSlideIdx} / ${total}` : "– / –";
    if (cntTxt !== lastCountTxt) { lastCountTxt = cntTxt; if (countEl) countEl.textContent = cntTxt; }

    if (force || key !== lastKey) {
      lastKey = key;
      /* base layer: letterbox + slide image */
      ctxB.setTransform(1, 0, 0, 1, 0, 0);
      ctxB.clearRect(0, 0, cBase.width, cBase.height);
      ctxB.setTransform(DPR, 0, 0, DPR, 0, 0);
      ctxB.fillStyle = "#070a11"; ctxB.fillRect(0, 0, W, H);
      ctxB.fillStyle = sl?.bc || "#12151d"; ctxB.fillRect(r.x, r.y, r.w, r.h);
      const entry = sl?.url ? slideImg(sl.url) : null;
      if (entry?.status === "loaded" && entry.img) {
        ctxB.save(); ctxB.beginPath(); ctxB.rect(r.x, r.y, r.w, r.h); ctxB.clip();
        applyViewport(ctxB, s, r); drawImageContained(ctxB, entry.img, r.w, r.h);
        ctxB.restore();
      } else if (sl?.url) {
        ctxB.setTransform(DPR, 0, 0, DPR, 0, 0);
        ctxB.fillStyle = "rgba(255,255,255,.45)";
        ctxB.font = `600 ${Math.max(11, Math.round(W / 62))}px Inter, system-ui, sans-serif`;
        ctxB.textAlign = "center"; ctxB.textBaseline = "middle";
        ctxB.fillText(entry?.status === "error" ? "Slide image unavailable — see the PDF tab" : "Loading slide…", W / 2, H / 2);
      }
      /* annotation layer (pen, highlighter, shapes, eraser, live stroke) */
      ctxA.setTransform(1, 0, 0, 1, 0, 0);
      ctxA.clearRect(0, 0, cAnno.width, cAnno.height);
      ctxA.save(); ctxA.beginPath(); ctxA.rect(r.x, r.y, r.w, r.h); ctxA.clip();
      applyViewport(ctxA, s, r);
      const objs = sl?.objects || [], erased = sl?.erasedIds || new Set();
      for (let i = 0; i < objs.length; i++) { const o = objs[i]; if (!erased.has(o.oid)) drawObject(ctxA, o, r); }
      if (s.activeStroke && s.activeStroke.mode !== "selection" && s.activeStroke.mode !== "eraser") drawObject(ctxA, s.activeStroke, r);
      ctxA.restore();

      if (s.curSlideIdx !== lastSlideIdx) {
        lastSlideIdx = s.curSlideIdx;
        if (btnPrev) btnPrev.disabled = btnNext.disabled = !slideChanges.length;
        preloadAround(s);
        if (slideCb) { try { slideCb(s.curSlideIdx, sl); } catch {} }
      }
    }

    /* laser pointer layer */
    ctxL.setTransform(1, 0, 0, 1, 0, 0);
    ctxL.clearRect(0, 0, cLaser.width, cLaser.height);
    if (s.pointer && s.pointerT >= 0 && targetSec - s.pointerT >= -0.2 && targetSec - s.pointerT < 2.0) {
      const alpha = Math.max(0, 1 - Math.max(0, targetSec - s.pointerT) / 2.0);
      ctxL.save(); ctxL.beginPath(); ctxL.rect(r.x, r.y, r.w, r.h); ctxL.clip();
      applyViewport(ctxL, s, r);
      const px = s.pointer.x * r.w, py = s.pointer.y * r.h;
      ctxL.globalAlpha = alpha * 0.32; ctxL.fillStyle = "#ef4444";
      ctxL.beginPath(); ctxL.arc(px, py, 15, 0, Math.PI * 2); ctxL.fill();
      ctxL.globalAlpha = alpha; ctxL.fillStyle = "#ff2d55";
      ctxL.beginPath(); ctxL.arc(px, py, 5.5, 0, Math.PI * 2); ctxL.fill();
      ctxL.restore();
    }
    paintPoll(targetSec);
  }

  /* ---- layout modes + floating cam ---- */
  function resize() {
    if (!active || destroyed) return false;
    const rect = wbStage.getBoundingClientRect();
    const w = Math.max(1, Math.round(rect.width)), h = Math.max(1, Math.round(rect.height));
    const nd = Math.min(2, window.devicePixelRatio || 1);
    if (rect.width < 2 || rect.height < 2) return false;
    if (w === W && h === H && nd === DPR) return false;
    W = w; H = h; DPR = nd;
    for (const c of [cBase, cAnno, cLaser]) { c.width = Math.round(W * DPR); c.height = Math.round(H * DPR); }
    lastKey = "";
    return true;
  }
  function applyCamPos() {
    if (!active || mode !== "slides") return;
    const sr = stage.getBoundingClientRect(), vr = video.getBoundingClientRect();
    if (sr.width < 2) return;
    const m = sr.width < 520 ? 8 : 12;
    const vw = vr.width || 140, vh = vr.height || vw * 9 / 16;
    const maxL = Math.max(0, sr.width - vw - m * 2), maxT = Math.max(0, sr.height - vh - m * 2);
    video.style.left = Math.round(m + camPos.fx * maxL) + "px";
    video.style.top = Math.round(m + camPos.fy * maxT) + "px";
  }
  function applyMode(m, persist = true) {
    if (!["slides", "split", "cam"].includes(m)) m = "slides";
    mode = m;
    stage.classList.add("wb-on");
    stage.classList.remove("mode-slides", "mode-split", "mode-cam");
    stage.classList.add("mode-" + m);
    bar.querySelectorAll("[data-wbmode]").forEach(b => b.classList.toggle("on", b.dataset.wbmode === m));
    if (m === "slides") { wbStage.classList.remove("hidden"); applyCamPos(); }
    else {
      video.style.left = ""; video.style.top = "";
      if (m === "cam") { wbStage.classList.add("hidden"); if (pollEl) { pollEl.classList.add("hidden"); pollKey = ""; } }
      else wbStage.classList.remove("hidden");
    }
    if (active && m !== "cam") {
      requestAnimationFrame(() => {
        if (destroyed || !active) return;
        resize(); applyCamPos(); drawScene(video.currentTime || 0, true); startRaf();
      });
    }
    if (persist && saveMode) saveMode(m);
  }
  function jumpSlide(delta) {
    if (!slideChanges.length) return;
    const now = video.currentTime || 0;
    if (delta > 0) {
      let best = null;
      for (const x of slideChanges) { if (x.t > now + 0.5) { if (!best || x.t < best.t) best = x; } }
      if (best) seekTo(best.t + 0.05);
    } else {
      let prev = null;
      for (const x of slideChanges) { if (x.t < now - 1.5) { if (!prev || x.t > prev.t) prev = x; } }
      if (prev) seekTo(prev.t + 0.05);
    }
  }

  /* ---- cam PiP dragging ---- */
  let drag = null, dragMoved = false;
  const onPD = e => {
    if (!active || mode !== "slides" || e.button !== 0) return;
    const vr = video.getBoundingClientRect(), sr = stage.getBoundingClientRect();
    drag = { id: e.pointerId, sx: e.clientX, sy: e.clientY, ox: vr.left - sr.left, oy: vr.top - sr.top, vw: vr.width, vh: vr.height };
    dragMoved = false;
    try { video.setPointerCapture(e.pointerId); } catch {}
  };
  const onPM = e => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.sx, dy = e.clientY - drag.sy;
    if (!dragMoved && Math.hypot(dx, dy) < 5) return;
    if (!dragMoved) { dragMoved = true; video.classList.add("wb-dragging"); }
    const sr = stage.getBoundingClientRect(), m = sr.width < 520 ? 8 : 12;
    const maxL = Math.max(1, sr.width - drag.vw - m * 2), maxT = Math.max(1, sr.height - drag.vh - m * 2);
    camPos.fx = Math.max(0, Math.min(1, (drag.ox + dx - m) / maxL));
    camPos.fy = Math.max(0, Math.min(1, (drag.oy + dy - m) / maxT));
    applyCamPos();
  };
  const endDrag = e => {
    if (!drag || (e && e.pointerId != null && e.pointerId !== drag.id)) return;
    try { video.releasePointerCapture(drag.id); } catch {}
    if (dragMoved) { suppressClickUntil = performance.now() + 340; video.classList.remove("wb-dragging"); }
    drag = null; dragMoved = false;
  };

  /* ---- rAF driver + video events ---- */
  function loop() {
    rafId = 0;
    if (destroyed || !active || mode === "cam") return;
    drawScene(video.currentTime || 0, false);
    if (video && !video.paused && !video.ended) rafId = requestAnimationFrame(loop);
  }
  function startRaf() {
    if (rafId || destroyed || !active || mode === "cam") return;
    if (!video || video.paused || video.ended) return;
    rafId = requestAnimationFrame(loop);
  }
  const onTime = () => { if (active && mode !== "cam") drawScene(video.currentTime || 0, false); };
  const onSeeked = () => { if (active && mode !== "cam") drawScene(video.currentTime || 0, true); };
  const onPlay = () => startRaf();

  video.addEventListener("timeupdate", onTime);
  video.addEventListener("seeking", onTime);
  video.addEventListener("seeked", onSeeked);
  video.addEventListener("play", onPlay);
  video.addEventListener("pointerdown", onPD);
  video.addEventListener("pointermove", onPM);
  video.addEventListener("pointerup", endDrag);
  video.addEventListener("pointercancel", endDrag);
  video.addEventListener("lostpointercapture", endDrag);
  video.addEventListener("dragstart", e => e.preventDefault());

  const ro = new ResizeObserver(() => {
    if (!active || destroyed) return;
    applyCamPos();
    if (mode !== "cam") {
      const changed = resize();
      drawScene(video.currentTime || 0, changed);
    }
  });
  ro.observe(stage);
  ro.observe(wbStage);

  bar.addEventListener("click", e => e.stopPropagation());
  bar.querySelectorAll("[data-wbmode]").forEach(b => b.onclick = e => {
    e.stopPropagation();
    applyMode(b.dataset.wbmode, true);
    if (flash) flash(b.dataset.wbmode === "cam" ? "Camera view" : b.dataset.wbmode === "split" ? "Split view" : "Slides + cam");
  });
  if (btnPrev) btnPrev.onclick = e => { e.stopPropagation(); jumpSlide(-1); };
  if (btnNext) btnNext.onclick = e => { e.stopPropagation(); jumpSlide(1); };
  if (pollEl) pollEl.addEventListener("click", e => e.stopPropagation());

  /* ---- screenshot (canvas layers + cam) ---- */
  function drawCover(ctx, vid, x, y, w, h) {
    const vw = vid.videoWidth, vh = vid.videoHeight;
    if (!vw || !vh) return;
    const s = Math.max(w / vw, h / vh), sw = w / s, sh = h / s;
    ctx.drawImage(vid, (vw - sw) / 2, (vh - sh) / 2, sw, sh, x, y, w, h);
  }
  function screenshot() {
    if (!active || mode === "cam") return null;
    const sr = stage.getBoundingClientRect();
    if (sr.width < 2) return null;
    const wbR = wbStage.getBoundingClientRect();
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const cvs = document.createElement("canvas");
    cvs.width = Math.round(sr.width * dpr); cvs.height = Math.round(sr.height * dpr);
    const c = cvs.getContext("2d");
    const k = cvs.width / sr.width;
    c.fillStyle = "#05070c"; c.fillRect(0, 0, cvs.width, cvs.height);
    const layers = (dx, dy, dw, dh) => {
      for (const layer of [cBase, cAnno, cLaser]) c.drawImage(layer, 0, 0, layer.width, layer.height, dx, dy, dw, dh);
    };
    try {
      if (mode === "split") {
        const wx = (wbR.left - sr.left) * k, ww = wbR.width * k, vx = (wbR.right - sr.left) * k;
        layers(wx, (wbR.top - sr.top) * k, ww, wbR.height * k);
        c.save(); c.beginPath(); c.rect(vx, 0, Math.max(0, cvs.width - vx), cvs.height); c.clip();
        drawCover(c, video, vx, 0, Math.max(0, cvs.width - vx), cvs.height);
        c.restore();
      } else {
        layers(0, 0, cvs.width, cvs.height);
        const vr = video.getBoundingClientRect();
        const vx = (vr.left - sr.left) * k, vy = (vr.top - sr.top) * k, vw = vr.width * k, vh = vr.height * k;
        c.save();
        const rad = Math.min(vw, vh) * 0.08;
        c.beginPath();
        if (c.roundRect) c.roundRect(vx, vy, vw, vh, rad); else c.rect(vx, vy, vw, vh);
        c.clip();
        drawCover(c, video, vx, vy, vw, vh);
        c.restore();
      }
    } catch {}
    try { return cvs.toDataURL("image/png"); } catch { return null; }
  }

  /* ---- public API ---- */
  const api = {
    get active() { return active; },
    get mode() { return mode; },
    load: async () => {
      if (loaded || destroyed) return active;
      if (loadPill) loadPill.classList.remove("hidden");
      try {
        loadAbort = new AbortController();
        const res = await fetch(`/api/whiteboard/${lec.id}`, { signal: loadAbort.signal });
        if (!res.ok) return false;
        const data = await res.json();
        if (destroyed) return false;
        if (!data || !data.available || !Array.isArray(data.events) || !data.events.length) return false;
        const parsed = wbParseLesson(data);
        if (!parsed.hasDrawOrSlide) return false;
        events = parsed.events; slideChanges = parsed.slideChanges; polls = parsed.polls; allSlides = parsed.allSlides;
        active = true; loaded = true;
        wbStage.classList.remove("hidden");
        bar.classList.remove("hidden");
        const saved = ["slides", "split", "cam"].includes(settings.wbMode) ? settings.wbMode : "slides";
        applyMode(saved, false);
        requestAnimationFrame(() => {
          if (destroyed || !active) return;
          resize(); applyCamPos(); drawScene(video.currentTime || 0, true); startRaf();
        });
        if (onReady) { try { onReady(); } catch {} }
        return true;
      } catch (e) {
        if (e?.name !== "AbortError") console.warn("whiteboard unavailable:", e?.message || e);
        return false;
      } finally {
        if (loadPill) loadPill.classList.add("hidden");
      }
    },
    renderAt: (t, force = true) => { if (active && mode !== "cam") drawScene(t, force); },
    setMode: m => applyMode(m, true),
    prevSlide: () => jumpSlide(-1),
    nextSlide: () => jumpSlide(1),
    onSlide: cb => { slideCb = cb; },
    timeline: () => {
      /* stable slides only: skip transient flashes (<1.5s) while the teacher flips rapidly */
      const seen = new Set(), out = [];
      for (let i = 0; i < slideChanges.length; i++) {
        const ch = slideChanges[i], nx = slideChanges[i + 1];
        if (nx && nx.t - ch.t < 1.5) continue;
        const k = ch.sid || `idx_${ch.idx}`;
        if (seen.has(k)) continue;
        seen.add(k); out.push(ch);
      }
      return out;
    },
    currentSlideInfo: () => ({ curIdx: lastSlideIdx < 0 ? 0 : lastSlideIdx, sid: (st && st.slides[st.curSlideIdx]?.sid) || "" }),
    isBusyDrag: () => performance.now() < suppressClickUntil,
    screenshot,
    cleanup: () => {
      destroyed = true; active = false;
      try { loadAbort?.abort(); } catch {}
      if (rafId) cancelAnimationFrame(rafId); rafId = 0;
      try { ro.disconnect(); } catch {}
      video.removeEventListener("timeupdate", onTime);
      video.removeEventListener("seeking", onTime);
      video.removeEventListener("seeked", onSeeked);
      video.removeEventListener("play", onPlay);
      video.removeEventListener("pointerdown", onPD);
      video.removeEventListener("pointermove", onPM);
      video.removeEventListener("pointerup", endDrag);
      video.removeEventListener("pointercancel", endDrag);
      video.removeEventListener("lostpointercapture", endDrag);
    }
  };
  return api;
}

async function viewWatch(id) {
  runCleanups();
  $("#app").innerHTML = `<div class="loading"><span class="spinner"></span>Loading lecture…</div>`;
  let lec;
  try { lec = await api(`/api/lecture/${id}`); }
  catch (e) {
    $("#app").innerHTML = `<div class="view">${emptyState("alert", "Lecture not found", esc(e.message), '<a class="btn ghost sm" href="#/">Go home</a>')}</div>`;
    return;
  }
  const isYT = lec.link_type === "YouTube", isHLS = lec.link_type === "HLS";
  const isAudio = lec.link_type === "Audio";
  const isDoc = lec.link_type === "PDF" || lec.link_type === "Text";
  const wbEligible = lec.platform === "una" && !isYT && !isAudio && !isDoc;
  let docPos = 0; // reading position in seconds-equivalent for document lectures
  const resume = progOf(id);
  const vid = () => $("#vid");
  window.__vid = vid;
  let wb = null;
  pl = { lec, hls: null, yt: null, loopA: null, loopB: null, lastSave: 0, endedFired: false,
    time() { if (isDoc) return docPos; return isYT ? (pl.yt?.getCurrentTime?.() || 0) : (vid()?.currentTime || 0); },
    dur() { if (isDoc) return lec.duration_sec || 60; return isYT ? (pl.yt?.getDuration?.() || lec.duration_sec || 0) : (vid()?.duration || lec.duration_sec || 0); },
    playing() { if (isDoc) return false; return isYT ? pl.yt?.getPlayerState?.() === 1 : !vid()?.paused; } };
  const resumePos = resume && resume.pos > 10 && resume.pos < resume.dur * 0.95 ? resume.pos : 0;
  const isFav = isFavL(lec.id);

  $("#app").innerHTML = `<div class="view">
    <div class="watch-head">
      <nav class="crumbs" style="margin-bottom:0" aria-label="Breadcrumb">
        <a href="#/course/${encodeURIComponent(lec.platform)}/${encodeURIComponent(lec.course_uid || "")}">${icoSvg("arrow-left", "ic-sm")} ${esc(lec.course || "Course")}</a>
        ${icoSvg("chevron-right", "ic-sm")}
        <span class="cur">${esc(lec.title)}</span>
      </nav>
      <div class="section-actions">
        <a class="icon-act" href="#/browse?platform=${encodeURIComponent(lec.platform)}&goal=${encodeURIComponent(lec.goal || "")}">${icoSvg("compass")} More in ${esc(trunc(lec.goal || PLAT_NAMES[lec.platform] || "this platform", 22))}</a>
      </div>
    </div>
    <div class="watch-layout" id="watch-layout">
      <div class="watch-main">
        <div class="p-glow" style="background:radial-gradient(closest-side, ${{ pw: "rgba(255,122,26,.9)", una: "rgba(18,201,138,.85)", apna: "rgba(139,92,246,.85)" }[lec.platform] || "rgba(124,155,255,.85)"}, transparent)"></div>
        <div class="pwrap" id="pwrap">
          <div class="pstage" id="pstage">
            ${isYT ? `<div class="ytbox"><div id="yt-player"></div><div class="yt-hit" title="Play / pause · double-click to seek"></div></div>`
      : isDoc ? (lec.link_type === "PDF"
              ? `<div class="docstage" id="docstage"><iframe id="doc-frame" src="/api/slides?u=${encodeURIComponent(lec.play_url)}" title="Lecture PDF"></iframe></div>`
              : `<div class="docstage reader-stage" id="reader"><div class="reader-inner" id="reader-inner"><div class="loading"><span class="spinner"></span></span>Loading lecture text…</div></div></div>`)
      : `<video id="vid" playsinline></video>${isAudio ? `
            <div class="audiostage" aria-hidden="true"><div class="eq"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><div class="aud-title">${esc(lec.title.replace(/^Lecture \d+\s*[—–-]\s*/, ""))}</div><div class="aud-sub">${icoSvg("headphones", "ic-xs")} Audio lecture · use the transport below</div></div>` : ""}`}
            ${wbEligible ? `<div class="wb-stage hidden" id="wb-stage" aria-hidden="true"><canvas id="wb-base"></canvas><canvas id="wb-anno"></canvas><canvas id="wb-laser"></canvas></div>
            <div class="wb-loading hidden" id="wb-loading">${icoSvg("layers")} Loading synced whiteboard…</div>
            <div class="wb-bar hidden" id="wb-bar" role="group" aria-label="Whiteboard view">
              <div class="wb-modes">
                <button type="button" data-wbmode="slides" title="Whiteboard + floating teacher cam">${icoSvg("layers")}<span>Slides</span></button>
                <button type="button" data-wbmode="split" title="Split whiteboard + teacher cam">${icoSvg("columns")}<span>Split</span></button>
                <button type="button" data-wbmode="cam" title="Teacher camera only">${icoSvg("camera")}<span>Cam</span></button>
              </div>
              <div class="wb-nav">
                <button type="button" id="wb-prev" title="Previous slide (PageUp)">${icoSvg("chevron-left")}</button>
                <span class="wb-count" id="wb-count">– / –</span>
                <button type="button" id="wb-next" title="Next slide (PageDown)">${icoSvg("chevron-right")}</button>
              </div>
            </div>
            <div class="wb-poll hidden" id="wb-poll"></div>` : ""}
            <div id="perr" class="errbox hidden"></div>
            <div id="pflash" class="flash hidden"></div>
            ${isDoc ? `
            <div class="docbar" id="docbar">
              <button class="cbtn" id="doc-open" title="Open the document in a new tab">${icoSvg("external")}</button>
              <div class="docbar-prog"><i id="doc-prog-fill" style="width:0%"></i></div>
              <span class="docbar-info" id="doc-pct">${lec.link_type === "PDF" ? "PDF lecture" : "0% read"}</span>
              <button class="btn sm" id="doc-done" title="Mark this lecture as completed">${icoSvg("check")} Mark completed</button>
            </div>` : ""}
            <div class="controls${isDoc ? " hidden" : ""}" id="controls">
              <div class="seekrow">
                <div class="seekwrap"><div class="bufbar" id="bufbar"></div>
                  <input type="range" class="seek" id="seek" min="0" max="1000" value="0" aria-label="Seek">
                  <span class="seek-tip hidden" id="seek-tip"></span></div>
              </div>
              <div class="btnrow">
                <button class="cbtn cbtn-play" id="btn-play" title="Play / pause (Space)">${icoSvg("play", "ic fill")}</button>
                <button class="cbtn" id="btn-prev" title="Previous lecture ([)">${icoSvg("skip-back", "ic fill")}</button>
                <button class="cbtn" id="btn-next" title="Next lecture (])">${icoSvg("skip-forward", "ic fill")}</button>
                <span class="time-lbl" id="time-lbl">0:00 <span class="sep">/</span> ${fmtClock(lec.duration_sec)}</span>
                <div class="vol-group">
                  <button class="cbtn" id="btn-vol" title="Mute (M)">${icoSvg("volume")}</button>
                  <input type="range" class="vol" id="vol" min="0" max="100" value="90" aria-label="Volume">
                </div>
                <button class="cbtn cbtn-txt" id="btn-A" title="Set loop A (A)">A</button>
                <button class="cbtn cbtn-txt" id="btn-B" title="Set loop B (B)">B</button>
                <span id="loop-chip" class="tbadge hidden">A–B loop</span>
                <div class="spacer"></div>
                <button class="cbtn cbtn-txt" id="btn-speed" title="Playback speed">1×</button>
                <button class="cbtn cbtn-txt hidden" id="btn-quality" title="Video quality">Auto</button>
                <button class="cbtn" id="btn-note" title="Add note at timestamp (N)">${icoSvg("pen")}</button>
                ${isYT || isAudio ? "" : `<button class="cbtn" id="btn-shot" title="Screenshot PNG">${icoSvg("camera")}</button><button class="cbtn" id="btn-pip" title="Picture-in-picture (P)">${icoSvg("pip")}</button>`}
                <button class="cbtn" id="btn-theater" title="Theatre mode (T)">${icoSvg("theater")}</button>
                <button class="cbtn" id="btn-fs" title="Fullscreen (F)">${icoSvg("fullscreen")}</button>
              </div>
            </div>
            <div class="menu hidden left" id="speed-menu"></div>
            <div class="menu hidden right" id="quality-menu"></div>
          </div>
        </div>
        <div class="pmeta">
          <div class="pmeta-top">
            <h1 class="p-title">${esc(lec.title)}</h1>
          </div>
          <div class="p-sub">
            ${platChip(lec.platform)} ${typeBadge(lec.link_type)}
            ${lec.goal ? `<span class="m">${icoSvg("target")} ${esc(lec.goal)}</span>` : ""}
            ${lec.teacher ? `<span class="sep"></span><span class="m">${icoSvg("user")} ${esc(lec.teacher)}</span>` : ""}
            ${lec.subject ? `<span class="sep"></span><span class="m">${icoSvg("book")} ${esc(trunc(lec.subject, 40))}</span>` : ""}
            ${lec.date ? `<span class="sep"></span><span class="m">${icoSvg("calendar")} ${esc(lec.date)}</span>` : ""}
            <span class="sep"></span><span class="m">${icoSvg("clock")} ${fmtClock(lec.duration_sec)}</span>
            ${resumePos ? `<span class="resume-note">${icoSvg("history", "ic-xs")} Resume at ${fmtClock(resumePos)}</span>` : ""}
          </div>
          <div class="watch-actions">
            <button class="icon-act ${isFav ? "on" : ""}" data-fav-lec="${lec.id}" data-act="fav-lec" data-id="${lec.id}">${icoSvg("star")}<span class="fav-label">${isFav ? "Favourited" : "Favourite"}</span></button>
            <button class="btn sm" data-act="dl" data-id="${lec.id}">${icoSvg("download")} Download</button>
            ${lec.extra_url ? `<button class="icon-act" data-act="slides" data-url="${esc(lec.extra_url)}">${icoSvg("file")} Slides PDF</button>` : ""}
            <button class="icon-act" data-act="copy" data-url="${esc(lec.play_url)}">${icoSvg("link")} Copy stream link</button>
            <button class="icon-act" data-act="open-orig" data-id="${lec.id}">${icoSvg("external")} Open original</button>
            <label class="toggle-check push" title="Automatically play the next lecture when this one ends">
              <input type="checkbox" id="autoplay-next" ${settings.autoplayNext ? "checked" : ""}><span class="tk"></span>Autoplay next
            </label>
          </div>
        </div>
      </div>
      <aside class="side-panel">
        <div class="tabs" role="tablist">
          <button data-tab="lectures" class="on" title="Course playlist">${icoSvg("list")}<span>Lectures</span></button>
          <button data-tab="notes" title="Notes &amp; bookmarks">${icoSvg("pen")}<span>Notes</span></button>
          ${(lec.extra_url || wbEligible) ? `<button data-tab="slides" title="${wbEligible ? "Synced whiteboard slides" : "Slides PDF"}">${icoSvg(wbEligible ? "layers" : "file")}<span>Slides</span></button>` : ""}
          <button data-tab="details" title="Lecture details">${icoSvg("info")}<span>Info</span></button>
          <button data-tab="ai" title="AI Notes for this lecture">${icoSvg("sparkles")}<span>AI Notes</span></button>
        </div>
        <div class="side-body" id="side-body"></div>
      </aside>
    </div>
  </div>`;

  /* ---- side panel ---- */
  const sideBody = $("#side-body");
  let sideToken = 0, curTab = "lectures";
  async function showTab(tab) {
    const token = ++sideToken; curTab = tab;
    $$(".tabs button").forEach(b => b.classList.toggle("on", b.dataset.tab === tab));
    if (tab === "lectures") {
      sideBody.innerHTML = `<div class="loading"><span class="spinner"></span>Loading playlist…</div>`;
      let items = [], page = 1;
      try {
        while (items.length < (lec.course_lectures || 0) && page <= 25) {
          const r = await api(`/api/lectures?platform=${encodeURIComponent(lec.platform)}&course_uid=${encodeURIComponent(lec.course_uid || "")}&per=200&page=${page}&sort=date_asc`);
          if (token !== sideToken) return;
          items.push(...r.items); if (items.length >= r.total || !r.items.length) break; page++;
        }
      } catch (e) {
        if (token === sideToken) sideBody.innerHTML = `<div class="side-empty">${icoSvg("alert")}Could not load playlist.<br>${esc(e.message)}</div>`;
        return;
      }
      if (token !== sideToken) return;
      sideBody.innerHTML = `<div class="pl-toolbar"><div class="input-wrap">${icoSvg("search")}<input id="pl-q" type="search" placeholder="Search in course…" autocomplete="off" spellcheck="false"></div><span class="pl-count" id="pl-count"></span></div><div id="pl-list"></div>`;
      const list = $("#pl-list"), cnt = $("#pl-count");
      const paint = (q = "") => {
        const ql = q.trim().toLowerCase();
        let shown = 0; const rows = [];
        items.forEach((l, i) => {
          if (ql && !String(l.title || "").toLowerCase().includes(ql)) return;
          shown++;
          const pct = pctOf(l.id), done = pct >= 92;
          rows.push(`<div class="minirow ${l.id === lec.id ? "now" : ""}" data-act="watch" data-id="${l.id}">
            <div class="lnum ${done ? "done" : ""}">${done ? icoSvg("check", "ic-xs") : (i + 1)}</div>
            <div style="flex:1;min-width:0">
              <div class="ltitle">${esc(l.title)}${l.id === lec.id ? '<span class="eq"><i></i><i></i><i></i></span>' : ""}</div>
              <div class="lmeta"><span class="m">${icoSvg("clock")} ${fmtClock(l.duration_sec)}</span><span class="m">${esc(l.date || "")}</span></div>
              ${pct > 1 && !done ? `<div class="pbar"><i style="width:${pct.toFixed(1)}%"></i></div>` : ""}
            </div></div>`);
        });
        list.innerHTML = rows.length ? rows.join("") : `<div class="side-empty">${icoSvg("search")}No lectures match “${esc(q)}”.</div>`;
        cnt.textContent = ql ? `${fmtNum(shown)} / ${fmtNum(items.length)}` : `${fmtNum(items.length)} lectures`;
      };
      paint();
      setTimeout(() => {
        const nowEl = sideBody.querySelector(".minirow.now"); if (!nowEl) return;
        const sb = sideBody.getBoundingClientRect(), nr = nowEl.getBoundingClientRect();
        sideBody.scrollTop += (nr.top - sb.top) - sb.height / 2 + nr.height / 2;
      }, 40);
      const pq = $("#pl-q");
      if (pq) pq.oninput = debounce(() => paint(pq.value), 150);
      return;
    }
    if (tab === "notes") { renderNotes(); return; }
    if (tab === "ai") { await renderAiTab(); return; }
    if (tab === "slides") {
      const su = lec.extra_url ? `/api/slides?u=${encodeURIComponent(lec.extra_url)}` : "";
      const dlName = esc((lec.title || "slides").replace(/[\\/:*?"<>|]/g, " ").trim().slice(0, 60)) + ".pdf";
      const pdfBtns = lec.extra_url ? `<div style="display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap">
          <a class="btn sm" href="${su}" target="_blank" rel="noopener">${icoSvg("external")} Open PDF</a>
          <a class="icon-act" href="${su}" download="${dlName}">${icoSvg("download")} Download PDF</a>
        </div>` : "";
      if (wbEligible) {
        if (wb && wb.active) {
          const tl = wb.timeline(), cur = wb.currentSlideInfo();
          sideBody.innerHTML = `<div class="wb-tl-head">${icoSvg("layers")}<div><b>Synced whiteboard slides.</b> Click any slide to jump to that moment — pen strokes and highlights replay exactly as the teacher drew them.</div></div>
            ${pdfBtns}
            ${tl.length ? `<div class="wb-timeline">${tl.map(ch => `
              <button type="button" class="wb-tl-card" data-wb-jump="${ch.t}" data-sid="${esc(ch.sid || "")}" data-idx="${ch.idx}">
                <span class="wb-tl-thumb">${ch.url ? `<img src="${esc(ch.url)}" alt="Slide ${ch.idx}" loading="lazy" referrerpolicy="no-referrer">` : `#${ch.idx}`}</span>
                <span class="wb-tl-meta"><span class="wb-tl-title">Slide ${ch.idx}</span><span class="wb-tl-time">${icoSvg("clock")} ${fmtClock(ch.t)}</span></span>
              </button>`).join("")}</div>`
              : `<div class="side-empty">${icoSvg("layers")}No slide changes were recorded — this lecture may use a single whiteboard page.</div>`}`;
          const cards = [...sideBody.querySelectorAll(".wb-tl-card")];
          cards.forEach(c => c.onclick = () => { seekTo(+c.dataset.wbJump + 0.05); flash("Slide " + c.dataset.idx); });
          const markActive = (idx, sl) => {
            const sid = sl?.sid || "";
            cards.forEach(c => {
              c.classList.toggle("on", sid ? c.dataset.sid === sid : +c.dataset.idx === idx);
            });
            const on = sideBody.querySelector(".wb-tl-card.on");
            if (on) { const sb = sideBody.getBoundingClientRect(), nr = on.getBoundingClientRect(); if (nr.top < sb.top + 8 || nr.bottom > sb.bottom - 8) sideBody.scrollTop += (nr.top - sb.top) - 96; }
          };
          wb.onSlide(markActive);
          markActive(cur.curIdx, { sid: cur.sid });
          return;
        }
        if (!lec.extra_url) {
          sideBody.innerHTML = `<div class="side-empty wb-tl-empty">${icoSvg("layers")}${wb ? "No synced whiteboard data is available for this lecture — the teacher's camera is the full recording." : "Loading synced slides…"}</div>`;
          return;
        }
        /* whiteboard still loading but a slides PDF exists → show the PDF for now (replaced once the whiteboard is ready) */
      }
      if (!lec.extra_url) return;
      sideBody.innerHTML = `${pdfBtns}
        <iframe class="slides-frame" src="${su}" title="Slides PDF" loading="lazy"></iframe>
        <div class="mut small" style="margin-top:9px">Slides are proxied and cached locally — the first load can take a few seconds.</div>`;
      return;
    }
    const orig = isHLS && lec.platform === "pw" ? `http://localhost:8765/player.html?folder=${encodeURIComponent((lec.play_url.match(/hls\/([^/]+)/) || [])[1] || "")}&rendition=720` : lec.play_url;
    sideBody.innerHTML = `<dl class="kv">
      <dt>Platform</dt><dd>${esc(PLAT_FULL[lec.platform] || lec.platform)}</dd>
      <dt>Goal</dt><dd>${esc(lec.goal || "—")}</dd>
      <dt>Teacher</dt><dd>${esc(lec.teacher || "—")}</dd>
      <dt>Subject</dt><dd>${esc(lec.subject || "—")}</dd>
      <dt>Course</dt><dd>${esc(lec.course || "—")}</dd>
      <dt>Date</dt><dd>${esc(lec.date || "—")}</dd>
      <dt>Duration</dt><dd>${fmtClock(lec.duration_sec)}</dd>
      <dt>Type</dt><dd>${esc(lec.link_type)} · <code>${esc(lec.media_id || "")}</code></dd>
      ${lec.size_mb ? `<dt>Size</dt><dd>${lec.size_mb} MB</dd>` : ""}
      <dt>Stream</dt><dd><a href="${esc(lec.play_url)}" target="_blank" rel="noopener">${esc(lec.play_url)}</a></dd>
      ${lec.extra_url ? `<dt>Slides</dt><dd><a href="${esc(lec.extra_url)}" target="_blank" rel="noopener">${esc(lec.extra_url)}</a></dd>` : ""}
      <dt>Original</dt><dd><a href="${esc(orig)}" target="_blank" rel="noopener">Open in source player ↗</a></dd>
      <dt>Lecture #</dt><dd><code>${lec.id}</code></dd></dl>`;
  }
  function renderNotes() {
    const notes = store.get(NOTES, {})[lec.id] || [];
    sideBody.innerHTML = `
      <div class="note-tools">
        <div class="input-wrap"><input id="note-input" type="text" placeholder="${isDoc ? "Note for this lecture… (Enter to save)" : `Note at ${fmtClock(pl.time())}… (Enter to save)`}" autocomplete="off"></div>
        <button class="btn sm" id="note-add">${icoSvg("plus")} Add</button>
        ${isDoc ? "" : `<button class="icon-act" id="note-bm" title="Bookmark this timestamp">${icoSvg("bookmark")}</button>`}
      </div>
      <div id="note-list">${notes.length ? notes.map((n, i) => `
        <div class="note">${isDoc ? "" : `<button class="t" data-note-jump="${n.t}" title="Jump to ${fmtClock(n.t)}">${fmtClock(n.t)}</button>`}
        <span class="txt">${n.kind === "bookmark" ? icoSvg("bookmark", "ic-xs") + " " : ""}${esc(n.text)}</span>
        <button class="del" data-note-del="${i}" title="Delete note">${icoSvg("x", "ic-xs")}</button></div>`).join("")
        : `<div class="side-empty">${icoSvg("pen")}No notes yet. Press <kbd>N</kbd> or type above to save a note${isDoc ? " for this document lecture" : " at the current timestamp"}.</div>`}</div>
      ${notes.length ? `<button class="icon-act note-export" id="note-export">${icoSvg("download")} Export notes (.md)</button>` : ""}`;
    const add = kind => {
      const inp = $("#note-input"); const txt = inp.value.trim();
      if (kind === "note" && !txt) return inp.focus();
      const all = store.get(NOTES, {}); (all[lec.id] ||= []).push({ t: isDoc ? 0 : Math.floor(pl.time()), text: txt || "Note", kind });
      store.set(NOTES, all); renderNotes(); toast(kind === "bookmark" ? "Bookmark saved" : "Note saved");
    };
    $("#note-add").onclick = () => add("note");
    const bm = $("#note-bm"); if (bm) bm.onclick = () => add("bookmark");
    $("#note-input").onkeydown = e => { if (e.key === "Enter") add("note"); };
    $$("[data-note-jump]").forEach(el => el.onclick = () => seekTo(+el.dataset.noteJump));
    $$("[data-note-del]").forEach(el => el.onclick = () => {
      const all = store.get(NOTES, {}); all[lec.id].splice(+el.dataset.noteDel, 1); store.set(NOTES, all); renderNotes();
    });
    const ex = $("#note-export");
    if (ex) ex.onclick = () => {
      const md = `# ${lec.title} — notes\n\nCourse: ${lec.course}\n\n` + notes.map(n => `- [${fmtClock(n.t)}] ${n.kind === "bookmark" ? "Bookmark: " : ""}${n.text}`).join("\n");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([md], { type: "text/markdown" }));
      a.download = `${lec.title.replace(/[\\/:*?"<>|]/g, " ").slice(0, 80)} notes.md`; a.click();
    };
  }
  /* ---- AI Notes tab ---- */
  let aiTabTimer = null;
  onCleanup(() => { clearInterval(aiTabTimer); aiTabTimer = null; });
  async function renderAiTab() {
    const token = sideToken;
    sideBody.innerHTML = `<div class="loading"><span class="spinner"></span>Checking AI notes…</div>`;
    let d;
    try { d = await api(`/api/ai/notes/lecture/${lec.id}`); }
    catch (e) {
      if (token === sideToken) sideBody.innerHTML = `<div class="side-empty">${icoSvg("alert")}Could not reach AI Notes.<br>${esc(e.message)}</div>`;
      return;
    }
    if (token !== sideToken) return;
    const note = d.note, job = d.active_job || (d.last_job && (d.last_job.status === "queued" || d.last_job.status === "running") ? d.last_job : null);
    const paint = () => {
      const n = note;
      sideBody.innerHTML = `
        ${job ? aiJobCard(job, { open: true }) : ""}
        ${n ? `<div class="ai-watch-note">
          <a class="ai-watch-thumb" href="#/note/${esc(n.id)}"><img src="${esc(n.preview_url)}" alt="" loading="lazy" onerror="this.style.display='none'"></a>
          <div class="ai-watch-note-body">
            <div class="ai-watch-kicker">${icoSvg("sparkles", "ic-xs")} Handwritten notebook ready</div>
            <a class="ai-watch-title" href="#/note/${esc(n.id)}">${esc(n.title)}</a>
            <div class="mut small">${n.pages || "?"} pages · ${esc(aiFmtDate(n.generated_at || n.created_at))}</div>
            <div class="ai-watch-acts">
              <a class="btn sm" href="#/note/${esc(n.id)}">${icoSvg("bookOpen")} Open notebook</a>
              <a class="icon-act sm" href="${esc(n.download_url)}">${icoSvg("download")} PDF</a>
            </div>
            <div class="ai-watch-panel">${aiPanelChips(n.panel)}${aiVerdictPill(n.panel)}</div>
          </div></div>` : ""}
        ${!n && !job ? `<div class="ai-watch-empty">
          <div class="empty-ico">${icoSvg("sparkles")}</div>
          <b>No AI notes for this lecture yet</b>
          <p>Your AI panel will watch the lecture, read the slides and write a handwritten notebook — using your timestamped notes too.</p>
          <button class="btn sm" id="ai-watch-gen">${icoSvg("sparkles")} Generate AI notes</button>
        </div>` : ""}
        ${n ? `<button class="icon-act sm" id="ai-watch-regen" style="margin-top:10px">${icoSvg("refresh", "ic-xs")} Regenerate with the AI panel</button>` : ""}`;
      const gen = $("#ai-watch-gen");
      if (gen) gen.onclick = async () => {
        gen.disabled = true; gen.textContent = "Starting…";
        try {
          const un = (store.get(NOTES, {})[lec.id] || []).map(x => ({ t: Math.max(0, Number(x.t) || 0), text: String(x.text || "").slice(0, 2000), kind: x.kind === "bookmark" ? "bookmark" : "note" }));
          await aiPost("/api/ai/notes/generate", { lecture_id: lec.id, user_notes: un });
          toast("✨ AI Notes started — you can keep watching");
          aiRefreshStatus();
          renderAiTab();
        } catch (e) { toast(esc(e.message), true); gen.disabled = false; gen.textContent = "Generate AI notes"; }
      };
      const regen = $("#ai-watch-regen");
      if (regen) regen.onclick = async () => {
        if (!confirm("Regenerate these notes with the AI panel? The current notebook is replaced.")) return;
        try {
          const un = (store.get(NOTES, {})[lec.id] || []).map(x => ({ t: Math.max(0, Number(x.t) || 0), text: String(x.text || "").slice(0, 2000), kind: x.kind === "bookmark" ? "bookmark" : "note" }));
          await aiPost("/api/ai/notes/generate", { lecture_id: lec.id, regenerate: true, user_notes: un });
          toast("✨ Regenerating notes…");
          aiRefreshStatus();
          renderAiTab();
        } catch (e) { toast(esc(e.message), true); }
      };
    };
    paint();
    clearInterval(aiTabTimer);
    if (job) {
      aiTabTimer = setInterval(async () => {
        if (curTab !== "ai") { clearInterval(aiTabTimer); return; }
        try {
          const r = await api(`/api/ai/notes/lecture/${lec.id}`);
          if (curTab !== "ai") { clearInterval(aiTabTimer); return; }
          if (r.note || !r.active_job) { clearInterval(aiTabTimer); renderAiTab(); }
          else { const j = r.active_job; const el = sideBody.querySelector(".aijob"); if (el) el.outerHTML = aiJobCard(j, { open: true }); }
        } catch {}
      }, 2500);
    }
  }
  $$(".tabs button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
  showTab("lectures");

  /* ---- transport ---- */
  const controls = $("#controls"), stage = $("#pstage"), wrap = $("#pwrap");
  const speedMenu = $("#speed-menu"), qualMenu = $("#quality-menu");
  const seekEl = $("#seek"), seekWrap = seekEl.closest(".seekwrap"), volEl = $("#vol");
  let hideTimer, clickTimer;
  const armHide = () => {
    clearTimeout(hideTimer);
    if (isYT) return;
    hideTimer = setTimeout(() => {
      if (pl.playing() && !controls.matches(":hover") && !speedMenu.matches(":hover") && !qualMenu.matches(":hover")) controls.classList.add("hide");
    }, 3000);
  };
  const poke = () => { controls.classList.remove("hide"); armHide(); };
  stage.addEventListener("mousemove", poke); stage.addEventListener("touchstart", poke, { passive: true });
  controls.addEventListener("mouseenter", () => clearTimeout(hideTimer));
  controls.addEventListener("mouseleave", armHide);
  onCleanup(() => { clearTimeout(hideTimer); clearTimeout(clickTimer); });
  const flash = txt => { const f = $("#pflash"); if (!f) return; f.textContent = txt; f.classList.remove("hidden"); clearTimeout(f._t); f._t = setTimeout(() => f.classList.add("hidden"), 700); };
  function seekTo(t) {
    t = Math.max(0, Math.min(pl.dur() || t, t));
    if (isYT && pl.yt?.seekTo) pl.yt.seekTo(t, true);
    else if (vid()) vid().currentTime = t;
    flash(fmtClock(t));
  }
  const setPlayIcon = playing => { const b = $("#btn-play"); if (b) b.innerHTML = icoSvg(playing ? "pause" : "play", "ic fill"); };
  const playPause = () => {
    if (isYT && pl.yt) { pl.playing() ? pl.yt.pauseVideo() : pl.yt.playVideo(); }
    else if (vid()) { vid().paused ? vid().play() : vid().pause(); }
    poke();
  };
  $("#btn-play").onclick = playPause;
  $("#btn-prev").onclick = () => { if (lec.prev_id) goWatch(lec.prev_id); };
  $("#btn-next").onclick = () => { if (lec.next_id) goWatch(lec.next_id); };
  $("#btn-prev").disabled = !lec.prev_id; $("#btn-next").disabled = !lec.next_id;

  let scrubbing = false;
  const endScrub = () => { scrubbing = false; };
  seekEl.addEventListener("pointerdown", () => { scrubbing = true; });
  window.addEventListener("pointerup", endScrub);
  onCleanup(() => window.removeEventListener("pointerup", endScrub));
  seekEl.addEventListener("input", () => {
    const v = +seekEl.value; seekWrap.style.setProperty("--seek", (v / 10) + "%");
    const d = pl.dur(); if (d) seekTo(v / 1000 * d);
  });
  seekEl.addEventListener("mousemove", e => {
    const r = seekEl.getBoundingClientRect(), tip = $("#seek-tip");
    const ratio = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
    tip.textContent = fmtClock(ratio * (pl.dur() || 0)); tip.style.left = (ratio * 100) + "%"; tip.classList.remove("hidden");
  });
  seekEl.addEventListener("mouseleave", () => $("#seek-tip").classList.add("hidden"));

  volEl.style.setProperty("--vol", volEl.value + "%");
  let volMuted = null;
  const refreshVolIcon = force => {
    const m = isYT ? !!(pl.yt?.isMuted?.()) : (() => { const v = vid(); return !v || v.muted || v.volume === 0; })();
    if (force || m !== volMuted) { volMuted = m; const b = $("#btn-vol"); if (b) b.innerHTML = icoSvg(m ? "volume-x" : "volume"); }
  };
  volEl.oninput = () => {
    volEl.style.setProperty("--vol", volEl.value + "%");
    const v = +volEl.value / 100;
    if (isYT && pl.yt?.setVolume) { pl.yt.setVolume(+volEl.value); if (v > 0 && pl.yt.isMuted?.()) pl.yt.unMute(); }
    else if (vid()) { vid().volume = v; if (v > 0) vid().muted = false; }
    refreshVolIcon();
  };
  $("#btn-vol").onclick = () => {
    if (isYT && pl.yt) { pl.yt.isMuted?.() ? pl.yt.unMute() : pl.yt.mute(); }
    else if (vid()) vid().muted = !vid().muted;
    refreshVolIcon(true); poke();
  };
  const setLoopChip = () => { const c = $("#loop-chip"); if (c) c.classList.toggle("hidden", !(pl.loopA != null && pl.loopB != null)); };
  $("#btn-A").onclick = () => { pl.loopA = Math.floor(pl.time()); $("#btn-A").classList.add("on"); flash("Loop A: " + fmtClock(pl.loopA)); setLoopChip(); };
  $("#btn-B").onclick = () => { pl.loopB = Math.floor(pl.time()); $("#btn-B").classList.add("on"); flash("Loop B: " + fmtClock(pl.loopB)); setLoopChip(); };
  $("#btn-note").onclick = () => { showTab("notes"); setTimeout(() => $("#note-input")?.focus(), 80); };
  $("#autoplay-next").onchange = e => { settings.autoplayNext = e.target.checked; saveSettings(); };
  $("#btn-theater").onclick = () => { $("#watch-layout").classList.toggle("wide"); poke(); };
  $("#btn-fs").onclick = () => { document.fullscreenElement ? document.exitFullscreen() : wrap.requestFullscreen?.(); };
  const pipBtn = $("#btn-pip");
  if (pipBtn) pipBtn.onclick = async () => { try { document.pictureInPictureElement ? await document.exitPictureInPicture() : await vid().requestPictureInPicture(); } catch { toast("PiP unavailable for this stream", true); } };
  const shotBtn = $("#btn-shot");
  if (shotBtn) shotBtn.onclick = () => {
    try {
      let url = wb && wb.active && wb.mode !== "cam" ? wb.screenshot() : null;
      const wbShot = Boolean(url);
      if (!url) {
        const v = vid(), c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight;
        c.getContext("2d").drawImage(v, 0, 0);
        url = c.toDataURL("image/png");
      }
      const a = document.createElement("a"); a.href = url;
      a.download = `${lec.title.replace(/[\\/:*?"<>|]/g, " ").slice(0, 70)} ${fmtClock(pl.time())}.png`; a.click();
      toast(wbShot ? "Whiteboard screenshot saved" : "Screenshot saved");
    } catch { toast("Screenshot blocked by stream CORS", true); }
  };

  /* menus */
  const speeds = [0.25, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5, 3];
  let curRate = settings.defaultSpeed || 1;
  if (!speeds.includes(curRate)) curRate = 1;
  speedMenu.innerHTML = speeds.map(s => `<button data-speed="${s}">${s}×</button>`).join("");
  const markRate = s => speedMenu.querySelectorAll("button").forEach(x => x.classList.toggle("on", +x.dataset.speed === s));
  const applyRate = s => {
    curRate = s; $("#btn-speed").textContent = s + "×";
    if (isYT && pl.yt?.setPlaybackRate) pl.yt.setPlaybackRate(s); else if (vid()) vid().playbackRate = s;
    markRate(s); speedMenu.classList.add("hidden"); flash(s + "×");
  };
  speedMenu.querySelectorAll("button").forEach(b => b.onclick = () => applyRate(+b.dataset.speed));
  markRate(curRate);
  if (curRate !== 1) $("#btn-speed").textContent = curRate + "×";
  $("#btn-speed").onclick = e => { e.stopPropagation(); qualMenu.classList.add("hidden"); speedMenu.classList.toggle("hidden"); };
  const ytQualLabel = (q, short = false) => {
    if (q === "default") return "Auto";
    const lng = { tiny: "144p", small: "240p", medium: "360p", large: "480p", hd720: "720p", hd1080: "1080p", hd1440: "1440p", hd2160: "2160p", highres: "4K" }[q] || String(q).toUpperCase();
    if (!short) return lng;
    if (q === "highres" || q === "hd2160") return "4K";
    if (/^hd/.test(q)) return "HD";
    return lng.replace("p", "");
  };
  let ytQualCur = "default";
  function renderYTQuality() {
    if (!isYT || !pl.yt) return;
    let lv = [];
    try { lv = pl.yt.getAvailableQualityLevels?.() || []; } catch {}
    const list = ["default", ...lv.filter(q => q && q !== "default" && String(q).toLowerCase() !== "auto")];
    if (ytQualCur !== "default" && !list.includes(ytQualCur)) ytQualCur = "default";
    qualMenu.innerHTML = list.map(q => `<button data-q="${esc(q)}" class="${q === ytQualCur ? "on" : ""}">${esc(ytQualLabel(q))}</button>`).join("");
    qualMenu.querySelectorAll("button").forEach(b => b.onclick = () => {
      const q = b.dataset.q;
      if (q !== "default") { try { pl.yt.setPlaybackQuality?.(q); } catch {} }
      ytQualCur = q;
      qualMenu.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
      $("#btn-quality").textContent = ytQualLabel(q, true);
      qualMenu.classList.add("hidden"); flash(b.textContent);
    });
  }
  $("#btn-quality").onclick = e => {
    e.stopPropagation(); speedMenu.classList.add("hidden");
    if (isYT && pl.yt) { renderYTQuality(); qualMenu.classList.remove("hidden"); }
    else qualMenu.classList.toggle("hidden");
  };
  const closeMenus = e => { if (!e.target.closest(".menu")) { speedMenu.classList.add("hidden"); qualMenu.classList.add("hidden"); } };
  document.addEventListener("click", closeMenus);
  onCleanup(() => document.removeEventListener("click", closeMenus));

  function showError(msg) {
    const b = $("#perr"); if (!b) return;
    b.innerHTML = `<div style="max-width:540px">${esc(msg)}</div><div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center">
      <button class="btn sm" id="err-retry">${icoSvg("refresh")} Retry</button>
      <a class="btn ghost sm" href="${esc(lec.play_url)}" target="_blank" rel="noopener">${icoSvg("external")} Open stream directly</a></div>`;
    b.classList.remove("hidden");
    const r = $("#err-retry"); if (r) r.onclick = () => location.reload();
  }
  stage.addEventListener("click", e => {
    if (isDoc) return;
    if (e.target.closest(".controls") || e.target.closest(".menu") || e.target.closest(".errbox")) return;
    if (wb && wb.isBusyDrag()) return;
    clearTimeout(clickTimer);
    clickTimer = setTimeout(() => playPause(), 190);
  });
  stage.addEventListener("dblclick", e => {
    if (isDoc) return;
    if (e.target.closest(".controls") || e.target.closest(".menu") || (wb && wb.isBusyDrag())) return;
    if (wb && wb.active && wb.mode === "slides" && e.target.id === "vid") { clearTimeout(clickTimer); playPause(); return; }
    clearTimeout(clickTimer);
    const r = stage.getBoundingClientRect(), x = (e.clientX - r.left) / r.width;
    if (x < 0.4) { seekTo(pl.time() - 10); flash("−10s"); } else if (x > 0.6) { seekTo(pl.time() + 10); flash("+10s"); } else playPause();
    poke();
  });

  /* ---- source init ---- */
  if (isDoc) {
    /* ---- document lectures: PDF viewer + text reader ---- */
    const fill = $("#doc-prog-fill"), pctEl = $("#doc-pct");
    const upd = (pct, force) => {
      const p = Math.min(100, Math.max(0, pct));
      docPos = Math.round(p / 100 * (lec.duration_sec || 60));
      if (fill) fill.style.width = p.toFixed(1) + "%";
      if (pctEl) pctEl.textContent = p >= 99 ? "Finished — 100%" : Math.round(p) + "% read";
      const d = lec.duration_sec || 60;
      const all = store.get(PROG, {});
      const prev = all[lec.id];
      const done = p >= 92;
      if (force || done || !prev || docPos > (prev.pos || 0)) {
        all[lec.id] = progRecord(lec, done ? d : docPos, d);
        store.set(PROG, all); updateNavCounts();
      }
      if (done && !pl.endedFired) { pl.endedFired = true; flash("Lecture complete ✓"); }
    };
    $("#doc-open").onclick = () => window.open(lec.play_url, "_blank", "noopener");
    $("#doc-done").onclick = () => {
      upd(100, true); markComplete(); flash("Lecture complete ✓"); aiCompleteLecture(lec);
      const b = $("#doc-done"); b.disabled = true; b.innerHTML = `${icoSvg("check")} Completed`;
    };
    const done0 = resume && resume.dur && resume.pos / resume.dur >= 0.92;
    if (done0) { if (fill) fill.style.width = "100%"; if (pctEl) pctEl.textContent = "Finished — 100%"; const b = $("#doc-done"); b.disabled = true; b.innerHTML = `${icoSvg("check")} Completed`; }
    if (lec.link_type === "Text") {
      (async () => {
        const inner = $("#reader-inner");
        try {
          const r = await api(`/api/text?u=${encodeURIComponent(lec.play_url)}`);
          const paras = String(r.text || "").split(/\n\s*\n/g).map(s => s.trim()).filter(Boolean);
          inner.innerHTML = `<h1 class="reader-title">${esc(lec.title.replace(/^Lecture \d+\s*[—–-]\s*/, ""))}</h1>
            <div class="reader-meta">${fmtNum(r.words)} words · about ${fmtNum(r.minutes)} min read · ${esc(lec.course || "")}</div>
            ${paras.map(p => `<p class="rp">${esc(p)}</p>`).join("")}
            <div class="reader-end">— end of lecture text —</div>`;
        } catch (e) {
          inner.innerHTML = `<div class="side-empty">${icoSvg("alert")}${esc(e.message)}</div>`;
        }
        const rd = $("#reader");
        if (!rd) return;
        const onScroll = () => {
          const max = rd.scrollHeight - rd.clientHeight;
          upd(max > 40 ? rd.scrollTop / max * 100 : 100);
        };
        rd.addEventListener("scroll", onScroll, { passive: true });
        onCleanup(() => rd.removeEventListener("scroll", onScroll));
        onScroll();
      })();
    }
  } else if (isYT) {
    $("#btn-quality").classList.remove("hidden"); $("#btn-quality").textContent = "Auto";
    await loadYTApi();
    if (!window.YT?.Player) { showError("YouTube player failed to load (network?)."); }
    else {
      pl.yt = new YT.Player("yt-player", {
        width: "100%", height: "100%",
        videoId: lec.media_id,
        playerVars: { autoplay: 1, rel: 0, modestbranding: 1, playsinline: 1, controls: 0, disablekb: 1, iv_load_policy: 3, fs: 0 },
        events: {
          onReady: e => {
            if (resumePos) { e.target.seekTo(resumePos, true); toast(`Resumed at ${fmtClock(resumePos)}`); }
            e.target.setVolume(+volEl.value);
            try { e.target.setPlaybackRate?.(curRate); } catch {}
            renderYTQuality();
            refreshVolIcon(true);
          },
          onStateChange: e => {
            if (e.data === 1) setPlayIcon(true); else if (e.data === 2 || e.data === 0) setPlayIcon(false);
            if (e.data === 0) onEnded(); if (e.data === 2) saveProgress(true);
          },
          onError: e => showError("YouTube playback error (code " + e.data + ") — video may be restricted or removed.")
        }
      });
    }
  } else {
    const v = vid();
    if (!v) return;
    v.playbackRate = curRate;
    v.addEventListener("loadedmetadata", () => { if (resumePos) { v.currentTime = resumePos; toast(`Resumed at ${fmtClock(resumePos)}`); } });
    v.addEventListener("play", () => { setPlayIcon(true); poke(); });
    v.addEventListener("pause", () => { setPlayIcon(false); saveProgress(true); });
    v.addEventListener("ended", onEnded);
    v.addEventListener("volumechange", () => refreshVolIcon());
    v.addEventListener("error", () => showError("Stream failed to load. " + (isHLS ? (lec.platform === "pw" ? "Is the PW helper on :8765 running? Try ./start.sh." : "Check your internet connection and press Retry.") : "")));
    v.addEventListener("progress", () => {
      try { const b = v.buffered, d = v.duration, bb = $("#bufbar"); if (b.length && d && bb) bb.style.width = (b.end(b.length - 1) / d * 100) + "%"; } catch {}
    });
    if (isHLS && window.Hls && Hls.isSupported()) {
      $("#btn-quality").classList.remove("hidden"); $("#btn-quality").textContent = "Auto";
      const hls = new Hls({ enableWorker: true, backBufferLength: 90 });
      pl.hls = hls; onCleanup(() => { try { hls.destroy(); } catch {} });
      hls.loadSource(lec.play_url); hls.attachMedia(v);
      hls.on(Hls.Events.MANIFEST_PARSED, (ev, data) => {
        v.playbackRate = curRate;
        v.play().catch(() => {});
        qualMenu.innerHTML = `<button data-lvl="-1" class="on">Auto</button>` + data.levels.map((l, i) =>
          `<button data-lvl="${i}">${l.height ? l.height + "p" : "Level " + (i + 1)}${l.bitrate ? " · " + Math.round(l.bitrate / 1000) + " kbps" : ""}</button>`).join("");
        if (lec.platform === "apna" && data.levels.length <= 1) { $("#btn-quality").classList.add("hidden"); qualMenu.classList.add("hidden"); }
        qualMenu.querySelectorAll("button").forEach(b => b.onclick = () => {
          hls.currentLevel = +b.dataset.lvl;
          qualMenu.querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
          $("#btn-quality").textContent = b.dataset.lvl === "-1" ? "Auto" : (b.textContent.split(" ")[0] || "HD");
          qualMenu.classList.add("hidden"); flash(b.textContent);
        });
      });
      hls.on(Hls.Events.ERROR, (ev, data) => {
        if (!data.fatal) return;
        if (data.type === Hls.ErrorTypes.NETWORK_ERROR) { toast("Stream network error — retrying…", true); setTimeout(() => hls.startLoad(), 2000); }
        else if (data.type === Hls.ErrorTypes.MEDIA_ERROR) { toast("Media error — recovering…", true); hls.recoverMediaError(); }
        else showError("HLS fatal error: " + data.details);
      });
    } else {
      v.src = lec.play_url;
      v.play().catch(() => {});
    }
  }
  /* ---- synced whiteboard (Unacademy) ---- */
  if (wbEligible) {
    wb = createWhiteboard({
      lec, stage, video: vid(), seekTo, flash,
      saveMode: m => { settings.wbMode = m; saveSettings(); },
      onReady: () => { if (curTab === "slides") showTab("slides"); }
    });
    if (wb) {
      pl.wb = wb; window.__wb = wb;
      onCleanup(() => { if (window.__wb === wb) window.__wb = null; try { wb.cleanup(); } catch {} wb = null; });
      wb.load();
    }
  }
  function onEnded() {
    if (pl.endedFired) return; pl.endedFired = true;
    markComplete(); saveProgress(true);
    setPlayIcon(false);
    flash("Lecture complete ✓");
    aiCompleteLecture(lec);
    if (settings.autoplayNext && lec.next_id) {
      const nextId = lec.next_id;
      toast(`Next lecture starting in 2s — <a href="#/watch/${nextId}">play now</a>`);
      setTimeout(() => { if (pl && pl.lec.id === lec.id) goWatch(nextId); }, 2000);
    }
  }
  /* ticker */
  const tick = setInterval(() => {
    if (!pl || pl.lec.id !== lec.id) return;
    const t = pl.time(), d = pl.dur(), dur = d || lec.duration_sec || 0;
    if (dur) {
      const ratio = Math.min(1, Math.max(0, t / dur));
      if (!scrubbing) seekEl.value = Math.round(ratio * 1000);
      seekWrap.style.setProperty("--seek", (ratio * 100).toFixed(2) + "%");
    }
    const tl = $("#time-lbl"); if (tl) tl.innerHTML = `${fmtClock(t)} <span class="sep">/</span> ${fmtClock(dur)}`;
    refreshVolIcon();
    if (pl.loopA != null && pl.loopB != null && t >= pl.loopB) seekTo(pl.loopA);
    if (t > 5) saveProgress(false);
  }, 250);
  onCleanup(() => { clearInterval(tick); saveProgress(true); });

  /* keyboard */
  const keyH = e => {
    if (e.target.closest("input,select,textarea") && e.key !== "Escape") return;
    const k = e.key, kl = k.toLowerCase();
    if (isDoc) {
      if (k === "[") { e.preventDefault(); if (lec.prev_id) goWatch(lec.prev_id); }
      else if (k === "]") { e.preventDefault(); if (lec.next_id) goWatch(lec.next_id); }
      else if (kl === "n") { e.preventDefault(); showTab("notes"); setTimeout(() => $("#note-input")?.focus(), 80); }
      else if (kl === "f") { e.preventDefault(); $("#btn-fs").click(); }
      else if (kl === "t") { e.preventDefault(); $("#btn-theater").click(); }
      return;
    }
    if (k === " " || kl === "k") { e.preventDefault(); playPause(); }
    else if (k === "ArrowLeft" || kl === "j") { e.preventDefault(); seekTo(pl.time() - (e.shiftKey ? 30 : 10)); }
    else if (k === "ArrowRight" || (kl === "l" && !e.ctrlKey)) { e.preventDefault(); seekTo(pl.time() + (e.shiftKey ? 30 : 10)); }
    else if (k === "ArrowUp") { e.preventDefault(); volEl.value = Math.min(100, +volEl.value + 10); volEl.oninput(); }
    else if (k === "ArrowDown") { e.preventDefault(); volEl.value = Math.max(0, +volEl.value - 10); volEl.oninput(); }
    else if (kl === "m") $("#btn-vol").click();
    else if (kl === "f") $("#btn-fs").click();
    else if (kl === "t") $("#btn-theater").click();
    else if (kl === "p" && $("#btn-pip")) $("#btn-pip").click();
    else if (kl === "d") downloadLecture(lec.id);
    else if (kl === "a") $("#btn-A").click();
    else if (kl === "b") $("#btn-B").click();
    else if (e.ctrlKey && kl === "l") { e.preventDefault(); if (pl.loopA != null && pl.loopB != null) { pl.loopA = pl.loopB = null; $("#btn-A").classList.remove("on"); $("#btn-B").classList.remove("on"); setLoopChip(); flash("A–B loop cleared"); } }
    else if (kl === "n") $("#btn-note").click();
    else if (wb && wb.active && k === "PageDown") { e.preventDefault(); wb.nextSlide(); }
    else if (wb && wb.active && k === "PageUp") { e.preventDefault(); wb.prevSlide(); }
    else if (k === "[") { if (lec.prev_id) goWatch(lec.prev_id); }
    else if (k === "]") { if (lec.next_id) goWatch(lec.next_id); }
    else if (k === "<") { const s = +(curRate - 0.25).toFixed(2); if (speeds.includes(s)) applyRate(s); }
    else if (k === ">") { const s = +(curRate + 0.25).toFixed(2); if (speeds.includes(s)) applyRate(s); }
    else if (/^[0-9]$/.test(k)) seekTo(pl.dur() * (+k) / 10);
  };
  document.addEventListener("keydown", keyH);
  onCleanup(() => document.removeEventListener("keydown", keyH));
  window.addEventListener("beforeunload", saveProgress);
  onCleanup(() => window.removeEventListener("beforeunload", saveProgress));
  poke();
}
function goWatch(id) { if (!id) return; saveProgress(true); location.hash = `#/watch/${id}`; }

/* ------------------------------------------------------------- FAVOURITES / CONTINUE / DOWNLOADS */
async function viewFavourites() {
  const lecs = Object.values(store.get(FAV_L, {}));
  const courses = Object.values(store.get(FAV_C, {}));
  $("#app").innerHTML = `<div class="view">
    <div class="page-head">
      <div><div class="eyebrow">Your library</div><h1 class="page-title">Favourites</h1>
        <p class="page-sub">${courses.length} course${courses.length === 1 ? "" : "s"} and ${lecs.length} lecture${lecs.length === 1 ? "" : "s"} saved for later.</p></div>
      <a class="btn ghost sm" href="#/browse">${icoSvg("compass")} Browse courses</a>
    </div>
    <div class="section-head" style="margin-top:8px">
      <div><h2 class="section-title">${icoSvg("book")} Courses</h2><div class="section-sub">${courses.length ? "Jump back into a saved course." : "Star a course from Browse to pin it here."}</div></div>
    </div>
    ${courses.length ? `<div class="grid">${courses.map(courseCard).join("")}</div>`
      : emptyState("book", "No favourite courses yet", "Tap the star on any course card to keep it one click away.", '<a class="btn ghost sm" href="#/browse">Browse courses</a>')}
    <div class="section-head">
      <div><h2 class="section-title">${icoSvg("star")} Lectures</h2><div class="section-sub">${lecs.length ? `${lecs.length} saved lecture${lecs.length === 1 ? "" : "s"}.` : "Star a lecture from any list or the player to add it here."}</div></div>
    </div>
    ${lecs.length ? `<div class="rows">${lecs.map(l => lectureRow(l)).join("")}</div>`
      : emptyState("star", "No favourite lectures yet", "Tap the star on any lecture row or in the player controls to save it here.", '<a class="btn ghost sm" href="#/search">Search lectures</a>')}
  </div>`;
}

function resumeRow(p) {
  const pct = p.dur ? Math.min(100, p.pos / p.dur * 100) : 0, done = pct >= 92;
  let when = ""; try { when = new Date(p.ts).toLocaleDateString("en-IN", { day: "numeric", month: "short" }); } catch {}
  return `<div class="lrow" data-act="watch" data-id="${p.id}" title="Resume lecture">
    <div class="lnum ${done ? "done" : ""}">${done ? icoSvg("check", "ic-sm") : icoSvg("play", "ic-sm fill")}</div>
    <div class="lmain">
      <div class="ltitle">${esc(p.title)}</div>
      <div class="lmeta">
        ${p.course ? `<span class="m">${icoSvg("book")} ${esc(p.course)}</span><span class="sep"></span>` : ""}
        <span class="m">${icoSvg("clock")} ${done ? "Completed" : `${fmtClock(p.pos)} / ${fmtClock(p.dur)}`}</span>
        ${when ? `<span class="sep"></span><span class="m">${icoSvg("calendar")} ${esc(when)}</span>` : ""}
        ${p.platform ? `<span class="sep"></span>${platChip(p.platform)}` : ""}
      </div>
      <div class="pbar" style="margin-top:8px;max-width:420px"><i style="width:${Math.max(pct, 1.5).toFixed(1)}%"></i></div>
    </div>
    <div class="lacts">
      <button class="icobtn" title="Remove from history" data-act="clear-prog" data-id="${p.id}">${icoSvg("x")}</button>
    </div>
  </div>`;
}
function viewContinue() {
  const all = Object.values(store.get(PROG, {})).sort((a, b) => b.ts - a.ts);
  const inProg = all.filter(p => p.dur && p.pos / p.dur < 0.92).length;
  $("#app").innerHTML = `<div class="view">
    <div class="page-head">
      <div><div class="eyebrow">Your library</div><h1 class="page-title">Continue learning</h1>
        <p class="page-sub">${all.length ? `${all.length} lecture${all.length === 1 ? "" : "s"} in your history · ${inProg} in progress.` : "Your resume positions and watch history will appear here."}</p></div>
      ${all.length ? `<button class="icon-act" id="clear-all-prog">${icoSvg("trash")} Clear all history</button>` : ""}
    </div>
    ${all.length ? `<div class="rows">${all.map(resumeRow).join("")}</div>`
      : emptyState("history", "Nothing watched yet", "Open any lecture — StudyHub remembers where you stopped and lets you resume from the course page or here.", '<a class="btn ghost sm" href="#/browse">Browse courses</a>')}
  </div>`;
  const c = $("#clear-all-prog");
  if (c) c.onclick = () => { store.set(PROG, {}); updateNavCounts(); viewContinue(); };
}

let dlTimer = null;
async function viewDownloads() {
  clearInterval(dlTimer); dlTimer = null;
  $("#app").innerHTML = `<div class="view">
    <div class="page-head">
      <div><div class="eyebrow">Offline library</div><h1 class="page-title">Downloads</h1>
        <p class="page-sub">Files save to <code>~/StudyHub/downloads/</code> — HLS → MP4 remux, YouTube → MP4 up to 1080p, MP4/WebM → direct copy, audio lectures → original file, PDF &amp; text lectures → the document itself.</p></div>
      <button class="icon-act" id="open-folder">${icoSvg("folder")} Open downloads folder</button>
    </div>
    <div class="dl-note">${icoSvg("info")}<div>Up to 2 downloads run in parallel. Use <b>Save file</b> once a job finishes to copy it from the local server to your device. Failed jobs keep their error below — retry from any lecture.</div></div>
    <div id="dl-list"><div class="loading"><span class="spinner"></span>Loading downloads…</div></div>
  </div>`;
  const of = $("#open-folder");
  if (of) of.onclick = async () => { try { await api("/api/open-downloads", { method: "POST" }); toast("Opening downloads folder…"); } catch (e) { toast(esc(e.message), true); } };
  const STATUS = { queued: ["clock", "Queued"], downloading: ["download", "Downloading"], done: ["check-circle", "Done"], error: ["alert", "Failed"], cancelled: ["x", "Cancelled"] };
  async function renderList() {
    let jobs;
    try { jobs = await api("/api/downloads"); } catch { return false; }
    const list = $("#dl-list"); if (!list) return false;
    list.innerHTML = jobs.length ? jobs.map(j => {
      const st = STATUS[j.status] || ["clock", j.status];
      return `<div class="dlrow ${esc(j.platform || "")}">
        <div class="dl-ico">${icoSvg(j.status === "done" ? "check-circle" : "film")}</div>
        <div class="dlmain">
          <div class="ltitle">${esc(j.title || j.file_name || "Download")}</div>
          <div class="dlmeta">
            ${j.platform ? platChip(j.platform) : ""}
            <span class="dl-status ${esc(j.status)}">${icoSvg(st[0], "ic-xs")} ${esc(st[1])}</span>
            ${j.status === "downloading" ? `<span>· ${j.progress || 0}%${j.speed ? " · " + esc(j.speed) : ""}</span>` : ""}
            ${j.status === "done" && j.size_mb ? `<span>· ${j.size_mb} MB</span>` : ""}
            ${j.error ? `<span style="color:var(--danger)">· ${esc(j.error)}</span>` : ""}
            <span class="mut" style="font-family:var(--mono);font-size:10.5px">· ${esc((j.file_name || "").slice(-38))}</span>
          </div>
          ${["downloading", "queued"].includes(j.status) ? `<div class="pbar"><i style="width:${j.progress || 0}%"></i></div>` : ""}
        </div>
        <div class="dl-actions">
          ${j.status === "done" && j.exists ? `<a class="btn sm" href="/api/downloads/${encodeURIComponent(j.job_id)}/file">${icoSvg("download")} Save file</a>` : ""}
          ${["downloading", "queued"].includes(j.status) ? `<button class="btn ghost sm" data-act="dl-cancel" data-job="${esc(j.job_id)}">Cancel</button>` : ""}
          <button class="icobtn" title="Delete job &amp; file" data-act="dl-del" data-job="${esc(j.job_id)}">${icoSvg("trash")}</button>
        </div>
      </div>`;
    }).join("") : emptyState("download", "No downloads yet", "Hit Download on any lecture or from inside the player — it will be queued here.", '<a class="btn ghost sm" href="#/browse">Browse courses</a>');
    pollBadge();
    return jobs.some(j => ["downloading", "queued"].includes(j.status));
  }
  const active = await renderList();
  if (active) dlTimer = setInterval(async () => { if (!(await renderList().catch(() => false))) { clearInterval(dlTimer); dlTimer = null; } }, 3000);
  onCleanup(() => { clearInterval(dlTimer); dlTimer = null; });
}

/* ------------------------------------------------------------- router */
function parseHash() {
  const h = location.hash.replace(/^#/, "") || "/";
  const [path, qs] = h.split("?");
  const params = Object.fromEntries(new URLSearchParams(qs || ""));
  const seg = path.split("/").filter(Boolean).map(s => { try { return decodeURIComponent(s); } catch { return s; } });
  return { seg, params };
}
const CRUMBS = { home: "Home", browse: "Browse courses", search: "Search lectures", favourites: "Favourites", continue: "Continue learning", downloads: "Downloads", course: "Course", watch: "Watch", notes: "AI Notes", note: "Notebook", merged: "Combined notebook", study: "Study Suite", "ai-settings": "AI Settings" };
async function render() {
  runCleanups();
  onBrowseStateChange = null; browsePageGo = null;
  const { seg, params } = parseHash();
  const view = seg[0] || "home";
  const navKey = (view === "course" || view === "watch") ? "browse" : (view === "note" || view === "merged") ? "notes" : view;
  $$(".side-nav a").forEach(a => a.classList.toggle("act", a.dataset.nav === navKey));
  const crumb = $("#top-crumb"); if (crumb) crumb.textContent = CRUMBS[view] || "StudyHub";
  $("#shortcuts-modal")?.classList.add("hidden");
  closeSidebar();
  try {
    if (view === "home") await viewHome();
    else if (view === "browse") await viewBrowse(params);
    else if (view === "course") await viewCourse(seg[1] || "", seg[2] || "");
    else if (view === "watch") await viewWatch(+seg[1]);
    else if (view === "search") await viewSearch(params.q || "");
    else if (view === "favourites") await viewFavourites();
    else if (view === "continue") viewContinue();
    else if (view === "downloads") await viewDownloads();
    else if (view === "notes") await viewNotes(params);
    else if (view === "note") await viewNote(seg[1] || "");
    else if (view === "merged") await viewMerged(seg[1] || "");
    else if (view === "study") await viewStudy(params);
    else if (view === "ai-settings") await viewAISettings();
    else { location.hash = "#/"; return; }
    if (view === "course" && courseSt.meta && crumb) crumb.textContent = courseSt.meta.course || "Course";
    if (view === "watch" && pl?.lec && crumb) crumb.textContent = pl.lec.course || "Watch";
  } catch (e) {
    $("#app").innerHTML = `<div class="view" style="max-width:600px;margin:40px auto">${emptyState("alert", "Something went wrong", esc(e.message), '<a class="btn ghost sm" href="#/">Go home</a>')}</div>`;
  }
  updateNavCounts();
  window.scrollTo({ top: 0 });
}
window.addEventListener("hashchange", render);

/* ------------------------------------------------------------- global clicks */
document.addEventListener("click", async e => {
  if (e.target.closest("[data-close-modal]")) { closeShortcuts(); return; }
  const el = e.target.closest("[data-act]");
  if (!el) return;
  const act = el.dataset.act;
  try {
    if (act === "open-shortcuts") openShortcuts();
    else if (act === "toggle-theme") toggleTheme();
    else if (act === "watch") goWatch(+el.dataset.id);
    else if (act === "dl") { e.stopPropagation(); downloadLecture(+el.dataset.id); }
    else if (act === "fav-lec") { e.stopPropagation(); await toggleFavLecture(+el.dataset.id); }
    else if (act === "fav-course") { e.stopPropagation(); await toggleFavCourse(el.dataset.platform, el.dataset.uid); }
    else if (act === "course") location.hash = `#/course/${encodeURIComponent(el.dataset.platform)}/${encodeURIComponent(el.dataset.uid)}`;
    else if (act === "goal") location.hash = `#/browse?platform=${encodeURIComponent(el.dataset.platform)}&goal=${encodeURIComponent(el.dataset.goal)}`;
    else if (act === "slides") { e.stopPropagation(); window.open(`/api/slides?u=${encodeURIComponent(el.dataset.url)}`, "_blank"); }
    else if (act === "copy") { await navigator.clipboard.writeText(el.dataset.url); toast("Stream link copied"); }
    else if (act === "open-orig") {
      const l = await api(`/api/lecture/${el.dataset.id}`);
      const url = l.link_type === "HLS" && l.platform === "pw" ? `http://localhost:8765/player.html?folder=${(l.play_url.match(/hls\/([^/]+)/) || [])[1] || ""}&rendition=720` : l.play_url;
      window.open(url, "_blank");
    }
    else if (act === "page") { if (browsePageGo) await browsePageGo(+el.dataset.p); }
    else if (act === "rm-filter") {
      if (!onBrowseStateChange) return;
      const k = el.dataset.key;
      if (k === "platform") { browse.platform = ""; browse.goal = browse.teacher = browse.subject = ""; }
      else if (k === "goal") { browse.goal = ""; browse.teacher = browse.subject = ""; }
      else if (k === "teacher") { browse.teacher = ""; browse.subject = ""; }
      else if (k === "sort") browse.sort = "lectures";
      else browse[k] = "";
      await onBrowseStateChange();
    }
    else if (act === "clear-filters") {
      if (!onBrowseStateChange) return;
      Object.assign(browse, { platform: "", goal: "", teacher: "", subject: "", q: "", sort: "lectures", page: 1 });
      await onBrowseStateChange();
    }
    else if (act === "go-search") { const q = el.dataset.q || ""; if (q) location.hash = `#/search?q=${encodeURIComponent(q)}`; }
    else if (act === "search-suggest") {
      const q = el.dataset.q || "", sq = $("#sq");
      if (sq) { sq.value = q; sq.dispatchEvent(new Event("input", { bubbles: true })); sq.focus(); }
      else if (q) location.hash = `#/search?q=${encodeURIComponent(q)}`;
    }
    else if (act === "clear-prog") { e.stopPropagation(); const all = store.get(PROG, {}); delete all[el.dataset.id]; store.set(PROG, all); updateNavCounts(); viewContinue(); }
    else if (act === "dl-cancel") { await api(`/api/downloads/${encodeURIComponent(el.dataset.job)}/cancel`, { method: "POST" }); viewDownloads(); }
    else if (act === "dl-del") { await api(`/api/downloads/${encodeURIComponent(el.dataset.job)}`, { method: "DELETE" }); viewDownloads(); }
  } catch (err) { toast(esc(err.message), true); }
});

/* ------------------------------------------------------------- theme + activity + insights + command palette (v7) */
const ACT = "sh_activity", THEME_KEY = "sh_theme", CMDK_RECENT = "sh_cmdk_recent";
const dayKey = (ts = Date.now()) => { const d = new Date(ts); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

function trackWatch(sec) {
  sec = Math.max(0, Math.min(90, +sec || 0));
  if (sec < 1) return;
  const a = store.get(ACT, {});
  const k = dayKey();
  a[k] = Math.round(((a[k] || 0) + sec / 60) * 10) / 10;
  const keys = Object.keys(a).sort();
  while (keys.length > 90) delete a[keys.shift()];
  store.set(ACT, a);
}

function insightsData() {
  const act = store.get(ACT, {});
  const today = dayKey(), yesterday = dayKey(Date.now() - 864e5);
  let streak = 0;
  for (let i = 0; i < 366; i++) {
    const k = dayKey(Date.now() - i * 864e5);
    if ((act[k] || 0) >= 0.5) streak++;
    else if (i === 0 && (act[yesterday] || 0) >= 0.5) continue; // today not started yet — streak may continue from yesterday
    else if (i === 0) { if (!(act[today] >= 0.5) && (act[yesterday] || 0) >= 0.5) continue; break; }
    else break;
  }
  const week = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(Date.now() - (6 - i) * 864e5);
    return { key: dayKey(d.getTime()), lbl: "SMTWTFS"[d.getDay()], min: act[dayKey(d.getTime())] || 0 };
  });
  const weekMin = Math.round(week.reduce((s, d) => s + d.min, 0));
  const done = Object.values(store.get(PROG, {})).filter(p => p.dur && p.pos / p.dur >= 0.92).length;
  return { streak, week, weekMin, done, todayMin: Math.round((act[today] || 0)) };
}

function insightsHtml() {
  const d = insightsData();
  const maxMin = Math.max(10, ...d.week.map(x => x.min));
  return `<div class="insights">
    <div class="insight flame"><div class="insight-top">${icoSvg("flame", "ic-xs")} Study streak</div><b>${d.streak} day${d.streak === 1 ? "" : "s"}</b><small>${d.streak > 0 ? "Keep it alive today" : "Watch a lecture to start one"}</small></div>
    <div class="insight clock"><div class="insight-top">${icoSvg("clock", "ic-xs")} This week</div><b>${d.weekMin >= 60 ? `${Math.floor(d.weekMin / 60)}h ${d.weekMin % 60}m` : `${d.weekMin} min`}</b><small>${d.todayMin} min today</small></div>
    <div class="insight check"><div class="insight-top">${icoSvg("check-circle", "ic-xs")} Completed</div><b>${fmtNum(d.done)}</b><small>lectures finished</small></div>
    <div class="insight chart"><div class="insight-top">${icoSvg("activity", "ic-xs")} Last 7 days</div>
      <div class="insight-week">${d.week.map((x, i) => `<i style="height:${Math.max(6, Math.round(x.min / maxMin * 100))}%" class="${i === 6 ? "today" : ""}" title="${x.lbl} · ${Math.round(x.min)} min"></i>`).join("")}</div>
      <div class="insight-week-lbl">${d.week.map(x => `<span>${x.lbl}</span>`).join("")}</div>
    </div>
  </div>`;
}

/* ---- theme ---- */
function currentTheme() { return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark"; }
function refreshThemeUi() {
  const btn = $("#theme-btn");
  if (btn) btn.innerHTML = icoSvg(currentTheme() === "light" ? "moon" : "sun");
  const mc = document.querySelector('meta[name="theme-color"]');
  if (mc) mc.setAttribute("content", currentTheme() === "light" ? "#f3f5fb" : "#070a11");
}
function setTheme(t, persist = true) {
  if (t === "system") t = matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
  const root = document.documentElement;
  root.classList.add("theme-anim");
  if (t === "light") root.setAttribute("data-theme", "light"); else root.removeAttribute("data-theme");
  setTimeout(() => root.classList.remove("theme-anim"), 400);
  if (persist) localStorage.setItem(THEME_KEY, t);
  refreshThemeUi();
}
function toggleTheme() {
  const next = currentTheme() === "light" ? "dark" : "light";
  setTheme(next);
  toast(next === "light" ? "Light theme on" : "Dark theme on");
}

/* ---- command palette (Ctrl+K) ---- */
let cmdk = null;
function cmdkNavItems() {
  return [
    { ico: "home", t: "Home", s: "Dashboard · continue watching", run: () => location.hash = "#/" },
    { ico: "compass", t: "Browse courses", s: "Filter by platform, goal, teacher", run: () => location.hash = "#/browse" },
    { ico: "search", t: "Search lectures", s: "Full-text search across the library", run: () => location.hash = "#/search" },
    { ico: "play", t: "Continue learning", s: "Lectures in progress", run: () => location.hash = "#/continue" },
    { ico: "star", t: "Favourites", s: "Your starred lectures & courses", run: () => location.hash = "#/favourites" },
    { ico: "download", t: "Downloads", s: "Offline lecture downloads", run: () => location.hash = "#/downloads" },
    { ico: "bookOpen", t: "AI Notes", s: "Handwritten notebooks library", run: () => location.hash = "#/notes" },
    { ico: "gear", t: "AI Settings", s: "Providers, panel, evidence mode", run: () => location.hash = "#/ai-settings" },
  ];
}
function cmdkActionItems() {
  return [
    { ico: currentTheme() === "light" ? "moon" : "sun", t: `Switch to ${currentTheme() === "light" ? "dark" : "light"} theme`, s: "Ctrl+J", run: toggleTheme },
    { ico: "keyboard", t: "Keyboard shortcuts", s: "?", run: () => openShortcuts() },
  ];
}
function cmdkOpen(prefill = "") {
  if (cmdk) { const q = $("#cmdk-q"); if (q) { q.focus(); q.select(); } return; }
  const ov = document.createElement("div");
  ov.className = "cmdk";
  ov.innerHTML = `<div class="cmdk-card" role="dialog" aria-label="Command palette">
    <div class="cmdk-input-row">${icoSvg("search")}<input id="cmdk-q" placeholder="Search lectures, courses, jump anywhere…" autocomplete="off" spellcheck="false"><kbd>Esc</kbd></div>
    <div class="cmdk-body" id="cmdk-body"></div>
    <div class="cmdk-foot"><span><kbd>↑</kbd><kbd>↓</kbd> navigate</span><span><kbd>Enter</kbd> open</span><span><kbd>Esc</kbd> close</span><span style="margin-left:auto">${icoSvg("sparkles", "ic-xs")} StudyHub palette</span></div>
  </div>`;
  document.body.appendChild(ov);
  const q = ov.querySelector("#cmdk-q"), body = ov.querySelector("#cmdk-body");
  cmdk = { ov, q, body, items: [], sel: 0, searchTimer: null, recent: store.get(CMDK_RECENT, []) };

  const paint = (groups) => {
    cmdk.items = [];
    const html = [];
    for (const [label, entries] of groups) {
      if (!entries.length) continue;
      html.push(`<div class="cmdk-group">${label}</div>`);
      for (const it of entries) {
        const idx = cmdk.items.length;
        cmdk.items.push(it);
        html.push(`<div class="cmdk-item ${idx === 0 ? "sel" : ""}" data-i="${idx}">
          <span class="cmdk-ico">${icoSvg(it.ico || "play")}</span>
          <span class="cmdk-txt"><span class="cmdk-t">${esc(it.t)}</span>${it.s ? `<span class="cmdk-s">${esc(it.s)}</span>` : ""}</span>
          <span class="cmdk-go">${icoSvg("arrow-right", "ic-sm")}</span></div>`);
      }
    }
    body.innerHTML = html.join("") || `<div class="cmdk-empty">No matches — try a lecture title or teacher name.</div>`;
    body.querySelectorAll(".cmdk-item").forEach(el => {
      el.onclick = () => cmdkRun(+el.dataset.i);
      el.onmousemove = () => { if (cmdk.sel !== +el.dataset.i) { cmdk.sel = +el.dataset.i; cmdkPaintSel(); } };
    });
    cmdk.sel = 0;
  };
  const cmdkPaintSel = () => {
    body.querySelectorAll(".cmdk-item").forEach(el => el.classList.toggle("sel", +el.dataset.i === cmdk.sel));
    body.querySelector(".cmdk-item.sel")?.scrollIntoView({ block: "nearest" });
  };
  const defaultGroups = () => {
    const recents = cmdk.recent.slice(0, 4).map(qq => ({ ico: "history", t: qq, s: "recent search", run: () => { location.hash = `#/search?q=${encodeURIComponent(qq)}`; } }));
    return [["Quick actions", cmdkActionItems()], ...(recents.length ? [["Recent", recents]] : []), ["Go to", cmdkNavItems()]];
  };
  cmdk.defaultGroups = defaultGroups;
  cmdk.paintGroups = paint;
  paint(defaultGroups());

  const runSearch = debounce(async (v) => {
    if (!cmdk || $("#cmdk-q")?.value.trim() !== v) return;
    try {
      const r = await api(`/api/search?q=${encodeURIComponent(v)}&per=6`);
      const lecs = (r.items || []).map(l => ({
        ico: l.platform === "pw" ? "atom" : l.platform === "una" ? "sigma" : "cpu",
        t: l.title, s: `${PLAT_NAMES[l.platform] || ""} · ${l.course || ""}${l.teacher ? " · " + l.teacher : ""} · ${fmtDur(l.duration_sec)}`,
        run: () => { location.hash = `#/watch/${l.id}`; }
      }));
      if (cmdk?.q.value.trim() !== v) return;
      const first = [{ ico: "search", t: `Search for “${trunc(v, 34)}”`, s: "full-text library search", run: () => { cmdkSaveRecent(v); location.hash = `#/search?q=${encodeURIComponent(v)}`; } }];
      paint([["Lectures", lecs.length ? first.concat(lecs) : first], ["Go to", cmdkNavItems()]]);
    } catch { /* keep default groups */ }
  }, 260);
  cmdk.runSearch = runSearch;

  q.value = prefill;
  q.addEventListener("input", () => {
    const v = q.value.trim();
    if (!v) { paint(defaultGroups()); return; }
    paint([["Search", [{ ico: "search", t: `Search for “${trunc(v, 34)}”`, s: "full-text library search", run: () => { cmdkSaveRecent(v); location.hash = `#/search?q=${encodeURIComponent(v)}`; } }]]]);
    runSearch(v);
  });
  const cmdkSaveRecent = (v) => {
    cmdk.recent = [v, ...cmdk.recent.filter(x => x !== v)].slice(0, 6);
    store.set(CMDK_RECENT, cmdk.recent);
  };
  cmdk.saveRecent = cmdkSaveRecent;

  const cmdkRun = (i) => {
    const it = cmdk.items[i];
    if (!it) return;
    const v = q.value.trim();
    if (v) cmdkSaveRecent(v);
    cmdkClose();
    try { it.run(); } catch (e) { toast(esc(e.message), true); }
  };
  cmdk.run = cmdkRun;

  ov.addEventListener("mousedown", e => { if (e.target === ov) cmdkClose(); });
  q.addEventListener("keydown", e => {
    if (e.key === "ArrowDown") { e.preventDefault(); cmdk.sel = (cmdk.sel + 1) % Math.max(1, cmdk.items.length); cmdkPaintSel(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); cmdk.sel = (cmdk.sel - 1 + cmdk.items.length) % Math.max(1, cmdk.items.length); cmdkPaintSel(); }
    else if (e.key === "Enter") { e.preventDefault(); cmdkRun(cmdk.sel); }
    else if (e.key === "Escape") { e.preventDefault(); cmdkClose(); }
  });
  body.addEventListener("click", e => { const el = e.target.closest(".cmdk-item"); if (el) cmdkRun(+el.dataset.i); });
  setTimeout(() => q.focus(), 30);
}
function cmdkClose() {
  if (!cmdk) return;
  cmdk.ov.remove();
  cmdk = null;
}

/* ---- PWA ---- */
if ("serviceWorker" in navigator && location.protocol !== "file:") {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

/* ------------------------------------------------------------- chrome / boot */
function openShortcuts() { $("#shortcuts-modal")?.classList.remove("hidden"); }
function closeShortcuts() { $("#shortcuts-modal")?.classList.add("hidden"); }
function closeSidebar() { $("#sidebar")?.classList.remove("open"); $("#sidebar-backdrop")?.classList.remove("show"); }
$("#shortcuts-modal")?.addEventListener("click", e => { if (e.target.id === "shortcuts-modal") closeShortcuts(); });
$("#menu-btn")?.addEventListener("click", () => { $("#sidebar").classList.toggle("open"); $("#sidebar-backdrop").classList.toggle("show"); });
$("#sidebar-backdrop")?.addEventListener("click", closeSidebar);
$("#sidebar")?.addEventListener("click", e => { if (e.target.closest("a")) closeSidebar(); });
$("#global-q").addEventListener("keydown", e => {
  if (e.key === "Enter") {
    const v = e.target.value.trim();
    if (v) { location.hash = `#/search?q=${encodeURIComponent(v)}`; e.target.blur(); }
  }
});
document.addEventListener("keydown", e => {
  const typing = e.target.closest?.("input,select,textarea");
  if (e.key === "/" && !typing) { e.preventDefault(); const g = $("#global-q"); if (g) { g.focus(); g.select?.(); } }
  else if (e.key === "?" && !typing) { const m = $("#shortcuts-modal"); m?.classList.toggle("hidden"); }
  else if (e.key === "Escape") { closeShortcuts(); closeSidebar(); cmdkClose(); }
  else if ((e.ctrlKey || e.metaKey) && (e.key === "k" || e.key === "K")) { e.preventDefault(); cmdk ? cmdkClose() : cmdkOpen(); }
  else if ((e.ctrlKey || e.metaKey) && (e.key === "j" || e.key === "J")) { e.preventDefault(); toggleTheme(); }
});
$("#cmdk-btn")?.addEventListener("click", () => cmdkOpen());

async function healthCheck() {
  try {
    const h = await api("/api/health");
    const dot = $("#pw-dot"); if (!dot) return;
    dot.className = "pw-dot " + (h.pw_player_8765 ? "ok" : "bad");
    dot.innerHTML = `<i></i>${h.pw_player_8765 ? "PW engine online · :8765" : "PW engine offline"}`;
    $("#pw-banner").classList.toggle("hidden", !!h.pw_player_8765);
  } catch {}
}
hydrateIcons();
refreshThemeUi();
healthCheck(); pollBadge(); updateNavCounts(); render();
setInterval(healthCheck, 30000);
