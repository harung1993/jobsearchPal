// palstack-guide-kit, web core (MIT). First-run guidance for any palStack web page: plain HTML or React.
// No dependencies, no build step, no words of its own: the host passes every string.
// Vendored from tools/palstack-guide-kit; never edit a vendored copy (README: "Updating").

export const VERSION = '0.1.0';

const REQUIRED_STRINGS = ['next', 'back', 'done', 'skip', 'stepOf', 'close', 'later', 'help'];
const DEFAULT_STATE = { v: 1, seen: {}, tips_off: false, checklist_hidden: false };
const SESSION_KEY = 'palstack-guide';

function normState(s) {
  const out = { ...DEFAULT_STATE, seen: {} };
  if (!s || typeof s !== 'object') return out;
  if (s.seen && typeof s.seen === 'object' && !Array.isArray(s.seen)) out.seen = { ...s.seen };
  for (const k of ['tips_off', 'checklist_hidden']) if (typeof s[k] === 'boolean') out[k] = s[k];
  return out;
}

function applyLocal(state, patch) {
  const s = normState(state);
  if (patch.reset === true) { s.seen = {}; s.tips_off = false; }
  if (typeof patch.seen === 'string' && !(patch.seen in s.seen)) s.seen[patch.seen] = new Date().toISOString().slice(0, 10);
  for (const k of ['tips_off', 'checklist_hidden']) if (typeof patch[k] === 'boolean') s[k] = patch[k];
  return s;
}

/** A store kept in this page only (tests, demos, pages with no server). */
export function memoryStore(initial) {
  let state = normState(initial);
  return {
    async load() { return normState(state); },
    async seen(key) { state = applyLocal(state, { seen: key }); },
    async patch(p) { state = applyLocal(state, p); return normState(state); },
  };
}

/**
 * A store behind the kit's HTTP contract (GET/PUT url). It never rejects: if the server can't be reached or answers
 * with something that isn't the contract, the change is kept here (memory, or sessionStorage with fallback 'session')
 * so the page keeps working and nothing shows twice in this visit.
 */
export function httpStore(url = '/api/guide', { fallback = 'memory', headers = {} } = {}) {
  let local = {};
  const readSession = () => {
    if (fallback !== 'session') return;
    try { local = JSON.parse(sessionStorage.getItem(SESSION_KEY) || '{}') || {}; } catch (e) { local = {}; }
  };
  const writeSession = () => {
    if (fallback !== 'session') return;
    try { sessionStorage.setItem(SESSION_KEY, JSON.stringify(local)); } catch (e) { /* private window: memory only */ }
  };
  readSession();
  const overlay = (s) => {
    const out = normState(s);
    out.seen = { ...out.seen, ...(local.seen || {}) };
    for (const k of ['tips_off', 'checklist_hidden']) if (typeof local[k] === 'boolean') out[k] = local[k];
    if (local.reset) { out.seen = { ...(local.seen || {}) }; }
    return out;
  };
  let last = normState(null);
  async function call(method, body) {
    for (let attempt = 0; attempt < (method === 'PUT' ? 2 : 1); attempt++) {
      try {
        const r = await fetch(url, {
          method, credentials: 'same-origin',
          headers: { accept: 'application/json', ...(body ? { 'content-type': 'application/json' } : {}), ...headers },
          body: body ? JSON.stringify(body) : undefined,
        });
        if (!r.ok || !(r.headers.get('content-type') || '').includes('json')) continue;
        const data = await r.json();
        if (data && typeof data === 'object' && data.state) return data;
      } catch (e) { /* offline or refused: fall back below */ }
    }
    return null;
  }
  const remember = (patch) => {
    local = { ...local, ...patch, seen: { ...(local.seen || {}) } };
    if (patch.reset) local.seen = {};
    if (typeof patch.seen === 'string') local.seen[patch.seen] = new Date().toISOString().slice(0, 10);
    writeSession();
  };
  return {
    lastChecklist: [],
    async load() {
      readSession();
      const data = await call('GET');
      if (data) { last = normState(data.state); this.lastChecklist = Array.isArray(data.checklist) ? data.checklist : []; }
      return overlay(last);
    },
    async seen(key) {
      remember({ seen: key });
      const data = await call('PUT', { seen: key });
      if (data) last = normState(data.state);
    },
    async patch(p) {
      remember(p);
      const data = await call('PUT', p);
      if (data) last = normState(data.state);
      return overlay(last);
    },
  };
}

