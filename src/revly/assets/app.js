'use strict';
(() => {
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
window.addEventListener('error', ev => {
  const s = document.getElementById('status');
  if (s) { s.textContent = 'Page script error: ' + ev.message + ' - what you typed is saved in this browser; reload the page and tell the author.'; s.classList.add('warn'); }
});
const META = JSON.parse($('#meta').textContent);
const RAW = JSON.parse($('#raw').textContent);
// Browsers share the storage of all local pages. A draft therefore belongs to this review, this round and these
// documents (source_sha): a page of another project with the same id, or of changed documents, has its own.
const DKEY = 'revly-draft:' + META.id + ':round-' + META.round;
const SKEY = DKEY + ':' + String(META.source_sha || '').slice(0, 16);
const VKEY = 'revly-view:' + META.id + ':round-' + META.round;
const VERDICTS = [['ok', 'OK'], ['change', 'Change'], ['delete', 'Delete'], ['question', 'Question']];
const VLABEL = Object.fromEntries(VERDICTS);

// Keys of entries, attributes and files come from the documents and may be called "constructor": look them up in
// objects without inherited names.
const bare = o => Object.assign(Object.create(null), o && typeof o === 'object' && !Array.isArray(o) ? o : {});
const own = (o, k) => (o && Object.hasOwn(o, k) ? o[k] : undefined);
// A stored or loaded draft in the shape the page works with.
function clean(state) {
  const t = Object.assign({ v: 1, submitted_at: null }, state);
  t.entries = bare(t.entries);
  for (const k of Object.keys(t.entries)) {
    const e = t.entries[k];
    if (!e || typeof e !== 'object') { delete t.entries[k]; continue; }
    e.attrs = bare(e.attrs);
    if (e.verdict && !Object.hasOwn(VLABEL, e.verdict)) e.verdict = null;
    if (typeof e.orig !== 'string') delete e.orig;
  }
  t.general = Array.isArray(t.general) ? t.general.filter(g => g && typeof g.text === 'string') : [];
  return t;
}
let S = clean({});
let storageOK = true, unsavedToFile = 0, lastFileSave = null, lastKey = null;

/* ---------- state ---------- */
function loadState() {
  try { const t = localStorage.getItem(SKEY); if (t) S = clean(JSON.parse(t)); }
  catch (e) { storageOK = false; }
}
let saveTimer = null;
function persist() {
  unsavedToFile++;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    try { localStorage.setItem(SKEY, JSON.stringify(Object.assign({}, S, { title: META.title, saved: new Date().toISOString() }))); setStatus('Draft autosaved in this browser at ' + hhmm() + (lastFileSave ? '' : ' - no draft file saved yet')); }
    catch (e) { storageOK = false; setStatus('Browser storage is not available. Use "Save draft file" often.', true); }
    $('#savedraft').classList.toggle('nag', unsavedToFile > 25);
  }, 250);
}
function hhmm() { const d = new Date(); return d.toTimeString().slice(0, 5); }
function setStatus(t, warn) { const s = $('#status'); s.textContent = t; s.classList.toggle('warn', !!warn); }
function E(key, create) {
  let e = S.entries[key];
  if (!e && create) e = S.entries[key] = { verdict: null, comment: '', attrs: bare() };
  return e;
}
const filled = x => typeof x === 'string' && x.trim().length > 0;
const edited = e => !!e && typeof e.edit === 'string';
function hasContent(e) { return !!e && (!!e.verdict || filled(e.comment) || Object.values(e.attrs || {}).some(filled) || edited(e)); }
function tidy(key) { const e = S.entries[key]; if (e && !hasContent(e)) delete S.entries[key]; }

