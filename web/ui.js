/* ==========================================================================
   Pravah — UI kit: icons, formatters, small components, charts
   ========================================================================== */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const esc = (s) => String(s == null ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
  .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

/* ----------------------------------------------------------------- icons -- */
const I = {
  home: '<path d="M3 10.5 12 3l9 7.5"/><path d="M5.5 9.5V20h13V9.5"/>',
  pen: '<path d="M4 20h4l10-10a2.5 2.5 0 0 0-3.5-3.5L4.5 16.5 4 20Z"/>',
  calendar: '<rect x="3.5" y="5" width="17" height="16" rx="2.5"/><path d="M3.5 10h17M8.5 3v4M15.5 3v4"/>',
  send: '<path d="M21 3 10.5 13.5"/><path d="M21 3l-7 18-3.5-7.5L3 10l18-7Z"/>',
  check: '<path d="m5 12.5 4.5 4.5L19 7"/>',
  checkCircle: '<circle cx="12" cy="12" r="9"/><path d="m8.5 12.2 2.4 2.4 4.6-4.9"/>',
  inbox: '<path d="M4 13h4l1.5 3h5L16 13h4"/><path d="M4 13 6 5h12l2 8v6H4v-6Z"/>',
  chart: '<path d="M4 20V9M10 20V4M16 20v-7M22 20H2"/>',
  users: '<circle cx="9" cy="8" r="3.4"/><path d="M2.8 20c0-3.4 2.8-5.6 6.2-5.6s6.2 2.2 6.2 5.6"/><path d="M16.5 5.2a3.4 3.4 0 0 1 0 6.4M18 14.8c2 .6 3.3 2.2 3.3 4.4"/>',
  shield: '<path d="M12 3 5 6v6c0 4.4 3 7.6 7 9 4-1.4 7-4.6 7-9V6l-7-3Z"/><path d="m9 12 2 2 4-4"/>',
  settings: '<circle cx="12" cy="12" r="3.2"/><path d="M19.4 14.6a7.8 7.8 0 0 0 0-5.2l1.6-1.2-1.8-3.1-1.9.7a7.8 7.8 0 0 0-4.5-2.6L12 1.5h-3.6l-.7 1.7a7.8 7.8 0 0 0-4.5 2.6l-1.9-.7L-.5 8.2l1.6 1.2a7.8 7.8 0 0 0 0 5.2L-.5 15.8l1.8 3.1 1.9-.7a7.8 7.8 0 0 0 4.5 2.6l.7 1.7H12l.7-1.7a7.8 7.8 0 0 0 4.5-2.6l1.9.7 1.8-3.1-1.5-1.2Z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.6-3.6"/>',
  bell: '<path d="M6 9a6 6 0 1 1 12 0c0 4 1.5 5.5 2 6H4c.5-.5 2-2 2-6Z"/><path d="M10 19a2 2 0 0 0 4 0"/>',
  logout: '<path d="M15 4h3.5A1.5 1.5 0 0 1 20 5.5v13A1.5 1.5 0 0 1 18.5 20H15"/><path d="M10 8l-4 4 4 4M6 12h9"/>',
  x: '<path d="M6 6l12 12M18 6 6 18"/>',
  arrowRight: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  external: '<path d="M14 4h6v6"/><path d="M20 4 11 13"/><path d="M18 14v5a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 4 19V8a1.5 1.5 0 0 1 1.5-1.5H10"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 2"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><circle cx="9" cy="10" r="1.6"/><path d="m4.5 17 4.5-4.5 3.5 3.5 3-2.5 4 4"/>',
  link: '<path d="M10 14a3.5 3.5 0 0 0 5 0l3-3a3.5 3.5 0 0 0-5-5l-1 1"/><path d="M14 10a3.5 3.5 0 0 0-5 0l-3 3a3.5 3.5 0 0 0 5 5l1-1"/>',
  trash: '<path d="M4 7h16M9 7V4.5h6V7M6 7l1 13h10l1-13"/>',
  edit: '<path d="M4 20h4L20 8l-4-4L4 16v4Z"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M15 5.5A1.5 1.5 0 0 0 13.5 4H5.5A1.5 1.5 0 0 0 4 5.5v8A1.5 1.5 0 0 0 5.5 15"/>',
  refresh: '<path d="M20 11a8 8 0 1 0-.6 4"/><path d="M20 5v6h-6"/>',
  play: '<circle cx="12" cy="12" r="9"/><path d="m10 8.5 6 3.5-6 3.5v-7Z"/>',
  alert: '<path d="M12 4 2.8 20h18.4L12 4Z"/><path d="M12 10v4M12 17.2v.1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8v.1"/>',
  chevronDown: '<path d="m6 9.5 6 6 6-6"/>',
  chevronRight: '<path d="m9 6 6 6-6 6"/>',
  filter: '<path d="M3 5h18l-7 8v6l-4 2v-8L3 5Z"/>',
  download: '<path d="M12 3v12M7 11l5 5 5-5"/><path d="M4 20h16"/>',
  upload: '<path d="M12 16V4M7 8l5-5 5 5"/><path d="M4 20h16"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z"/><circle cx="12" cy="12" r="3"/>',
  lock: '<rect x="4.5" y="10" width="15" height="10.5" rx="2.2"/><path d="M8 10V7.5a4 4 0 0 1 8 0V10"/>',
  plug: '<path d="M9 3v5M15 3v5"/><path d="M6 8h12v3a6 6 0 0 1-12 0V8Z"/><path d="M12 17v4"/>',
  activity: '<path d="M3 12h4l2.5-6 4 12 2.5-6h5"/>',
  sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z"/>',
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/>',
  grid: '<rect x="3.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.6"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.6"/><rect x="13.5" y="13.5" width="7" height="7" rx="1.6"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.1M3.5 12h.1M3.5 18h.1"/>',
  logo: '',
};

const ic = (name, size = 18, cls = '') =>
  `<svg class="${cls}" viewBox="0 0 24 24" width="${size}" height="${size}" fill="none"
     stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"
     aria-hidden="true">${I[name] || ''}</svg>`;

function brandMark(size = 30) {
  return `<svg class="mark" viewBox="0 0 40 40" width="${size}" height="${size}" aria-hidden="true">
    <rect width="40" height="40" rx="11" fill="#4F46E5"/>
    <path d="M11 28c0-9.4 7.6-17 17-17" stroke="#fff" stroke-width="2.6" stroke-linecap="round" opacity=".55" fill="none"/>
    <path d="M11 28c0-5.5 4.5-10 10-10" stroke="#fff" stroke-width="2.6" stroke-linecap="round" opacity=".8" fill="none"/>
    <circle cx="11" cy="28" r="3.2" fill="#fff"/>
  </svg>`;
}

/* ----------------------------------------------------------- formatters -- */
const nf = new Intl.NumberFormat('en-IN');
const num = (n) => nf.format(Math.round(Number(n) || 0));

function compact(n) {
  const v = Number(n) || 0;
  if (v >= 1e7) return (v / 1e7).toFixed(v >= 1e8 ? 0 : 1).replace(/\.0$/, '') + ' Cr';
  if (v >= 1e5) return (v / 1e5).toFixed(v >= 1e6 ? 0 : 1).replace(/\.0$/, '') + ' L';
  if (v >= 1e3) return (v / 1e3).toFixed(v >= 1e4 ? 0 : 1).replace(/\.0$/, '') + 'K';
  return String(Math.round(v));
}

function initials(name) {
  return (name || '?').split(/\s+/).filter(Boolean).slice(0, 2)
    .map((w) => w[0]).join('').toUpperCase();
}

function timeAgo(iso) {
  if (!iso) return '—';
  const then = new Date(String(iso).replace(' ', 'T'));
  if (isNaN(then)) return iso;
  const secs = Math.round((Date.now() - then.getTime()) / 1000);
  if (secs < 60) return 'just now';
  if (secs < 3600) return Math.floor(secs / 60) + ' min ago';
  if (secs < 86400) return Math.floor(secs / 3600) + ' h ago';
  if (secs < 604800) return Math.floor(secs / 86400) + ' d ago';
  return then.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' });
}

function fmtWhen(when) {
  if (!when) return '—';
  const d = new Date(String(when).replace(' ', 'T'));
  if (isNaN(d)) return when;
  const today = new Date();
  const sameDay = d.toDateString() === today.toDateString();
  const time = d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', hour12: true });
  if (sameDay) return `Today, ${time}`;
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) + ', ' + time;
}