function prefersReduced() {
  try { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (e) { return false; }
}

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') n.className = v;
    else if (k === 'text') n.textContent = v;
    else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? '' : String(v));
  }
  for (const kid of kids) if (kid !== null && kid !== undefined) n.append(kid);
  return n;
}

/** Web links and same-site paths only: never javascript:, data: or a protocol-relative //host. */
function safeHref(href) {
  return typeof href === 'string' && /^(https?:|\/(?!\/))/i.test(href);
}

function fill(template, values) {
  return template.replace(/\{(\w+)\}/g, (m, k) => (k in values ? String(values[k]) : m));
}

/**
 * The guide for one page. `strings` must hold every key in REQUIRED_STRINGS. `store` is memoryStore() or
 * httpStore(). `reducedMotion` overrides the system setting.
 */
export function createGuide({ strings, store, reducedMotion, root = document } = {}) {
  if (!strings || typeof strings !== 'object') throw new Error('palstack-guide: strings are required');
  for (const k of REQUIRED_STRINGS) {
    if (typeof strings[k] !== 'string' || !strings[k]) throw new Error(`palstack-guide: missing string "${k}"`);
  }
  if (!store) throw new Error('palstack-guide: store is required');
  const reduced = typeof reducedMotion === 'boolean' ? reducedMotion : prefersReduced();
  let state = normState(null);
  const blocks = new Set();
  let open = null; // the piece showing now: {name, close()}
  const cleanups = [];

  const ready = Promise.resolve(store.load()).then((s) => { state = normState(s); }, () => {});

  const guide = {
    VERSION, reduced, ready, strings,
    state: () => normState(state),
    isSeen: (key) => key in state.seen,
    block(name) { blocks.add(name); },
    unblock(name) { blocks.delete(name); },
    // Busy while a piece is open, a host blocker is set, or one of the page's own <dialog>s is open.
    busy: () => !!open || blocks.size > 0 || !!(document.body && document.body.dataset.guideBlock)
      || !!document.querySelector('dialog[open]'),
    async markSeen(key) {
      state = applyLocal(state, { seen: key });
      await store.seen(key);
    },
    async patch(p) {
      state = applyLocal(state, p);
      const s = await store.patch(p);
      if (s) state = normState({ ...s, seen: { ...s.seen, ...state.seen } });
      return normState(state);
    },
    destroy() {
      if (open) open.close('destroyed');
      while (cleanups.length) cleanups.pop()();
    },
  };

  // The one-at-a-time rule: a piece claims the screen before it shows, and releases it when it closes.
  guide._claim = (name, close) => {
    if (guide.busy()) return false;
    open = { name, close };
    return true;
  };
  guide._release = () => { open = null; };
  guide._cleanup = (fn) => cleanups.push(fn);
  guide._root = root;
  guide.tour = (key, steps, opts) => runTour(guide, key, steps, opts);
  guide.tips = (container) => wireTips(guide, container || root);
  guide.intros = (container, opts) => wireIntros(guide, container || root, opts);
  guide.checklist = (node, items, opts) => renderChecklist(guide, node, items, opts);
  guide.steps = (sheet) => openSteps(guide, sheet);
  return guide;
}

// ---------------------------------------------------------------------------------------------------------------
// Tips: an (i) button beside a label; its words are in a <template> the button names with data-guide-tip.

