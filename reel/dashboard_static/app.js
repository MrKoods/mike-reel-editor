// Mike Reels dashboard: home (workflow + to-dos + board), reel page, how-it-works page.
// Talks to reel/dashboard.py. No libraries.
"use strict";

const STATUS = { waiting: "Waiting for you", hold: "HOLD", failed: "Failed", claude: "Needs Claude", ready: "Ready to run" };
const WHO_ICON = { you: "✋", claude: "🤖", code: "▶" };
const DEC = [["keep", "Keep"], ["cut", "Cut"], ["unsure", "Not sure"]];
let BOARD = null, REEL = null, boardTimer = null, DRAGGING = false;
const CARD_TYPE = "application/x-reel-card";

// ---------- helpers ----------
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtT = t => (t == null ? "" : `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`);
const fmtLen = s => (s ? `${Math.round(s)} s` : "");
const cap = s => ({ qc: "QC" }[s] || s.charAt(0).toUpperCase() + s.slice(1));
const reelHref = c => `#/reel/${encodeURIComponent(c.job)}${c.reel ? "/" + encodeURIComponent(c.reel) : ""}`;
const lane = (wf, k) => wf.find(w => w.lane === k) || { lane: k, name: k, who: "code", you: "", does: "", n: "" };
const whoTag = (who, labels) => `<span class="who who-${who}">${WHO_ICON[who]} ${esc(labels[who])}</span>`;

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

function modal(html) { $("#modal-box").innerHTML = html; $("#modal").classList.remove("hidden"); }
function closeModal() { $("#modal").classList.add("hidden"); $("#modal-box").innerHTML = ""; }

async function openFolder(target, job, reel) {
  try { const r = await api("/api/open", { target, job, reel }); toast("Opened " + r.opened); }
  catch (e) { toast(e.message, true); }
}
// Drag a video out of the page: Chrome saves it as a file wherever it's dropped (desktop, a folder, an upload box).
function dragVideo(el, url, name) {
  if (!url) return;
  el.setAttribute("draggable", "true");
  el.addEventListener("dragstart", e => {
    const abs = location.origin + url;
    e.dataTransfer.effectAllowed = "copy";
    e.dataTransfer.setData("DownloadURL", `video/mp4:${name.replace(/:/g, "-")}:${abs}`);
    e.dataTransfer.setData("text/uri-list", abs);
    e.dataTransfer.setData("text/plain", abs);
    el.classList.add("dragging");
  });
  el.addEventListener("dragend", () => el.classList.remove("dragging"));
}

function copy(text) { navigator.clipboard.writeText(text).then(() => toast("Copied. Paste it into Claude Code.")); }

// ---------- routing ----------
window.addEventListener("hashchange", route);
route();

function route() {
  clearInterval(boardTimer);
  window.scrollTo(0, 0);
  const h = decodeURIComponent(location.hash.slice(1));
  const m = h.match(/^\/reel\/([^/]+)(?:\/(.+))?$/);
  if (m) return showReel(m[1], m[2] || "");
  if (h === "/guide") return showGuide();
  showBoard();
  boardTimer = setInterval(() => { if (!DRAGGING && $("#modal").classList.contains("hidden")) showBoard(true); }, 10000);
}

async function ensureBoard() {
  if (!BOARD) { BOARD = await api("/api/board"); renderTop(BOARD); }
  return BOARD;
}