/* ---------- entries ---------- */
const entryEl = key => $$('.entry').find(el => el.dataset.entry === key);
function depthOf(el) { let d = 0, p = el.parentElement && el.parentElement.closest('.entry'); while (p) { d++; p = p.parentElement && p.parentElement.closest('.entry'); } return d; }
function initEntries() {
  for (const el of $$('.entry')) {
    const head = $(':scope > .ehead', el);
    const isFile = el.classList.contains('file');
    const hasKids = !!$(':scope > .ebody .entry', el);
    const depth = depthOf(el);
    if (hasKids && depth <= 2) { head.classList.add('stick', 'stick' + depth); }
    const tog = document.createElement('button');
    tog.type = 'button'; tog.className = 'tog'; tog.dataset.act = 'toggle'; tog.title = 'Collapse or expand'; tog.setAttribute('aria-label', 'Collapse or expand');
    head.prepend(tog);
    const ctl = document.createElement('div'); ctl.className = 'ctl';
    for (const [v, label] of VERDICTS) {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'vb'; b.dataset.v = v; b.dataset.act = 'verdict'; b.textContent = label; b.setAttribute('aria-pressed', 'false');
      ctl.append(b);
    }
    const mk = (act, label, title) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'cbtn'; b.dataset.act = act; b.textContent = label; b.title = title; return b; };
    ctl.append(mk('comment', 'Comment', 'Write a comment on this entry'));
    if (el.dataset.text === '1') ctl.append(mk('edit', 'Edit text', 'Write the wording you want for this text'));
    if (el.dataset.l1) ctl.append(mk('src', 'Source', 'Show the lines of this entry in the file'));
    if (hasKids) ctl.append(mk('okbelow', 'OK below', 'Mark every entry below this one that has no verdict yet as OK'));
    head.append(ctl);
    for (const row of $$(':scope > .ebody > .attrs > .attr', el)) {
      const btn = document.createElement('button');
      btn.type = 'button'; btn.className = 'abtn'; btn.dataset.act = 'anote'; btn.title = 'Note on this attribute only'; btn.textContent = '\u270E';
      row.append(btn);
    }
    const fb = document.createElement('div'); fb.className = 'fb'; fb.hidden = true;
    const body = $(':scope > .ebody', el);
    const firstGroup = $(':scope > .group', body);
    body.insertBefore(fb, firstGroup || null);
  }
}
function ensureComment(el, focus) {
  const fb = $(':scope > .ebody > .fb', el);
  let ta = $('textarea', fb);
  if (!ta) {
    fb.innerHTML = '<div class="lbl">Your comment on this entry (all attributes; for one attribute use the pencil on its row)</div><textarea placeholder="Comment, requested change, question ..."></textarea>';
    ta = $('textarea', fb);
    ta.addEventListener('input', () => { const e = E(el.dataset.entry, true); e.comment = ta.value; tidy(el.dataset.entry); persist(); paint(el); counters(); });
  }
  fb.hidden = false;
  const e = E(el.dataset.entry);
  ta.value = e ? e.comment || '' : '';
  if (focus) ta.focus();
}
/* ---------- edit text ---------- */
// The text of a block as it is in the file (lines t1..t2); an edit is kept only while it differs from it, together
// with that text (orig), so that it is never put into a document that says something else by now.
function original(el) { return (own(RAW, el.dataset.file) || '').split('\n').slice(+el.dataset.t1 - 1, +el.dataset.t2).join('\n'); }
function dropEdit(key) { const e = E(key); if (e) { delete e.edit; delete e.orig; } }
function ensureEdit(el, focus) {
  const fb = $(':scope > .ebody > .fb', el);
  let box = $(':scope > .ebody > .edbox', el);
  if (!box) {
    box = document.createElement('div'); box.className = 'edbox';
    box.innerHTML = '<div class="lbl">Your wording for this text (the export carries the whole document with it)</div><textarea spellcheck="true"></textarea><div class="edrow"><button type="button" class="cbtn" data-act="edreset">Back to the original</button><span class="edstate"></span></div>';
    fb.after(box);
    const ta = $('textarea', box);
    ta.addEventListener('input', () => {
      const key = el.dataset.entry;
      if (ta.value === original(el)) dropEdit(key); else Object.assign(E(key, true), { edit: ta.value, orig: original(el) });
      tidy(key); persist(); paint(el); counters(); edState(el);
    });
  }
  const e = E(el.dataset.entry), ta = $('textarea', box);
  ta.value = edited(e) ? e.edit : original(el);
  ta.rows = Math.min(24, Math.max(3, ta.value.split('\n').length + 1));
  box.hidden = false; edState(el);
  if (focus) ta.focus();
}
function edState(el) {
  const box = $(':scope > .ebody > .edbox', el); if (!box) return;
  $('.edstate', box).textContent = edited(E(el.dataset.entry)) ? 'edited' : 'unchanged';
}
function ensureANote(row, el, focus) {
  let box = row.nextElementSibling && row.nextElementSibling.classList.contains('anbox') ? row.nextElementSibling : null;
  const name = row.dataset.attr;
  if (!box) {
    box = document.createElement('div'); box.className = 'anbox';
    const ta = document.createElement('textarea'); ta.placeholder = 'Note on attribute ' + name + ' ...'; box.append(ta);
    row.after(box);
    $('textarea', box).addEventListener('input', ev => {
      const e = E(el.dataset.entry, true); e.attrs = e.attrs || bare(); e.attrs[name] = ev.target.value;
      if (!filled(ev.target.value)) delete e.attrs[name];
      tidy(el.dataset.entry); persist(); paint(el); counters();
    });
  }
  const e = E(el.dataset.entry);
  $('textarea', box).value = (e && e.attrs && e.attrs[name]) || '';
  if (focus) $('textarea', box).focus();
}
function paint(el) {
  const key = el.dataset.entry, e = E(key);
  el.classList.remove('v-ok', 'v-change', 'v-delete', 'v-question');
  if (e && e.verdict) el.classList.add('v-' + e.verdict);
  const commented = !!e && (filled(e.comment) || Object.values(e.attrs || {}).some(filled));
  el.classList.toggle('has-comment', commented);
  el.classList.toggle('has-edit', edited(e));
  for (const b of $$(':scope > .ehead .vb', el)) b.setAttribute('aria-pressed', String(!!e && e.verdict === b.dataset.v));
  for (const row of $$(':scope > .ebody > .attrs > .attr', el)) row.classList.toggle('has-note', !!e && filled(own(e.attrs, row.dataset.attr)));
  const a = $('#side a[data-entry="' + cssq(key) + '"]');
  if (a) {
    const dot = $('.dot', a);
    if (dot) dot.className = 'dot' + (e && e.verdict ? ' v-' + e.verdict : (commented || edited(e) ? ' v-comment' : ''));
  }
}
const cssq = s => s.replace(/["\\]/g, '\\$&');
// An entry asks for a look in this round when it is new, changed or removed, or got no feedback in the round before
// (in round 1 every entry does). The counters count these plus every entry that has feedback anyway, so that they
// agree with the filter "Not reviewed yet" and with the key n.
const needsLook = el => el.dataset.chg !== 'same' || el.dataset.unrev === '1';
const counted = el => needsLook(el) || hasContent(E(el.dataset.entry));
function counters() {
  const all = $$('.entry:not(.file)').filter(counted);
  let done = 0, c = { ok: 0, change: 0, delete: 0, question: 0 }, comments = 0, edits = 0;
  for (const el of all) if (hasContent(E(el.dataset.entry))) done++;
  // verdicts and comments are counted like the export counts them: file items included
  for (const el of $$('.entry')) {
    const e = E(el.dataset.entry);
    if (e && e.verdict) c[e.verdict]++;
    if (e && (filled(e.comment) || Object.values(e.attrs || {}).some(filled))) comments++;
    if (edited(e)) edits++;
  }
  $('#progress .bar i').style.width = (all.length ? 100 * done / all.length : 0) + '%';
  $('#progress .txt').textContent = done + ' of ' + all.length + ' reviewed | OK ' + c.ok + ' | Change ' + c.change + ' | Delete ' + c.delete + ' | Question ' + c.question + ' | comments ' + comments + (edits ? ' | edits ' + edits : '');
  const n = S.general.filter(g => filled(g.text)).length;
  $('#genbtn').textContent = 'General feedback' + (n ? ' (' + n + ')' : '');
  for (const f of $$('#side a.file')) {
    const pane = $('.filepane[data-file="' + cssq(f.dataset.file) + '"]');
    const es = $$('.entry:not(.file)', pane).filter(counted);
    const d = es.filter(el => hasContent(E(el.dataset.entry))).length;
    $('.cnt', f).textContent = d + '/' + es.length;
  }
}

/* ---------- clicks ---------- */
$('#main').addEventListener('click', ev => {
  const b = ev.target.closest('[data-act]');
  if (!b) { const en = ev.target.closest('.entry'); if (en) setFocus(en); return; }
  const el = b.closest('.entry'); setFocus(el);
  const act = b.dataset.act, key = el.dataset.entry;
  if (act === 'toggle') el.classList.toggle('collapsed');
  else if (act === 'verdict') {
    const e = E(key, true); e.verdict = e.verdict === b.dataset.v ? null : b.dataset.v; tidy(key); persist(); paint(el); counters(); applyFilter();
  } else if (act === 'comment') {
    const fb = $(':scope > .ebody > .fb', el);
    if (!fb.hidden && !filled((E(key) || {}).comment)) fb.hidden = true; else ensureComment(el, true);
  } else if (act === 'edit') {
    const box = $(':scope > .ebody > .edbox', el);
    if (box && !box.hidden && !edited(E(key))) box.hidden = true; else ensureEdit(el, true);
  } else if (act === 'edreset') {
    dropEdit(key); tidy(key); persist();
    ensureEdit(el, true); paint(el); counters();
  } else if (act === 'anote') {
    const row = b.closest('.attr'); const box = row.nextElementSibling;
    if (box && box.classList.contains('anbox') && !filled(own((E(key) || {}).attrs, row.dataset.attr))) box.remove(); else ensureANote(row, el, true);
  } else if (act === 'src') {
    let pre = $(':scope > .ebody > pre.src', el);
    if (pre) { pre.remove(); return; }
    const lines = (own(RAW, el.dataset.file) || '').split('\n'), l1 = +el.dataset.l1, l2 = +el.dataset.l2;
    pre = document.createElement('pre'); pre.className = 'src';
    pre.innerHTML = lines.slice(l1 - 1, l2).map((t, i) => '<span class="ln">' + (l1 + i) + '</span>' + t.replace(/&/g, '&amp;').replace(/</g, '&lt;')).join('\n');
    $(':scope > .ebody', el).prepend(pre);
  } else if (act === 'okbelow') {
    let n = 0;
    for (const sub of $$('.entry', el)) {
      if (sub === el || sub.classList.contains('chg-removed')) continue;
      const e = E(sub.dataset.entry, true);
      if (!e.verdict) { e.verdict = 'ok'; n++; }
      tidy(sub.dataset.entry); paint(sub);
    }
    persist(); counters(); applyFilter(); setStatus(n + ' entries below marked OK');
  } else if (act === 'filemark') {
    /* reserved */
  }
});
function setFocus(el) {
  if (!el) return;
  $$('.entry.focus').forEach(x => x.classList.remove('focus'));
  el.classList.add('focus'); lastKey = el.dataset.entry;
}

/* ---------- sticky headers ---------- */
// Each sticky header sits below the top bar and the sticky headers of its containers; every entry scrolls into
// view below all of them.
function stickyLayout() {
  const topH = $('#top').offsetHeight;
  for (const el of $$('.entry')) {
    let off = topH, p = el.parentElement && el.parentElement.closest('.entry');
    while (p) { const h = $(':scope > .ehead', p); if (h.classList.contains('stick')) off += h.offsetHeight; p = p.parentElement && p.parentElement.closest('.entry'); }
    const head = $(':scope > .ehead', el);
    if (head.classList.contains('stick')) head.style.top = off + 'px';
    el.style.scrollMarginTop = (off + 6) + 'px';
  }
}
let stickyTimer = null;
const stickyLater = () => { clearTimeout(stickyTimer); stickyTimer = setTimeout(stickyLayout, 60); };

/* ---------- navigation ---------- */
function showFile(name) {
  for (const p of $$('.filepane')) p.classList.toggle('active', p.dataset.file === name);
  for (const a of $$('#side a.file')) a.classList.toggle('here', a.dataset.file === name);
}
function go(key, quiet) {
  const el = entryEl(key); if (!el) return false;
  const pane = el.closest('.filepane'); showFile(pane.dataset.file);
  let p = el.parentElement;
  while (p) { if (p.classList && p.classList.contains('entry')) p.classList.remove('collapsed'); p = p.parentElement; }
  el.classList.remove('hidden', 'collapsed');
  el.scrollIntoView({ block: 'start', behavior: quiet ? 'auto' : 'smooth' });
  setFocus(el); el.classList.remove('flash'); void el.offsetWidth; el.classList.add('flash');
  $$('#side a.here:not(.file)').forEach(a => a.classList.remove('here'));
  const a = $('#side a[data-entry="' + cssq(key) + '"]'); if (a) a.classList.add('here');
  try { localStorage.setItem(VKEY, key); } catch (e) {}
  return true;
}
function hashKey() { const h = location.hash.slice(1); try { return decodeURIComponent(h); } catch (e) { return h; } }
window.addEventListener('hashchange', () => { const k = hashKey(); if (k) go(k); });
function visibleEntries() { return $$('.filepane.active .entry:not(.file):not(.hidden)').filter(el => !el.closest('.collapsed:not(.entry), .entry.collapsed > .ebody') || true); }
function step(dir) {
  const list = $$('.filepane.active .entry:not(.hidden)');
  let i = list.findIndex(el => el.dataset.entry === lastKey);
  i = Math.max(0, Math.min(list.length - 1, i + dir));
  const el = list[i]; if (el) { setFocus(el); el.scrollIntoView({ block: 'center' }); history.replaceState(null, '', '#' + encodeURIComponent(el.dataset.entry)); }
}
function nextUnreviewed() {
  const list = $$('.filepane.active .entry:not(.file):not(.hidden)');
  let i = list.findIndex(el => el.dataset.entry === lastKey);
  for (let k = 1; k <= list.length; k++) {
    const el = list[(i + k) % list.length];
    if (!hasContent(E(el.dataset.entry)) && (!el.classList.contains('chg-same') || el.dataset.unrev === '1')) { location.hash = '#' + encodeURIComponent(el.dataset.entry); go(el.dataset.entry); return; }
  }
  setStatus('Nothing left without a verdict or comment in this file.');
}
document.addEventListener('keydown', ev => {
  if (ev.target.matches('textarea,input,select') || ev.ctrlKey || ev.metaKey || ev.altKey) { if (ev.key === 'Escape') ev.target.blur(); return; }
  const el = lastKey && entryEl(lastKey);
  if (ev.key === 'j') step(1); else if (ev.key === 'k') step(-1);
  else if (ev.key === 'c' && el) { ev.preventDefault(); ensureComment(el, true); }
  else if (ev.key === 'e' && el && el.dataset.text === '1') { ev.preventDefault(); ensureEdit(el, true); }
  else if (ev.key === 'o' && el) { const b = $(':scope > .ehead .vb[data-v="ok"]', el); b && b.click(); }
  else if (ev.key === 'g') { ev.preventDefault(); toggleGen(true); }
  else if (ev.key === 'n') nextUnreviewed();
  else if (ev.key === 'Escape') toggleGen(false);
});

/* ---------- filter and search ---------- */
const F = { mode: 'all', q: '' };
function matchMode(el) {
  const e = E(el.dataset.entry), chg = el.dataset.chg || '';
  switch (F.mode) {
    case 'todo': return !hasContent(e) && (chg !== 'same' || el.dataset.unrev === '1');
    case 'commented': return !!e && (filled(e.comment) || Object.values(e.attrs || {}).some(filled));
    case 'ok': case 'change': case 'delete': case 'question': return !!e && e.verdict === F.mode;
    case 'edited': return edited(e);
    case 'changed': return chg === 'changed' || chg === 'new' || chg === 'removed';
    case 'prev': return el.dataset.prev === '1';
    case 'unrev': return el.dataset.unrev === '1';
    default: return true;
  }
}
function applyFilter() {
  const terms = F.q.toLowerCase().split(/\s+/).filter(Boolean);
  const all = $$('.entry:not(.file)');
  for (const el of all) {
    const own = (el.dataset.s || '').toLowerCase();
    el.classList.toggle('match', matchMode(el) && terms.every(t => own.includes(t)));
  }
  const filtering = F.mode !== 'all' || terms.length > 0;
  for (const el of all) el.classList.toggle('hidden', filtering && !el.classList.contains('match') && !$('.entry.match', el));
}
function initFilters() {
  for (const b of $$('#filters [data-mode]')) b.addEventListener('click', () => {
    F.mode = b.dataset.mode; $$('#filters [data-mode]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); applyFilter();
  });
  $('#q').addEventListener('input', ev => { F.q = ev.target.value; applyFilter(); });
  $('#expandall').addEventListener('click', () => $$('.filepane.active .entry').forEach(e => e.classList.remove('collapsed')));
  $('#collapseall').addEventListener('click', () => $$('.filepane.active .entry:not(.file)').forEach(e => { if ($('.entry', e)) e.classList.add('collapsed'); }));
  $('#nextbtn').addEventListener('click', nextUnreviewed);
}

/* ---------- general feedback ---------- */
function toggleGen(open) {
  const g = $('#gen'); g.classList.toggle('open', open === undefined ? !g.classList.contains('open') : open);
  if (g.classList.contains('open')) { renderGen(); if (!S.general.length) addGeneral(); }
}
function addGeneral() {
  S.general.unshift({ id: 'g' + Date.now().toString(36), text: '', t: new Date().toISOString(), ctx: lastKey || null });
  renderGen(); const ta = $('#gen .gn textarea'); if (ta) ta.focus();
}
function renderGen() {
  const box = $('#gen .glist'); box.innerHTML = '';
  for (const g of S.general) {
    const d = document.createElement('div'); d.className = 'gn';
    const ctxEl = g.ctx && entryEl(g.ctx);
    d.innerHTML = '<div class="meta"><span>' + new Date(g.t).toLocaleString() + '</span>' + (ctxEl ? '<a href="#' + encodeURIComponent(g.ctx) + '">written near: ' + (ctxEl.dataset.title || g.ctx).replace(/</g, '&lt;').slice(0, 40) + '</a>' : '') + '<span class="sp"></span><button type="button" class="btn" data-del>Delete</button></div><textarea placeholder="General feedback, not tied to one entry ..."></textarea>';
    const ta = $('textarea', d); ta.value = g.text;
    ta.addEventListener('input', () => { g.text = ta.value; persist(); counters(); });
    $('[data-del]', d).addEventListener('click', () => { if (!filled(g.text) || confirm('Delete this note?')) { S.general = S.general.filter(x => x !== g); persist(); renderGen(); counters(); } });
    box.append(d);
  }
}

/* ---------- export, draft files ---------- */
function crumbs(el) {
  const out = []; let p = el;
  while (p) { if (p.classList && p.classList.contains('entry')) out.unshift(p.dataset.title || p.dataset.entry); p = p.parentElement; }
  return out;
}
function attrValue(el, name) {
  const row = $$(':scope > .ebody > .attrs > .attr', el).find(r => r.dataset.attr === name);
  return row ? $('.av', row).innerText.trim() : '';
}
// The documents with the reviewer's wording: every edited block replaces its lines (last block first).
function editedDocuments() {
  const byFile = Object.create(null);
  for (const el of $$('.entry[data-text="1"]')) {
    const e = E(el.dataset.entry); if (!edited(e)) continue;
    (byFile[el.dataset.file] = byFile[el.dataset.file] || []).push({ t1: +el.dataset.t1, t2: +el.dataset.t2, text: e.edit });
  }
  return Object.keys(byFile).map(file => {
    const lines = (own(RAW, file) || '').split('\n');
    const edits = byFile[file].sort((a, b) => b.t1 - a.t1);
    for (const x of edits) lines.splice(x.t1 - 1, x.t2 - x.t1 + 1, ...x.text.split('\n'));
    return { file, name: own(META.edit_names, file) || own(META.files, file) || file, text: lines.join('\n'), edits: edits.length };
  });
}
function buildFeedback() {
  const entries = [];
  // every entry, the file items (person.yaml, ...) included: a comment on a file is feedback too
  for (const el of $$('.entry')) {
    const e = E(el.dataset.entry); if (!hasContent(e)) continue;
    entries.push({
      entry: el.dataset.entry, file: el.dataset.file, title: el.dataset.title, path: crumbs(el),
      verdict: e.verdict || null, comment: (e.comment || '').trim(),
      attrs: Object.entries(e.attrs || {}).filter(([, v]) => filled(v)).map(([name, note]) => ({ name, note: note.trim(), value: attrValue(el, name) }))
    });
    if (edited(e)) entries[entries.length - 1].edited = e.edit;
  }
  const documents = editedDocuments();
  const c = { ok: 0, change: 0, delete: 0, question: 0 };
  entries.forEach(x => { if (x.verdict) c[x.verdict]++; });
  const fb = {
    format: 'review-feedback/2', review: META.id, title: META.title, round: META.round, submitted: new Date().toISOString(),
    source_sha: META.source_sha, counts: Object.assign({ entries_with_feedback: entries.length, general_notes: S.general.filter(g => filled(g.text)).length }, c),
    general: S.general.filter(g => filled(g.text)).slice().reverse().map(g => ({ id: g.id, text: g.text.trim(), written: g.t, near: g.ctx })),
    entries
  };
  if (documents.length) { fb.documents = documents; fb.counts.edited_entries = documents.reduce((n, d) => n + d.edits, 0); }
  return fb;
}
// A fence of tildes longer than any run of tildes that starts a line of the text.
function fence(text) { let n = 7; for (const m of text.matchAll(/^~+/gm)) n = Math.max(n, m[0].length); return '~'.repeat(n + 1); }
const oneLine = s => String(s == null ? '' : s).split(/\s+/).join(' ').trim();
function toMarkdown(fb) {
  const L = ['# ' + fb.title + ': feedback, round ' + fb.round, '', 'Submitted: ' + fb.submitted + ' | source: ' + (fb.source_sha || '').slice(0, 12), ''];
  L.push('Entries with feedback: ' + fb.counts.entries_with_feedback + ' | OK ' + fb.counts.ok + ' | Change ' + fb.counts.change + ' | Delete ' + fb.counts.delete + ' | Question ' + fb.counts.question + ' | general notes ' + fb.counts.general_notes, '');
  L.push('## General feedback', '');
  if (!fb.general.length) L.push('(none)', '');
  fb.general.forEach((g, i) => L.push((i + 1) + '. [' + g.id + '] ' + g.text.replace(/\n/g, '\n   '), ''));
  L.push('## Entries', '');
  for (const x of fb.entries) {
    L.push('### ' + oneLine(x.title) + (x.verdict ? '  [' + (VLABEL[x.verdict] || x.verdict) + ']' : ''), '', 'Entry: `' + x.entry + '` | ' + x.path.map(oneLine).join(' > '), '');
    if (x.comment) L.push(x.comment.split('\n').map(l => l ? '> ' + l : '>').join('\n'), '');
    for (const a of x.attrs) L.push('- Attribute `' + a.name + '`: ' + a.note.replace(/\n/g, ' '), '  Current value: ' + a.value.replace(/\n/g, ' / ').slice(0, 300));
    if (x.attrs.length) L.push('');
    if (typeof x.edited === 'string') { const f = fence(x.edited); L.push('Edited text:', f, x.edited, f, ''); }
  }
  if (fb.documents && fb.documents.length) {
    L.push('## Edited documents', '');
    for (const d of fb.documents) { const f = fence(d.text); L.push('### ' + d.name + ' (`' + d.file + '`)', '', f, d.text, f, ''); }
  }
  return L.join('\n');
}
function download(name, text, type) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], { type: type || 'application/json' })); a.download = name;
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
function draftObject() { return { format: 'review-draft/1', review: META.id, round: META.round, source_sha: META.source_sha, saved: new Date().toISOString(), state: S }; }
function saveDraftFile() {
  download(META.id + '-round-' + META.round + '-draft.json', JSON.stringify(draftObject(), null, 1));
  unsavedToFile = 0; lastFileSave = hhmm(); $('#savedraft').classList.remove('nag');
  setStatus('Draft file downloaded at ' + lastFileSave + '. Keep it next to the review page.');
}
// Take over a draft, perhaps written on another version of the documents (sha: their source_sha, where known).
// Feedback on entries this page does not have, and edits of texts that have changed since, move to the general
// feedback: the export still carries them, and no document gets an old wording back.
function adopt(state, sha) {
  S = clean(state); delete S.title; delete S.saved; S.settled = true;
  const els = new Map($$('.entry').map(el => [el.dataset.entry, el]));
  let gone = 0, changed = 0;
  const move = (key, why, out) => S.general.push({ id: 'g' + Date.now().toString(36) + 'm' + (gone + changed), t: new Date().toISOString(),
    ctx: els.has(key) ? key : null, text: 'On the entry "' + key + '", ' + why + ':\n' + out.join('\n') });
  const wording = e => 'Edited text:\n' + (e.edit || '(text removed)');
  for (const key of Object.keys(S.entries)) {
    const e = S.entries[key], el = els.get(key), out = [];
    if (el) {
      if (!edited(e)) continue;
      const text = el.dataset.text === '1' ? original(el) : null;
      const from = e.orig === undefined && sha === META.source_sha ? text : e.orig;
      if (text !== null && from === text) continue;
      if (e.edit !== text) { changed++; move(key, 'whose text ' + (e.orig === undefined ? 'may have' : 'has') + ' changed since this edit', [wording(e)]); }
      dropEdit(key); tidy(key);
      continue;
    }
    if (e.verdict && e.verdict !== 'ok') out.push('Verdict: ' + VLABEL[e.verdict]);
    if (filled(e.comment)) out.push(e.comment.trim());
    for (const [name, note] of Object.entries(e.attrs)) if (filled(note)) out.push('Attribute ' + name + ': ' + note.trim());
    if (edited(e)) out.push(wording(e));
    delete S.entries[key];
    if (out.length) { gone++; move(key, 'which is not on this page any more', out); }
  }
  persist(); refreshAll();
  // The status line is overwritten by the next autosave: this stays until it is closed.
  const box = $('#olddraft'), p = document.createElement('div'), ok = document.createElement('button');
  p.textContent = ['Draft loaded.', gone ? 'Entries that are not on this page any more: ' + gone + '.' : '',
    changed ? 'Edited texts that do not fit these documents any more: ' + changed + '.' : '',
    gone + changed ? 'Your words on them are in the general feedback.' : '',
    sha === META.source_sha ? '' : 'Verdicts and comments are kept: look again at the texts that have changed.'].filter(Boolean).join(' ');
  ok.type = 'button'; ok.className = 'btn'; ok.textContent = 'Close';
  ok.addEventListener('click', () => { box.hidden = true; });
  box.replaceChildren(p, ok); box.hidden = false;
}
// Drafts of this review id and round in this browser that were written on other documents. They are offered until
// the reviewer loads one or declines (S.settled, kept with the draft); a page that had none to offer never asks later.
function otherDrafts() {
  const out = [];
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (k === SKEY || (k !== DKEY && !k.startsWith(DKEY + ':'))) continue;
      let d; try { d = JSON.parse(localStorage.getItem(k)); } catch (e) { continue; }
      const c = clean(d), n = Object.values(c.entries).filter(hasContent).length + c.general.filter(g => filled(g.text)).length;
      if (n) out.push({ k, d, n });
    }
  } catch (e) { /* no storage: nothing to offer */ }
  return out.sort((a, b) => String(b.d.saved || '').localeCompare(String(a.d.saved || ''))).slice(0, 3);
}
function offerDrafts() {
  const list = S.settled ? [] : otherDrafts(), box = $('#olddraft');
  if (!list.length) { S.settled = true; return; }
  const p = document.createElement('div');
  p.textContent = 'This browser holds a draft for a review with the same id and round, written on other documents or on an earlier version of these. Nothing of it is on this page yet.';
  box.append(p);
  for (const { k, d, n } of list) {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'btn';
    b.textContent = 'Load "' + String(d.title || META.id).slice(0, 60) + '" (' + n + (n > 1 ? ' points' : ' point') + (d.saved ? ', ' + new Date(d.saved).toLocaleString() : '') + ')';
    b.addEventListener('click', () => {
      if (hasAny() && !confirm('Replace the feedback on this page with that draft?')) return;
      let now = d; try { now = JSON.parse(localStorage.getItem(k)) || d; } catch (e) {}
      adopt(now);
    });
    box.append(b);
  }
  const no = document.createElement('button'); no.type = 'button'; no.className = 'btn'; no.textContent = 'Start without it';
  no.addEventListener('click', () => { box.hidden = true; S.settled = true; persist(); });
  box.append(no); box.hidden = false;
}
function loadDraftFile(file) {
  const r = new FileReader();
  r.onload = () => {
    try {
      const d = JSON.parse(r.result);
      if (d.format !== 'review-draft/1' || d.review !== META.id) throw new Error('This is not a draft of this review.');
      if (d.round !== META.round && !confirm('This draft is from round ' + d.round + ', this page is round ' + META.round + '. Load it anyway?')) return;
      if (d.round === META.round && d.source_sha && d.source_sha !== META.source_sha && !confirm('This draft was written on another version of the documents. Load it anyway?')) return;
      if (hasAny() && !confirm('Replace the feedback in this browser with the feedback in the file?')) return;
      adopt(d.state, d.source_sha);
    } catch (e) { alert('Could not load the draft: ' + e.message); }
  };
  r.readAsText(file);
}
const hasAny = () => Object.keys(S.entries).length > 0 || S.general.some(g => filled(g.text));
function refreshAll() {
  $$('.anbox, .edbox').forEach(x => x.remove()); $$('.fb').forEach(x => { x.innerHTML = ''; x.hidden = true; });
  for (const el of $$('.entry')) {
    paint(el);
    const e = E(el.dataset.entry);
    if (e && filled(e.comment)) ensureComment(el, false);
    if (e) for (const row of $$(':scope > .ebody > .attrs > .attr', el)) if (filled(own(e.attrs, row.dataset.attr))) ensureANote(row, el, false);
    if (edited(e)) ensureEdit(el, false);
  }
  counters(); applyFilter(); if ($('#gen').classList.contains('open')) renderGen();
}
function openSubmit() {
  const fb = buildFeedback(), d = $('#submit');
  const noTextList = fb.entries.filter(x => x.verdict && x.verdict !== 'ok' && !x.comment && !x.attrs.length && typeof x.edited !== 'string');
  const noText = noTextList.length;
  const todo = $$('.entry:not(.file)').filter(el => !hasContent(E(el.dataset.entry)) && (el.dataset.chg !== 'same' || el.dataset.unrev === '1')).length;
  const escH = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
  const links = noText ? '<ul class="notext">' + noTextList.map(x => '<li><a href="#' + encodeURIComponent(x.entry) + '" data-entry="' + escH(x.entry) + '">' + escH((x.path || []).slice(1).join(' > ') || x.title) + '</a> <span class="vtag ' + escH(x.verdict) + '">' + escH(VLABEL[x.verdict] || x.verdict) + '</span></li>').join('') + '</ul>' : '';
  $('.sum', d).innerHTML = '<ul><li>' + fb.counts.entries_with_feedback + ' entries with feedback (OK ' + fb.counts.ok + ', Change ' + fb.counts.change + ', Delete ' + fb.counts.delete + ', Question ' + fb.counts.question + ')</li><li>' + fb.counts.general_notes + ' general notes</li>' +
    (fb.documents ? '<li>' + fb.counts.edited_entries + ' edited texts in ' + fb.documents.length + ' document' + (fb.documents.length > 1 ? 's' : '') + '</li>' : '') +
    (todo ? '<li>' + todo + ' entries without verdict or comment (they count as "no comment")</li>' : '') +
    (noText ? '<li class="warnline">' + noText + ' entries have the verdict Change, Delete or Question but no text - the author cannot tell what you want there:' + links + '</li>' : '') + '</ul>';
  for (const a of $$('.sum a[data-entry]', d)) a.addEventListener('click', ev => { ev.preventDefault(); d.close(); history.pushState(null, '', '#' + encodeURIComponent(a.dataset.entry)); go(a.dataset.entry); });
  $('#fsapi', d).hidden = !window.showDirectoryPicker;
  d.showModal();
}
async function submitDownload() {
  const fb = buildFeedback(), base = META.id + '-feedback-round-' + META.round;
  download(base + '.json', JSON.stringify(fb, null, 1));
  if ($('#withmd').checked) setTimeout(() => download(base + '.md', toMarkdown(fb), 'text/markdown'), 400);
  S.submitted_at = fb.submitted; persist(); $('#submit').close();
  setStatus('Feedback files downloaded (' + base + '). Save them in the review folder and tell the author.');
}
async function submitFolder() {
  try {
    const dir = await window.showDirectoryPicker({ mode: 'readwrite' });
    const fb = buildFeedback(), base = META.id + '-feedback-round-' + META.round;
    const put = async (n, t) => { const h = await dir.getFileHandle(n, { create: true }); const w = await h.createWritable(); await w.write(t); await w.close(); };
    await put(base + '.json', JSON.stringify(fb, null, 1));
    if ($('#withmd').checked) await put(base + '.md', toMarkdown(fb));
    S.submitted_at = fb.submitted; persist(); $('#submit').close();
    setStatus('Feedback files written to the chosen folder. Tell the author.');
  } catch (e) { if (e.name !== 'AbortError') alert('Could not write to the folder: ' + e.message); }
}

