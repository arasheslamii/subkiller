// Subscription Killer dashboard — vanilla JS, live over SSE.
const $ = (s, el = document) => el.querySelector(s);
const gbp = (n) => "£" + Number(n || 0).toFixed(2);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
let dash = null, cfg = null, shownTotal = null;
const runs = new Map();          // run_id -> {el, service, t0, steps, timer}
const runByService = new Map();  // service -> run_id
const freshStamps = new Set();

async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}

// ---------------- receipt (FIND + REMIND) ----------------
function dueText(s) {
  const d = s.days_to_next;
  if (s.is_trial) return `<span class="soon">Trial ends ${d <= 0 ? "today" : d === 1 ? "tomorrow" : `in ${d} days`}</span>, then ${gbp(s.amount_gbp)}/mo`;
  const when = new Date(s.next_charge).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  const freq = { weekly: "every week", monthly: "monthly", quarterly: "every 3 months", annual: "yearly" }[s.frequency] || s.frequency;
  const per = s.frequency === "weekly" ? `${gbp(s.amount_gbp)} a week, ` : "";
  return `${per}${freq}, next ${d <= 3 ? `<span class="soon">${when}</span>` : when}`;
}

function renderReceipt() {
  const has = dash && dash.subscriptions.length;
  $("#empty").hidden = !!has; $("#filled").hidden = !has;
  if (!has) return;
  animateTotal(dash.total_monthly_gbp);
  const saved = $("#saved");
  saved.hidden = !dash.saved_monthly_gbp;
  saved.innerHTML = `<span class="saved-label">Saved</span><span class="saved-num">${gbp(dash.saved_monthly_gbp)}<small>/mo</small></span><span class="saved-yr">${gbp(dash.saved_monthly_gbp * 12)} a year back in your pocket</span>`;
  const ta = $("#trial-alert");
  ta.hidden = !dash.trials_ending_soon.length;
  ta.textContent = dash.trials_ending_soon.length ? `${dash.trials_ending_soon.join(", ")}: free trial ends soon. Cancel before you're charged.` : "";
  const active = dash.subscriptions.filter((s) => s.status === "active").length;
  $("#receipt-meta").textContent = `${dash.subscriptions.length} recurring charges found, ${active} still active`;
  $("#items").innerHTML = dash.subscriptions.map((s) => {
    const running = s.service_key && runByService.has(s.service_key) && runs.get(runByService.get(s.service_key))?.live;
    const cls = ["item", s.is_trial && "trial", s.status === "cancelled" && "cancelled", running && "running"].filter(Boolean).join(" ");
    let act;
    if (s.status === "cancelled") act = "";
    else if (s.agent_cancellable) act = running ? `<span class="manual">Agent working…</span>` : `<button class="btn primary" data-cancel="${s.id}">Cancel</button>`;
    else act = `<span class="tag-manual" title="Cancel this one yourself, the agent doesn't support this site yet">Manual</span>`;
    const stamp = s.status === "cancelled" && s.proof
      ? `<div class="stamp ${freshStamps.has(s.service_key) ? "fresh" : ""}">Cancelled<small>${esc(s.proof.confirmation_code)}</small></div>` : "";
    let auto = "";
    if (s.is_trial && s.agent_cancellable && s.status === "active" && !running) {
      if (s.auto_cancel_at) {
        const at = new Date(s.auto_cancel_at).toLocaleString("en-GB", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
        auto = `<div class="item-auto set">Agent will cancel it on ${at}, before you're charged.
          <button class="link" data-sched-run="${s.id}">Run it now</button> <button class="link" data-sched-del="${s.id}">Undo</button></div>`;
      } else {
        auto = `<div class="item-auto"><button class="link" data-sched="${s.id}">Auto-cancel before the trial ends</button></div>`;
      }
    }
    return `<li class="${cls}">
      <div class="item-name">${esc(s.name)}</div><div class="item-amt">${gbp(s.monthly_gbp)}</div>
      <div class="item-sub">${dueText(s)}</div><div class="item-act">${act}</div>${auto}${stamp}</li>`;
  }).join("");
  freshStamps.clear();
  const reachable = dash.subscriptions.filter((s) => s.agent_cancellable && s.status === "active").length;
  $("#btn-cancel-all").disabled = !reachable;
  $("#btn-cancel-all").textContent = reachable ? reachable > 1 ? `Cancel all ${reachable} at once` : "Cancel the one the agent can reach" : "Nothing left for the agent to cancel";
  $("#parallel-hint").textContent = cfg ? `Each one gets its own agent and cloud browser, up to ${cfg.max_parallel} at a time.` : "";
}

function animateTotal(target) {
  const el = $("#total");
  const from = shownTotal ?? target;
  shownTotal = target;
  if (from === target || matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = gbp(target); return; }
  const t0 = performance.now(), dur = 1100;
  const step = (now) => {
    const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
    el.textContent = gbp(from + (target - from) * e);
    if (k < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

async function refresh() { dash = await api("/api/subscriptions"); renderReceipt(); }

// ---------------- agent desk (CANCEL) ----------------
function serviceName(key) { return cfg?.services?.[key]?.name || key; }

function ensureRun(run_id, service, t) {
  if (runs.has(run_id)) return runs.get(run_id);
  $("#desk-empty")?.remove();
  const el = $("#run-tpl").content.firstElementChild.cloneNode(true);
  $(".run-name", el).textContent = serviceName(service);
  $("#runs").prepend(el);
  const r = { el, service, t0: t ? Math.min(t * 1000, Date.now()) : Date.now(), steps: 0, live: true };
  r.timer = setInterval(() => {
    const s = Math.floor((Date.now() - r.t0) / 1000);
    $(".run-clock", el).textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }, 500);
  runs.set(run_id, r);
  runByService.set(service, run_id);
  setStatus(r, "Queued");
  el.classList.add("live");
  return r;
}

// Status chip progression, inferred from what the agent says and does (never goes backwards).
const STAGE_RX = [/log ?in|sign ?in|password|email|credential|secret|account/i, /cancel|membership|subscription|settings|manage/i, /offer|discount|stay|pause|no,? thanks|decline|keep|retention|are you sure|survey|reason|fee/i];
function stage(r, n) {
  if (n <= (r.stage ?? -1)) return;
  r.stage = n;
  $$(".stages li", r.el).forEach((li, i) => { li.classList.toggle("done", i < n); li.classList.toggle("on", i === n); });
}
function inferStage(r, text, tool) {
  if (VAULT_TOOLS.has(tool)) return stage(r, 0);
  for (let i = STAGE_RX.length - 1; i >= 0; i--) if (STAGE_RX[i].test(text || "")) { if (i > (r.stage ?? -1)) stage(r, i); return; }
}
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
function setStatus(r, text) { $(".run-status", r.el).textContent = text; }

function log(r, html, cls = "", ts) {
  const ol = $(".log", r.el);
  const s = Math.max(0, Math.floor(((ts ? ts * 1000 : Date.now()) - r.t0) / 1000));
  const li = document.createElement("li");
  li.innerHTML = `<span class="t">${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}</span><span class="${cls}">${html}</span>`;
  const atBottom = ol.scrollHeight - ol.scrollTop - ol.clientHeight < 40;
  ol.append(li);
  if (atBottom) ol.scrollTop = ol.scrollHeight;
}

// Frames load asynchronously and can finish out of order (slow S3 fetch, SSE replay burst).
// Only ever paint a frame newer than the one on screen, so the last frame is always the agent's last view.
function showShot(r, src, tries = 0) {
  const seq = tries ? src.seq : (r.shotSeq = (r.shotSeq || 0) + 1);
  const url = typeof src === "string" ? src : src.url;
  const img = $(".screen img", r.el);
  const pre = new Image();
  pre.onload = () => {
    if (seq < (r.shownSeq || 0)) return;
    r.shownSeq = seq;
    img.src = pre.src; img.hidden = false; $(".screen-wait", r.el)?.remove();
  };
  pre.onerror = () => { if (tries < 2 && seq === r.shotSeq) setTimeout(() => showShot(r, { url, seq }, tries + 1), 800); };
  pre.src = "/api/shot?src=" + encodeURIComponent(url) + (tries ? `&r=${tries}` : "");
}

function finish(r, e) {
  r.live = false; clearInterval(r.timer);
  r.el.classList.remove("live");
  $(".approval", r.el).hidden = true; syncModal();
  const a = e.answer && typeof e.answer === "object" ? e.answer : {};
  const res = $(".result", r.el);
  res.hidden = false;
  if (a.cancelled) {
    r.el.classList.add("ok"); res.className = "result ok";
    setStatus(r, `Cancelled in ${e.seconds}s`);
    stage(r, 3); $$(".stages li", r.el).forEach((li) => { li.classList.add("done"); li.classList.remove("on"); });
    const scr = $(".screen", r.el);
    if (!$(".run-stamp", scr)) scr.insertAdjacentHTML("beforeend", `<div class="run-stamp${isLive(e) ? " fresh" : ""}">Cancelled</div>`);
    res.innerHTML = `<div class="res-label">Confirmation code</div><div class="res-code">${esc(a.confirmation_code || "—")}</div>` +
      (a.offers_declined?.length ? `<div class="res-row">Turned down: ${esc(a.offers_declined.join("; "))}</div>` : "") +
      (a.fee_paid_gbp ? `<div class="res-row">Fee you approved: ${gbp(a.fee_paid_gbp)}</div>` : "");
  } else if (e.status === "completed") {
    r.el.classList.add("stopped"); res.className = "result stopped";
    setStatus(r, "Stopped, not cancelled");
    res.innerHTML = `<b>Not cancelled.</b> ${esc(a.summary || (typeof e.answer === "string" ? e.answer : ""))}`;
  } else {
    r.el.classList.add("fail"); res.className = "result fail";
    setStatus(r, "Failed");
    res.innerHTML = `<b>The agent couldn't finish.</b> ${esc(e.error || e.status || "")}`;
  }
  const name = serviceName(r.service);
  if (isLive(e)) maybeCelebrate();
  if (isLive(e)) speak?.(a.cancelled ? `${name} is cancelled.` : e.status === "completed" ? `${name} was not cancelled.` : `${name} failed.`);
  refresh();
}

function showApproval(r, e) {
  const box = $(".approval", r.el);
  box.hidden = false;
  $(".approval-q", box).textContent = e.question;
  $(".approval-svc", box).textContent = `${serviceName(r.service)} agent needs your decision`;
  document.body.classList.add("modal-open");
  const opts = $(".approval-opts", box);
  opts.innerHTML = "";
  e.options.forEach((o) => {
    const b = document.createElement("button");
    b.className = "btn " + (/^(yes|approve|pay|ok)/i.test(o) ? "approve" : /^(no|deny|don|stop|cancel)/i.test(o) ? "deny" : "");
    b.textContent = o;
    b.onclick = async () => {
      opts.querySelectorAll("button").forEach((x) => (x.disabled = true));
      await api(`/api/approvals/${e.session_id}/${encodeURIComponent(e.call_id)}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ answer: o }) }).catch(() => {});
    };
    opts.append(b);
  });
  const total = e.timeout_s || 90;
  let left = total;
  clearInterval(box._t);
  const tick = () => {
    $(".ring-n", box).textContent = Math.max(0, left);
    box.style.setProperty("--k", Math.max(0, left) / total);
    $(".approval-timer", box).textContent = left > 0 ? `No answer in ${left}s and the agent won't pay, it will stop.` : "";
  };
  tick();
  box._t = setInterval(() => {
    left -= 1; tick();
    if (left <= 0 || box.hidden) { clearInterval(box._t); syncModal(); }
  }, 1000);
  if (isLive(e)) speak?.(e.question);
}

function syncModal() { document.body.classList.toggle("modal-open", $$(".run .approval").some((b) => !b.hidden)); }

// Payoff: once every agent on the desk has finished and at least one cancelled, glow + confetti.
function maybeCelebrate() {
  const all = [...runs.values()];
  if (!all.length || all.some((x) => x.live) || !all.some((x) => x.el.classList.contains("ok"))) return;
  document.body.classList.remove("celebrate"); void document.body.offsetWidth; document.body.classList.add("celebrate");
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const box = document.createElement("div"); box.className = "confetti"; box.setAttribute("aria-hidden", "true");
  const cols = ["#22E58A", "#7CF5C0", "#FFFFFF", "#A78BFA", "#FBBF24"];
  for (let i = 0; i < 90; i++) {
    const p = document.createElement("i");
    p.style.cssText = `left:${Math.random() * 100}%;background:${cols[i % cols.length]};animation-delay:${Math.random() * .6}s;animation-duration:${2.2 + Math.random() * 1.6}s;--dx:${(Math.random() - .5) * 240}px;--rot:${Math.random() * 900}deg`;
    box.append(p);
  }
  document.body.append(box); setTimeout(() => box.remove(), 4800);
}

// Replayed history (page load / reconnect) is drawn but never spoken again.
const isLive = (e) => !cfg?.now || (e.t || 0) >= cfg.now;

const VAULT_TOOLS = new Set(["list_secrets", "fill_secret_at"]);
const OUR_TOOLS = new Set(["get_subscription_context", "ask_user", "log_cancellation"]);

function onEvent(e) {
  const k = e.kind;
  if (k === "subscriptions_updated") return refresh();
  if (k === "subscription_cancelled") { freshStamps.add(e.service); return refresh(); }
  if (!e.run_id) return;
  const r = ensureRun(e.run_id, e.service, e.t);
  const ts = e.t;
  switch (k) {
    case "queued":
      if (e.origin === "schedule" && !$(".badge-sched", r.el)) $(".run-name", r.el).insertAdjacentHTML("afterend", `<span class="badge-sched">Scheduled</span>`);
      setStatus(r, e.origin === "schedule" ? "Started by H Schedules" : "Waiting for a free browser"); renderReceipt(); break;
    case "session":
      setStatus(r, "Starting");
      if (e.agent_view_url) { const a = $(".agent-view", r.el); a.href = e.agent_view_url; a.hidden = false; }
      log(r, "Started an H agent session in a fresh cloud browser", "", ts);
      break;
    case "state": if (e.text === "running") setStatus(r, "Working"); if (e.text === "awaiting_tool_results") setStatus(r, "Waiting on our tools"); break;
    case "observe":
      if (e.url) { $(".url", r.el).textContent = e.url; if (/login|signin|sign-in/i.test(e.url)) stage(r, 0); else if (/cancel/i.test(e.url)) stage(r, 1); }
      if (e.image) showShot(r, e.image);
      break;
    case "think": log(r, esc(e.text), "think", ts); inferStage(r, e.text); break;
    case "action":
      if (OUR_TOOLS.has(e.tool) || e.tool === "answer") break; // shown via tool_call / done
      r.steps += 1; $(".run-steps", r.el).textContent = `${r.steps} actions`;
      log(r, `${esc(e.label)} ${esc(e.text || "")}`, VAULT_TOOLS.has(e.tool) ? "vault" : "", ts);
      inferStage(r, `${e.label || ""} ${e.text || ""}`, e.tool);
      break;
    case "tool_call":
      log(r, `Asked our app: <b>${esc(e.tool)}</b>`, "tool", ts);
      break;
    case "tool_result":
      if (e.tool === "log_cancellation") log(r, `Proof saved: ${esc(e.result?.confirmation_code)}`, "tool", ts);
      if (e.tool === "get_subscription_context") log(r, `Got your account and cancellation rules`, "tool", ts);
      break;
    case "approval_request": stage(r, 2); showApproval(r, e); setStatus(r, "Needs your decision"); log(r, `Asked you: ${esc(e.question)}`, "tool", ts); break;
    case "approval_resolved":
      $(".approval", r.el).hidden = true; syncModal();
      log(r, e.by === "user" ? `You answered: ${esc(e.answer)}` : "No answer in time, so the agent won't pay", "tool", ts);
      setStatus(r, "Working");
      break;
    case "error": log(r, esc(e.text), "err", ts); break;
    case "done": finish(r, e); break;
  }
}

let lastT = 0;
function connect() {
  const es = new EventSource("/api/events");
  es.onmessage = (m) => {
    const e = JSON.parse(m.data);
    if (e.t && e.t <= lastT) return; // already handled before a reconnect replay
    lastT = Math.max(lastT, e.t || 0);
    onEvent(e);
  };
  es.onerror = () => { es.close(); setTimeout(connect, 1500); };
}

// ---------------- actions ----------------
document.addEventListener("click", async (ev) => {
  const ds = ev.target?.dataset || {};
  if (ds.sched || ds.schedRun || ds.schedDel) {
    ev.target.disabled = true;
    const id = ds.sched || ds.schedRun || ds.schedDel;
    const req = ds.sched ? api(`/api/schedule/${id}`, { method: "POST" })
      : ds.schedRun ? (showDesk(), api(`/api/schedule/${id}/run`, { method: "POST" }))
      : api(`/api/schedule/${id}`, { method: "DELETE" });
    await req.catch((x) => alertBox(x.message));
    return refresh();
  }
  const id = ds.cancel;
  if (id) { ev.target.disabled = true; showDesk(); await api(`/api/cancel/${id}`, { method: "POST" }).catch((x) => alertBox(x.message)); }
});
// bring the agent desk into view so everyone watches the browsers start
const showDesk = () => scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
$("#btn-cancel-all").onclick = () => { showDesk(); api("/api/cancel-all", { method: "POST" }).catch((x) => alertBox(x.message)); };
$("#btn-sample").onclick = () => api("/api/statement/sample", { method: "POST" }).then((d) => { dash = d; renderReceipt(); });
$("#btn-reset").onclick = async () => {
  runs.forEach((r) => clearInterval(r.timer)); runs.clear(); runByService.clear();
  $("#runs").innerHTML = `<div class="desk-empty" id="desk-empty"><p>Press <b>Cancel</b> on a subscription to watch the agent work.</p></div>`;
  document.body.classList.remove("celebrate", "modal-open");
  shownTotal = null; dash = await api("/api/reset", { method: "POST" }); renderReceipt();
};
async function upload(file) {
  const fd = new FormData(); fd.append("file", file);
  try { dash = await api("/api/statement", { method: "POST", body: fd }); renderReceipt(); } catch (x) { alertBox(x.message); }
}
$("#file").onchange = (e) => e.target.files[0] && upload(e.target.files[0]);
["dragenter", "dragover"].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); document.body.classList.add("dragging"); }));
["dragleave", "drop"].forEach((t) => addEventListener(t, (e) => { e.preventDefault(); document.body.classList.remove("dragging"); }));
addEventListener("drop", (e) => e.dataTransfer.files[0] && upload(e.dataTransfer.files[0]));
function alertBox(msg) { $("#desk-sub").textContent = msg; }

// voice hook (stretch, filled in by voice.js if present)
let speak = null;

(async () => {
  cfg = await api("/api/config");
  await refresh();
  connect();
})();