// ---------- top bar ----------
function renderTop(b) {
  const you = b.cards.filter(c => c.status === "waiting" || c.lane === "deliver").length;
  const holds = b.cards.filter(c => c.status === "hold" || c.status === "failed").length;
  const doc = b.doctor, inbox = b.inbox;
  $("#topstats").innerHTML = `
    <button class="stat ${inbox.ok ? (inbox.count ? "warn" : "") : "bad"}" id="t-inbox" title="${esc(inbox.ok ? inbox.names.join(", ") : inbox.error)}">
      Inbox: <b>${inbox.ok ? inbox.count : "?"}</b>${inbox.ok ? " new" : " (Drive not found)"}</button>
    <a class="stat ${you ? "warn" : ""}" href="#/">For you: <b>${you}</b></a>
    ${holds ? `<a class="stat bad" href="#/">HOLD / failed: <b>${holds}</b></a>` : ""}
    <button class="stat ${doc.ok ? "ok" : "bad"}" id="t-doc" title="Click to run reel doctor again">
      Doctor: <b>${doc.ok ? "all ok" : doc.bad.length + " to fix"}</b></button>
    ${b.running.length ? `<span class="stat run">Running: ${b.running.map(r => esc(r.step + " " + (r.job === "*" ? "" : r.job.replace(/^.*_/, "")))).join(", ")}</span>` : ""}
    <span class="spacer"></span>
    <button class="stat" id="t-folder" title="${esc(b.paths.studio)}">📁 Studio folder</button>
    <a class="stat" href="#/guide">How it works</a>`;
  $("#t-doc").onclick = () => showDoctor(doc);
  $("#t-inbox").onclick = () => showInbox(inbox);
  $("#t-folder").onclick = () => openFolder("studio");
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
    <p>Intake makes a working copy of each clip in the studio's Clips folder and moves the original to Raw Archive
    (it's never edited there). Then each new clip needs <b>log</b>, and Claude does <b>select</b>. Or just tell Claude Code “edit the inbox”.</p>`
    : "<p>Nothing new. Drop raw clips in Drive “1 Inbox” to start.</p>"}
    <div class="foot"><button class="btn" id="m-x">Close</button>
    ${inbox.count ? `<button class="btn primary" id="m-go">Run intake</button>` : ""}</div>`);
  $("#m-x").onclick = closeModal;
  if (inbox.count) $("#m-go").onclick = () => runStep({ step: "intake", job: "", reel: "", label: "Run intake" }, () => showBoard());
}

// ---------- home: next step, to-dos, workflow board ----------
async function showBoard(quiet) {
  let b;
  try { b = await api("/api/board"); } catch (e) { if (!quiet) $("#app").innerHTML = `<p class="pad">${esc(e.message)}</p>`; return; }
  if (location.hash && location.hash !== "#/" && location.hash !== "#") return;
  BOARD = b;
  renderTop(b);
  const wf = b.workflow;
  const order = wf.map(w => w.lane);
  const byLane = k => b.cards.filter(c => (c.board_lane || c.lane) === k);  // where Nick put it, else its real stage

  // what Nick does: his checkpoints, deliver confirms, HOLDs and failures, in workflow order
  const mine = b.cards.filter(c => c.status === "waiting" || c.status === "hold" || c.status === "failed" || c.lane === "deliver")
    .sort((x, y) => order.indexOf(x.lane) - order.indexOf(y.lane));
  const claude = b.cards.filter(c => c.status === "claude");
  const ready = b.cards.filter(c => c.status === "ready" && c.lane !== "deliver");

  // the hero: the earliest lane where Nick has something to do (problems first)
  let hero = "";
  const problems = mine.filter(c => c.status === "hold" || c.status === "failed");
  const first = problems[0] || mine[0];
  if (first) {
    const L = lane(wf, first.lane);
    const same = mine.filter(c => c.lane === first.lane && c.status === first.status);
    const open = same.reduce((n, c) => n + (c.look_open || 0), 0);
    const title = first.status === "hold" ? `Decide a compliance HOLD` : first.status === "failed" ? `A step failed`
      : `${L.name}: ${same.length} reel${same.length > 1 ? "s" : ""}`;
    hero = `<section class="hero"><div class="hero-l"><div class="eyebrow">Your next step</div><h2>${esc(title)}</h2>
      <p>${esc(first.status === "hold" || first.status === "failed" ? first.reason : L.you)}</p>
      ${first.lane === "review" && open ? `<p class="muted">${open} LOOK AT line${open > 1 ? "s" : ""} to decide across these reels.</p>` : ""}</div>
      <div class="hero-r"><a class="btn primary big" href="${reelHref(first)}">Start with ${esc(first.clip)}${first.reel ? " · " + esc(first.reel) : ""} →</a></div></section>`;
  } else if (claude.length) {
    hero = `<section class="hero"><div class="hero-l"><div class="eyebrow">Your next step</div><h2>Hand ${claude.length} reel${claude.length > 1 ? "s" : ""} to Claude</h2>
      <p>Nothing is waiting on you. Copy the prompt below into Claude Code (VS Code, mike-reel-editor folder).</p></div></section>`;
  } else if (ready.length) {
    hero = `<section class="hero"><div class="hero-l"><div class="eyebrow">Your next step</div><h2>Run the next step</h2>
      <p>${ready.length} reel${ready.length > 1 ? "s are" : " is"} ready for a button step. Open one and press the blue button.</p></div></section>`;
  } else {
    hero = `<section class="hero"><div class="hero-l"><div class="eyebrow">Your next step</div><h2>All caught up</h2>
      <p>${b.inbox.count ? `${b.inbox.count} new clip(s) in the Inbox: use the Inbox button to take them in.` : "Drop new clips in Drive “1 Inbox” to start a batch."}</p></div></section>`;
  }

  const li = c => `<li><a href="${reelHref(c)}">${esc(c.clip)}${c.reel ? " · " + esc(c.reel) : ""}</a>
    <span class="pill s-${c.status}">${STATUS[c.status]}</span> <span class="muted">${esc(c.reason)}</span></li>`;
  const groupedMine = [...new Set(mine.map(c => c.lane))].map(k => {
    const L = lane(wf, k), list = mine.filter(c => c.lane === k);
    return `<div class="tgroup"><div class="tg-h">${esc(L.name)} <span class="muted">(${list.length})</span></div>
      <div class="how">How: ${esc(L.you)}</div><ul>${list.map(li).join("")}</ul></div>`;
  }).join("");
  const allPrompts = claude.map(c => c.prompt).join("\n");
  const todo = `<div class="todos">
    <div class="tcol t-you"><h3>${WHO_ICON.you} You <span class="muted">${mine.length}</span></h3>${groupedMine || `<p class="muted">Nothing waiting on you.</p>`}</div>
    <div class="tcol t-claude"><h3>${WHO_ICON.claude} Claude <span class="muted">${claude.length}</span></h3>
      ${claude.length ? `<p class="how">How: copy the prompt into Claude Code. The cards move on their own once Claude is done.</p>
        <ul>${claude.map(li).join("")}</ul><code class="prompt">${esc(allPrompts)}</code>
        <button class="btn" id="copy-all">Copy ${claude.length > 1 ? "all " + claude.length + " prompts" : "prompt"}</button>`
        : `<p class="muted">Nothing for Claude right now.</p>`}</div>
    <div class="tcol t-code"><h3>${WHO_ICON.code} Buttons ready <span class="muted">${ready.length}</span></h3>
      ${ready.length ? `<p class="how">How: open the reel and press the blue button. It asks first and shows its progress.</p><ul>${ready.map(li).join("")}</ul>`
        : `<p class="muted">No button steps waiting.</p>`}</div></div>`;

  // where the batch is: the 9 steps, done / now / next
  const check = b.checklist.map(r => {
    const icon = { done: "✅", now: "▶", next: "⏭", todo: "⬜" }[r.mark];
    const counts = r.step === "feedback" ? (r.here ? `${r.here} in review` : "") : `${r.done}/${r.total} done`;
    return `<div class="ck ${r.mark}" title="${esc(Object.entries(r.statuses).map(([k, v]) => `${v} ${STATUS[k] || k}`).join(", "))}">
      <span>${icon} ${r.n} ${esc(r.label)}</span><span class="c">${counts}</span></div>`;
  }).join("");

  // the workflow board: every lane, empty ones folded
  const cols = wf.map(L => {
    const cs = byLane(L.lane);
    if (!cs.length) return `<div class="lane folded who-b-${L.who}" data-lane="${esc(L.lane)}" title="${esc(L.name + ": " + L.does)}">
      <div class="lh"><span class="ln">${esc(L.n)}</span><span class="vt">${esc(L.name)}</span><span class="cnt">0</span></div></div>`;
    const groups = {};
    cs.forEach(c => (groups[c.script || c.key] = groups[c.script || c.key] || []).push(c));
    const body = Object.entries(groups).map(([sid, list]) => {
      const total = (b.alternates[sid] || []).length;
      if (list.length === 1 && total < 2) return cardHtml(list[0]);
      return `<div class="group"><div class="gh"><b>${esc(sid)}</b> · ${esc(list[0].topic)} · ${total || list.length} takes · ★ = preferred</div>
        ${list.map(cardHtml).join("")}</div>`;
    }).join("");
    return `<div class="lane who-b-${L.who}" data-lane="${esc(L.lane)}"><div class="lh"><span class="ln">${esc(L.n)}</span><b>${esc(L.name)}</b>
      <span class="cnt">${cs.length}</span></div>${whoTag(L.who, b.who)}<div class="does">${esc(L.does)}</div>${body}</div>`;
  }).join("");
  const gridCols = wf.map(L => (byLane(L.lane).length ? "minmax(210px, 1fr)" : "42px")).join(" ");

  $("#app").innerHTML = `${hero}${todo}
    <div class="section-h"><h2>Where the batch is</h2><span class="muted">the 9 steps · ✅ done · ▶ now · ⏭ next</span></div>
    <div class="check">${check}</div>
    <div class="section-h"><h2>Workflow board</h2><span class="muted">left to right: ${WHO_ICON.code} button steps ·
      ${WHO_ICON.claude} Claude · ${WHO_ICON.you} your checkpoints. Click a card to open it. Drag a card to any column to
      organise the board (the automation still runs as normal: the card follows it again when its real stage changes);
      drag it out to your desktop, a folder or an upload window to copy its video. <a href="#/guide">How it works</a></span></div>
    <div class="board" style="grid-template-columns:${gridCols}">${cols}</div>`;
  if ($("#copy-all")) $("#copy-all").onclick = () => copy(allPrompts);
  document.querySelectorAll(".card").forEach(el => {
    el.onclick = e => { if (!e.target.closest(".star, .back")) location.hash = el.dataset.href; };
    el.setAttribute("draggable", "true");
    el.addEventListener("dragstart", e => {
      DRAGGING = true;
      e.dataTransfer.effectAllowed = "copyMove";
      e.dataTransfer.setData(CARD_TYPE, el.dataset.key);           // dropped on a column: move it there
      if (el.dataset.vurl) {                                        // dropped outside the browser: copy the video
        const abs = location.origin + el.dataset.vurl;
        e.dataTransfer.setData("DownloadURL", `video/mp4:${(el.dataset.vname || "video.mp4").replace(/:/g, "-")}:${abs}`);
        e.dataTransfer.setData("text/uri-list", abs);
      }
      el.classList.add("dragging");
      document.body.classList.add("card-dragging");
    });
    el.addEventListener("dragend", () => {
      DRAGGING = false;
      el.classList.remove("dragging");
      document.body.classList.remove("card-dragging");
      document.querySelectorAll(".lane.drop-ok").forEach(x => x.classList.remove("drop-ok"));
    });
  });
  document.querySelectorAll(".lane[data-lane]").forEach(col => {
    col.addEventListener("dragover", e => {
      if (!e.dataTransfer.types.includes(CARD_TYPE)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
      col.classList.add("drop-ok");
    });
    col.addEventListener("dragleave", e => { if (!col.contains(e.relatedTarget)) col.classList.remove("drop-ok"); });
    col.addEventListener("drop", e => {
      const key = e.dataTransfer.getData(CARD_TYPE);
      if (!key) return;
      e.preventDefault();
      col.classList.remove("drop-ok");
      DRAGGING = false;
      moveCard(key, col.dataset.lane);
    });
  });
  document.querySelectorAll(".card .back").forEach(el => el.onclick = e => {
    e.stopPropagation();
    moveCard(el.dataset.key, el.dataset.lane);
  });
  document.querySelectorAll(".card .star").forEach(el => el.onclick = async e => {
    e.stopPropagation();
    try { await api("/api/preferred", { job: el.dataset.job, reel: el.dataset.reel }); showBoard(true); }
    catch (err) { toast(err.message, true); }
  });
}

async function moveCard(key, toLane) {
  const c = BOARD && BOARD.cards.find(x => x.key === key);
  if (c && (c.board_lane || c.lane) === toLane) return;
  try {
    await api("/api/move", { key, lane: toLane });
    const L = lane(BOARD.workflow, toLane);
    toast(c && toLane === c.lane ? `Back on its real stage: ${L.name}` : `Moved to ${L.name}. The automation is unchanged.`);
    showBoard(true);
  } catch (e) { toast(e.message, true); }
}

function cardHtml(c) {
  const badges = [];
  if (c.length) badges.push(`<span class="pill b-len">${fmtLen(c.length)}</span>`);
  if (c.flags) badges.push(`<span class="pill b-flag">⚠ ${c.flags} flag${c.flags > 1 ? "s" : ""}</span>`);
  if (c.look) badges.push(`<span class="pill b-look">LOOK AT ${c.look - c.look_open}/${c.look} decided</span>`);
  if (c.stale && c.stale.length) badges.push(`<span class="pill b-stale">↻ out of date: ${esc(c.stale.join(", "))}</span>`);
  if (c.notes) badges.push(`<span class="pill b-stale">✎ notes</span>`);
  const star = c.reel ? `<button class="star ${c.preferred ? "on" : ""}" title="Preferred take" data-job="${esc(c.job)}" data-reel="${esc(c.reel)}">★</button>` : "";
  const v = c.video;
  if (c.moved && BOARD) {
    const real = lane(BOARD.workflow, c.lane);
    badges.unshift(`<span class="pill b-moved" title="You put this card here. Its real stage is ${esc(real.name)}; it follows the automation again when that changes.">↔ moved · real stage: ${esc(real.name)}</span>
      <button class="back" data-key="${esc(c.key)}" data-lane="${esc(c.lane)}" title="Put it back on its real stage">↺</button>`);
  }
  return `<div class="card ${c.moved ? "moved" : ""}" data-key="${esc(c.key)}" data-href="${reelHref(c)}" ${v ? `data-vurl="${esc(v.url)}" data-vname="${esc(v.name)}" title="Click to open · drag to copy the ${esc(v.label.toLowerCase())}"` : ""}>
    <div class="row1"><span class="clip">${esc(c.clip)}</span>${star}</div>
    <div class="topic">${c.script ? `<b>${esc(c.script)}</b> · ` : ""}${esc(c.topic || "no script yet")}</div>
    <div class="badges"><span class="pill s-${c.status}">${STATUS[c.status] || esc(c.status)}</span>${badges.join("")}</div>
    <div class="why">${esc(c.reason)}</div>
    ${v ? `<div class="drag-hint">⠿ drag to a column to move · out of the browser to copy the ${esc(v.label.toLowerCase())}</div>` : ""}</div>`;
}

// ---------- how it works ----------
async function showGuide() {
  let b;
  try { b = await ensureBoard(); } catch (e) { $("#app").innerHTML = `<p class="pad">${esc(e.message)}</p>`; return; }
  const p = b.paths;
  $("#app").innerHTML = `<div class="guide">
    <a href="#/">← Back to the board</a>
    <h1>How it works</h1>
    <p>Mike films, the clips go in Drive “1 Inbox”, and each one moves left to right through these stages until it's a finished
      reel in Drive “2 For Review”. Three kinds of stage:</p>
    <p>${whoTag("code", b.who)} code that runs when you press its button (Claude can also run it in a session) ·
      ${whoTag("claude", b.who)} judgment work: copy the dashboard's prompt into Claude Code ·
      ${whoTag("you", b.who)} your checkpoints. Nothing gets posted by anyone but Mike.</p>
    <ol class="wf">${b.workflow.map(w => `<li class="who-b-${w.who}"><div class="wf-h"><span class="ln">${esc(w.n)}</span>
      <b>${esc(w.name)}</b> ${whoTag(w.who, b.who)}</div><div>${esc(w.does)}</div>
      <div class="how">What to do: ${esc(w.you)}</div></li>`).join("")}</ol>
    <h2>Where things are</h2>
    <div class="folders">
      <div class="fold"><b>Studio folder: everything for the reels</b><code>${esc(p.studio)}</code>
        <ul><li><b>Open Dashboard.cmd</b> starts this page (the Desktop shortcut points to it)</li>
        <li><b>START HERE.txt</b> this guide, as a text file</li>
        <li><b>Clips\\</b> one folder per raw clip; inside, <b>reels\\&lt;script id&gt;\\</b> holds the rough cut, the final render,
          <b>nick-notes.md</b> (your notes) and <b>decisions.json</b> (your Keep / Cut choices)</li>
        <li><b>preferred-takes.json</b> the takes you starred</li></ul>
        <button class="btn" id="g-open">📁 Open studio folder</button></div>
      <div class="fold"><b>Drive: the hand-offs</b><code>${esc(p.drive)}</code>
        <ul><li><b>1 Inbox</b> new clips → <b>2 For Review</b> finished reels for you → <b>3 Approved</b> (you move it) → <b>4 Posted</b> (Mike)</li>
        <li><b>Raw Archive</b> original clips, never edited</li></ul></div>
      <div class="fold"><b>The editor's code (GitHub)</b><code>${esc(p.code)}</code>
        <ul><li>Open this folder in VS Code to talk to Claude Code. You never need to change anything in it.</li></ul></div>
    </div>
    <h2>Words you'll see</h2>
    <dl class="gloss">${b.glossary.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>
  </div>`;
  $("#g-open").onclick = () => openFolder("studio");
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
  let b = null;
  try { b = await ensureBoard(); } catch { /* the page still works without the board */ }
  const c = d.card, wf = d.workflow, L = lane(wf, c.lane);
  const li = wf.findIndex(w => w.lane === c.lane);
  const staleSteps = new Set(c.stale || []);

  // the workflow path for this reel
  const path = wf.map((w, i) => {
    const st = i < li ? "done" : i === li ? "cur" : "todo";
    const stale = staleSteps.has(w.lane);
    return `<span class="tk ${st} ${stale ? "stale" : ""}" title="${esc(w.does)}">${i < li && !stale ? "✓ " : stale ? "↻ " : ""}${WHO_ICON[w.who]} ${esc(w.name)}</span>`;
  }).join('<span class="arr">›</span>');

  // previous / next reel in the same lane, for working through a batch
  let nav = "";
  if (b) {
    const same = b.cards.filter(x => x.lane === c.lane);
    const i = same.findIndex(x => x.key === c.key);
    if (same.length > 1 && i >= 0) {
      const prev = same[(i - 1 + same.length) % same.length], next = same[(i + 1) % same.length];
      nav = `<span class="nav"><a class="btn" href="${reelHref(prev)}">‹ ${esc(prev.clip)}</a>
        <span class="muted">${i + 1} of ${same.length} in ${esc(L.name)}</span>
        <a class="btn" href="${reelHref(next)}">${esc(next.clip)} ›</a></span>`;
    }
  }

  // "what to do now": the lane's how-to plus the one action that moves it on
  const nextLane = wf[li + 1];
  const primary = d.actions.find(a => a.current && a.enabled);
  let doNow = `<p>${esc(L.you)}</p>`;
  if (c.lane === "review") {
    const decided = d.look.filter(l => l.decision && l.decision !== "unsure").length;
    doNow = `<ol class="steps">
      <li>Play the rough cut <button class="btn" id="play-rough">▶ Play from the start</button></li>
      <li>On the right, click each LOOK AT line to hear it and choose <b>Keep</b>, <b>Cut</b> or <b>Not sure</b>
        <span class="progress"><span style="width:${d.look.length ? (100 * decided / d.look.length) : 0}%"></span></span>
        <b>${decided} of ${d.look.length}</b> decided</li>
      <li>Optional: anything else in <b>My notes</b></li>
      <li>When every line is decided, copy the prompt that appears here into Claude Code</li></ol>`;
  }
  if (c.status === "hold" || c.status === "failed") doNow += `<div class="blocked">⛔ ${esc(c.reason)}</div>`;
  if (c.prompt) doNow += `<div class="claude"><b>${WHO_ICON.claude} For Claude:</b> copy this into Claude Code (VS Code, mike-reel-editor folder):
      <code id="prompt">${esc(c.prompt)}</code><button class="btn" id="copy">Copy prompt</button></div>`;
  if (primary && c.status === "ready") doNow += `<button class="btn primary big" id="do-primary">${esc(primary.label)}</button>
      <span class="muted"> ${esc(primary.confirm)}</span>`;
  if (c.lane === "approve") {
    const ap = d.actions.find(a => a.step === "approve");
    if (ap && ap.enabled) doNow += `<button class="btn primary big" id="do-approve">Approve paper edit</button>
      <button class="btn" id="go-paper">Read the paper edit</button>`;
  }
  if (c.lane === "watch" && d.review_folder) doNow += `<button class="btn primary big" id="open-review">📁 Open it in 2 For Review</button>`;
  if (nextLane) doNow += `<div class="muted after">After this: ${WHO_ICON[nextLane.who]} ${esc(nextLane.name)}</div>`;

  const btns = d.actions.map(a => `<button class="btn ${a.current && a.enabled ? "primary" : ""}" data-step="${a.step}" ${a.enabled ? "" : "disabled"}
      title="${esc(a.enabled ? a.confirm : a.why)}">${esc(a.label)}</button>`).join("");
  const blocked = [...new Set(d.actions.filter(a => !a.enabled && /HOLD/.test(a.why)).map(a => a.why))];
  const staleNote = c.steps.filter(s => s.state === "stale").map(s => `<div class="blocked amber">↻ ${esc(cap(s.step))} is out of date: ${esc(s.why)}</div>`).join("");
  const stepTrack = c.steps.map(s => `<span class="tk ${s.state} ${s.step === c.current ? "cur" : ""}" title="${esc(s.why || s.at || "")}">${
    { done: "✓ ", stale: "↻ ", hold: "⛔ ", waiting: "… ", error: "✗ " }[s.state] || ""}${esc(cap(s.step))}${s.state === "stale" ? " (out of date)" : ""}</span>`).join("");
  const star = d.reel ? `<button class="btn" id="pref">${c.preferred ? "★ Preferred take" : "☆ Mark as preferred take"}</button>` : "";

  $("#app").innerHTML = `<div class="reel">
    <div class="reel-head"><a href="#/">← Board</a>
      <h1>${esc(d.clip)}${d.reel ? " · " + esc(d.reel) : ""} <span class="muted" style="font-weight:400">${esc(d.title || (d.script || {}).topic || "")}</span></h1>
      <span class="pill s-${c.status}">${STATUS[c.status]}</span>${star}${nav}</div>
    <div class="path">${path}</div>
    ${c.moved ? `<div class="moved-note">↔ On the board you moved this card to <b>${esc(lane(wf, c.board_lane).name)}</b>. Its real stage is
      <b>${esc(L.name)}</b> (below); the steps follow that. <button class="btn" id="put-back">↺ Put it back on the board</button></div>` : ""}
    <section class="donow who-b-${L.who}"><div class="eyebrow">What to do now · ${esc(L.name)} · ${whoTag(L.who, d.who)}</div>${doNow}</section>
    <details class="actions" ${staleNote || blocked.length ? "open" : ""}><summary><b>All steps</b> <span class="muted">run or re-run any step · each asks before it runs · one at a time per clip</span></summary>
      <div class="track">${stepTrack}</div><div class="btns">${btns}</div>${blocked.map(x => `<div class="blocked">⛔ ${esc(x)}</div>`).join("")}${staleNote}
      ${d.running.length ? `<div class="blocked purple">Running now: ${d.running.map(r => esc(r.step)).join(", ")}</div>` : ""}</details>
    <div class="grid2">
      <div>
        <div class="panel"><div class="vtabs" id="vtabs"></div><video id="vid" controls preload="metadata"></video>
          <div class="drag-handle" id="drag-cur" title="Drag onto your desktop, a folder or an upload window">⠿ Drag this video out</div></div>
        <div class="panel"><h2>Transcript <span class="muted" id="tl-label" style="font-weight:400"></span></h2>
          <div class="legend">Click a word to jump there. <span style="border-bottom:2px solid var(--amber)">LOOK AT</span> ·
            <span style="background:var(--red-bg);color:var(--red)">flag</span> · <s class="muted">not in this reel</s></div>
          <div class="words" id="words"></div></div>
      </div>
      <div><div class="tabs" id="tabs"></div><div id="tab"></div></div>
    </div></div>`;

  document.querySelectorAll(".actions [data-step]").forEach(el => el.onclick = () => startAction(d, el.dataset.step));
  if ($("#do-primary")) $("#do-primary").onclick = () => startAction(d, primary.step);
  if ($("#do-approve")) $("#do-approve").onclick = () => startAction(d, "approve");
  if ($("#go-paper")) $("#go-paper").onclick = () => { curTab = "paper"; renderTab(); $("#tabs").scrollIntoView({ behavior: "smooth" }); };
  if ($("#open-review")) $("#open-review").onclick = () => openFolder("review", d.job, d.reel);
  if ($("#copy")) $("#copy").onclick = () => copy(c.prompt);
  if ($("#put-back")) $("#put-back").onclick = async () => {
    try { await api("/api/move", { key: c.key, lane: c.lane }); BOARD = null; showReel(d.job, d.reel || "", true); }
    catch (e) { toast(e.message, true); }
  };
  if ($("#pref")) $("#pref").onclick = async () => {
    try { await api("/api/preferred", { job: d.job, reel: d.reel }); BOARD = null; showReel(d.job, d.reel, true); } catch (e) { toast(e.message, true); }
  };

  // video
  VID = $("#vid");
  $("#vtabs").innerHTML = d.videos.map(v => `<button data-k="${esc(v.key)}" title="Click to play · drag to copy the file">${esc(v.label)}</button>`).join("") ||
    `<span class="muted">No video yet.</span>`;
  document.querySelectorAll("#vtabs button").forEach(x => {
    x.onclick = () => pickVideo(x.dataset.k);
    const v = d.videos.find(y => y.key === x.dataset.k);
    dragVideo(x, v.url, v.name);
  });
  const handle = $("#drag-cur");
  handle.setAttribute("draggable", "true");
  handle.addEventListener("dragstart", e => {
    if (!curVideo) return e.preventDefault();
    const abs = location.origin + curVideo.url;
    e.dataTransfer.effectAllowed = "copy";
    e.dataTransfer.setData("DownloadURL", `video/mp4:${curVideo.name.replace(/:/g, "-")}:${abs}`);
    e.dataTransfer.setData("text/uri-list", abs);
  });
  if (!d.videos.length) handle.classList.add("hidden");
  const start = d.videos.find(v => v.key === prevKey) || d.videos.find(v => v.key.startsWith("final")) ||
    d.videos.find(v => v.key === "rough") || d.videos[0];
  if (start) pickVideo(start.key, prevTime);
  VID.addEventListener("play", tick); VID.addEventListener("seeked", () => highlight(true));
  VID.addEventListener("pause", () => cancelAnimationFrame(rafId));
  if ($("#play-rough")) $("#play-rough").onclick = () => { if (d.videos.find(v => v.key === "rough")) pickVideo("rough"); seek(0.3, true); };

  // tabs
  const tabs = [["review", `Review${d.look.length ? ` (${d.look.filter(l => !l.decision || l.decision === "unsure").length} open)` : ""}`],
    ["flags", `Compliance${(d.flags.live.length + d.flags.recorded.length) ? " ⚠" : ""}`], ["paper", "Paper edit"],
    ["script", "Script vs said"], ["qc", "QC & caption"], ["more", "Files & history"]];
  $("#tabs").innerHTML = tabs.map(([k, l]) => `<button data-t="${k}">${esc(l)}</button>`).join("");
  document.querySelectorAll("#tabs button").forEach(x => x.onclick = () => { curTab = x.dataset.t; renderTab(); });
  renderTab();
}

function startAction(d, step) {
  const a = d.actions.find(x => x.step === step);
  if (!a) return;
  runStep({ ...a, job: d.job, reel: d.reel || "" }, () => { BOARD = null; showReel(d.job, d.reel || "", true); });
}

function pickVideo(key, t = 0) {
  const v = REEL.videos.find(x => x.key === key);
  if (!v) return;
  curVideo = v;
  document.querySelectorAll("#vtabs button").forEach(b => b.classList.toggle("on", b.dataset.k === key));
  if ($("#drag-cur")) $("#drag-cur").textContent = `⠿ Drag out: ${v.name}`;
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
      return `<div class="look ${l.decision ? "d-" + l.decision : ""}"><div class="${l.quote ? "q" : ""}" data-i="${i}">${l.quote ? `▶ “${esc(l.quote)}”` : `<b>${esc(l.note)}</b>`}</div>
        ${l.quote ? `<div class="note">${esc(l.note)}</div>` : ""}
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <span class="t">${where ? esc(where) : "no single place in the video"}</span>
          <span class="seg3">${DEC.map(([k, lab]) => `<button class="${k} ${l.decision === k ? "on" : ""}" data-id="${l.id}" data-d="${k}">${lab}</button>`).join("")}</span>
        </div></div>`;
    }).join("") : `<p class="muted">No LOOK AT notes for this reel.</p>`;
    el.innerHTML = `<div class="panel"><h2>LOOK AT lines</h2>
        <p class="muted" style="margin-top:0">Click a line to hear it. Your choices are saved to <code>decisions.json</code> in this reel's folder;
        Claude applies them to the cut (nothing here re-renders). Keep = leave it in · Cut = take it out · Not sure = ask again.</p>${looks}</div>
      ${d.reel ? `<div class="panel"><h2>My notes</h2><textarea id="notes" placeholder="Anything about this reel: what to change, what you liked…">${esc(d.nick_notes)}</textarea>
        <div style="display:flex;gap:8px;align-items:center;margin-top:6px"><button class="btn primary" id="save-notes">Save notes</button>
        <span class="muted" id="notes-state">Saved to nick-notes.md in this reel's folder (Ctrl+S saves)</span></div></div>` : ""}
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
    const ap = d.actions.find(a => a.step === "approve");
    el.innerHTML = `<div class="panel"><h2>Paper edit (what's kept)</h2>
      ${p.intro.map(x => `<p style="margin:4px 0">${esc(x)}</p>`).join("")}
      <table class="pe">${p.rows.map(r => `<tr><td class="muted">${r.n}</td><td class="muted">seg ${esc(r.seg)}</td><td>${esc(r.kept)}</td></tr>`).join("")}</table>
      ${p.after.map(x => `<p class="muted" style="margin:6px 0">${esc(x)}</p>`).join("")}
      ${!p.rows.length ? `<p class="muted">No paper edit yet.</p>` : ""}
      ${ap && ap.enabled ? `<button class="btn primary" id="tab-approve">Approve paper edit</button>` : ""}</div>`;
    if ($("#tab-approve")) $("#tab-approve").onclick = () => startAction(d, "approve");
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
    el.innerHTML = `<div class="panel"><h2>Files</h2>
        <p class="muted" style="margin-top:0">In the studio folder (${esc((BOARD && BOARD.paths.studio) || "")}).</p>
        <table class="pe">${d.files.map(f => `<tr><td>${esc(f.what)}</td><td class="muted mono">${esc(f.path)}</td></tr>`).join("")}</table>
        <div class="btns" style="margin-top:8px"><button class="btn" id="o-clip">📁 Open clip folder</button>
          ${d.reel ? `<button class="btn" id="o-reel">📁 Open reel folder</button>` : ""}
          ${d.review_folder ? `<button class="btn" id="o-review">📁 Open in 2 For Review</button>` : ""}</div></div>
      <div class="panel"><h2>Takes of ${esc(d.reel || "")}</h2>${d.alternates.length > 1 ? d.alternates.map(a =>
        `<div style="margin:4px 0">${a.preferred ? "★" : "☆"} <a href="#/reel/${encodeURIComponent(a.job)}/${encodeURIComponent(a.reel)}">${esc(a.clip)}</a>
         <span class="muted">${fmtLen(a.length)}</span>${a.job === d.job ? " <span class='muted'>(this one)</span>" : ""}</div>`).join("")
        : `<p class="muted">Only one take of this script.</p>`}</div>
      <div class="panel"><h2>Clip notes</h2>${[...d.intake_notes, ...d.layout_notes].map(n => `<div>• ${esc(n)}</div>`).join("") || `<p class="muted">None.</p>`}</div>
      <div class="panel"><h2>Runs from this dashboard</h2>${d.runs.length ? d.runs.slice().reverse().map(r =>
        `<details><summary>${esc(r.ended || r.started)} · ${esc(r.step)}${r.reel ? " " + esc(r.reel) : ""} · ${r.rc === 0 ? "ok" : r.rc === 2 ? "checks to look at" : "failed (" + esc(r.rc) + ")"}</summary>
         <pre class="out">${esc((r.tail || []).join("\n"))}</pre></details>`).join("") : `<p class="muted">None yet.</p>`}</div>`;
    $("#o-clip").onclick = () => openFolder("clip", d.job);
    if ($("#o-reel")) $("#o-reel").onclick = () => openFolder("reel", d.job, d.reel);
    if ($("#o-review")) $("#o-review").onclick = () => openFolder("review", d.job, d.reel);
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
    toast(next ? `Saved: ${DEC.find(x => x[0] === next)[1]}` : "Cleared");
    BOARD = null;
    showReel(REEL.job, REEL.reel || "", true);  // the "what to do now" box depends on the decisions
  } catch (e) { toast(e.message, true); }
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
      <button class="btn ${isDeliver ? "danger" : "primary"}" id="m-yes" ${isDeliver ? "disabled" : ""}>${isDeliver ? "Deliver" : a.step === "approve" ? "Approve" : "Run"}</button></div>`);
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