function countdownText(seconds) {
  if (seconds === null || seconds === undefined) return '—';
  if (seconds <= 0) return 'due now';
  const s = Math.abs(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  if (h > 0) return `${h}h ${String(m).padStart(2, '0')}m`;
  if (m > 0) return `${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`;
  return `00:${String(sec).padStart(2, '0')}`;
}

/* -------------------------------------------------------------- platform -- */
const PLAT = {
  Telegram: { cls: 'tg', short: 'TG', name: 'Telegram', color: '#229ED9' },
  LinkedIn: { cls: 'li', short: 'in', name: 'LinkedIn', color: '#0A66C2' },
};
const platKey = (p) => Object.keys(PLAT).find(
  (k) => k.toLowerCase() === String(p || '').trim().toLowerCase()) || '';
const platInfo = (p) => PLAT[platKey(p)] || { cls: 'fb', short: String(p || '?').slice(0, 2), color: '#64748B' };
const plat = (p, size = '') =>
  `<span class="plat ${platInfo(p).cls} ${size}" title="${esc(p)}">${platInfo(p).short}</span>`;
const platRow = (list) => `<span class="plat-row">${(list || []).map((p) => plat(p)).join('')}</span>`;

const STATUS_TONE = {
  Draft: 'grey', 'In review': 'amber', Approved: 'blue', Scheduled: 'violet',
  Published: 'green', Rejected: 'red', 'Changes requested': 'red',
  Scheduled_retry: 'amber', Publishing: 'blue', Retrying: 'amber', Failed: 'red',
};
const statusChip = (status) =>
  `<span class="chip ${STATUS_TONE[status] || 'grey'}"><span class="d"></span>${esc(status)}</span>`;

const avatarFor = (name, cls = '') =>
  `<span class="avatar ${cls}">${esc(initials(name))}</span>`;

/* ------------------------------------------------------------ components -- */
function toast(message, kind = 'info', title = '') {
  let host = $('.toasts');
  if (!host) {
    host = document.createElement('div');
    host.className = 'toasts';
    document.body.appendChild(host);
  }
  const icon = kind === 'ok' ? 'checkCircle' : kind === 'err' ? 'alert' : 'info';
  const el = document.createElement('div');
  el.className = 'toast';
  el.innerHTML = `<span class="ic ${kind}">${ic(icon, 14)}</span>
    <div class="body">${title ? `<b>${esc(title)}</b><br>` : ''}${esc(message)}</div>`;
  host.appendChild(el);
  setTimeout(() => {
    el.style.transition = 'opacity .2s, transform .2s';
    el.style.opacity = '0';
    el.style.transform = 'translateY(6px)';
    setTimeout(() => el.remove(), 220);
  }, kind === 'err' ? 6500 : 4200);
}

function openModal(html, wide = false) {
  closeModal();
  const overlay = document.createElement('div');
  overlay.className = 'overlay';
  overlay.id = 'overlay';
  overlay.innerHTML = `<div class="modal ${wide ? 'wide' : ''}" role="dialog" aria-modal="true">${html}</div>`;
  overlay.addEventListener('mousedown', (e) => { if (e.target === overlay) closeModal(); });
  document.body.appendChild(overlay);
  const first = overlay.querySelector('input,textarea,select,button');
  if (first) setTimeout(() => first.focus(), 60);
  return overlay;
}
function closeModal() { const o = $('#overlay'); if (o) o.remove(); }

function modalShell({ title, body, footer, wide }) {
  return `<div class="modal-head"><h2>${esc(title)}</h2>
      <button class="btn ghost sm x" onclick="closeModal()">${ic('x', 15)}</button>
    </div>
    <div class="modal-body">${body}</div>
    ${footer ? `<div class="modal-foot">${footer}</div>` : ''}`;
}

function confirmDialog({ title, message, confirmLabel = 'Confirm', danger = false, onConfirm }) {
  openModal(modalShell({
    title,
    body: `<p class="muted" style="font-size:13.5px;line-height:1.6">${esc(message)}</p>`,
    footer: `<button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn ${danger ? 'danger' : 'primary'}" id="confirm-ok">${esc(confirmLabel)}</button>`,
  }));
  $('#confirm-ok').onclick = async () => { closeModal(); await onConfirm(); };
}

const emptyState = (icon, title, text, action = '') =>
  `<div class="empty"><div class="ic">${ic(icon, 20)}</div>
    <h3>${esc(title)}</h3><p>${esc(text)}</p>${action}</div>`;

/* ---------------------------------------------------------------- charts -- */
function lineChart(labels, series, opts = {}) {
  const w = 720, h = opts.height || 210, pad = { t: 12, r: 12, b: 26, l: 38 };
  const iw = w - pad.l - pad.r, ih = h - pad.t - pad.b;
  const all = series.flatMap((s) => s.data);
  const max = Math.max(1, ...all) * 1.12;
  const x = (i) => pad.l + (iw * (i / Math.max(1, labels.length - 1)));
  const y = (v) => pad.t + ih - (ih * (v / max));

  const grid = [0, 0.25, 0.5, 0.75, 1].map((f) => {
    const yy = pad.t + ih * f;
    const val = Math.round(max * (1 - f));
    return `<line x1="${pad.l}" y1="${yy}" x2="${w - pad.r}" y2="${yy}" stroke="#EEF1F6" stroke-width="1"/>
      <text x="${pad.l - 8}" y="${yy + 3.5}" text-anchor="end" font-size="10" fill="#94A3B8">${compact(val)}</text>`;
  }).join('');

  const paths = series.map((s) => {
    const pts = s.data.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`);
    const line = `M${pts.join(' L')}`;
    const area = `${line} L${x(s.data.length - 1).toFixed(1)},${pad.t + ih} L${x(0).toFixed(1)},${pad.t + ih} Z`;
    return `<defs><linearGradient id="g-${s.id}" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="${s.color}" stop-opacity=".18"/>
        <stop offset="1" stop-color="${s.color}" stop-opacity="0"/>
      </linearGradient></defs>
      ${s.fill === false ? '' : `<path d="${area}" fill="url(#g-${s.id})"/>`}
      <path d="${line}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      ${s.data.map((v, i) => `<circle cx="${x(i)}" cy="${y(v)}" r="2.6" fill="#fff" stroke="${s.color}" stroke-width="1.8"><title>${esc(labels[i])}: ${num(v)}</title></circle>`).join('')}`;
  }).join('');

  const ticks = labels.map((l, i) => {
    if (labels.length > 8 && i % 2 !== 0 && i !== labels.length - 1) return '';
    return `<text x="${x(i)}" y="${h - 8}" text-anchor="middle" font-size="10" fill="#94A3B8">${esc(l)}</text>`;
  }).join('');

  return `<svg viewBox="0 0 ${w} ${h}" width="100%" height="${h}" preserveAspectRatio="none" role="img">
    ${grid}${ticks}${paths}</svg>`;
}

function barList(items, { labelKey = 'label', valueKey = 'value', color = 'var(--brand)' } = {}) {
  const max = Math.max(1, ...items.map((i) => Number(i[valueKey]) || 0));
  return `<div class="bars">${items.map((i) => `
    <div class="bar-row">
      <span class="truncate muted" style="font-size:12.5px">${esc(i[labelKey])}</span>
      <span class="bar-track"><span class="bar-fill" style="width:${Math.max(3, (Number(i[valueKey]) / max) * 100)}%;background:${i.color || color}"></span></span>
      <span class="val">${compact(i[valueKey])}</span>
    </div>`).join('')}</div>`;
}
