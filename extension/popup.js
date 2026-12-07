// The popup: connect once with the code from jobsearchPal, then read the page and send it.
const $ = (id) => document.getElementById(id);
let conf = null, page = null;

function show(which) { $("connect").hidden = which !== "connect"; $("main").hidden = which !== "main"; }
function msg(el, text, ok) { el.textContent = text; el.className = "msg " + (ok ? "ok" : "bad"); }

function decode(code) {
  const c = code.trim().replace(/^pal1\./, "");
  const j = JSON.parse(atob(c.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((c.length + 3) % 4)));
  if (!j.url || !j.key) throw new Error("bad code");
  return { url: j.url.replace(/\/+$/, ""), key: j.key };
}

$("save").onclick = async () => {
  let c;
  try { c = decode($("code").value); } catch (e) { return msg($("connmsg"), "That isn't a connection code. Copy it again from Leads.", false); }
  const ok = await chrome.permissions.request({ origins: [new URL(c.url).origin + "/*"] });
  if (!ok) return msg($("connmsg"), "Chrome needs your OK to reach " + c.url + ".", false);
  await chrome.storage.local.set({ pal: c });
  conf = c; show("main"); read();
};
$("gear").onclick = () => { $("code").value = ""; $("connmsg").textContent = conf ? "Connected to " + conf.url + ". Paste a new code to change it." : ""; show("connect"); };

async function read() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    const [r] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: palExtract });
    page = r.result;
  } catch (e) {
    $("status").textContent = "Chrome doesn't let extensions read this page. Open the job on its own site and try again.";
    return;
  }
  const one = page.one || {};
  if (page.list.length >= 2) {
    $("status").textContent = page.site + ": " + page.list.length + " jobs listed on this page.";
    $("many-n").textContent = "Pick the ones to send";
    const ul = $("list"); ul.innerHTML = "";
    page.list.forEach((j, i) => {
      const li = document.createElement("li");
      li.innerHTML = `<input type="checkbox" data-i="${i}"><label style="margin:0;color:inherit;font-size:13px"><span></span><span class="sub"></span></label>`;
      li.querySelector("span").textContent = j.title;
      li.querySelector(".sub").textContent = [j.company, j.location, j.meta].filter(Boolean).join(" · ");
      li.querySelector("label").onclick = () => { const b = li.querySelector("input"); b.checked = !b.checked; };
      ul.appendChild(li);
    });
    $("many").hidden = false;
    if (one.title && one.description) { $("just-open").hidden = false; $("just-open").textContent = "Send only the open job: " + one.title; }
  } else {
    single(one);
  }
}

function single(one) {
  $("many").hidden = true;
  $("status").textContent = one.title ? page.site + ": check the details, then send." : "Couldn't find a job on this page. Fill in what you can, or select the job text first and press the button again.";
  $("f-title").value = one.title || ""; $("f-company").value = one.company || ""; $("f-location").value = one.location || "";
  $("f-meta").textContent = [one.meta, one.pay, one.posted_at && "posted " + one.posted_at.slice(0, 10)].filter(Boolean).join(" · ");
  $("one").hidden = false;
}

$("all").onclick = () => { const boxes = [...document.querySelectorAll("#list input")]; const on = boxes.some((b) => !b.checked); boxes.forEach((b) => (b.checked = on)); };
$("just-open").onclick = () => single(page.one);
$("send-one").onclick = () => send([{ ...page.one, title: $("f-title").value, company: $("f-company").value, location: $("f-location").value }], $("send-one"));
$("send-many").onclick = () => {
  const picked = [...document.querySelectorAll("#list input:checked")].map((b) => page.list[+b.dataset.i]);
  if (!picked.length) return msg($("result"), "Tick at least one job.", false);
  send(picked, $("send-many"));
};

async function send(jobs, btn) {
  btn.disabled = true; msg($("result"), "Sending...", true);
  try {
    const r = await fetch(conf.url + "/api/send", { method: "POST", headers: { "content-type": "application/json", "x-pal-key": conf.key },
                                                    body: JSON.stringify({ site: page.site, jobs }) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || "the server said " + r.status);
    const parts = [d.added && `${d.added} added`, d.updated && `${d.updated} already in Leads`, d.applied && `${d.applied} already applied`, d.skipped && `${d.skipped} skipped`].filter(Boolean);
    const applied = (d.results || []).find((x) => x.result === "applied");
    msg($("result"), (parts.join(", ") || "Nothing sent") + (applied && jobs.length === 1 ? `: you ${applied.why}.` : "."), !!(d.added || d.updated));
  } catch (e) {
    msg($("result"), "Couldn't reach Pal (" + e.message + "). Is the server on, and is this computer on Tailscale?", false);
  } finally { btn.disabled = false; }
}

chrome.storage.local.get("pal").then(({ pal }) => { conf = pal || null; if (conf) { show("main"); read(); } else show("connect"); });
