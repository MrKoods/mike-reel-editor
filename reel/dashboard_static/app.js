// Mike Reel Dashboard: board + reel page. Talks to reel/dashboard.py. No libraries.
"use strict";

const STATUS = { waiting: "Waiting for you", hold: "HOLD", failed: "Failed", claude: "Needs Claude", ready: "Ready to run" };
const DEC = [["keep", "Keep"], ["cut", "Cut"], ["unsure", "Not sure"]];
let BOARD = null, REEL = null, boardTimer = null;

// ---------- helpers ----------
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtT = t => (t == null ? "" : `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`);
const fmtLen = s => (s ? `${Math.round(s)} s` : "");

async function api(path, body) {
  const opt = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json", "X-Reel-Dashboard": "1" }, body: JSON.stringify(body),
  };
  const r = await fetch(path, opt);
  const j = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
  if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`);
  return j;
}

function toast(msg, err) {
  const t = $("#toast");
  t.textContent = msg; t.className = "toast" + (err ? " err" : "");
  clearTimeout(t._h); t._h = setTimeout(() => t.classList.add("hidden"), err ? 6000 : 2200);
}

function modal(html) {
  $("#modal-box").innerHTML = html;
  $("#modal").classList.remove("hidden");
}
function closeModal() { $("#modal").classList.add("hidden"); $("#modal-box").innerHTML = ""; }

// ---------- routing ----------
window.addEventListener("hashchange", route);
route();

function route() {
  clearInterval(boardTimer);
  const h = decodeURIComponent(location.hash.slice(1));
  const m = h.match(/^\/reel\/([^/]+)(?:\/(.+))?$/);
  if (m) return showReel(m[1], m[2] || "");
  showBoard();
  boardTimer = setInterval(() => { if ($("#modal").classList.contains("hidden")) showBoard(true); }, 10000);
}

// ---------- top bar ----------
function renderTop(b) {
  const waiting = b.waiting.filter(w => w.status === "waiting").length;
  const holds = b.waiting.filter(w => w.status === "hold" || w.status === "failed").length;
  const doc = b.doctor;
  const inbox = b.inbox;
  $("#topstats").innerHTML = `
    <button class="stat ${inbox.ok ? (inbox.count ? "warn" : "") : "bad"}" id="t-inbox" title="${esc(inbox.ok ? inbox.names.join(", ") : inbox.error)}">
      Inbox: <b>${inbox.ok ? inbox.count : "?"}</b>${inbox.ok ? " new" : " (Drive not found)"}</button>
    <a class="stat ${waiting ? "warn" : ""}" href="#/">Waiting for you: <b>${waiting}</b></a>
    ${holds ? `<a class="stat bad" href="#/">HOLD / failed: <b>${holds}</b></a>` : ""}
    <button class="stat ${doc.ok ? "ok" : "bad"}" id="t-doc" title="Click to run reel doctor again">
      Doctor: <b>${doc.ok ? "all ok" : doc.bad.length + " to fix"}</b></button>
    ${b.running.length ? `<span class="stat run">Running: ${b.running.map(r => esc(r.step + " " + (r.job === "*" ? "" : r.job.replace(/^.*_/, "")))).join(", ")}</span>` : ""}`;
  $("#t-doc").onclick = () => showDoctor(doc);
  $("#t-inbox").onclick = () => showInbox(inbox);
}

function showDoctor(doc) {
  modal(`<h2>reel doctor</h2><p class="muted">Checked ${esc(doc.at)}</p>
    <div class="kv">${doc.rows.map(r => `<span>${r.ok ? "✅" : "❌"} ${esc(r.name)}</span><span class="muted">${esc(r.detail)}</span>`).join("")}</div>
    <div class="foot"><button class="btn" id="m-re">Check again</button><button class="btn primary" id="m-x">Close</button></div>`);
  $("#m-x").onclick = closeModal;
  $("#m-re").onclick = async () => {
    $("#m-re").disabled = true; $("#m-re").textContent = "Checking…";
    try { const r = await api("/api/doctor", {}); BOARD.doctor = r.doctor; BOARD.inbox = r.inbox; renderTop(BOARD); showDoctor(r.doctor); }
    catch (e) { toast(e.message, true); }
  };
}

function showInbox(inbox) {
  if (!inbox.ok) return modal(`<h2>Inbox</h2><p>${esc(inbox.error)}</p><div class="foot"><button class="btn primary" onclick="closeModal()">Close</button></div>`);
  modal(`<h2>Drive “1 Inbox”: ${inbox.count} new clip${inbox.count === 1 ? "" : "s"}</h2>
    ${inbox.count ? `<ul>${inbox.names.map(n => `<li>${esc(n)}</li>`).join("")}</ul>
    <p>Intake makes a working copy of each clip and moves the original to Raw Archive (it's never edited there).
    Then each new clip needs <b>log</b>, and Claude does <b>select</b>. Or just tell Claude Code “edit the inbox”.</p>` : "<p>Nothing new.</p>"}
    <div class="foot"><button class="btn" id="m-x">Close</button>
    ${inbox.count ? `<button class="btn primary" id="m-go">Run intake</button>` : ""}</div>`);
  $("#m-x").onclick = closeModal;
  if (inbox.count) $("#m-go").onclick = () => runStep({ step: "intake", job: "", reel: "" }, () => showBoard());
}

// ---------- board ----------
async function showBoard(quiet) {
  let b;
  try { b = await api("/api/board"); } catch (e) { if (!quiet) $("#app").innerHTML = `<p class="pad">${esc(e.message)}</p>`; return; }
  if (location.hash && location.hash !== "#/" && location.hash !== "#") return;
  BOARD = b;
  renderTop(b);
  const cardsAt = s => b.cards.filter(c => c.current === s);
  const check = b.checklist.map(r => {
    const icon = { done: "✅", now: "▶", next: "⏭", todo: "⬜" }[r.mark];
    const st = Object.entries(r.statuses).map(([k, v]) => `${v} ${STATUS[k] ? STATUS[k].toLowerCase() : k}`).join(", ");
    const counts = r.step === "feedback" ? (r.here ? `${r.here} in review` : "") : `${r.done}/${r.total} done`;
    return `<div class="ck ${r.mark}"><div class="n">${icon} ${r.n} · ${r.mark === "todo" ? "" : r.mark}</div>
      <div class="t">${esc(r.label)}</div><div class="c">${counts}${st ? "<br>" + esc(st) : ""}</div></div>`;
  }).join("");
  const waiting = b.waiting.length ? `<details class="waiting" open><summary>Waiting for you / blocked (${b.waiting.length})</summary><ul>${
    b.waiting.map(w => `<li><a href="#/reel/${encodeURIComponent(w.key)}">${esc(w.clip)}${w.reel ? " · " + esc(w.reel) : ""}</a>
      <span class="pill s-${w.status}">${STATUS[w.status]}</span> ${esc(w.reason)}</li>`).join("")}</ul></details>` : "";
  const cols = b.steps.map(s => {
    const cs = cardsAt(s.step);
    const groups = {};
    cs.forEach(c => (groups[c.script || c.key] = groups[c.script || c.key] || []).push(c));
    const body = Object.entries(groups).map(([sid, list]) => {
      const total = (b.alternates[sid] || []).length;
      if (list.length === 1 && total < 2) return cardHtml(list[0]);
      return `<div class="group"><div class="gh"><b>${esc(sid)}</b> · ${esc(list[0].topic)} · ${total || list.length} takes</div>
        ${list.map(cardHtml).join("")}</div>`;
    }).join("");
    return `<div class="col"><h3><span>${s.n} ${esc(s.label)}</span><span class="cnt">${cs.length}</span></h3>${body}</div>`;
  }).join("");
  $("#app").innerHTML = `<div class="check">${check}</div>${waiting}<div class="board">${cols}</div>`;
  document.querySelectorAll(".card").forEach(el => el.onclick = e => {
    if (e.target.closest(".star")) return;
    location.hash = "#/reel/" + el.dataset.key;
  });
  document.querySelectorAll(".card .star").forEach(el => el.onclick = async e => {
    e.stopPropagation();
    try { await api("/api/preferred", { job: el.dataset.job, reel: el.dataset.reel }); showBoard(true); }
    catch (err) { toast(err.message, true); }
  });
}

function cardHtml(c) {
  const badges = [];
  if (c.length) badges.push(`<span class="pill b-len">${fmtLen(c.length)}</span>`);
  if (c.flags) badges.push(`<span class="pill b-flag">⚠ ${c.flags} flag${c.flags > 1 ? "s" : ""}</span>`);
  if (c.look) badges.push(`<span class="pill b-look">LOOK AT ${c.look}${c.look_open < c.look ? ` (${c.look - c.look_open} decided)` : ""}</span>`);
  if (c.stale.length) badges.push(`<span class="pill b-stale">out of date: ${esc(c.stale.join(", "))}</span>`);
  if (c.notes) badges.push(`<span class="pill b-stale">✎ notes</span>`);
  const star = c.reel ? `<button class="star ${c.preferred ? "on" : ""}" title="Preferred take" data-job="${esc(c.job)}" data-reel="${esc(c.reel)}">★</button>` : "";
  return `<div class="card" data-key="${encodeURIComponent(c.job)}${c.reel ? "/" + encodeURIComponent(c.reel) : ""}">
    <div class="row1"><span class="clip">${esc(c.clip)}</span>${star}</div>
    <div class="topic">${c.script ? `<b>${esc(c.script)}</b> · ` : ""}${esc(c.topic || "no script yet")}</div>
    <div class="badges"><span class="pill s-${c.status}">${STATUS[c.status] || esc(c.status)}</span>${badges.join("")}</div>
    <div class="why">${esc(c.reason)}</div></div>`;
}

// ---------- reel page ----------
let VID = null, curVideo = null, rafId = null, curTab = "review";

async function showReel(job, reel, keepVideo) {
  let d;
  try { d = await api(`/api/reel?job=${encodeURIComponent(job)}&reel=${encodeURIComponent(reel)}`); }
  catch (e) { $("#app").innerHTML = `<p class="pad">${esc(e.message)} · <a href="#/">back to the board</a></p>`; return; }
  const prevTime = keepVideo && VID ? VID.currentTime : 0;
  const prevKey = keepVideo ? curVideo?.key : null;
  REEL = d;
  if (!BOARD) api("/api/board").then(b => { BOARD = b; renderTop(b); }).catch(() => {});
  const c = d.card;
  const track = c.steps.map(s => `<span class="tk ${s.state} ${s.step === c.current ? "cur" : ""}" title="${esc(s.why || s.at || "")}">${
    { done: "✓ ", stale: "↻ ", hold: "⛔ ", waiting: "… ", error: "✗ " }[s.state] || ""}${esc(cap(s.step))}${s.state === "stale" ? " (out of date)" : ""}</span>`).join("");
  const btns = d.actions.map(a => `<button class="btn ${a.current && a.enabled ? "primary" : ""}" data-step="${a.step}" ${a.enabled ? "" : "disabled"}
      title="${esc(a.enabled ? a.confirm : a.why)}">${esc(a.label)}</button>`).join("");
  const blocked = [...new Set(d.actions.filter(a => !a.enabled && /HOLD/.test(a.why)).map(a => a.why))];
  const staleNote = c.steps.filter(s => s.state === "stale").map(s => `<div class="blocked" style="color:var(--amber)">↻ ${esc(cap(s.step))} is out of date: ${esc(s.why)}</div>`).join("");
  const claude = c.prompt ? `<div class="claude"><b>Needs Claude:</b> ${esc(c.reason)}. Copy this into Claude Code:
      <code id="prompt">${esc(c.prompt)}</code><button class="btn" id="copy">Copy</button></div>` : "";
  const star = d.reel ? `<button class="btn" id="pref">${c.preferred ? "★ Preferred take" : "☆ Mark as preferred take"}</button>` : "";

  $("#app").innerHTML = `<div class="reel">
    <div class="reel-head"><a href="#/">← Board</a>
      <h1>${esc(d.clip)}${d.reel ? " · " + esc(d.reel) : ""} <span class="muted" style="font-weight:400">${esc(d.title || (d.script || {}).topic || "")}</span></h1>
      <span class="pill s-${c.status}">${STATUS[c.status]}</span><span class="muted">${esc(c.reason)}</span>${star}</div>
    <div class="track">${track}</div>
    <div class="actions"><b>Steps</b> <span class="muted">(each asks before it runs; one at a time per clip)</span>
      <div class="btns">${btns}</div>${blocked.map(b => `<div class="blocked">⛔ ${esc(b)}</div>`).join("")}${staleNote}${claude}
      ${d.running.length ? `<div class="blocked" style="color:var(--purple)">Running now: ${d.running.map(r => esc(r.step)).join(", ")}</div>` : ""}</div>
    <div class="grid2">
      <div>
        <div class="panel"><div class="vtabs" id="vtabs"></div><video id="vid" controls preload="metadata"></video></div>
        <div class="panel"><h2>Transcript <span class="muted" id="tl-label" style="font-weight:400"></span></h2>
          <div class="legend">Click a word to jump there. <span style="border-bottom:2px solid #f0a73a">LOOK AT</span> ·
            <span style="background:var(--red-bg);color:var(--red)">flag</span> · <s class="muted">not in this reel</s></div>
          <div class="words" id="words"></div></div>
      </div>
      <div><div class="tabs" id="tabs"></div><div id="tab"></div></div>
    </div></div>`;

  // actions
  document.querySelectorAll(".actions [data-step]").forEach(el => el.onclick = () => {
    const a = d.actions.find(x => x.step === el.dataset.step);
    runStep({ ...a, job: d.job, reel: d.reel || "" }, () => showReel(d.job, d.reel || "", true));
  });
  if ($("#copy")) $("#copy").onclick = () => navigator.clipboard.writeText(c.prompt).then(() => toast("Copied. Paste it into Claude Code."));
  if ($("#pref")) $("#pref").onclick = async () => {
    try { await api("/api/preferred", { job: d.job, reel: d.reel }); showReel(d.job, d.reel, true); } catch (e) { toast(e.message, true); }
  };

  // video
  VID = $("#vid");
  $("#vtabs").innerHTML = d.videos.map(v => `<button data-k="${esc(v.key)}">${esc(v.label)}</button>`).join("") ||
    `<span class="muted">No video yet.</span>`;
  document.querySelectorAll("#vtabs button").forEach(b => b.onclick = () => pickVideo(b.dataset.k));
  const start = d.videos.find(v => v.key === prevKey) || d.videos.find(v => v.key.startsWith("final")) ||
    d.videos.find(v => v.key === "rough") || d.videos[0];
  if (start) pickVideo(start.key, prevTime);
  VID.addEventListener("play", tick); VID.addEventListener("seeked", () => highlight(true));
  VID.addEventListener("pause", () => cancelAnimationFrame(rafId));

  // tabs
  const tabs = [["review", `Review${d.look.length ? ` (${d.look.filter(l => !l.decision || l.decision === "unsure").length} open)` : ""}`],
    ["flags", `Compliance${(d.flags.live.length + d.flags.recorded.length) ? " ⚠" : ""}`], ["paper", "Paper edit"],
    ["script", "Script vs said"], ["qc", "QC & caption"], ["more", "Takes & history"]];
  $("#tabs").innerHTML = tabs.map(([k, l]) => `<button data-t="${k}">${esc(l)}</button>`).join("");
  document.querySelectorAll("#tabs button").forEach(b => b.onclick = () => { curTab = b.dataset.t; renderTab(); });
  renderTab();
}

const cap = s => ({ qc: "QC" }[s] || s.charAt(0).toUpperCase() + s.slice(1));

function pickVideo(key, t = 0) {
  const v = REEL.videos.find(x => x.key === key);
  if (!v) return;
  curVideo = v;
  document.querySelectorAll("#vtabs button").forEach(b => b.classList.toggle("on", b.dataset.k === key));
  VID.src = v.url;
  if (t) VID.addEventListener("loadedmetadata", () => { VID.currentTime = t; }, { once: true });
  renderWords();
}

function timelineWords() {
  return curVideo && curVideo.timeline === "reel" ? REEL.words.reel : REEL.words.source;
}

function renderWords() {
  const reelTl = curVideo && curVideo.timeline === "reel";
  const ws = timelineWords();
  $("#tl-label").textContent = curVideo ? (reelTl ? "(times in the reel)" : "(times in the whole clip)") : "";
  const looks = [], flags = [];
  REEL.look.forEach(l => { const p = reelTl ? l.reel : l.source; if (p) looks.push([p.start, p.end]); });
  [...REEL.flags.live, ...REEL.flags.recorded].forEach(f => {
    const t = reelTl ? f.reel_t : f.source_t;
    if (t != null) flags.push([t, t + 0.05 + 0.4 * (f.text.split(" ").length - 1)]);
  });
  const inR = (t, rs) => rs.some(([a, b]) => t >= a - 0.01 && t <= b + 0.01);
  const kept = REEL.kept_ranges.map(r => [r.a, r.b]);
  $("#words").innerHTML = ws.length ? ws.map((w, i) => {
    const cls = [];
    if (!reelTl && kept.length && !inR(w.t, kept)) cls.push("out");
    if (inR(w.t, looks)) cls.push("look");
    if (inR(w.t, flags)) cls.push("flag");
    return `<span data-i="${i}" class="${cls.join(" ")}" title="${fmtT(w.t)}">${esc(w.w)}</span>`;
  }).join(" ") : `<span class="muted">No words for this version yet.</span>`;
  document.querySelectorAll("#words span[data-i]").forEach(s => s.onclick = () => seek(ws[+s.dataset.i].t, true));
  lastIdx = -1; highlight(true);
}

let lastIdx = -1;
function highlight(scroll) {
  const ws = timelineWords();
  if (!VID || !ws.length) return;
  const t = VID.currentTime;
  let lo = 0, hi = ws.length - 1, idx = -1;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (ws[m].t <= t) { idx = m; lo = m + 1; } else hi = m - 1; }
  if (idx >= 0 && t > ws[idx].e + 0.35) idx = -1;
  if (idx === lastIdx) return;
  const box = $("#words");
  box.querySelector("span.now")?.classList.remove("now");
  if (idx >= 0) {
    const el = box.querySelector(`span[data-i="${idx}"]`);
    if (el) { el.classList.add("now"); if (scroll) el.scrollIntoView({ block: "nearest" }); }
  }
  lastIdx = idx;
}
function tick() { highlight(true); rafId = requestAnimationFrame(tick); }

function seek(t, play) {
  if (!VID || t == null) return;
  const go = () => { VID.currentTime = Math.max(0, t - 0.3); if (play) VID.play().catch(() => {}); };
  if (VID.readyState >= 1) go(); else VID.addEventListener("loadedmetadata", go, { once: true });
  VID.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

// jump to a place given both timelines: stay on this video when it has the place, else switch
function jump(reelT, srcT) {
  const reelTl = curVideo && curVideo.timeline === "reel";
  if (reelTl && reelT != null) return seek(reelT, true);
  if (!reelTl && srcT != null) return seek(srcT, true);
  const other = REEL.videos.find(v => (reelT != null ? v.timeline === "reel" : v.timeline === "source"));
  if (other) { pickVideo(other.key); seek(reelT != null ? reelT : srcT, true); }
  else toast("That line isn't in any video yet.", true);
}

function renderTab() {
  const d = REEL;
  document.querySelectorAll("#tabs button").forEach(b => b.classList.toggle("on", b.dataset.t === curTab));
  const el = $("#tab");
  if (curTab === "review") {
    const looks = d.look.length ? d.look.map((l, i) => {
      const s = l.source, r = l.reel;
      const where = [r ? `reel ${fmtT(r.start)}` : "", s ? `clip ${fmtT(s.start)} · segment ${s.seg}, words ${s.from}–${s.to}${s.partial ? " (check the exact end)" : ""}` : ""].filter(Boolean).join(" · ");
      return `<div class="look"><div class="${l.quote ? "q" : ""}" data-i="${i}">${l.quote ? `“${esc(l.quote)}”` : `<b>${esc(l.note)}</b>`}</div>
        ${l.quote ? `<div class="note">${esc(l.note)}</div>` : ""}
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <span class="t">${where ? "▶ " + esc(where) : "no single place in the video"}</span>
          <span class="seg3">${DEC.map(([k, lab]) => `<button class="${k} ${l.decision === k ? "on" : ""}" data-id="${l.id}" data-d="${k}">${lab}</button>`).join("")}</span>
        </div></div>`;
    }).join("") : `<p class="muted">No LOOK AT notes for this reel.</p>`;
    el.innerHTML = `<div class="panel"><h2>LOOK AT lines</h2>
        <p class="muted" style="margin-top:0">Click a line to hear it. Your choices go to <code>decisions.json</code>; Claude applies them
        to the cut (nothing here re-renders). Keep = leave it in · Cut = take it out · Not sure = ask again.</p>${looks}</div>
      ${d.reel ? `<div class="panel"><h2>My notes</h2><textarea id="notes" placeholder="Anything about this reel: what to change, what you liked…">${esc(d.nick_notes)}</textarea>
        <div style="display:flex;gap:8px;align-items:center;margin-top:6px"><button class="btn primary" id="save-notes">Save notes</button>
        <span class="muted" id="notes-state">Saved to reels/${esc(d.reel)}/nick-notes.md</span></div></div>` : ""}
      ${d.edl_notes ? `<div class="panel"><h2>Claude's notes on the takes</h2><div class="muted">${esc(d.edl_notes)}</div></div>` : ""}`;
    el.querySelectorAll(".look .q").forEach(q => q.onclick = () => { const l = d.look[+q.dataset.i]; jump(l.reel?.start, l.source?.start); });
    el.querySelectorAll(".seg3 button").forEach(b => b.onclick = () => decide(b.dataset.id, b.dataset.d));
    const ta = $("#notes");
    if (!ta) return;
    ta.oninput = () => { $("#notes-state").textContent = "Not saved yet"; };
    ta.onkeydown = e => { if (e.ctrlKey && e.key === "s") { e.preventDefault(); saveNotes(); } };
    $("#save-notes").onclick = saveNotes;
  } else if (curTab === "flags") {
    const one = f => `<div class="flag" data-r="${f.reel_t ?? ""}" data-s="${f.source_t ?? ""}"><b>“${esc(f.text)}”</b> (${esc(f.where)}) — ${esc(f.why)}
      <div class="w">${f.reel_t != null ? `reel ${fmtT(f.reel_t)}` : ""}${f.source_t != null ? ` · clip ${fmtT(f.source_t)}` : ""}${f.step ? ` · found by ${esc(f.step)}` : ""}</div></div>`;
    const qcHold = d.qc && d.qc.hold.length ? d.qc.hold.map(h => `<div class="flag">${esc(h)}<div class="w">from qc.json</div></div>`).join("") : "";
    el.innerHTML = `<div class="panel"><h2>In the reel now</h2><p class="muted" style="margin-top:0">Checked against rules/compliance.json on the reel's current words, chips and caption. Any flag here blocks finish, qc and deliver until the line is decided and the reel re-assembled.</p>
      ${d.flags.live.map(one).join("") || `<p class="muted">Nothing flagged.</p>`}</div>
      <div class="panel"><h2>Recorded by the steps</h2>${d.flags.recorded.map(one).join("") || ""}${qcHold}${(!d.flags.recorded.length && !qcHold) ? `<p class="muted">None.</p>` : ""}</div>`;
    el.querySelectorAll(".flag[data-r]").forEach(f => f.onclick = () => jump(f.dataset.r === "" ? null : +f.dataset.r, f.dataset.s === "" ? null : +f.dataset.s));
  } else if (curTab === "paper") {
    const p = d.paper;
    el.innerHTML = `<div class="panel"><h2>Paper edit (what's kept)</h2>
      ${p.intro.map(x => `<p style="margin:4px 0">${esc(x)}</p>`).join("")}
      <table class="pe">${p.rows.map(r => `<tr><td class="muted">${r.n}</td><td class="muted">seg ${esc(r.seg)}</td><td>${esc(r.kept)}</td></tr>`).join("")}</table>
      ${p.after.map(x => `<p class="muted" style="margin:6px 0">${esc(x)}</p>`).join("")}
      ${!p.rows.length ? `<p class="muted">No paper edit yet.</p>` : ""}</div>`;
  } else if (curTab === "script") {
    const cmp = d.compare;
    el.innerHTML = d.script ? `<div class="panel"><h2>Script ${esc(d.script.id)} vs what Mike said</h2>
      <div class="legend"><span class="miss">script words he didn't say</span> · <span class="extra">his words not in the script</span></div>
      <div class="cmp"><div><h3>Script (exact)</h3>${scriptHtml(cmp)}
        ${d.script.on_screen ? `<h3 style="margin-top:10px">On screen</h3><div class="muted" style="white-space:pre-line">${esc(d.script.on_screen)}</div>` : ""}
        ${d.script.direction ? `<h3 style="margin-top:10px">Direction</h3><div class="muted">${esc(d.script.direction)}</div>` : ""}</div>
      <div><h3>Mike said (${REEL.words.reel.length ? "in the rough cut" : "kept in the paper edit"})</h3>
        <div>${cmp.said.map(w => w.hit ? esc(w.w) : `<span class="extra">${esc(w.w)}</span>`).join(" ")}</div></div></div></div>`
      : `<p class="muted">No script matched yet.</p>`;
  } else if (curTab === "qc") {
    const q = d.qc;
    el.innerHTML = `<div class="panel"><h2>QC</h2>${q ? `<p><span class="pill ${q.status === "PASS" ? "s-ready" : "s-hold"}">${esc(q.status)}</span>
        ${esc(q.duration)} s · ${esc(q.loudness_lufs)} LUFS · ${esc(q.size)}</p>
        ${q.hold.map(h => `<div class="flag">${esc(h)}</div>`).join("")}
        ${q.warnings.length ? `<ul>${q.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}` : `<p class="muted">QC hasn't run yet.</p>`}
        ${d.contact_sheet ? `<img class="sheet" src="${esc(d.contact_sheet)}" alt="contact sheet">` : ""}</div>
      <div class="panel"><h2>Post caption</h2>${d.caption ? `<pre class="cap">${esc(d.caption)}</pre>` : `<p class="muted">caption.txt isn't written yet (Claude writes it at the qc step).</p>`}</div>`;
  } else if (curTab === "more") {
    el.innerHTML = `<div class="panel"><h2>Takes of ${esc(d.reel || "")}</h2>${d.alternates.length > 1 ? d.alternates.map(a =>
        `<div style="margin:4px 0">${a.preferred ? "★" : "☆"} <a href="#/reel/${encodeURIComponent(a.job)}/${encodeURIComponent(a.reel)}">${esc(a.clip)}</a>
         <span class="muted">${fmtLen(a.length)}</span>${a.job === d.job ? " <span class='muted'>(this one)</span>" : ""}</div>`).join("")
        : `<p class="muted">Only one take of this script.</p>`}</div>
      <div class="panel"><h2>Clip notes</h2>${[...d.intake_notes, ...d.layout_notes].map(n => `<div>• ${esc(n)}</div>`).join("") || `<p class="muted">None.</p>`}</div>
      <div class="panel"><h2>Runs from this dashboard</h2>${d.runs.length ? d.runs.slice().reverse().map(r =>
        `<details><summary>${esc(r.ended || r.started)} · ${esc(r.step)}${r.reel ? " " + esc(r.reel) : ""} · ${r.rc === 0 ? "ok" : r.rc === 2 ? "checks to look at" : "failed (" + esc(r.rc) + ")"}</summary>
         <pre class="out">${esc((r.tail || []).join("\n"))}</pre></details>`).join("") : `<p class="muted">None yet.</p>`}</div>`;
  }
}

function scriptHtml(cmp) {
  // keep the script's line breaks while marking words
  let i = 0;
  return cmp.script_lines.map(line => line.split(/\s+/).filter(Boolean).map(() => {
    const w = cmp.script[i++]; return w.hit ? esc(w.w) : `<span class="miss">${esc(w.w)}</span>`;
  }).join(" ")).map(l => `<div>${l || "&nbsp;"}</div>`).join("");
}

async function decide(id, val) {
  const line = REEL.look.find(l => l.id === id);
  const next = line.decision === val ? null : val;
  try {
    await api("/api/decisions", { job: REEL.job, reel: REEL.reel, decisions: { [id]: next } });
    line.decision = next;
    renderTab();
    toast(next ? `Saved: ${DEC.find(x => x[0] === next)[1]}` : "Cleared");
    refreshHeader();
  } catch (e) { toast(e.message, true); }
}

async function refreshHeader() {
  // status (waiting -> needs Claude) depends on the decisions: reload, keeping the video where it is
  showReel(REEL.job, REEL.reel || "", true);
}

async function saveNotes() {
  try {
    await api("/api/notes", { job: REEL.job, reel: REEL.reel, text: $("#notes").value });
    REEL.nick_notes = $("#notes").value;
    $("#notes-state").textContent = "Saved " + new Date().toLocaleTimeString();
  } catch (e) { toast(e.message, true); }
}

// ---------- running a step ----------
function runStep(a, after) {
  const isDeliver = a.step === "deliver";
  modal(`<h2>${esc(a.label || "Run " + a.step)}${a.job ? ` · ${esc(a.job.replace(/^.*?_/, ""))}` : ""}${a.reel ? " · " + esc(a.reel) : ""}</h2>
    <p>${esc(a.confirm || "Run this step?")}</p>
    ${isDeliver ? `<p><b>This copies the reel to Drive “2 For Review”.</b> Type <b>${esc(a.reel)}</b> to confirm:
      <input id="typed" autocomplete="off" style="width:110px"></p>` : ""}
    <div class="foot"><button class="btn" id="m-no">Cancel</button>
      <button class="btn ${isDeliver ? "danger" : "primary"}" id="m-yes" ${isDeliver ? "disabled" : ""}>${isDeliver ? "Deliver" : "Run"}</button></div>`);
  $("#m-no").onclick = closeModal;
  if (isDeliver) { $("#typed").oninput = e => { $("#m-yes").disabled = e.target.value.trim() !== a.reel; }; $("#typed").focus(); }
  $("#m-yes").onclick = async () => {
    let r;
    try { r = await api("/api/run", { job: a.job, reel: a.reel, step: a.step, typed: isDeliver ? $("#typed").value : "" }); }
    catch (e) { return toast(e.message, true); }
    follow(r.id, a, after);
  };
}

function follow(id, a, after) {
  modal(`<h2>Running ${esc(a.step)}${a.reel ? " · " + esc(a.reel) : ""}</h2>
    <p class="muted" id="r-state">Working… you can close this; it keeps running.</p><pre class="out" id="r-out"></pre>
    <div class="foot"><button class="btn primary" id="m-x">Close</button></div>`);
  let since = 0, stop = false;
  $("#m-x").onclick = () => { stop = true; closeModal(); after && after(); };
  const poll = async () => {
    if (stop) return;
    try {
      const r = await api(`/api/run?id=${id}&since=${since}`);
      since = r.next;
      const out = $("#r-out");
      if (!out) return;
      if (r.lines.length) { out.textContent += r.lines.join("\n") + "\n"; out.scrollTop = out.scrollHeight; }
      if (r.done) {
        $("#r-state").innerHTML = r.rc === 0 ? "✅ Done." : r.rc === 2 ? "⚠ Finished, with checks to look at (see above)." : `❌ Failed (exit ${r.rc}). Nothing else was touched; tell Claude what it says if it's unclear.`;
        return;
      }
    } catch (e) { $("#r-state").textContent = e.message; }
    setTimeout(poll, 700);
  };
  poll();
}
