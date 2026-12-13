/* Ask (redesign step 5, 2026-12-10): the drawer on every page. Questions are answered from the person's own record
   with no AI (POST /ask); a pasted job link shows the role, the plan and one button (Get it ready = the one-role run,
   which uses credits and never submits). Everything the server sends is drawn with textContent. A run being followed
   is kept in sessionStorage, so closing the drawer or changing page picks it up again. */
(function () {
  "use strict";
  const launch = document.getElementById("askd-launch");
  if (!launch) return;
  const root = document.documentElement;
  const MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
  const FOLLOW = "ask-follow";
  const POLL_MS = 3000;
  const SUGGEST = ["Who should I follow up with?", "What should I apply to?", "How is my claim week?"];
  const kbd = launch.querySelector("kbd");
  if (kbd) kbd.textContent = MAC ? "⌘K" : "Ctrl K";

  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function svg(paths, cls) {
    const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg");
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("aria-hidden", "true");
    if (cls) s.setAttribute("class", cls);
    paths.forEach(d => {
      const p = document.createElementNS(ns, "path");
      p.setAttribute("d", d);
      s.append(p);
    });
    return s;
  }
  const ICON_X = ["M6 6l12 12", "M18 6L6 18"], ICON_SEND = ["M5 12h14", "M13 6l6 6-6 6"], ICON_TICK = ["M5 12.5l4.5 4.5L19 7.5"];
  function stroke(s) { s.setAttribute("fill", "none"); s.setAttribute("stroke", "currentColor"); s.setAttribute("stroke-width", "2"); s.setAttribute("stroke-linecap", "round"); s.setAttribute("stroke-linejoin", "round"); return s; }
  function safeHref(h) { return typeof h === "string" && (/^\/(?!\/)/.test(h) || /^https?:\/\//i.test(h)) ? h : ""; }

  // ---- the drawer ----
  const scrim = el("div", "askd-scrim");
  const box = el("aside", "askd");
  box.id = "askd";
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-modal", "true");
  box.setAttribute("aria-labelledby", "askd-h");
  box.inert = true;
  const head = el("div", "askd-head"), h = el("h2", null, "Your coach"), x = el("button", "askd-x");
  h.id = "askd-h";
  x.type = "button";
  x.setAttribute("aria-label", "Close Ask");
  x.append(stroke(svg(ICON_X)));
  head.append(h, x);
  const form = el("form", "askd-form"), q = el("textarea"), send = el("button", "askd-send");
  q.id = "askd-q";
  q.rows = 1;
  q.placeholder = "Ask your coach, or paste a job link";
  q.setAttribute("aria-label", "Ask your coach a question or paste a job link");
  send.type = "submit";
  send.setAttribute("aria-label", "Send");
  send.append(stroke(svg(ICON_SEND)));
  form.append(q, send);
  const body = el("div", "askd-body");
  body.setAttribute("aria-live", "polite");
  const foot = el("p", "askd-foot", "Answers come from your own record. No AI is used to answer.");
  // Three tabs (Harun picked layout A, 2026-12-13): Today (the moment, your week, tips, practice), Practice (a session
  // right here) and Chat (questions from your record, and your own AI when it's on). The box sits at the bottom.
  const tabs = el("div", "askd-tabs");
  tabs.setAttribute("role", "tablist");
  tabs.setAttribute("aria-label", "Coach");
  const TABS = [["today", "Today"], ["practice", "Practice"], ["chat", "Chat"]];
  const tabBtn = {};
  TABS.forEach(([id, label]) => {
    const b = el("button", "askd-tab", label);
    b.type = "button";
    b.setAttribute("role", "tab");
    b.dataset.tab = id;
    b.addEventListener("click", () => setTab(id));
    tabBtn[id] = b;
    tabs.append(b);
  });
  box.append(head, tabs, body, form, foot);
  document.body.append(scrim, box);

  let isOpen = false, closeTimer = 0, pollTimer = 0, seq = 0, atStart = false, tab = "today", chatOn = false;
  function markTab(id) {
    tab = id;
    TABS.forEach(([t]) => tabBtn[t].setAttribute("aria-selected", String(t === id)));
    const chatting = id === "chat" && chatOn;
    q.placeholder = chatting ? "Talk it over with your coach" : "Ask your coach, or paste a job link";
    foot.textContent = chatting ? "Chat uses your own AI, inside your monthly budget. It never sees your check-ins, notes or emails."
      : "Answers come from your own record. No AI is used to answer.";
  }
  function setTab(id, arg) {
    drill = null;
    seq++;
    stopPoll();
    markTab(id);
    if (id === "practice") showPractice(arg || "");
    else if (id === "chat") showChat();
    else start();
  }

  function open(instant) {
    clearTimeout(closeTimer);
    if (isOpen) return;
    isOpen = true;
    box.classList.toggle("instant", !!instant);
    root.classList.toggle("askd-instant", !!instant);
    box.inert = false;
    root.classList.add("askd-on");
    box.classList.add("open");
    launch.setAttribute("aria-expanded", "true");
    peek.hidden = true;
    if (!body.firstChild || follow()) { markTab("today"); start(); }
    q.focus({ preventScroll: true });
  }
  function close(instant) {
    if (!isOpen) return;
    isOpen = false;
    box.classList.toggle("instant", !!instant);
    root.classList.toggle("askd-instant", !!instant);
    box.classList.remove("open");
    root.classList.remove("askd-on");
    box.inert = true;
    launch.setAttribute("aria-expanded", "false");
    launch.focus({ preventScroll: true });
    stopPoll();
    // The contents leave once the drawer is out of sight, so the next open rises again.
    closeTimer = setTimeout(() => { body.replaceChildren(); }, 260);
  }

  launch.setAttribute("aria-controls", "askd");
  launch.setAttribute("aria-expanded", "false");
  launch.addEventListener("click", () => open(false));
  x.addEventListener("click", () => close(false));
  // The coach speaks first (moments, 2026-12-13): a dot on the button when today's moment is new, and on a wide screen
  // its first line beside the button. Opening Coach on it marks it seen; it stays the day's moment.
  const peek = el("button", "askd-peek");
  peek.type = "button";
  peek.hidden = true;
  peek.addEventListener("click", () => open(false));
  document.body.append(peek);
  function seenMoment(key) {
    launch.classList.remove("has-moment");
    launch.setAttribute("aria-label", "Coach");
    peek.hidden = true;
    const fd = new FormData();
    fd.append("key", key);
    fetch("/coach/seen", { method: "POST", body: fd, credentials: "same-origin" }).catch(() => {});
  }
  fetch("/coach/peek", { credentials: "same-origin", headers: { accept: "application/json" } })
    .then(r => (r.ok ? r.json() : null))
    .then(d => {
      if (!d || !d.has || isOpen) return;
      launch.classList.add("has-moment");
      launch.setAttribute("aria-label", "Coach: something new from your coach");
      if (d.preview && window.matchMedia("(min-width: 900px)").matches) { peek.textContent = d.preview; peek.hidden = false; }
    })
    .catch(() => {});
  // A moment's step: #log opens Log an application; #dua-week opens the work-search sheet on Today, else the log page.
  body.addEventListener("click", e => {
    const go = e.target.closest("[data-moment-go]");
    if (!go) return;
    const href = go.getAttribute("href");
    if (href === "#log") {
      const b = document.querySelector(".applied-open");
      e.preventDefault();
      close(false);
      if (b) b.click(); else location.assign("/roles?view=applied");
    } else if (href === "#dua-week") {
      const d = document.getElementById("dua-week");
      e.preventDefault();
      close(false);
      if (d && d.showModal) d.showModal(); else location.assign("/dua?tab=log");
    }
  });
  // Plan it / Change your plan: on Today the planner's sheet takes over from the drawer; elsewhere the link goes to /plan.
  body.addEventListener("click", e => {
    const a = e.target.closest("[data-plan-open]"), sheet = document.getElementById("plan");
    if (!a || !sheet || !sheet.showModal) return;
    e.preventDefault();
    close(false);
    if (!sheet.open) sheet.showModal();
  });
  scrim.addEventListener("click", () => close(false));
  document.addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && !e.altKey && !e.shiftKey && (e.key === "k" || e.key === "K")) {
      e.preventDefault();  // a keyboard toggle opens and closes with no motion
      isOpen ? close(true) : open(true);
      return;
    }
    if (!isOpen) return;
    if (e.key === "Escape") {  // with an empty box, Escape goes back to the suggestions first, then closes
      e.preventDefault();
      if (!atStart && !q.value.trim()) { setTab(tab); q.focus(); } else close(false);
      return;
    }
    if (e.key === "Tab") {  // keep focus inside while open
      const f = [...box.querySelectorAll("button,a[href],textarea,input,[tabindex]:not([tabindex='-1'])")].filter(n => !n.disabled && n.offsetParent);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  q.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); }
  });
  q.addEventListener("input", () => {
    q.style.height = "auto";
    q.style.height = Math.min(q.scrollHeight, 140) + "px";
    if (!q.value.trim() && !atStart && !follow() && !(tab === "chat" && chatOn)) setTab(tab);  // a cleared box: the tab's start again
  });
  form.addEventListener("submit", e => {
    e.preventDefault();
    const text = q.value.trim();
    if (!text) return;
    const link = /^\s*https?:\/\/\S+\s*$/.test(text) || text.length >= 300;
    if (tab === "chat" && chatOn && !link) return chatSend(text);
    markTab("chat");
    ask(text);
  });

  // ---- chat with your coach (2026-12-13): only when turned on in Settings; every reply says which model wrote it ----
  let chatLog = null;
  function chatLine(role, text, model) {
    const d = el("div", "askc-turn askc-" + role);
    d.append(el("p", null, text));
    if (model) d.append(el("p", "askc-by", "Written by " + model + " on your account"));
    chatLog.append(d);
    body.scrollTop = body.scrollHeight;
    return d;
  }
  function chipsList(extra) {
    const chips = el("ul", "askd-chips");
    SUGGEST.forEach(s2 => { const li = el("li"); li.append(chip(s2)); chips.append(li); });
    const who = el("li");
    who.append(chip("Who do I know at?"));
    chips.append(who);
    const pr = el("li"), pb = el("button", "askd-chip", "Let's practise");
    pb.type = "button";
    pb.onclick = () => setTab("practice");
    pr.append(pb);
    chips.append(pr);
    return chips;
  }
  async function showChat() {
    const mine = seq;
    chatLog = el("div", "askc-log");
    chatLog.setAttribute("aria-live", "polite");
    show(el("p", "askd-intro", "Ask about your search, or paste a job link to get the application ready."), chipsList(), chatLog);
    atStart = true;
    try {
      const r = await fetch("/coach/chat", { credentials: "same-origin", headers: { accept: "application/json" } });
      const j = await r.json();
      if (mine !== seq) return;
      chatOn = !!j.on;
      markTab("chat");
      if (chatOn) {
        const here = el("li"), hb = el("button", "askd-chip", "Practise here, with notes");
        hb.type = "button";
        hb.onclick = () => drillStart();
        here.append(hb);
        body.querySelector(".askd-chips")?.append(here);
        const wipe = el("button", "askc-link", "Clear chat");
        wipe.type = "button";
        wipe.onclick = async () => { await post("/coach/chat/clear", {}); chatLog.replaceChildren(); q.focus(); };
        const h3 = el("div", "askc-head");
        h3.append(el("h3", null, "Talk it over"), wipe);
        chatLog.before(h3);
        (j.turns || []).forEach(t => chatLine(t.role, t.text, t.model));
      }
    } catch (err) { /* questions still work */ }
  }
  // A practice interview in the chat (2026-12-13), only with chat on: the coach asks three questions one at a time, the
  // person types each answer, their own AI gives notes (POST /practice/feedback), and the minutes go to the plan.
  let drill = null;
  async function drillStart() {
    if (!chatLog || !chatLog.isConnected) await showChat();
    let j = {};
    try { j = await (await fetch("/practice/session.json", { credentials: "same-origin" })).json(); } catch (err) { j = {}; }
    const qs = j.questions || [];
    if (!qs.length) return chatLine("note", "Practice didn't load. Try again in a moment.");
    drill = { qs, i: 0, t0: Date.now() };
    chatLine("coach", "Let's practise: three questions. Type your answer to each, the way you'd say it, and I'll give you notes. Nothing is recorded.");
    drillAsk();
  }
  function drillAsk() {
    const qn = drill.qs[drill.i];
    const d = chatLine("coach", `Question ${drill.i + 1} of ${drill.qs.length}: ${qn.text}`);
    if (qn.tip) d.append(el("p", "askc-by", qn.tip));
    q.placeholder = "Type your answer";
    q.focus();
  }
  async function drillAnswer(text) {
    const qn = drill.qs[drill.i];
    const wait = skeleton("Reading your answer");
    chatLog.append(wait);
    let r;
    try { r = await post("/practice/feedback", { question: qn.text, answer: text }); } catch (err) { r = { j: { kind: "error" } }; }
    wait.remove();
    const j = r.j || {};
    if (j.kind === "crisis") { drill = null; const d = el("div", "askc-crisis"); d.innerHTML = j.html || ""; chatLog.append(d); return; }
    if (j.kind === "reply") chatLine("coach", j.text, j.model);
    else chatLine("note", "I couldn't get notes on that one, but it still counts. On to the next.");
    drill.i++;
    if (drill.i < drill.qs.length) return drillAsk();
    const minutes = Math.max(1, Math.min(60, Math.round((Date.now() - drill.t0) / 60000)));
    const ids = drill.qs.map(x => x.id).join(",");
    drill = null;
    markTab("chat");
    let m = 0;
    try { const d = await post("/practice/done", { question_ids: ids, minutes }); m = (d.j || {}).minutes || 0; } catch (err) { m = 0; }
    chatLine("coach", "Three done. That's real preparation." + (m ? ` ${m} minute${m === 1 ? "" : "s"} added to interview prep on your plan for today.` : ""));
  }
  async function chatSend(text) {
    q.value = "";
    q.style.height = "";
    if (!chatLog || !chatLog.isConnected) await showChat();
    chatLine("person", text);
    if (drill) return drillAnswer(text);
    const wait = skeleton("Your coach is writing");
    chatLog.append(wait);
    let r;
    try { r = await post("/coach/chat", { text }); } catch (err) { r = { j: { kind: "error" } }; }
    wait.remove();
    const j = r.j || {};
    if (j.kind === "reply") return chatLine("coach", j.text, j.model);
    if (j.kind === "crisis") { const d = el("div", "askc-crisis"); d.innerHTML = j.html || ""; chatLog.append(d); return; }
    chatLine("note", {
      off: "Chat is off. Turn it on in Settings, under Daily run.",
      no_source: "No AI source is on. Turn one on in Settings, under Daily run, and chat will use it.",
      budget: "This month's AI budget is used up. Chat comes back next month, or raise the budget in Settings.",
    }[j.kind] || "Your AI didn't answer. Try again in a moment.");
  }

  // ---- practice, right here (2026-12-13): the same panel /practice shows, run by practice.js ----
  async function showPractice(forJob) {
    const mine = seq, wrap = el("div", "askd-practice");
    show(wrap, skeleton("Getting your questions"));
    atStart = true;
    let html = "";
    try {
      const r = await fetch("/practice/panel" + (forJob ? "?for=" + encodeURIComponent(forJob) : ""), { credentials: "same-origin" });
      html = r.ok ? await r.text() : "";
    } catch (err) { html = ""; }
    if (mine !== seq || !isOpen) return;
    if (!html) return problem("Practice didn't load. Try again in a moment.");
    show(wrap);
    atStart = true;
    wrap.innerHTML = html;  // server-rendered from this install's own questions
    if (window.jspPractice) window.jspPractice.mount(wrap.querySelector("[data-practice]"));
  }
  body.addEventListener("click", e => {
    const t = e.target.closest("a[href], [data-chat-open], [data-pr-home], [data-pr-again]");
    if (!t) return;
    if (t.matches("[data-chat-open]")) { e.preventDefault(); setTab("chat"); return; }
    if (t.matches("[data-pr-home]")) { e.preventDefault(); setTab("today"); return; }
    if (t.matches("[data-pr-again]")) { e.preventDefault(); setTab("practice"); return; }
    const href = t.getAttribute("href") || "";
    const m = /^\/practice(?:\?for=([^&#]*))?$/.exec(href);
    if (m) { e.preventDefault(); setTab("practice", m[1] ? decodeURIComponent(m[1]) : ""); }
  });

  // ---- talking to the server ----
  async function post(path, data) {
    const r = await fetch(path, { method: "POST", headers: { "x-in-page": "1", "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams(data), credentials: "same-origin" });
    let j = {};
    try { j = await r.json(); } catch (err) { j = {}; }
    return { ok: r.ok, status: r.status, j };
  }
  function show(...nodes) {
    atStart = false;
    const wrap = el("div", "askd-rise");
    wrap.append(...nodes);
    body.replaceChildren(wrap);
    body.scrollTop = 0;
  }
  function problem(text) { show(el("p", "askd-v", text || "That didn't work. Try again in a moment.")); }

  function start() {
    const f = follow();
    if (f) { markTab("chat"); showProgress(f); atStart = true; return; }
    const week = el("div", "askd-week");
    show(week);
    atStart = true;
    // Your week first (Harun 2026-12-13: Ask is also the coach): the server renders it; if it can't, the questions stand alone.
    const mine = ++seq;
    fetch("/ask/week", { credentials: "same-origin", headers: { accept: "text/html" } })
      .then(r => (r.ok ? r.text() : ""))
      .then(html => {
        if (!html || mine !== seq || !isOpen || !week.isConnected) return;
        week.innerHTML = html;
        const m = week.querySelector("[data-moment-key]");
        if (m) seenMoment(m.dataset.momentKey);
      })
      .catch(() => {});
  }
  function chip(text) {
    const b = el("button", "askd-chip", text);
    b.type = "button";
    // "Who do I know at?" needs a company: put the words in the box to finish, rather than asking it bare
    b.onclick = /\bat\??$/i.test(text) ? () => { q.value = text.replace(/\?$/, "") + " "; q.focus(); } : () => { q.value = text; ask(text); };
    return b;
  }

  async function ask(text, extra) {
    const my = ++seq;
    stopPoll();
    const link = !!extra || /^\s*https?:\/\/\S+\s*$/.test(text) || text.length >= 300;
    if (link) show(el("p", "askd-url", text.length > 120 ? text.slice(0, 117) + "…" : text), skeleton("Reading the posting"));
    let r;
    try { r = await post("/ask", Object.assign({ q: text }, extra || {})); } catch (err) { return my === seq && problem(); }
    if (my !== seq) return;
    if (!r.ok) return problem(r.j.title || r.j.detail);
    q.value = "";
    q.style.height = "";
    if (r.j.link) return showLink(r.j.link, text);
    showAnswer(r.j);
  }
  function skeleton(label) {
    const s = el("div", "askd-skel");
    s.setAttribute("role", "status");
    s.setAttribute("aria-label", label);
    s.append(el("i"), el("i"), el("i"));
    return s;
  }

  function showAnswer(a) {
    const out = [el("p", "askd-q", a.q)];
    (a.blocks || []).forEach(b => {
      if (b.t === "verdict") out.push(el("p", "askd-v", b.text));
      else if (b.t === "rows") out.push(rows(b.rows || []));
      else if (b.t === "ring") out.push(ring(b));
      else if (b.t === "chips") {
        const u = el("ul", "askd-chips");
        (b.items || []).forEach(t => { const li = el("li"); li.append(chip(t)); u.append(li); });
        out.push(u);
      } else if (b.t === "source") out.push(el("p", "askd-src", b.text));
    });
    // the other questions, one tap away (a miss already offers its own)
    if (a.kind) {
      const more = el("ul", "askd-chips askd-more");
      [...SUGGEST, "Who do I know at?"].filter(t => t !== a.q).forEach(t => { const li = el("li"); li.append(chip(t)); more.append(li); });
      out.push(el("p", "askd-more-h", "Ask something else"), more);
    }
    show(...out);
  }
  function rows(items) {
    const u = el("ul", "askd-rows");
    items.forEach(i => {
      const li = el("li"), href = safeHref(i.href), a = el(href ? "a" : "div");
      if (href) { a.href = href; if (/^https?:/i.test(href)) { a.target = "_blank"; a.rel = "noopener"; } }
      a.append(el("span", "a", i.a), el("span", "b", i.b));
      if (href && i.go) a.append(el("span", "go", i.go));
      li.append(a);
      u.append(li);
    });
    return u;
  }
  function ring(b) {
    const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg"), R = 24, C = 2 * Math.PI * R;
    s.setAttribute("viewBox", "0 0 56 56");
    s.setAttribute("aria-hidden", "true");
    [["trk", 0], ["val", 1]].forEach(([cls, v]) => {
      const c = document.createElementNS(ns, "circle");
      c.setAttribute("cx", "28"); c.setAttribute("cy", "28"); c.setAttribute("r", String(R));
      c.setAttribute("fill", "none"); c.setAttribute("stroke-width", "6"); c.setAttribute("class", cls);
      if (v) {
        c.setAttribute("stroke-linecap", "round");
        c.style.strokeDasharray = String(C);
        c.style.strokeDashoffset = String(C);
        const frac = b.floor ? Math.min(1, b.done / b.floor) : 0;
        requestAnimationFrame(() => requestAnimationFrame(() => { c.style.strokeDashoffset = String(C * (1 - frac)); }));
      }
      s.append(c);
    });
    const w = el("div", "askd-ring"), t = el("div");
    t.append(el("b", null, `${b.done} of ${b.floor}`), el("span", null, b.line));
    w.append(s, t);
    return w;
  }

  // ---- a pasted job link ----
  function showLink(L, pasted) {
    if (L.mode === "need_text") return showNeedText(L, pasted);
    const f = L.fields || {};
    const card = el("section", "askd-role");
    card.append(el("p", "askd-site", L.mode === "read" ? `${L.site || "Posting"} · read from the posting` : `${L.site || "Posting"} · from the link`));
    const inputs = {};
    if (L.mode === "check") {
      card.append(el("p", "askd-note", L.note));
      const fl = el("div", "askd-fields");
      [["company", "Company"], ["title", "Role"], ["location", "Place"]].forEach(([k, lab]) => {
        const l = el("label", null, lab), i = el("input");
        i.value = f[k] || "";
        i.name = k;
        inputs[k] = i;
        l.append(i);
        fl.append(l);
      });
      card.append(fl);
    } else {
      card.append(el("h3", null, f.title), el("p", "co", [f.company, f.location, f.pay].filter(Boolean).join(" · ")));
    }
    const facts = el("ul", "askd-facts");
    const fact = (k, v, cls) => { const li = el("li"); li.append(el("span", "k", k), el("span", cls || null, v)); facts.append(li); };
    if (L.fit != null) fact("Fit", L.fit.toFixed(1));
    fact("Applied", L.applied ? L.applied : "You haven't applied here", L.applied ? "warn" : null);
    if (L.know && L.know.length) fact("You know", L.know.join(", "));
    card.append(facts);
    const fields = () => { const o = Object.assign({}, f); Object.keys(inputs).forEach(k => { o[k] = inputs[k].value.trim(); }); return o; };

    if (L.applied) return show(card, el("p", "askd-src", "Read with no AI · nothing saved"));
    const plan = el("ol", "askd-plan");
    (L.plan || []).forEach(p => {
      const li = el("li"), d = el("span", "askd-dot"), t = el("span", null, p.t);
      d.append(svg(ICON_TICK));
      t.append(el("small", null, p.note));
      li.append(d, t, el("span", "askd-cost" + (p.cost === "AI" ? " ai" : ""), p.cost === "AI" ? "Uses AI" : "Free"));
      plan.append(li);
    });
    const acts = el("div", "askd-acts");
    const go = el("button", "btn primary", L.by_hand ? "Prepare my kit · uses credits" : "Get it ready · uses credits");
    const keep = el("button", "btn ghost", "Just save it to Roles");
    go.type = keep.type = "button";
    acts.append(go, keep);
    const msg = el("p", "askd-note");
    go.onclick = () => getReady(fields(), L, [go, keep], msg);
    keep.onclick = () => saveOnly(fields(), [go, keep], msg);
    show(card, el("h4", "askd-h4", "The plan"), plan, acts, msg, el("p", "askd-src", "Read with no AI · nothing is spent until you press"));
  }

  function showNeedText(L, pasted) {
    const p = el("div", "askd-paste"), t = el("textarea"), b = el("button", "btn primary", "Read it");
    t.setAttribute("aria-label", "The posting's text");
    t.placeholder = "Paste the posting's text";
    b.type = "button";
    // sent as a posting whatever its length, with the link it was pasted for
    b.onclick = () => { const v = t.value.trim(); if (v) ask(v, { posting: "1", url: /^https?:\/\//i.test(pasted) ? pasted : "" }); };
    p.append(t, b);
    show(el("p", "askd-url", pasted), el("p", "askd-v", L.note), p);
    t.focus();
  }

  async function saveOnly(fields, btns, msg) {
    btns.forEach(b => { b.disabled = true; });
    let r;
    try { r = await post("/ask/link/save", fields); } catch (err) { r = { ok: false, j: {} }; }
    if (!r.ok) { btns.forEach(b => { b.disabled = false; }); msg.textContent = r.j.why || r.j.title || "That didn't save. Try again."; return; }
    if (r.j.result === "applied") { msg.textContent = r.j.why; return; }
    const a = el("a", "btn ghost", "Open it in Roles");
    a.href = safeHref(r.j.href) || "/roles";
    show(el("p", "askd-v", r.j.result === "updated" ? "It was already in Roles. It's starred now." : "Saved to Roles and starred, so it's on your board."), a);
  }

  async function getReady(fields, L, btns, msg) {
    btns.forEach(b => { b.disabled = true; });
    msg.textContent = "";
    let s;
    try { s = await post("/ask/link/save", fields); } catch (err) { s = { ok: false, j: {} }; }
    if (!s.ok || s.j.result === "applied") {
      btns.forEach(b => { b.disabled = false; });
      msg.textContent = s.j.why || s.j.title || "That didn't save. Try again.";
      return;
    }
    const mode = L.by_hand ? "prep" : "apply";
    let r;
    try { r = await post("/ask/link/run", { key: s.j.key, mode }); } catch (err) { r = { ok: false, j: {} }; }
    if (r.ok && r.j.started) {
      const f = { key: s.j.key, mode, title: fields.title, company: fields.company, href: s.j.href, polls: 0 };
      try { sessionStorage.setItem(FOLLOW, JSON.stringify(f)); } catch (err) { /* private mode: no follow-up */ }
      return showProgress(f);
    }
    btns[1].disabled = false;
    msg.textContent = r.j.why === "applied" ? "You applied to this role already, so nothing new started."
      : r.j.why === "busy" ? "Saved to Roles. A run is going right now, so nothing new started. Try again when it ends (the Run log shows it)."
      : r.status === 403 || r.j.why === "demo" ? "Saved to Roles. In the demo nothing runs; in your own copy this tailors your resume and fills the form."
      : "Saved to Roles, but the run didn't start. Try again from the role's page.";
  }

  function follow() { try { return JSON.parse(sessionStorage.getItem(FOLLOW) || "null"); } catch (err) { return null; } }
  function stopPoll() { clearTimeout(pollTimer); pollTimer = 0; }

  function showProgress(f) {
    const headL = el("p", "askd-site", f.mode === "prep" ? "Preparing your kit" : "Getting it ready");
    const title = el("h3", null, f.title), co = el("p", "co", f.company);
    const card = el("section", "askd-role");
    card.append(headL, title, co);
    const bar = el("div", "askd-bar"), fill = el("span");
    bar.append(fill);
    bar.setAttribute("role", "progressbar");
    bar.setAttribute("aria-label", "Progress");
    const steps = el("ol", "askd-steps");
    const line = el("p", "askd-note", "You can close this. It keeps going, and Today shows it when it's ready.");
    const end = el("div");
    show(card, bar, steps, line, end);
    const draw = st => {
      const n = st.steps.filter(x => x.state === "done").length;
      fill.style.transform = `scaleX(${n / st.steps.length})`;
      bar.setAttribute("aria-valuenow", String(n));
      bar.setAttribute("aria-valuemax", String(st.steps.length));
      st.steps.forEach((x, i) => {
        let li = steps.children[i];
        if (!li) {
          li = el("li");
          const d = el("span", "askd-dot");
          d.append(svg(ICON_TICK));
          li.append(d, el("span", null, x.t), el("span", "askd-cost"));
          steps.append(li);
        }
        li.className = x.state;
        li.children[2].textContent = x.state === "running" ? "Working" : "";
      });
    };
    const tick = async () => {
      let r;
      try {
        r = await fetch(`/ask/link/status?key=${encodeURIComponent(f.key)}&mode=${f.mode}`, { credentials: "same-origin" });
        r = r.ok ? await r.json() : null;
      } catch (err) { r = null; }
      if (!r || !isOpen) { if (isOpen) pollTimer = setTimeout(tick, POLL_MS); return; }
      draw(r);
      f.polls = (f.polls || 0) + 1;
      try { sessionStorage.setItem(FOLLOW, JSON.stringify(f)); } catch (err) { /* ignore */ }
      if (r.done) {
        try { sessionStorage.removeItem(FOLLOW); } catch (err) { /* ignore */ }
        const ready = el("section", "askd-ready"), a = el("a", "btn primary", r.cta);
        a.href = safeHref(r.href) || "/";
        ready.append(el("h3", null, r.kit ? "Your kit is ready" : "Ready for you to check"),
          el("p", null, r.kit ? "Resume, letter and answers are together. Apply on their site with your own account." : "Every field is filled. Look it over, then you press Submit."), a);
        line.remove();
        end.replaceChildren(ready);
        return;
      }
      if (!r.running && f.polls >= 3) {
        try { sessionStorage.removeItem(FOLLOW); } catch (err) { /* ignore */ }
        const a = el("a", "btn ghost", "Open the run log");
        a.href = "/runs";
        line.textContent = "The run ended before this was ready. The run log says why.";
        end.replaceChildren(a);
        return;
      }
      pollTimer = setTimeout(tick, POLL_MS);
    };
    tick();
  }
})();