function wireTips(guide, container) {
  let current = null; // {btn, pop}
  const buttons = [...container.querySelectorAll('[data-guide-tip]')];
  const close = (refocus) => {
    if (!current) return;
    const { btn, pop } = current;
    current = null;
    pop.remove();
    btn.setAttribute('aria-expanded', 'false');
    document.removeEventListener('keydown', onKey, true);
    document.removeEventListener('pointerdown', onOutside, true);
    window.removeEventListener('resize', onMove);
    window.removeEventListener('scroll', onMove, true);
    guide._release();
    if (refocus) btn.focus();
  };
  const onKey = (ev) => { if (ev.key === 'Escape') { ev.preventDefault(); close(true); } };
  const onOutside = (ev) => { if (current && !current.pop.contains(ev.target) && ev.target !== current.btn) close(false); };
  const onMove = () => { if (current) position(current.btn, current.pop); };

  function position(btn, pop) {
    const r = btn.getBoundingClientRect();
    const vw = window.innerWidth;
    const w = Math.min(320, vw - EDGE * 2);
    pop.style.width = `${w}px`;
    pop.style.left = `${Math.max(EDGE, Math.min(r.left + r.width / 2 - w / 2, vw - w - EDGE))}px`;
    const h = pop.offsetHeight;
    const below = r.bottom + 8;
    pop.style.top = `${below + h > window.innerHeight - EDGE && r.top - 8 - h > EDGE ? r.top - 8 - h : below}px`;
  }

  function open(btn) {
    const tpl = document.getElementById(btn.dataset.guideTip);
    if (!tpl) return;
    if (!guide._claim('tip', () => close(false))) return;
    const pop = el('div', { class: 'pg-tip', id: `pg-tip-${++uid}`, role: 'note', 'data-guide-piece': 'tip',
      'data-reduced': String(guide.reduced) });
    pop.append(tpl.content ? tpl.content.cloneNode(true) : document.createTextNode(tpl.textContent));
    btn.setAttribute('aria-controls', pop.id);
    btn.setAttribute('aria-expanded', 'true');
    document.body.append(pop);
    position(btn, pop);
    current = { btn, pop };
    document.addEventListener('keydown', onKey, true);
    document.addEventListener('pointerdown', onOutside, true);
    window.addEventListener('resize', onMove);
    window.addEventListener('scroll', onMove, true);
  }

  const handlers = buttons.map((btn) => {
    btn.setAttribute('aria-expanded', 'false');
    btn.hidden = guide.state().tips_off;
    const onClick = (ev) => {
      ev.preventDefault();
      if (current && current.btn === btn) { close(true); return; }
      close(false);
      open(btn);
    };
    btn.addEventListener('click', onClick);
    return () => btn.removeEventListener('click', onClick);
  });
  const api = { close: () => close(false), destroy() { close(false); handlers.forEach((f) => f()); } };
  guide._cleanup(api.destroy);
  return api;
}

// ---------------------------------------------------------------------------------------------------------------
// Intro cards: one card at the top of a page, closed for good with its x. After `quietAfter` have been closed,
// the rest stay hidden until the host shows one (from its help button).

function wireIntros(guide, container, { quietAfter = 2 } = {}) {
  const nodes = [...container.querySelectorAll('[data-guide-intro]')];
  const closedCount = () => Object.keys(guide.state().seen).filter((k) => k.startsWith('intro:')).length;
  const quiet = closedCount() >= quietAfter;
  for (const node of nodes) {
    const key = node.dataset.guideIntro;
    node.dataset.guidePiece = 'intro';
    node.dataset.reduced = String(guide.reduced);
    if (!node.querySelector('.pg-intro-close')) {
      node.prepend(el('button', {
        type: 'button', class: 'pg-intro-close', 'aria-label': guide.strings.close, text: '×',
        onclick: () => { node.hidden = true; guide.markSeen(key); },
      }));
    }
    node.hidden = guide.isSeen(key) || quiet;
  }
  return {
    show(key) {
      const node = nodes.find((n) => n.dataset.guideIntro === key);
      if (node) node.hidden = false;
    },
  };
}

// ---------------------------------------------------------------------------------------------------------------
// Getting started list: the host's server decides what is done; the kit only draws it and remembers "hidden".

const SVG_NS = 'http://www.w3.org/2000/svg';