/* ---------- init ---------- */
function init() {
  loadState();
  if (!storageOK) setStatus('Browser storage is not available. Use "Save draft file" often.', true);
  initEntries(); initFilters();
  $('#genbtn').addEventListener('click', () => toggleGen());
  $('#gen .close').addEventListener('click', () => toggleGen(false));
  $('#gen .add').addEventListener('click', addGeneral);
  $('#savedraft').addEventListener('click', saveDraftFile);
  $('#loaddraft').addEventListener('change', ev => { if (ev.target.files[0]) loadDraftFile(ev.target.files[0]); ev.target.value = ''; });
  $('#submitbtn').addEventListener('click', openSubmit);
  $('#submit .cancel').addEventListener('click', () => $('#submit').close());
  $('#submit .dl').addEventListener('click', submitDownload);
  $('#submit .fs').addEventListener('click', submitFolder);
  for (const a of $$('#side a.file')) a.addEventListener('click', ev => { ev.preventDefault(); showFile(a.dataset.file); history.pushState(null, '', '#' + encodeURIComponent(a.dataset.entry)); window.scrollTo(0, 0); });
  refreshAll();
  const topH = () => { document.documentElement.style.setProperty('--topH', $('#top').offsetHeight + 'px'); stickyLater(); };
  topH(); stickyLayout(); window.addEventListener('resize', topH); new ResizeObserver(topH).observe($('#top'));
  $('#main').addEventListener('click', stickyLater);
  let k = hashKey();
  if (!k) { try { k = localStorage.getItem(VKEY) || ''; } catch (e) {} }
  if (!(k && go(k, true))) showFile($('.filepane').dataset.file);
  if (storageOK && hasAny()) setStatus('Draft restored from this browser (' + Object.keys(S.entries).length + ' entries, ' + S.general.filter(g => filled(g.text)).length + ' general notes).');
  offerDrafts();
  window.addEventListener('beforeunload', ev => { if (unsavedToFile > 0 && !storageOK) { ev.preventDefault(); ev.returnValue = ''; } });
}
init();
})();
