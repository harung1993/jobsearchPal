// Runs inside the job page when you press the button (chrome.scripting, activeTab). Reads only what the page shows.
// Returns {site, one: job|null, list: [job...]}. A job: {title, company, location, work_setting, pay, url, description,
// meta (the "2 days ago · 37 applicants" line), posted_at (ISO, when the page's own data says)}.
// Self-contained on purpose: Chrome sends this one function into the page, without the rest of this file.
function palExtract() {
  const T = (el) => (el ? (el.innerText || el.textContent || "").replace(/\s+/g, " ").trim() : "");
  const q = (sel, root = document) => { for (const s of sel.split("|")) { const e = root.querySelector(s); if (e && T(e)) return e; } return null; };
  const txt = (sel, root) => T(q(sel, root));
  const host = location.hostname.replace(/^www\./, "");
  const setting = (s) => { const m = /\b(remote|hybrid|on-?site|in[- ]office)\b/i.exec(s || ""); if (!m) return "";
    const w = m[1].toLowerCase(); return w === "remote" ? "remote" : w === "hybrid" ? "hybrid" : "on-site"; };
  const strip = (html) => { const d = document.createElement("div"); d.innerHTML = html || "";
    if (/<\w+[^>]*>/.test(T(d))) d.innerHTML = T(d);  // some boards escape the HTML twice
    return T(d); };
  const abs = (h) => { try { return new URL(h, location.href).href; } catch (e) { return ""; } };

  // 1. schema.org JobPosting (Greenhouse, Lever, Ashby, Workday, Dice, ZipRecruiter, Built In, most careers pages)
  function ld() {
    const found = [];
    const walk = (o) => { if (!o || typeof o !== "object") return; if (Array.isArray(o)) return o.forEach(walk);
      const t = o["@type"]; if (t === "JobPosting" || (Array.isArray(t) && t.includes("JobPosting"))) found.push(o);
      if (o["@graph"]) walk(o["@graph"]); };
    document.querySelectorAll('script[type="application/ld+json"]').forEach((s) => { try { walk(JSON.parse(s.textContent)); } catch (e) {} });
    const j = found[0]; if (!j) return null;
    const org = j.hiringOrganization || {}; const locs = [].concat(j.jobLocation || []);
    const place = locs.map((l) => { const a = (l && l.address) || {}; return [a.addressLocality, a.addressRegion].filter(Boolean).join(", "); }).filter(Boolean);
    let pay = ""; const b = j.baseSalary && j.baseSalary.value;
    if (b && (b.minValue || b.value)) pay = "$" + (b.minValue || b.value) + (b.maxValue ? " - $" + b.maxValue : "") + (b.unitText ? " / " + String(b.unitText).toLowerCase() : "");
    return { title: j.title || "", company: (typeof org === "string" ? org : org.name) || "", location: place.join("; "),
             work_setting: /TELECOMMUTE/i.test(j.jobLocationType || "") ? "remote" : "", pay,
             url: j.url || "", description: strip(j.description).slice(0, 20000), posted_at: j.datePosted || "", meta: "" };
  }

  // 2. The big boards, where you're signed in and the page has no JobPosting data
  function linkedin() {
    const id = new URLSearchParams(location.search).get("currentJobId") || (/\/jobs\/view\/(\d+)/.exec(location.pathname) || [])[1];
    const top = ".job-details-jobs-unified-top-card__container--two-pane|.jobs-unified-top-card|.job-view-layout|.top-card-layout";
    const title = txt(".job-details-jobs-unified-top-card__job-title|.jobs-unified-top-card__job-title|.top-card-layout__title|.t-24.t-bold");
    const company = txt(".job-details-jobs-unified-top-card__company-name|.jobs-unified-top-card__company-name|.topcard__org-name-link|.topcard__flavor");
    const meta = [txt(".job-details-jobs-unified-top-card__primary-description-container|.job-details-jobs-unified-top-card__tertiary-description-container|.jobs-unified-top-card__primary-description|.topcard__flavor-row"),
                  txt(".job-details-preferences-and-skills|.job-details-jobs-unified-top-card__job-insight|.jobs-unified-top-card__job-insight|.job-details-fit-level-preferences")].filter(Boolean).join(" · ");
    const one = title ? { title, company, location: (meta.split("·")[0] || "").trim(), work_setting: setting(meta), pay: (/\$[\d,.]+K?(?:\/yr)?\s*-\s*\$[\d,.]+K?(?:\/yr)?/.exec(meta) || [""])[0],
      url: id ? "https://www.linkedin.com/jobs/view/" + id + "/" : location.href.split("?")[0],
      description: txt("#job-details|.jobs-description__content|.jobs-box__html-content|.description__text").slice(0, 20000), meta, posted_at: "" } : null;
    const list = [];
    document.querySelectorAll("li[data-occludable-job-id], div.job-card-container[data-job-id], .jobs-search-results__list-item, ul.jobs-search__results-list > li").forEach((c) => {
      const cid = c.getAttribute("data-occludable-job-id") || c.getAttribute("data-job-id") || (/\/jobs\/view\/[^?]*?(\d{6,})/.exec((c.querySelector("a[href*='/jobs/view/']") || {}).href || "") || [])[1];
      const t = txt(".job-card-list__title--link strong|.job-card-list__title|.job-card-container__link|.base-search-card__title|a[href*='/jobs/view/']", c).replace(/ with verification$/i, "");
      if (!t || !cid) return;
      const sub = txt(".artdeco-entity-lockup__subtitle|.job-card-container__primary-description|.base-search-card__subtitle", c);
      const loc = txt(".artdeco-entity-lockup__caption|.job-card-container__metadata-item|.job-search-card__location", c);
      const when = [txt("time", c), txt(".job-card-container__footer-wrapper|.job-card-list__footer-wrapper|.job-search-card__benefits", c)].filter(Boolean).join(" · ");
      list.push({ title: t, company: sub, location: loc, work_setting: setting(loc), pay: "", url: "https://www.linkedin.com/jobs/view/" + cid + "/", description: "", meta: when, posted_at: (c.querySelector("time[datetime]") || {}).dateTime || "" });
    });
    return { one, list };
  }
  function indeed() {
    const jk = new URLSearchParams(location.search).get("vjk") || new URLSearchParams(location.search).get("jk");
    const pane = q(".jobsearch-RightPane|#jobsearch-ViewjobPaneWrapper|.jobsearch-ViewJobLayout") || document;
    const title = txt("h1.jobsearch-JobInfoHeader-title|[data-testid='jobsearch-JobInfoHeader-title']|h2.jobsearch-JobInfoHeader-title", pane).replace(/ - job post$/i, "");
    const one = title ? { title, company: txt("[data-testid='inlineHeader-companyName']|[data-company-name='true']|.jobsearch-CompanyInfoContainer a", pane),
      location: txt("[data-testid='inlineHeader-companyLocation']|[data-testid='job-location']|[data-testid='jobsearch-JobInfoHeader-companyLocation']", pane),
      work_setting: "", pay: txt("#salaryInfoAndJobType|[data-testid='jobsearch-OtherJobDetailsContainer']", pane),
      url: jk ? "https://www.indeed.com/viewjob?jk=" + jk : location.href, description: txt("#jobDescriptionText", pane).slice(0, 20000), meta: "", posted_at: "" } : null;
    if (one) one.work_setting = setting(one.location + " " + one.pay);
    const list = [];
    document.querySelectorAll(".job_seen_beacon, .cardOutline, li .resultContent").forEach((c) => {
      const a = c.querySelector("a[data-jk], h2 a[id^='job_']"); const k = a && (a.getAttribute("data-jk") || a.id.replace(/^job_/, ""));
      const t = (c.querySelector("h2.jobTitle span[title]") || {}).title || txt("h2.jobTitle|h2", c);
      if (!t || !k || list.some((x) => x.url.endsWith(k))) return;
      const loc = txt("[data-testid='text-location']|.companyLocation", c);
      list.push({ title: t, company: txt("[data-testid='company-name']|.companyName", c), location: loc, work_setting: setting(loc),
                  pay: txt("[data-testid='attribute_snippet_testid']|.salary-snippet-container", c), url: "https://www.indeed.com/viewjob?jk=" + k,
                  description: "", meta: txt("[data-testid='myJobsStateDate']|.date", c), posted_at: "" });
    });
    return { one, list };
  }
  function glassdoor() {
    const title = txt("[data-test='job-title']|h1[id^='jd-job-title']|h1");
    const one = title ? { title, company: txt("[data-test='employer-name']|[data-test='employerName']|[class*='EmployerProfile_employerName']").replace(/\s*\d\.\d\s*★?$/, ""),
      location: txt("[data-test='location']"), work_setting: "", pay: txt("[data-test='detailSalary']"), url: location.href,
      description: txt("[class*='JobDetails_jobDescription']|.jobDescriptionContent|[data-test='jobDescriptionContent']").slice(0, 20000), meta: "", posted_at: "" } : null;
    if (one) one.work_setting = setting(one.location);
    const list = [];
    document.querySelectorAll("li[data-test='jobListing']").forEach((c) => {
      const a = c.querySelector("a[data-test='job-title']"); if (!a) return;
      const loc = txt("[data-test='emp-location']", c);
      list.push({ title: T(a), company: txt("[class*='EmployerProfile_compactEmployerName']|[class*='employerName']|[class*='EmployerProfile_employerName']", c).replace(/\s*\d\.\d\s*★?$/, ""),
                  location: loc, work_setting: setting(loc), pay: txt("[data-test='detailSalary']", c), url: abs(a.getAttribute("href")),
                  description: "", meta: txt("[data-test='job-age']", c), posted_at: "" });
    });
    return { one, list };
  }

  // 3. Anything else: the page's own job data, else its heading and text (the server reads it like a paste)
  function generic() {
    const sel = String(window.getSelection() || "").trim();
    const og = (p) => ((document.querySelector(`meta[property='og:${p}']`) || {}).content || "").trim();
    const body = sel.length > 200 ? sel : T(q("main|article|[role='main']") || document.body);
    return { title: txt("h1") || og("title") || document.title, company: og("site_name").replace(/\s*[-|–]?\s*(careers?|jobs?)( at .*)?$/i, ""), location: "", work_setting: setting(body.slice(0, 2000)),
             pay: "", url: location.href, description: body.slice(0, 20000), meta: "", posted_at: "" };
  }

  const site = /linkedin\.com$/.test(host) ? "LinkedIn" : /(^|\.)indeed\.com$/.test(host) ? "Indeed" : /glassdoor\./.test(host) ? "Glassdoor" : host;
  let got = { one: null, list: [] };
  try { got = site === "LinkedIn" ? linkedin() : site === "Indeed" ? indeed() : site === "Glassdoor" ? glassdoor() : got; } catch (e) {}
  const schema = ld();
  let one = got.one;
  if (schema && one) { for (const k of Object.keys(schema)) if (!one[k] && schema[k]) one[k] = schema[k]; }
  one = one || schema || generic();
  if (!one.url) one.url = location.href;
  return { site, one, list: got.list.slice(0, 60) };
}