function checkMark() {
  const svg = document.createElementNS(SVG_NS, 'svg');
  for (const [k, v] of Object.entries({ viewBox: '0 0 20 20', width: '20', height: '20', 'aria-hidden': 'true', focusable: 'false' })) svg.setAttribute(k, v);
  const ring = document.createElementNS(SVG_NS, 'circle');
  for (const [k, v] of Object.entries({ cx: '10', cy: '10', r: '9', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.6' })) ring.setAttribute(k, v);
  const tick = document.createElementNS(SVG_NS, 'path');
  for (const [k, v] of Object.entries({ class: 'pg-tick', d: 'M5.8 10.4l2.8 2.8 5.6-6', fill: 'none', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' })) tick.setAttribute(k, v);
  svg.append(ring, tick);
  return svg;
}

function renderChecklist(guide, node, items, opts = {}) {
  for (const k of ['title', 'doneLabel', 'todoLabel', 'hideLabel']) {
    if (typeof opts[k] !== 'string' || !opts[k]) throw new Error(`palstack-guide: checklist needs "${k}"`);
  }
  node.replaceChildren();
  if (guide.state().checklist_hidden) { node.hidden = true; return null; }
  node.hidden = false;
  const list = el('ol', { class: 'pg-items' });
  for (const it of items || []) {
    const mark = el('span', { class: 'pg-mark' }, checkMark());
    const label = safeHref(it.href) && !it.done ? el('a', { href: it.href, text: it.title }) : el('span', { text: it.title });
    list.append(el('li', { class: it.done ? 'pg-done' : 'pg-todo', 'data-key': it.key }, mark, label,
      el('span', { class: 'pg-sr', text: ` (${it.done ? opts.doneLabel : opts.todoLabel})` })));
  }
  const hide = el('button', {
    type: 'button', class: 'pg-hide', text: opts.hideLabel,
    onclick: () => {
      box.remove();
      node.hidden = true;
      guide.patch({ checklist_hidden: true });
      if (typeof opts.onHide === 'function') opts.onHide();
    },
  });
  const box = el('section', { class: 'pg-checklist', 'data-guide-piece': 'checklist', 'data-reduced': String(guide.reduced),
    'aria-label': opts.title }, el('h2', { class: 'pg-checklist-title', text: opts.title }), list, hide);
  node.append(box);
  return box;
}

// ---------------------------------------------------------------------------------------------------------------
// "Show me how": numbered steps, each a picture and one sentence, with a way out ("Skip, do it later").

function openSteps(guide, { title, steps = [], later = true } = {}) {
  if (!title) throw new Error('palstack-guide: a steps sheet needs a title');
  if (!guide._claim('steps', () => finish('later'))) return Promise.resolve('refused');
  const S = guide.strings;
  const back = document.activeElement;
  const id = `pg-steps-${++uid}`;
  let resolveIt;
  let finished = false;
  const done = new Promise((r) => { resolveIt = r; });
  const list = el('ol', { class: 'pg-steps' });
  steps.forEach((s) => {
    const href = s.link && typeof s.link.href === 'string' ? s.link.href : '';
    const safe = safeHref(href);
    list.append(el('li', {},
      el('p', { text: s.text || '' }),
      s.img ? el('img', { src: s.img, alt: s.alt || '', loading: 'lazy', decoding: 'async' }) : null,
      safe ? el('a', { class: 'pg-step-link', href, target: '_blank', rel: 'noopener noreferrer', text: s.link.label || href }) : null));
  });
  const doneBtn = el('button', { type: 'button', class: 'pg-btn pg-primary pg-done', text: S.done, onclick: () => finish('done') });
  const laterBtn = later ? el('button', { type: 'button', class: 'pg-skip pg-later', text: S.later, onclick: () => finish('later') }) : null;
  const sheet = el('div', { class: 'pg-sheet', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': `${id}-t`,
    'data-guide-piece': 'steps', 'data-reduced': String(guide.reduced), tabindex: '-1' },
  el('h2', { class: 'pg-title', id: `${id}-t`, text: title }), list,
  el('div', { class: 'pg-foot' }, laterBtn, el('div', { class: 'pg-nav' }, doneBtn)));
  const dim = el('div', { class: 'pg-dim pg-shade', 'aria-hidden': 'true' });
  dim.addEventListener('click', (ev) => { ev.preventDefault(); ev.stopPropagation(); });
  const layer = el('div', { class: 'pg-layer', 'data-reduced': String(guide.reduced) }, dim, sheet);
  const onKey = (ev) => {
    if (ev.key === 'Escape') { ev.preventDefault(); finish('later'); return; }
    trapTab(sheet, ev);
  };
  function finish(how) {
    if (finished) return;
    finished = true;
    document.removeEventListener('keydown', onKey, true);
    layer.remove();
    guide._release();
    if (back && back.isConnected && typeof back.focus === 'function') back.focus();
    resolveIt(how);
  }
  document.body.append(layer);
  document.addEventListener('keydown', onKey, true);
  doneBtn.focus({ preventScroll: true });
  sheet.scrollTop = 0;
  return done;
}

// ---------------------------------------------------------------------------------------------------------------
// Tour

const MAX_STOPS = 5;
const PAD = 8;        // light around the target
const GAP = 14;       // between the light and the card (room for the arrow)
const EDGE = 12;      // nearest the card comes to the window edge
const SHEET_BELOW = 640; // narrower than this, the card sits at the bottom

let uid = 0;

function findTarget(root, name) {
  // The first visible element with this data-guide value: a page may mark the same thing twice (a sidebar link on a
  // computer, a tab-bar link on a phone) and show only one.
  for (const node of root.querySelectorAll(`[data-guide="${CSS.escape(name)}"]`)) {
    const r = node.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    const cs = getComputedStyle(node);
    if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    return node;
  }
  return null;
}

function pinned(node) {
  for (let n = node; n && n !== document.body; n = n.parentElement) {
    const pos = getComputedStyle(n).position;
    if (pos === 'fixed' || pos === 'sticky') return true;
  }
  return false;
}

function focusables(container) {
  return [...container.querySelectorAll('button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])')]
    .filter((n) => !n.disabled && n.offsetParent !== null);
}

function trapTab(container, ev) {
  if (ev.key !== 'Tab') return;
  const list = focusables(container);
  if (!list.length) { ev.preventDefault(); return; }
  const i = list.indexOf(document.activeElement);
  const next = ev.shiftKey ? (i <= 0 ? list.length - 1 : i - 1) : (i === -1 || i === list.length - 1 ? 0 : i + 1);
  ev.preventDefault();
  list[next].focus();
}

function inView(r) {
  return r.top >= 0 && r.bottom <= window.innerHeight;
}

async function runTour(guide, key, steps, { force = false } = {}) {
  if (!Array.isArray(steps)) throw new Error('palstack-guide: steps must be a list');
  if (steps.length > MAX_STOPS) throw new Error(`palstack-guide: a tour has at most ${MAX_STOPS} stops`);
  await guide.ready;
  if (!force && guide.isSeen(key)) return 'seen';
  const root = guide._root;
  const stops = steps.filter((s) => findTarget(root, s.target));
  if (!stops.length) return 'empty';

  return new Promise((resolve) => {
    let index = 0;
    let target = null;
    let raf = 0;
    let finished = false;
    const S = guide.strings;
    const back = document.activeElement;
    const id = `pg-tour-${++uid}`;
    const h = el;

    const layer = h('div', { class: 'pg-layer', 'data-reduced': String(guide.reduced) });
    const dim = h('div', { class: 'pg-dim', 'aria-hidden': 'true' });
    const spot = h('div', { class: 'pg-spot', 'aria-hidden': 'true' });
    const arrow = h('div', { class: 'pg-arrow', 'aria-hidden': 'true' });
    const stepText = h('p', { class: 'pg-step' });
    const title = h('h2', { class: 'pg-title', id: `${id}-t` });
    const body = h('p', { class: 'pg-body', id: `${id}-b` });
    const live = h('p', { class: 'pg-sr', 'aria-live': 'polite' });
    const skipBtn = h('button', { type: 'button', class: 'pg-skip', text: S.skip, onclick: () => finish('skipped') });
    const backBtn = h('button', { type: 'button', class: 'pg-btn pg-back', text: S.back, onclick: () => go(-1) });
    const nextBtn = h('button', { type: 'button', class: 'pg-btn pg-primary pg-next', onclick: () => go(1) });
    const card = h('div', {
      class: 'pg-card', role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': `${id}-t`, 'aria-describedby': `${id}-b`,
      'data-guide-piece': 'tour', 'data-reduced': String(guide.reduced), tabindex: '-1',
    }, arrow, h('div', { class: 'pg-inner' }, stepText, title, body,
      h('div', { class: 'pg-foot' }, skipBtn, h('div', { class: 'pg-nav' }, backBtn, nextBtn)), live));
    // A click on the dimmed page does nothing: only Skip, Esc or the last Done end a tour.
    dim.addEventListener('click', (ev) => { ev.preventDefault(); ev.stopPropagation(); });
    layer.append(dim, spot, card);

    const onKey = (ev) => {
      if (ev.key === 'Escape') { ev.preventDefault(); finish('skipped'); return; }
      if (ev.key === 'ArrowRight' && !(ev.target instanceof HTMLInputElement)) { ev.preventDefault(); go(1); return; }
      if (ev.key === 'ArrowLeft' && !(ev.target instanceof HTMLInputElement)) { ev.preventDefault(); go(-1); return; }
      trapTab(card, ev);
    };
    const schedule = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(place); };
    const ro = typeof ResizeObserver === 'function' ? new ResizeObserver(schedule) : null;

    function finish(how) {
      if (finished) return;
      finished = true;
      cancelAnimationFrame(raf);
      document.removeEventListener('keydown', onKey, true);
      window.removeEventListener('resize', schedule);
      window.removeEventListener('scroll', schedule, true);
      if (ro) ro.disconnect();
      layer.remove();
      guide._release();
      if (how === 'done' || how === 'skipped') guide.markSeen(key);
      if (back && back.isConnected && typeof back.focus === 'function') back.focus();
      resolve(how);
    }

    if (!guide._claim('tour', finish)) { resolve('refused'); return; }

    function show(dir) {
      // Skip stops whose element went away since the tour started, in the direction of travel.
      while (index >= 0 && index < stops.length && !findTarget(root, stops[index].target)) index += dir || 1;
      if (index >= stops.length) { finish('done'); return; }
      if (index < 0) { index = 0; show(1); return; }
      const s = stops[index];
      if (ro && target) ro.unobserve(target);
      target = findTarget(root, s.target);
      if (ro) ro.observe(target);
      const n = index + 1;
      const total = stops.length;
      stepText.textContent = fill(S.stepOf, { n, total });
      title.textContent = s.title || '';
      body.textContent = s.body || '';
      live.textContent = `${stepText.textContent}: ${title.textContent}`;
      backBtn.hidden = index === 0;
      nextBtn.textContent = index === stops.length - 1 ? S.done : S.next;
      const r = target.getBoundingClientRect();
      const narrow = window.innerWidth < SHEET_BELOW;
      // A tall element is scrolled to its top (its heading), anything else to the middle.
      const tall = r.height > window.innerHeight * 0.5;
      if (!inView(r)) target.scrollIntoView({ block: narrow || tall ? 'start' : 'center', inline: 'nearest' });
      place();
      if (!card.contains(document.activeElement)) nextBtn.focus({ preventScroll: true });
    }

    function go(dir) {
      if (finished) return;
      if (dir > 0 && index === stops.length - 1) { finish('done'); return; }
      index += dir;
      if (index < 0) { index = 0; return; }
      show(dir);
      nextBtn.focus({ preventScroll: true });
    }

    function place() {
      if (finished || !target) return;
      if (!target.isConnected) { show(1); return; }
      const r = target.getBoundingClientRect();
      const vw = window.innerWidth;
      const vh = window.innerHeight;
      spot.style.top = `${r.top - PAD}px`;
      spot.style.left = `${r.left - PAD}px`;
      spot.style.width = `${r.width + PAD * 2}px`;
      spot.style.height = `${r.height + PAD * 2}px`;
      if (vw < SHEET_BELOW) {
        for (const p of ['top', 'left', 'width']) card.style.removeProperty(p);
        const ch = card.offsetHeight;
        let rr = r;
        // Keep the lit element clear of the sheet: scroll it up when the page can still scroll and the element isn't
        // pinned (a bottom tab bar never moves). Re-measure only if the page really moved, or this would loop.
        if (rr.bottom + PAD > vh - ch && rr.top - PAD > 0 && !pinned(target)) {
          const by = Math.min(rr.bottom + PAD - (vh - ch) + EDGE, rr.top - PAD);
          const y0 = window.scrollY;
          if (by > 1) window.scrollBy(0, by);
          if (window.scrollY !== y0) { schedule(); rr = target.getBoundingClientRect(); }
        }
        // Still under the sheet (pinned, or the end of the page): the sheet moves to the top of the screen.
        card.dataset.place = rr.bottom + PAD > vh - ch && rr.top - PAD >= ch ? 'sheet-top' : 'sheet';
        return;
      }
      const cw = Math.min(380, vw - EDGE * 2);
      card.style.width = `${cw}px`;
      const ch = card.offsetHeight;
      const below = r.bottom + PAD + GAP;
      const above = r.top - PAD - GAP - ch;
      let place = 'below';
      let top = below;
      if (below + ch > vh - EDGE) {
        if (above >= EDGE) { place = 'above'; top = above; } else {
          // No room beside a tall element: sit at the bottom of the window, over its lower part, so its heading and
          // first lines stay in view. No arrow then.
          place = 'over';
          top = Math.max(EDGE, vh - ch - EDGE);
        }
      }
      const left = Math.max(EDGE, Math.min(r.left, vw - cw - EDGE));
      card.dataset.place = place;
      card.style.top = `${top}px`;
      card.style.left = `${left}px`;
      const ax = Math.max(18, Math.min(r.left + Math.min(r.width / 2, 48) - left, cw - 30));
      arrow.style.left = `${ax}px`;
    }

    document.body.append(layer);
    document.addEventListener('keydown', onKey, true);
    window.addEventListener('resize', schedule);
    window.addEventListener('scroll', schedule, true);
    if (ro) ro.observe(card);
    show(1);
  });
}
