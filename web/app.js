/* ==========================================================================
   Pravah — application shell and the four pages
   Analytics · Accounts · Content Flow · About
   ========================================================================== */

const State = {
  user: null,
  route: 'analytics',
  draft: null,
  anaRange: '14d',
  calMonth: null,
  calYear: null,
  flowTab: 'queue',
  skew: 0,
};

const DEMO = {
  'arijit.sarkar@merulabs.in': { role: 'Administrator' },
  'meera.nair@merulabs.in': { role: 'Content Manager' },
  'rohan.verma@merulabs.in': { role: 'Content Creator' },
  'dev.patel@merulabs.in': { role: 'Analyst' },
};
const DEMO_PASSWORD = 'demo1234';

const isManager = () => ['admin', 'manager'].includes(State.user?.role);
const isAdmin = () => State.user?.role === 'admin';
const canCreate = () => ['admin', 'manager', 'creator'].includes(State.user?.role);
const canSeeAccounts = () => ['admin', 'manager', 'creator'].includes(State.user?.role);

/* ------------------------------------------------------------------ boot -- */
async function boot() {
  if (!API.token) return renderAuth();
  try {
    const me = await API.get('/auth/me');
    State.user = me;
    await loadWorkspace();
    State.user = DB.meta.me || me;
    renderShell();
    Stream.start();
    await syncClock();

    const fromHash = location.hash.replace('#/', '');
    navigate(fromHash || (isFirstRun() ? 'accounts' : 'analytics'));
  } catch (err) {
    API.clearSession();
    renderAuth(err.status === 401 ? '' : err.message);
  }
}

/* ------------------------------------------------------------------ auth -- */
function renderAuth(error = '') {
  document.getElementById('app').innerHTML = `
  <div class="auth">
    <aside class="auth-side">
      <div class="brand">${brandMark(30)}<span class="name">pravah</span></div>
      <div class="pitch">
        <h1>One flow from idea to live post.</h1>
        <p>Write once, get it approved, schedule it to the minute, and publish to
           Telegram and LinkedIn — with the permalink to prove it.</p>
        <div class="flow">
          ${['Write and preview for every platform',
             'Approve without an email thread',
             'Schedule to the minute — the publisher does the rest',
             'Measure what actually went out']
            .map((t, i) => `<div class="step"><span class="n">${i + 1}</span><span class="t">${t}</span></div>`).join('')}
        </div>
      </div>
      <div class="foot">Pravah · a social operations workspace</div>
    </aside>
    <main class="auth-main"><div class="auth-card" id="auth-card"></div></main>
  </div>`;
  renderAuthStep(error);
}

function renderAuthStep(error = '', step = 'password', email = '', otp = '') {
  const card = $('#auth-card');
  if (!card) return;

  if (step === 'otp') {
    card.innerHTML = `
      <h2>Enter your code</h2>
      <p class="sub">We sent a 6-digit code to <b>${esc(email)}</b>.</p>
      ${otp ? `<div class="dev-otp">${ic('info', 15)}<div><b>Demo mode</b> — your code is
        <span class="mono" style="font-weight:700;letter-spacing:.08em">${esc(otp)}</span></div></div>` : ''}
      <div class="otp-boxes" id="otp-boxes">
        ${Array.from({ length: 6 }, (_, i) => `<input inputmode="numeric" maxlength="1" data-i="${i}" value="${esc((otp || '')[i] || '')}">`).join('')}
      </div>
      ${error ? `<div class="notice warn mb-2">${ic('alert', 15)}<div>${esc(error)}</div></div>` : ''}
      <button class="btn primary lg block" id="verify-btn">Verify and continue</button>
      <p class="muted mt-2" style="font-size:12.5px;text-align:center">
        <button class="btn-link" id="back-btn">Use a different account</button></p>`;

    const boxes = $$('#otp-boxes input');
    boxes.forEach((box) => {
      box.addEventListener('input', () => {
        box.value = box.value.replace(/\D/g, '').slice(0, 1);
        if (box.value && box.dataset.i < 5) boxes[Number(box.dataset.i) + 1].focus();
      });
      box.addEventListener('keydown', (e) => {
        if (e.key === 'Backspace' && !box.value && box.dataset.i > 0) boxes[Number(box.dataset.i) - 1].focus();
      });
    });
    (otp ? boxes[5] : boxes[0]).focus();

    const submit = () => verifyOtp(email, boxes.map((b) => b.value).join(''));
    $('#verify-btn').onclick = submit;
    boxes[5].addEventListener('keydown', (e) => { if (e.key === 'Enter') submit(); });
    $('#back-btn').onclick = () => renderAuthStep('', 'password', email);
    return;
  }

  card.innerHTML = `
    <h2>Sign in</h2>
    <p class="sub">Use a demo role to explore the workspace.</p>
    <div class="role-pick">
      ${Object.entries(DEMO).map(([mail, d]) => `
        <button data-email="${mail}">
          <span class="r">${esc(d.role)}</span>
          <span class="e">${esc(mail.split('@')[0])}</span>
        </button>`).join('')}
    </div>
    <form id="login-form" class="form-stack">
      <div class="field"><label for="email">Email</label>
        <input class="input" id="email" type="email" value="${esc(email || 'arijit.sarkar@merulabs.in')}" required></div>
      <div class="field"><label for="password">Password</label>
        <input class="input" id="password" type="password" value="${DEMO_PASSWORD}" required></div>
      ${error ? `<div class="notice warn">${ic('alert', 15)}<div>${esc(error)}</div></div>` : ''}
      <button class="btn primary lg block" type="submit">Continue</button>
    </form>
    <p class="faint mt-3" style="font-size:11.5px;text-align:center">
      Demo password <span class="kbd">demo1234</span> · the two-factor code appears on the next screen</p>`;

  $$('.role-pick button').forEach((b) => {
    b.onclick = () => { $('#email').value = b.dataset.email; $('#password').value = DEMO_PASSWORD; $('#password').focus(); };
  });
  $('#login-form').onsubmit = async (e) => {
    e.preventDefault();
    const emailValue = $('#email').value.trim();
    try {
      const res = await API.post('/auth/login', { email: emailValue, password: $('#password').value });
      renderAuthStep('', 'otp', emailValue, res.dev_otp || '');
    } catch (err) {
      renderAuthStep(err.message, 'password', emailValue);
    }
  };
}

async function verifyOtp(email, otp) {
  try {
    const res = await API.post('/auth/verify-otp', { email, otp });
    API.saveSession(res.access_token, res.user);
    State.user = res.user;
    await loadWorkspace();
    State.user = DB.meta.me || res.user;
    renderShell();
    Stream.start();
    await syncClock();
    navigate(isFirstRun() ? 'accounts' : 'analytics');
    toast(`Signed in as ${State.user.full_name}`, 'ok');
  } catch (err) {
    renderAuthStep(err.message, 'otp', email);
  }
}

async function signOut() {
  try { await API.post('/auth/logout'); } catch (e) { /* session may be gone */ }
  API.clearSession();
  Stream.stop();
  State.user = null;
  renderAuth();
}

/* ----------------------------------------------------------------- shell -- */
const NAV = [
  { id: 'analytics', label: 'Analytics', roles: ['admin', 'manager', 'creator', 'analyst'] },
  { id: 'accounts', label: 'Accounts', roles: ['admin', 'manager', 'creator'] },
  { id: 'flow', label: 'Content Flow', roles: ['admin', 'manager', 'creator'] },
  { id: 'about', label: 'About', roles: ['admin', 'manager', 'creator', 'analyst'] },
];

function visibleNav() {
  return NAV.filter((n) => n.roles.includes(State.user?.role));
}

function renderShell() {
  document.getElementById('app').innerHTML = `
    <header class="topnav">
      <div class="brand">${brandMark(30)}
        <div><div class="name">pravah</div><div class="tag">social operations</div></div>
      </div>
      <div class="spacer"></div>
      <nav class="navlinks" id="navlinks"></nav>
      <div class="nav-sep"></div>
      <button class="icon-btn" id="bell" title="Notifications">${ic('bell', 18)}
        <span class="badge-dot" id="bell-dot" style="display:none"></span></button>
      <button class="who-btn" id="who"></button>
      <button class="icon-btn" id="logout" title="Sign out">${ic('logout', 18)}</button>
    </header>
    <main id="view"></main>`;

  renderNav();
  renderWho();
  $('#bell').onclick = showNotifications;
  $('#logout').onclick = () => confirmDialog({
    title: 'Sign out?', message: 'You will return to the sign-in screen.',
    confirmLabel: 'Sign out', onConfirm: signOut,
  });
  window.addEventListener('hashchange', () => {
    const r = location.hash.replace('#/', '');
    if (r && r !== State.route) navigate(r, {}, true);
  });
}

function renderNav() {
  const nav = $('#navlinks');
  if (!nav) return;
  const unread = DB.notifications.filter((n) => !n.read).length;
  nav.innerHTML = visibleNav().map((n) => `
    <button class="navlink ${State.route === n.id ? 'active' : ''}" data-route="${n.id}">
      ${n.label}
    </button>`).join('');
  $$('.navlink').forEach((b) => { b.onclick = () => navigate(b.dataset.route); });
}

function renderWho() {
  const who = $('#who');
  if (!who) return;
  const u = State.user || {};
  who.innerHTML = `<span class="avatar">${esc(initials(u.full_name))}</span>
    <div><div class="nm">${esc((u.full_name || '').split(' ')[0])}</div>
    <div class="rl">${esc(u.role_label || u.role || '')}</div></div>
    ${ic('chevronDown', 14)}`;
  who.onclick = showUserMenu;
}

function showUserMenu() {
  const u = State.user || {};
  openModal(modalShell({
    title: u.full_name || 'Account',
    body: `<div class="col" style="gap:12px">
      <div class="row" style="gap:10px">${avatarFor(u.full_name, 'lg')}
        <div><div style="font-size:13.5px;font-weight:600">${esc(u.email || '')}</div>
        <div class="faint" style="font-size:12px">${esc(u.role_label || u.role || '')} · ${esc(u.code || '')}</div></div></div>
      <div class="divider"></div>
      <button class="btn block" onclick="closeModal();showNotifications()">${ic('bell', 15)} Notifications</button>
      ${isAdmin() ? `<button class="btn block" onclick="closeModal();showTeam()">${ic('users', 15)} Team &amp; audit trail</button>` : ''}
      <button class="btn block" onclick="closeModal();showHelp()">${ic('info', 15)} How publishing works</button>
      <div class="divider"></div>
      <button class="btn danger block" onclick="closeModal();signOut()">${ic('logout', 15)} Sign out</button>
    </div>`,
  }));
}

/* ---------------------------------------------------------------- router -- */
/**
 * A creator with nothing published yet should land on Accounts, because the
 * first real task is connecting a platform. Once they have published anything
 * (or visited Content Flow), the workspace opens on Analytics like normal.
 */
function isFirstRun() {
  if (!canSeeAccounts()) return false;
  if ((DB.published.live_count || 0) > 0) return false;
  return localStorage.getItem('pravah_onboarded') !== '1';
}

function navigate(route, opts = {}, fromHash = false) {
  if (!visibleNav().some((n) => n.id === route)) route = 'analytics';
  if (route === 'flow') localStorage.setItem('pravah_onboarded', '1');
  State.route = route;
  if (!fromHash) location.hash = '#/' + route;
  renderNav();
  render();
}

const VIEWS = {
  analytics: viewAnalytics,
  accounts: viewAccounts,
  flow: viewFlow,
  about: viewAbout,
};

function render() {
  const view = $('#view');
  if (!view) return;
  const fn = VIEWS[State.route] || viewAnalytics;
  view.innerHTML = fn();
  (afterRender[State.route] || (() => {}))();
  updateBell();
}

const afterRender = {};

async function reload() {
  await loadWorkspace();
  State.user = DB.meta.me || State.user;
  render();
}

async function act(fn, okMsg = '') {
  try {
    const res = await fn();
    if (okMsg) toast(okMsg, 'ok');
    await reload();
    return res;
  } catch (err) {
    toast(err.message, 'err', 'Could not complete');
    return null;
  }
}

/* ============================================================ 1 · ANALYTICS */

function viewAnalytics() {
  const s = DB.analytics.summary || {};
  const d = DB.analytics.deltas || {};
  const series = DB.analytics.series || {};
  const counts = DB.dashboard.counts || {};
  const engagements = (s.likes || 0) + (s.comments || 0) + (s.shares || 0);
  const noPublishes = (s.published_all_time || 0) === 0;
  const noMetrics = (s.measured || 0) === 0;
  const range = State.anaRange;

  const labels = (series.labels || []).map((l) => String(l).slice(5));
  const hasSeries = (series.impressions || []).some((v) => v > 0);
  const chart = hasSeries
    ? lineChart(labels, [
        { id: 'imp', data: series.impressions, color: '#1D4ED8' },
        { id: 'reach', data: series.reach, color: '#0E7490', fill: false },
      ])
    : lineChart(labels, [{ id: 'pub', data: series.published || [], color: '#1D4ED8' }]);

  const delta = (v, suffix = '% vs previous period') => {
    if (!v) return '<span class="faint">no change</span>';
    const up = v > 0;
    return `<span class="${up ? 'up' : 'down'}">${up ? '↑' : '↓'} ${Math.abs(v)}%</span>
      <span class="faint">${suffix}</span>`;
  };

  const platformRows = (DB.analytics.byPlatform || []);
  const platformTotal = platformRows.reduce((sum, p) => sum + (p.impressions || 0), 0);

  return `
  <div class="page">
    <div class="page-head">
      <div>
        <h1>Analytics</h1>
        <p class="sub">Only what Pravah can verify: the posts it published and the numbers the platforms returned.</p>
      </div>
      <div class="right">
        <div class="tabs" id="ana-tabs">
          ${['7d', '14d', '30d'].map((r) => `<button data-range="${r}" class="${range === r ? 'on' : ''}">${r}</button>`).join('')}
        </div>
        ${isManager() ? `<button class="btn" onclick="refreshMetrics()">${ic('refresh', 15)} Refresh metrics</button>` : ''}
        <button class="btn" onclick="exportReport('CSV')">${ic('download', 15)} Export CSV</button>
      </div>
    </div>

    ${noPublishes ? `<div class="notice info mb-3">${ic('info', 15)}
      <div><b>Nothing published yet.</b> Pravah records real numbers only — publish a post and this page
      starts filling with data from the platform.</div></div>`
    : noMetrics ? `<div class="notice mb-3">${ic('info', 15)}
      <div><b>${s.published || 0} post${s.published === 1 ? '' : 's'} published in this period.</b>
      Post-level metrics have not been read back yet — use <b>Refresh metrics</b>, or note that LinkedIn
      does not expose metrics for member posts.</div></div>` : ''}

    <div class="grid g-5">
      ${statTile('Views', (s.impressions || 0) ? compact(s.impressions) : '—', delta(d.impressions), 'eye')}
      ${statTile('Reach', (s.reach || 0) ? compact(s.reach) : '—', delta(d.reach), 'users')}
      ${statTile('Engagements', engagements ? compact(engagements) : '—',
                 engagements ? `${num(s.likes || 0)} likes · ${num(s.comments || 0)} comments · ${num(s.shares || 0)} shares`
                             : 'likes, comments, shares', 'activity')}
      ${statTile('Followers', (s.followers || 0) ? compact(s.followers) : '—',
                 'reported by the platforms', 'sparkle')}
      ${statTile('Published', num(s.published || 0),
                 `${s.live || 0} live · ${s.sandbox || 0} sandbox`, 'checkCircle')}
    </div>

    <div class="split mt-4">
      <div class="card">
        <div class="card-head">
          <h2>${hasSeries ? 'Performance over time' : 'Publishing activity'}</h2>
          <div class="right chart-legend">
            ${hasSeries
              ? `<span class="k"><span class="sw" style="background:#1D4ED8"></span>Views</span>
                 <span class="k"><span class="sw" style="background:#0E7490"></span>Reach</span>`
              : `<span class="k"><span class="sw" style="background:#1D4ED8"></span>Posts published per day</span>`}
          </div>
        </div>
        <div class="card-body"><div class="chart-wrap">${noPublishes
          ? emptyState('chart', 'Nothing to measure yet', 'Publish a post and its numbers appear here.')
          : chart}</div></div>
      </div>

      <div class="col" style="gap:16px">
        <div class="card">
          <div class="card-head"><h2>By platform</h2>
            <div class="right faint" style="font-size:12px">${platformTotal ? 'views' : 'posts'}</div></div>
          <div class="card-body">
            ${platformRows.length
              ? barList(platformRows.map((p) => ({
                  label: p.platform,
                  value: platformTotal ? p.impressions : p.published,
                  color: platInfo(p.platform).color })))
              : `<p class="faint" style="font-size:12.5px">No posts published yet.</p>`}
          </div>
        </div>
        <div class="card">
          <div class="card-head"><h2>Engagement mix</h2></div>
          <div class="card-body">
            ${engagements ? barList([
              { label: 'Likes', value: s.likes || 0, color: '#1D4ED8' },
              { label: 'Shares', value: s.shares || 0, color: '#0E7490' },
              { label: 'Comments', value: s.comments || 0, color: '#7C3AED' },
            ]) : `<p class="faint" style="font-size:12.5px">No engagement recorded yet.</p>`}
          </div>
        </div>
      </div>
    </div>

    <div class="card mt-4">
      <div class="card-head"><h2>Published posts</h2>
        <div class="right faint" style="font-size:12px">newest first</div></div>
      <table class="table">
        <thead><tr><th>Post</th><th>Platform</th><th class="num">Views</th><th class="num">Likes</th>
          <th class="num">Engagement</th><th></th></tr></thead>
        <tbody>${(DB.analytics.topPosts || []).map((p) => `<tr>
          <td><span style="font-weight:550">${esc(p.title)}</span>
            <div class="faint mono" style="font-size:11px">${esc(p.code || '')} ·
              ${esc(p.published_at || '')}</div></td>
          <td>${platRow(p.platforms && p.platforms.length ? p.platforms : [p.platform])}</td>
          <td class="num">${p.measured ? num(p.impressions) : '<span class="faint">—</span>'}</td>
          <td class="num">${p.measured ? num(p.likes) : '<span class="faint">—</span>'}</td>
          <td class="num">${p.measured ? p.engagement + '%' : '<span class="faint">—</span>'}</td>
          <td class="num">${p.permalink
            ? `<a class="btn-link" href="${esc(p.permalink)}" target="_blank" rel="noopener">Open ${ic('external', 12)}</a>`
            : `<span class="chip ${p.sandbox ? 'sandbox' : 'grey'}">${p.sandbox ? 'Sandbox' : 'No link'}</span>`}</td>
        </tr>`).join('') || `<tr><td colspan="6" class="faint">No posts published yet</td></tr>`}</tbody>
      </table>
    </div>

    <div class="split mt-4">
      <div class="card">
        <div class="card-head"><h2>Engagements</h2>
          <div class="right"><span class="chip amber">${DB.engagement.filter((e) => e.status === 'Unresolved').length} open</span></div></div>
        ${DB.engagement.length ? DB.engagement.slice(0, 6).map((e) => engagementRow(e)).join('')
          : emptyState('inbox', 'No conversations yet', 'Comments and mentions arrive here once a post is live.')}
      </div>
      <div class="card">
        <div class="card-head"><h2>Recently published</h2>
          <div class="right"><button class="btn-link" onclick="navigate('flow')">Flow ${ic('arrowRight', 12)}</button></div></div>
        ${DB.published.items.length ? DB.published.items.slice(0, 4).map((p) => publishedRow(p)).join('')
          : emptyState('send', 'Nothing published', 'Your published posts, with their real links, land here.')}
      </div>
    </div>
  </div>`;
}

async function refreshMetrics() {
  await act(async () => {
    const res = await API.post('/analytics/refresh');
    const note = res.notes && res.notes.length ? res.notes[0] : '';
    toast(`${res.updated} post${res.updated === 1 ? '' : 's'} updated`
      + (res.skipped ? ` · ${res.skipped} without platform metrics` : '')
      + (note ? ` — ${note}` : ''), res.updated ? 'ok' : 'info', 'Metrics refresh');
    return res;
  });
}

afterRender.analytics = () => {
  $$('#ana-tabs button').forEach((b) => {
    b.onclick = async () => {
      State.anaRange = b.dataset.range;
      await _loadAnalytics();
      render();
    };
  });
};

function statTile(label, value, detail, icon) {
  return `<div class="stat">
    <div class="k">${ic(icon, 13)} ${esc(label)}</div>
    <div class="v">${esc(value)}</div>
    <div class="d truncate">${detail}</div>
  </div>`;
}

function engagementRow(e) {
  return `<div class="post-card" style="padding:14px 20px">
    ${plat(e.platform, 'lg')}
    <div style="min-width:0">
      <div class="row" style="gap:8px">
        <span style="font-size:13px;font-weight:600">${esc(e.author)}</span>
        <span class="chip grey">${esc(e.type)}</span>
        <span class="chip ${e.status === 'Unresolved' ? 'amber' : e.status === 'Flagged' ? 'red' : 'green'}">${esc(e.status)}</span>
        <span class="faint" style="font-size:11.5px;margin-left:auto">${esc(e.at)}</span>
      </div>
      <p style="font-size:13px;color:var(--ink-2);margin-top:6px">${esc(e.text)}</p>
      ${e.status === 'Unresolved' ? `<div class="row mt-2" style="gap:8px">
        <input class="input" id="rp-${e.id}" placeholder="Write a reply…" style="max-width:360px;height:34px">
        <button class="btn sm primary" onclick="replyEngagement(${e.id})">${ic('send', 13)} Reply</button>
      </div>` : `<div class="notice ok mt-2" style="padding:8px 11px">${ic('check', 13)}
        <div><b>Replied</b> · ${esc((e.thread || []).filter((m) => m.me).map((m) => m.text).join(' '))}</div></div>`}
    </div>
  </div>`;
}

function publishedRow(p) {
  return `<div class="post-card" style="padding:14px 20px">
    ${plat(p.provider || 'LinkedIn', 'lg')}
    <div style="min-width:0">
      <div class="row" style="gap:8px">
        <span style="font-size:13px;font-weight:600">${esc(p.title || 'Untitled')}</span>
        <span class="chip ${p.sandbox ? 'sandbox' : 'live'}">${p.sandbox ? 'Sandbox' : 'Live'}</span>
        <span class="faint" style="font-size:11.5px;margin-left:auto">${esc(timeAgo(p.published_at || p.publish_datetime))}</span>
      </div>
      ${p.permalink ? `<a class="link" href="${esc(p.permalink)}" target="_blank" rel="noopener">
        ${ic('external', 12)} View on ${esc(p.provider || 'platform')}</a>` : ''}
    </div>
  </div>`;
}

async function replyEngagement(id) {
  const text = ($('#rp-' + id) || {}).value || '';
  if (!text.trim()) return toast('Write a reply first', 'err');
  await act(() => API.post(`/engagement/${id}/reply`, { text }), 'Reply sent');
}

async function exportReport() {
  const today = new Date();
  const from = new Date(today.getTime() - 30 * 86400000);
  const iso = (d) => d.toISOString().slice(0, 10);
  try {
    const res = await API.call('/reports/export', {
      method: 'POST', raw: true,
      body: { report_type: 'performance', scope: 'All accounts',
              date_from: iso(from), date_to: iso(today), export_format: 'CSV' },
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `pravah_performance_${iso(today)}.csv`; a.click();
    URL.revokeObjectURL(url);
    toast('CSV downloaded', 'ok');
  } catch (err) {
    toast(err.message, 'err', 'Export failed');
  }
}

/* ============================================================= 2 · ACCOUNTS */

function viewAccounts() {
  const providers = DB.providers || [];
  const setup = DB.setup || { items: [] };
  const live = DB.accounts.filter((a) => !a.sandbox && a.connection_status === 'Connected');
  const configured = providers.filter((p) => p.configured);
  const firstRun = live.length === 0;

  return `
  <div class="page">
    <div class="page-head">
      <div>
        <h1>${firstRun ? 'Connect your first account' : 'Accounts'}</h1>
        <p class="sub">${firstRun
          ? 'Three short steps. You stay on this page the whole time — nothing to install, no files to edit.'
          : 'The platforms Pravah posts to, and how each one is connected.'}</p>
      </div>
      <div class="right">
        <span class="chip ${live.length ? 'live' : 'sandbox'}">${live.length} connected</span>
      </div>
    </div>

    ${firstRun ? `<div class="card mb-3">
      <div class="card-body" style="padding:22px 24px">
        <div class="row" style="gap:22px;align-items:flex-start;flex-wrap:wrap">
          <div style="flex:1;min-width:260px">
            <div class="eyebrow">Getting started</div>
            <h2 class="mt-1" style="font-size:18px">Let's connect one platform</h2>
            <p class="muted mt-1" style="font-size:13.5px;line-height:1.7">
              Pravah posts on your behalf, so each platform has to give permission once.
              We will walk you through it — most people finish in five minutes.</p>
            <div class="row wrap mt-3" style="gap:8px">
              ${providers.map((p, i) => `<button class="btn ${i === 0 ? 'primary' : ''}"
                data-setup="${esc(p.platform)}"
                onclick="setupModal('${p.platform}')">${plat(p.platform)} ${esc(p.platform)}</button>`).join('')}
            </div>
            <p class="faint mt-2" style="font-size:12px">Telegram takes about two minutes if you want a second channel.</p>
          </div>
          <div style="flex:1;min-width:250px;background:var(--surface-2);border:1px solid var(--line);
                      border-radius:12px;padding:16px 18px">
            <div class="eyebrow">What you need</div>
            <p class="muted mt-1" style="font-size:13px;line-height:1.65">
              An account on whichever platform you pick — that's it. No developer tools, no terminal,
              no files.</p>
            <p class="muted mt-2" style="font-size:13px;line-height:1.65">
              Pravah walks you through the two values it needs and remembers them for you.</p>
          </div>
        </div>
      </div>
    </div>` : ''}

    <div class="split">
      <div class="grid g-2">
        ${providers.map((p) => accountCard(p)).join('')}
      </div>

      <div class="col" style="gap:16px">
        <div class="card">
          <div class="card-head"><h2>Progress</h2></div>
          <div class="card-body">
            <div class="checklist">
              ${checkItem(1, configured.length > 0, 'App keys added',
                configured.length ? configured.map((p) => p.platform).join(', ') : 'Click Set up on a platform')}
              ${checkItem(2, live.length > 0, 'Platform signed in',
                live.length ? live.map((a) => a.platform).join(', ') : 'Not yet')}
              ${checkItem(3, DB.posts.length > 0, 'First post created',
                DB.posts.length ? `${DB.posts.length} in the workspace` : 'Write one in Content Flow')}
              ${checkItem(4, (DB.published.live_count || 0) > 0, 'First post published',
                (DB.published.live_count || 0) > 0 ? 'Publishing for real' : 'Schedule one and watch it go live')}
            </div>
            <button class="btn primary block mt-3" onclick="navigate('flow')">
              ${ic('pen', 15)} Go to Content Flow</button>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><h2>Is it safe?</h2></div>
          <div class="card-body col" style="gap:11px;font-size:12.8px;color:var(--muted);line-height:1.6">
            <p><b style="color:var(--ink)">Pravah never sees your password.</b> You sign in on the
              platform's own screen and it hands back a key.</p>
            <p><b style="color:var(--ink)">Keys are encrypted</b> before they are stored, and never
              shown again on screen.</p>
            <p><b style="color:var(--ink)">You can revoke access</b> at any time with Disconnect, or
              from the platform's own security settings.</p>
          </div>
        </div>
      </div>
    </div>
  </div>`;
}

function checkItem(n, done, title, sub) {
  const cls = done ? 'done' : (n === 1 ? 'active' : '');
  return `<div class="item ${cls}">
    <span class="num">${done ? ic('check', 13) : n}</span>
    <div><div class="t">${esc(title)}</div><div class="s">${esc(sub)}</div></div>
  </div>`;
}

function accountCard(p) {
  const account = DB.accounts.find((a) => a.platform === p.platform);
  const connected = account && account.connection_status === 'Connected';
  const live = account && !account.sandbox;
  const status = live ? 'Live' : connected ? 'Sandbox' : p.configured ? 'Ready' : 'Not set up';

  return `<div class="acct">
    <div class="top">${plat(p.platform, 'xl')}
      <div style="flex:1"><div class="nm">${esc(p.platform)}</div>
        <div class="hd">${connected ? esc(account.handle) : (p.configured ? 'Ready to connect' : 'Two values to add')}</div></div>
      <span class="chip ${live ? 'live' : connected ? 'sandbox' : p.configured ? 'blue' : 'grey'}">${status}</span>
    </div>
    <div class="body">
      ${connected && account.followers
        ? `<div class="kv"><span>Followers</span><span>${compact(account.followers)}</span></div>` : ''}
      ${live ? `<div class="kv"><span>Last checked</span><span>${esc(account.last_checked_at || 'never')}</span></div>` : ''}
      <p style="font-size:12.5px;color:var(--muted);line-height:1.55;margin:0">${
        live ? 'Connected and ready to publish.'
        : p.configured ? 'Keys saved — one click to sign in.'
        : 'Not connected yet.'}</p>
    </div>
    <div class="actions">
      ${live
        ? `<button class="btn sm" onclick="testAccount(${account.id})">${ic('activity', 13)} Test</button>
           <button class="btn sm danger" onclick="disconnectAccount(${account.id})">Disconnect</button>`
        : p.configured
          ? `<button class="btn sm primary" onclick="connectOAuth('${p.platform}')">${ic('plug', 13)} Connect ${esc(p.platform)}</button>
             <button class="btn sm" onclick="setupModal('${p.platform}')">${ic('settings', 13)} Keys</button>`
          : `<button class="btn sm primary" onclick="setupModal('${p.platform}')">${ic('settings', 13)} Set up ${esc(p.platform)}</button>`}
    </div>
  </div>`;
}

function connectOAuth(platform) {
  const provider = (DB.providers || []).find((p) => p.platform === platform);
  if (provider && !provider.configured) return setupModal(platform);
  // Must be absolute when the interface is hosted apart from the API, otherwise
  // the popup opens on the frontend origin and 404s.
  const url = `${API.base}/accounts/oauth/${platform.toLowerCase()}/start?token=${encodeURIComponent(API.token)}`;
  const win = window.open(url, 'pravah_oauth', 'width=620,height=760,menubar=no,toolbar=no');
  if (!win) toast('Your browser blocked the popup — allow popups for this site', 'err');
  else toast(`Finish the ${platform} sign-in in the popup window`, 'info');
}

window.addEventListener('message', async (event) => {
  const data = event.data || {};
  if (data.type !== 'pravah-oauth') return;
  if (data.status === 'connected') {
    toast(data.message || 'Account connected', 'ok', `${data.platform} connected`);
    await reload();
  } else {
    toast(data.message || 'Connection failed', 'err', `${data.platform} not connected`);
  }
});

/**
 * The one place a non-technical user has to go.
 * Telegram finishes here in two fields; LinkedIn adds a sign-in window.
 */
function setupModal(platform) {
  const info = (DB.setup?.items || []).find((i) => i.platform === platform) || {};
  const base = DB.setup?.public_base_url || DB.integrations?.public_base_url || 'http://127.0.0.1:8000';
  const callback = `${base}/api/accounts/oauth/${platform.toLowerCase()}/callback`;
  const idLabel = info.id_label || 'App ID';
  const secretLabel = info.secret_label || 'App secret';
  const consoleUrl = info.console || '';
  const consoleName = info.console_name || 'the developer console';
  const permissions = info.permissions || '';
  const redirectHint = info.redirect_hint || 'the redirect URL settings';
  const note = info.note || '';
  const minutes = info.minutes || '';
  const isTelegram = platform === 'Telegram';
  const already = info.configured;

  const stepNum = (n, done) => `<span class="num" style="width:26px;height:26px;border-radius:50%;
    background:${done ? 'var(--green-soft)' : 'var(--accent)'};color:${done ? 'var(--green-ink)' : '#fff'};
    display:grid;place-items:center;font-size:12px;font-weight:700;flex:none">${n}</span>`;

  const telegramBody = `
    <div class="col" style="gap:20px">
      <div class="row" style="gap:14px;align-items:flex-start">
        ${stepNum(1)}
        <div style="flex:1">
          <div style="font-size:14px;font-weight:600">Create a bot in Telegram</div>
          <p class="muted" style="font-size:12.8px;line-height:1.6;margin-top:3px">
            Open <b>@BotFather</b>, send <span class="kbd">/newbot</span>, give it any name, and it replies
            with a token. That is the whole setup — no approval, no waiting.</p>
          <button class="btn sm mt-2" onclick="window.open('https://t.me/BotFather','_blank','noopener')">
            ${ic('external', 13)} Open @BotFather</button>
        </div>
      </div>

      <div class="row" style="gap:14px;align-items:flex-start">
        ${stepNum(2)}
        <div style="flex:1">
          <div style="font-size:14px;font-weight:600">Add the bot to your channel</div>
          <p class="muted" style="font-size:12.8px;line-height:1.6;margin-top:3px">
            Channel → Administrators → Add Admin → pick your bot → allow <b>Post messages</b>.
            Without this the bot can read the channel but not post to it.</p>
        </div>
      </div>

      <div class="row" style="gap:14px;align-items:flex-start">
        ${stepNum(3)}
        <div style="flex:1">
          <div style="font-size:14px;font-weight:600">Paste both values here</div>
          <div class="form-stack mt-2">
            <div class="field"><label>${esc(idLabel)}</label>
              <input class="input" id="su-id" placeholder="@yourchannel" autocomplete="off">
              <span class="hint">${esc(info.id_hint || '')}</span></div>
            <div class="field"><label>${esc(secretLabel)}</label>
              <input class="input" id="su-secret" placeholder="7788991234:AAH…" autocomplete="off">
              <span class="hint">${esc(info.secret_hint || '')}</span></div>
          </div>
        </div>
      </div>
    </div>`;

  const linkedinBody = `
    <div class="col" style="gap:20px">
      <div class="row" style="gap:14px;align-items:flex-start">
        ${stepNum(1)}
        <div style="flex:1">
          <div style="font-size:14px;font-weight:600">Open ${esc(consoleName)}</div>
          <p class="muted" style="font-size:12.8px;line-height:1.6;margin-top:3px">
            Create an app — free, about ${esc(minutes || 'three minutes')}. Name it anything, for example “Pravah”.</p>
          ${permissions ? `<p class="muted" style="font-size:12.8px;line-height:1.6;margin-top:4px">
            When asked for permissions, enable: <b>${esc(permissions)}</b>.</p>` : ''}
          ${note ? `<div class="notice mt-2" style="padding:9px 11px">${ic('info', 14)}
            <div style="font-size:12.2px">${esc(note)}</div></div>` : ''}
          <button class="btn sm mt-2" onclick="window.open('${esc(consoleUrl)}','_blank','noopener')">
            ${ic('external', 13)} Open ${esc(consoleName)}</button>
        </div>
      </div>

      <div class="row" style="gap:14px;align-items:flex-start">
        ${stepNum(2)}
        <div style="flex:1">
          <div style="font-size:14px;font-weight:600">Copy the two values here</div>
          <p class="muted" style="font-size:12.8px;line-height:1.6;margin-top:3px">
            Both are on the app's <b>Auth</b> tab.</p>
          <div class="form-stack mt-2">
            <div class="field"><label>${esc(idLabel)}</label>
              <input class="input" id="su-id" placeholder="Paste it here" autocomplete="off"></div>
            <div class="field"><label>${esc(secretLabel)}</label>
              <input class="input" id="su-secret" type="password" placeholder="Paste it here" autocomplete="off"></div>
          </div>
        </div>
      </div>

      <div class="row" style="gap:14px;align-items:flex-start">
        ${stepNum(3)}
        <div style="flex:1">
          <div style="font-size:14px;font-weight:600">Paste this address back into the app</div>
          <p class="muted" style="font-size:12.8px;line-height:1.6;margin-top:3px">
            LinkedIn needs to know where to send you back after you sign in. Paste it into
            <b>${esc(redirectHint)}</b>:</p>
          <div class="row mt-2" style="gap:8px">
            <input class="input mono" value="${esc(callback)}" readonly style="font-size:11.5px">
            <button class="btn sm" onclick="copyText('${esc(callback)}')">${ic('copy', 13)} Copy</button>
          </div>
        </div>
      </div>
    </div>`;

  openModal(modalShell({
    title: `Set up ${platform}`,
    wide: true,
    body: `${already ? `<div class="notice ok mb-3">${ic('checkCircle', 15)}
        <div>${esc(platform)} is already set up. Saving again replaces what is there.</div></div>` : ''}
      ${isTelegram ? telegramBody : linkedinBody}`,
    footer: `<button class="btn" onclick="closeModal()">Later</button>
      <button class="btn primary" id="su-save">${ic('check', 15)}
        ${isTelegram ? 'Save and connect' : 'Save and sign in'}</button>`,
  }), true);

  $('#su-save').onclick = async () => {
    const clientId = ($('#su-id') || {}).value?.trim() || '';
    const clientSecret = ($('#su-secret') || {}).value?.trim() || '';
    if (!clientId || !clientSecret) {
      return toast(`Fill in both the ${idLabel.toLowerCase()} and the ${secretLabel.toLowerCase()}`, 'err');
    }
    try {
      const res = await API.post(`/setup/${platform.toLowerCase()}`,
        { client_id: clientId, client_secret: clientSecret });
      closeModal();
      toast(res.message, 'ok', `${platform} connected`);
      await reload();
      if (!res.connected) connectOAuth(platform);
    } catch (err) {
      toast(err.message, 'err', 'Could not save');
    }
  };
}

function copyText(text) {
  navigator.clipboard.writeText(text)
    .then(() => toast('Copied', 'ok'))
    .catch(() => toast('Select the field and copy it manually', 'info'));
}

async function testAccount(id) {
  await act(async () => {
    const res = await API.post(`/accounts/${id}/test`);
    if (res.ok) toast(res.detail, 'ok', 'Connection healthy');
    else toast(`${res.detail}${res.hint ? ' — ' + res.hint : ''}`, 'err', 'Connection problem');
    return res;
  });
}

function disconnectAccount(id) {
  const account = findAccount(id);
  confirmDialog({
    title: 'Disconnect this account?',
    message: `${account ? account.platform : 'This account'} will stop publishing and its token will be removed.`,
    confirmLabel: 'Disconnect', danger: true,
    onConfirm: () => act(() => API.post(`/accounts/${id}/disconnect`), 'Account disconnected'),
  });
}

/* ======================================================== 3 · CONTENT FLOW */

function viewFlow() {
  const tab = State.flowTab;
  const queue = [...DB.schedules].sort((a, b) => a.publish_datetime.localeCompare(b.publish_datetime));
  const upcoming = queue.filter((s) => ['Scheduled', 'Retrying', 'Publishing'].includes(s.status));
  const history = queue.filter((s) => !['Scheduled', 'Retrying', 'Publishing'].includes(s.status));
  const ready = DB.posts.filter((p) => p.status === 'Approved');
  const pending = DB.approvals.filter((a) => a.state === 'pending');

  return `
  <div class="page">
    <div class="page-head">
      <div>
        <h1>Content Flow</h1>
        <p class="sub">Everything from first draft to a post that is live — calendar, approvals and exact publish time.</p>
      </div>
      <div class="right">
        <div class="tabs" id="flow-tabs">
          <button data-tab="queue" class="${tab === 'queue' ? 'on' : ''}">Queue ${upcoming.length ? `(${upcoming.length})` : ''}</button>
          <button data-tab="calendar" class="${tab === 'calendar' ? 'on' : ''}">Calendar</button>
          <button data-tab="approvals" class="${tab === 'approvals' ? 'on' : ''}">Approvals ${pending.length ? `(${pending.length})` : ''}</button>
        </div>
        ${canCreate() ? `<button class="btn primary" onclick="openComposer()">${ic('plus', 15)} New post</button>` : ''}
      </div>
    </div>
    ${tab === 'queue' ? flowQueue(upcoming, history, ready)
      : tab === 'calendar' ? calendarView()
      : flowApprovals(pending)}
  </div>`;
}

afterRender.flow = () => {
  $$('#flow-tabs button').forEach((b) => {
    b.onclick = () => { State.flowTab = b.dataset.tab; render(); };
  });
  tickCountdowns();
};

function flowQueue(upcoming, history, ready) {
  return `
    <div class="split">
      <div class="col" style="gap:18px">
        <div class="card">
          <div class="card-head"><h2>Publishing queue</h2>
            <div class="right"><span class="chip grey">${upcoming.length} scheduled</span></div></div>
          ${upcoming.length ? upcoming.map((s) => queueRow(s)).join('')
            : emptyState('calendar', 'Nothing scheduled',
                'Approve a post, then give it a date and a time. The publisher posts it on the minute.')}
        </div>

        <div class="card">
          <div class="card-head"><h2>Ready to schedule</h2>
            <div class="right faint" style="font-size:12px">approved posts</div></div>
          ${ready.length ? ready.map((p) => `
            <div class="queue-row">
              ${platRow(p.platforms)}
              <div class="t"><div class="title">${esc(p.title)}</div>
                <div class="sub"><span>${esc(p.campaign || p.category)}</span><span>·</span>
                  <span>v${p.version_no}</span><span>·</span><span>${esc(p.author || '—')}</span></div></div>
              <span class="chip grey">${esc(p.category)}</span>
              <div class="row" style="gap:6px">
                <button class="btn sm primary" onclick="scheduleModal(${p.id})">${ic('calendar', 13)} Schedule</button>
              </div>
            </div>`).join('')
            : emptyState('shield', 'Nothing approved yet',
                'Posts appear here after a manager approves them.')}
        </div>

        ${history.length ? `<div class="card">
          <div class="card-head"><h2>History</h2></div>
          ${history.map((s) => queueRow(s)).join('')}
        </div>` : ''}
      </div>

      <div class="col" style="gap:16px">
        <div class="card">
          <div class="card-head"><h2>Drafts</h2>
            <div class="right"><button class="btn-link" onclick="openComposer()">New ${ic('plus', 12)}</button></div></div>
          ${DB.posts.filter((p) => ['Draft', 'Changes requested', 'Rejected'].includes(p.status)).length
            ? DB.posts.filter((p) => ['Draft', 'Changes requested', 'Rejected'].includes(p.status))
                .slice(0, 6).map((p) => `
                <div class="queue-row" style="grid-template-columns:minmax(0,1fr) auto;padding:12px 18px">
                  <div class="t"><div class="title">${esc(p.title)}</div>
                    <div class="sub">${platRow(p.platforms)} ${statusChip(p.status)}</div></div>
                  <button class="btn sm" onclick="openComposer(${p.id})">${ic('edit', 13)} Edit</button>
                </div>`).join('')
            : emptyState('pen', 'No drafts', 'Start a post and save it here.')}
        </div>

        <div class="card">
          <div class="card-head"><h2>How the flow runs</h2></div>
          <div class="card-body">
            <div class="checklist">
              ${['Draft', 'Review', 'Approved', 'Scheduled', 'Published'].map((step, i) => {
                const counts = {
                  Draft: DB.posts.filter((p) => p.status === 'Draft').length,
                  Review: DB.posts.filter((p) => p.status === 'In review').length,
                  Approved: DB.posts.filter((p) => p.status === 'Approved').length,
                  Scheduled: DB.posts.filter((p) => p.status === 'Scheduled').length,
                  Published: DB.posts.filter((p) => p.status === 'Published').length,
                };
                return `<div class="item">
                  <span class="num">${i + 1}</span>
                  <div style="flex:1"><div class="t">${step}</div>
                    <div class="s">${counts[step]} post${counts[step] === 1 ? '' : 's'}</div></div>
                </div>`;
              }).join('')}
            </div>
          </div>
        </div>
      </div>
    </div>`;
}

function queueRow(s) {
  const isLive = s.status === 'Published';
  const failed = s.status === 'Failed';
  const publishing = s.status === 'Publishing';
  return `<div class="queue-row">
    ${plat(s.provider || (s.account.match(/\((.*?)\)/) || [])[1] || 'LinkedIn', 'lg')}
    <div class="t">
      <div class="title">${esc(s.title || 'Untitled')}</div>
      <div class="sub">
        <span>${esc(s.account)}</span><span>·</span><span>${esc(fmtWhen(s.publish_datetime))}</span>
        ${s.recurrence && s.recurrence !== 'None' ? `<span class="chip grey">${esc(s.recurrence)}</span>` : ''}
        ${isLive ? `<span class="chip ${s.sandbox ? 'sandbox' : 'live'}">${s.sandbox ? 'Sandbox' : 'Live'}</span>` : ''}
        ${failed ? `<span class="chip red" title="${esc(s.error_message)}">Failed</span>` : ''}
      </div>
    </div>
    <div>${isLive ? `<span class="chip green">${ic('check', 12)} Published</span>`
      : failed ? `<span class="chip red">${ic('alert', 12)} Failed</span>`
      : publishing ? `<span class="publishing"><span class="spinner"></span> Publishing…</span>`
      : s.status === 'Retrying' ? `<span class="chip amber">${ic('refresh', 12)} Retrying</span>`
      : `<span class="countdown" data-due="${esc(s.publish_datetime)}">${countdownText(s.seconds_until)}</span>`}</div>
    <div class="row" style="gap:6px">
      ${isLive && s.permalink ? `<a class="btn sm" href="${esc(s.permalink)}" target="_blank" rel="noopener">${ic('external', 13)} View</a>` : ''}
      ${!isLive && !failed && !publishing && isManager() ? `<button class="btn sm" onclick="publishNow(${s.id})" title="Publish now">${ic('play', 13)} Publish now</button>` : ''}
      ${failed && isManager() ? `<button class="btn sm" onclick="retryPublish(${s.id})">${ic('refresh', 13)} Retry</button>` : ''}
      ${!isLive && !publishing ? `<button class="btn ghost sm" onclick="cancelSchedule(${s.id})" title="Cancel">${ic('x', 13)}</button>` : ''}
    </div>
  </div>`;
}

function flowApprovals(pending) {
  const decided = DB.approvals.filter((a) => a.state !== 'pending');
  const reviewer = isManager();
  return `
    ${!reviewer ? `<div class="notice info mb-3">${ic('info', 15)}
      <div>You can send posts for review. A Content Manager approves them — you will see the decision here.</div></div>` : ''}
    ${pending.length ? pending.map((a) => approvalCard(a, reviewer)).join('')
      : `<div class="card">${emptyState('checkCircle', 'Nothing waiting for review',
          'Submitted posts land here for a manager to approve, reject or send back.')}</div>`}
    ${decided.length ? `<div class="card mt-4">
      <div class="card-head"><h2>Recent decisions</h2></div>
      ${decided.map((a) => `<div class="queue-row">
        ${platRow(a.platforms)}
        <div class="t"><div class="title">${esc(a.title)}</div>
          <div class="sub"><span>${esc(a.author)}</span><span>·</span>
            <span>${esc(timeAgo(a.decision_at || a.submitted))}</span>
            ${a.review_comments ? `<span>·</span><span class="truncate" style="max-width:320px">${esc(a.review_comments)}</span>` : ''}</div></div>
        ${statusChip(a.state === 'approved' ? 'Approved' : a.state === 'rejected' ? 'Rejected' : 'Changes requested')}
        <span></span>
      </div>`).join('')}</div>` : ''}`;
}

function approvalCard(a, reviewer) {
  return `<div class="card mb-3">
    <div class="card-head">
      ${platRow(a.platforms)}
      <h2 style="margin-left:2px">${esc(a.title)}</h2>
      <div class="right"><span class="chip ${a.priority === 'High' ? 'red' : 'grey'}">${esc(a.priority)}</span>
        <span class="chip grey">v${a.version}</span></div>
    </div>
    <div class="card-body">
      <div class="row" style="gap:8px;margin-bottom:10px">
        ${avatarFor(a.author, 'sm')}
        <span style="font-size:12.5px;color:var(--muted)">${esc(a.author)} · submitted ${esc(timeAgo(a.submitted))}
          · ${esc(a.campaign || 'no campaign')}</span>
      </div>
      <p style="font-size:13.5px;line-height:1.65;color:var(--ink-2);white-space:pre-wrap">${esc(a.caption)}</p>
      ${reviewer ? `<div class="divider"></div>
        <div class="field"><label>Comment (required to reject or request changes)</label>
          <textarea class="textarea" id="rv-${a.id}" rows="2" placeholder="What should change?"></textarea></div>
        <div class="row mt-2" style="gap:8px">
          <button class="btn primary sm" onclick="decide(${a.id},'approve')">${ic('check', 13)} Approve</button>
          <button class="btn sm" onclick="decide(${a.id},'changes')">Request changes</button>
          <button class="btn danger sm" onclick="decide(${a.id},'reject')">Reject</button>
        </div>` : `<div class="row mt-2"><span class="chip amber">${ic('clock', 12)} Waiting for a manager</span></div>`}
    </div>
  </div>`;
}

async function decide(id, decision) {
  const comments = ($('#rv-' + id) || {}).value || '';
  if (decision !== 'approve' && !comments.trim()) {
    return toast('Add a comment before rejecting or requesting changes', 'err');
  }
  await act(() => API.post(`/approvals/${id}/decide`, { decision, comments }), 'Decision recorded');
}

/* --------------------------------------------------------------- calendar -- */
function calendarView() {
  const now = new Date();
  const month = State.calMonth === null || State.calMonth === undefined ? now.getMonth() : State.calMonth;
  const year = State.calYear === null || State.calYear === undefined ? now.getFullYear() : State.calYear;
  const first = new Date(year, month, 1);
  const startDow = (first.getDay() + 6) % 7;
  const days = new Date(year, month + 1, 0).getDate();

  const events = {};
  DB.schedules.forEach((s) => {
    const key = (s.publish_datetime || '').slice(0, 10);
    (events[key] = events[key] || []).push(s);
  });

  const cells = [];
  for (let i = 0; i < startDow; i++) cells.push('<div></div>');
  for (let d = 1; d <= days; d++) {
    const key = `${year}-${String(month + 1).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
    const list = events[key] || [];
    const isToday = d === now.getDate() && month === now.getMonth() && year === now.getFullYear();
    cells.push(`<div style="min-height:96px;border:1px solid var(--line-2);border-radius:9px;padding:7px;
        background:${isToday ? 'var(--accent-soft)' : '#fff'}">
      <div class="row" style="gap:5px">
        <span style="font-size:12px;font-weight:${isToday ? 700 : 550};
          color:${isToday ? 'var(--accent-ink)' : 'var(--ink-2)'}">${d}</span>
        ${list.length ? `<span class="chip grey" style="height:16px;font-size:10px">${list.length}</span>` : ''}
      </div>
      ${list.slice(0, 3).map((s) => `<div class="truncate" style="font-size:10.5px;margin-top:4px;color:var(--muted)">
        <b style="color:var(--ink-2)">${esc((s.publish_datetime || '').slice(11))}</b> ${esc(s.title)}</div>`).join('')}
    </div>`);
  }

  return `<div class="card">
    <div class="card-head">
      <h2>${first.toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}</h2>
      <div class="right">
        <button class="btn sm" onclick="shiftMonth(-1)">${ic('chevronRight', 14, 'flip')}</button>
        <button class="btn sm" onclick="State.calMonth=null;State.calYear=null;render()">Today</button>
        <button class="btn sm" onclick="shiftMonth(1)">${ic('chevronRight', 14)}</button>
      </div>
    </div>
    <div class="card-body">
      <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px;margin-bottom:6px">
        ${['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => `<div class="eyebrow" style="text-align:center">${d}</div>`).join('')}
      </div>
      <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px">${cells.join('')}</div>
    </div>
  </div>`;
}

function shiftMonth(delta) {
  const now = new Date();
  let m = (State.calMonth === null || State.calMonth === undefined ? now.getMonth() : State.calMonth) + delta;
  let y = State.calYear === null || State.calYear === undefined ? now.getFullYear() : State.calYear;
  if (m < 0) { m = 11; y--; }
  if (m > 11) { m = 0; y++; }
  State.calMonth = m; State.calYear = y;
  render();
}

/* ------------------------------------------------------------- scheduling -- */
function scheduleModal(postId) {
  const post = findPost(postId);
  if (!post) return;
  const accounts = DB.accounts.filter((a) => a.connection_status === 'Connected');
  const preferred = accounts.filter((a) => (post.platforms || []).includes(a.platform));
  const options = preferred.length ? preferred : accounts;
  if (!options.length) {
    return toast('Connect an account first — Accounts page', 'err', 'No account available');
  }
  const soon = new Date(Date.now() + 2 * 60 * 1000);
  const sandbox = options.every((a) => a.sandbox);

  openModal(modalShell({
    title: 'Schedule this post',
    body: `
      <div class="notice ${sandbox ? 'warn' : 'ok'} mb-3">${ic(sandbox ? 'alert' : 'checkCircle', 15)}
        <div>${sandbox
          ? 'This account is in <b>sandbox mode</b> — the post will be recorded but not sent to the platform.'
          : 'Live account. This post will publish to the real platform.'}</div></div>
      <div class="form-stack">
        <div class="field"><label>Account</label>
          <select class="select" id="s-account">
            ${options.map((a) => `<option value="${a.id}">${esc(a.platform)} — ${esc(a.handle)}${a.sandbox ? ' (sandbox)' : ''}</option>`).join('')}
          </select></div>
        <div class="form-row">
          <div class="field"><label>Date</label><input class="input" type="date" id="s-date" value="${soon.toISOString().slice(0, 10)}"></div>
          <div class="field"><label>Time (IST)</label><input class="input" type="time" id="s-time" value="${soon.toTimeString().slice(0, 5)}"></div>
        </div>
        <div class="row wrap" style="gap:6px">
          <span class="faint" style="font-size:12px">Quick:</span>
          ${[['+1 min', 1], ['+5 min', 5], ['+1 hour', 60]].map(([label, mins]) =>
            `<button class="btn sm" data-mins="${mins}">${label}</button>`).join('')}
          <button class="btn sm" data-mins="tomorrow">Tomorrow 10:00</button>
        </div>
        <div class="field"><label>Repeat</label>
          <select class="select" id="s-recur"><option>None</option><option>Daily</option><option>Weekly</option><option>Monthly</option></select></div>
      </div>`,
    footer: `<button class="btn" onclick="closeModal()">Cancel</button>
      <button class="btn primary" id="s-go">${ic('calendar', 15)} Schedule</button>`,
  }));

  $$('[data-mins]').forEach((b) => {
    b.onclick = () => {
      const val = b.dataset.mins;
      const target = val === 'tomorrow'
        ? new Date(new Date().setDate(new Date().getDate() + 1))
        : new Date(Date.now() + Number(val) * 60000);
      if (val === 'tomorrow') target.setHours(10, 0, 0, 0);
      $('#s-date').value = target.toISOString().slice(0, 10);
      $('#s-time').value = target.toTimeString().slice(0, 5);
      toast(val === 'tomorrow' ? 'Set for tomorrow 10:00' : `Set for ${val} from now`, 'ok');
    };
  });

  $('#s-go').onclick = async () => {
    const body = {
      post_id: postId, account_id: Number($('#s-account').value),
      publish_date: $('#s-date').value, publish_time: $('#s-time').value,
      time_zone: 'IST', recurrence: $('#s-recur').value,
    };
    closeModal();
    const res = await act(() => API.post('/schedules', body), '');
    if (res) {
      toast(res.message, res.live ? 'ok' : 'info', res.live ? 'Scheduled — live' : 'Scheduled (sandbox)');
      State.flowTab = 'queue';
      navigate('flow');
    }
  };
}

async function publishNow(id) {
  await act(async () => {
    const res = await API.post(`/schedules/${id}/publish`);
    toast(res.sandbox ? 'Published in sandbox — nothing was sent to the platform'
      : `Live on ${res.schedule.provider}${res.permalink ? ' · ' + res.permalink : ''}`,
      res.sandbox ? 'info' : 'ok', res.sandbox ? 'Sandbox publish' : 'Published');
    return res;
  });
}

async function retryPublish(id) {
  await act(async () => {
    const res = await API.post(`/schedules/${id}/retry`);
    toast(res.permalink || 'Published on retry', 'ok', 'Published');
    return res;
  });
}

async function cancelSchedule(id) {
  const s = findSchedule(id);
  confirmDialog({
    title: 'Cancel this schedule?',
    message: `“${s ? s.title : 'This post'}” returns to Approved and leaves the queue.`,
    confirmLabel: 'Cancel schedule', danger: true,
    onConfirm: () => act(() => API.post(`/schedules/${id}/cancel`), 'Schedule cancelled'),
  });
}

/* --------------------------------------------------------------- composer -- */
function openComposer(postId) {
  const existing = postId ? findPost(postId) : null;
  State.draft = existing ? {
    id: existing.id, title: existing.title, caption: existing.caption,
    hashtags: existing.hashtags || '', link_url: existing.link_url || '',
    platforms: [...(existing.platforms || [])], category: existing.category,
    campaign: existing.campaign,
    media_ids: (existing.media_ids || '').split(',').filter(Boolean).map(Number),
  } : { id: null, title: '', caption: '', hashtags: '', link_url: '',
         platforms: ['LinkedIn'], category: 'Product', campaign: '', media_ids: [] };

  openModal(`<div class="modal-head"><h2>${existing ? 'Edit post' : 'New post'}</h2>
      <button class="btn ghost sm x" onclick="closeModal()">${ic('x', 15)}</button></div>
    <div class="modal-body" id="composer-body"></div>
    <div class="modal-foot">
      <button class="btn" onclick="saveDraft()">${ic('copy', 15)} Save draft</button>
      <button class="btn primary" onclick="submitForReview()">${ic('send', 15)} Send for review</button>
    </div>`, true);
  renderComposer();
}

function renderComposer() {
  const d = State.draft;
  const body = $('#composer-body');
  if (!body || !d) return;
  const limits = DB.meta.platform_limits || {};
  const len = (d.caption || '').length;
  const tightest = d.platforms.length ? Math.min(...d.platforms.map((p) => limits[p] || 3000)) : 3000;
  const over = d.platforms.filter((p) => len > (limits[p] || 3000));
  const text = (d.caption || 'Your caption will appear here…') + (d.hashtags ? '\n\n' + d.hashtags : '');
  const media = d.media_ids.map((id) => findMedia(id)).filter(Boolean)[0];

  body.innerHTML = `
    <div class="split">
      <div class="col" style="gap:16px">
        <div class="field"><label>Internal title</label>
          <input class="input" id="c-title" placeholder="e.g. Diwali launch — teaser" value="${esc(d.title)}"></div>
        <div class="field">
          <label>Caption</label>
          <textarea class="textarea" id="c-caption" rows="8" placeholder="What do you want to say?">${esc(d.caption)}</textarea>
          <div class="hint" id="counter">${len} / ${tightest} characters${over.length ? ` · <b style="color:var(--red)">too long for ${over.join(', ')}</b>` : ''}</div>
        </div>
        <div class="field"><label>Hashtags</label>
          <input class="input" id="c-tags" placeholder="#MeruLabs #IndicAI" value="${esc(d.hashtags)}"></div>
        <div class="form-row">
          <div class="field"><label>Category</label>
            <select class="select" id="c-cat">
              ${(DB.meta.categories || []).map((c) => `<option ${c === d.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}
            </select></div>
          <div class="field"><label>Campaign</label>
            <select class="select" id="c-camp">
              <option value="">No campaign</option>
              ${(DB.meta.campaigns || []).map((c) => `<option ${c === d.campaign ? 'selected' : ''}>${esc(c)}</option>`).join('')}
            </select></div>
        </div>
        <div class="field"><label>Link (optional)</label>
          <input class="input" id="c-link" placeholder="https://" value="${esc(d.link_url)}"></div>
        <div class="field">
          <label>Media</label>
          <div class="row" style="gap:8px;flex-wrap:wrap">
            <button class="btn sm" onclick="pickMedia()">${ic('image', 14)} Choose from library</button>
            <label class="btn sm">${ic('upload', 14)} Upload
              <input type="file" id="file-input" accept="image/*,video/mp4" style="display:none"></label>
          </div>
          <div class="row wrap mt-2" style="gap:8px">
            ${d.media_ids.length ? d.media_ids.map((id) => mediaThumb(id)).join('')
              : `<span class="faint" style="font-size:12px">No media attached. Optional — Telegram sends it as a photo, LinkedIn as an image.</span>`}
          </div>
        </div>
      </div>

      <div class="col" style="gap:14px">
        <div>
          <div class="eyebrow" style="margin-bottom:8px">Platforms</div>
          <div class="row wrap" id="plat-toggles">
            ${(DB.meta.platforms || []).filter((p) => p !== 'YouTube').map((p) => `
              <button class="plat-toggle ${d.platforms.includes(p) ? 'on' : 'off'}" data-plat="${p}">
                ${plat(p)} ${esc(p)} ${d.platforms.includes(p) ? ic('check', 13, 'tick') : ''}
              </button>`).join('')}
          </div>
        </div>
        <div>
          <div class="eyebrow" style="margin-bottom:8px">Preview</div>
          <div class="preview-stack">
            ${(d.platforms.length ? d.platforms : ['LinkedIn']).map((p) => `
              <div class="preview">
                <div class="ph">${plat(p, 'lg')}
                  <div><div class="nm">${esc(accountName(p))}</div>
                    <div class="hd">${p} · just now</div></div></div>
                <div class="pt">${esc(text)}</div>
                ${media ? `<div class="pimg" style="background:${mediaBg(media)}"></div>` : ''}
                <div class="pf"><span>Like</span><span>Comment</span><span>Share</span></div>
              </div>`).join('')}
          </div>
        </div>
      </div>
    </div>`;

  const bind = (id, key, ev = 'input') => {
    const el = $('#' + id);
    if (!el) return;
    el.addEventListener(ev, () => { State.draft[key] = el.value; });
  };
  bind('c-title', 'title'); bind('c-caption', 'caption'); bind('c-tags', 'hashtags');
  bind('c-link', 'link_url'); bind('c-cat', 'category', 'change'); bind('c-camp', 'campaign', 'change');

  const caption = $('#c-caption');
  if (caption) caption.addEventListener('input', () => {
    const value = caption.value;
    const count = value.length;
    const tight = State.draft.platforms.length
      ? Math.min(...State.draft.platforms.map((p) => (DB.meta.platform_limits || {})[p] || 3000)) : 3000;
    const tooLong = State.draft.platforms.filter((p) => count > ((DB.meta.platform_limits || {})[p] || 3000));
    $('#counter').innerHTML = `${count} / ${tight} characters`
      + (tooLong.length ? ` · <b style="color:var(--red)">too long for ${tooLong.join(', ')}</b>` : '');
  });

  $$('#plat-toggles .plat-toggle').forEach((b) => {
    b.onclick = () => {
      const p = b.dataset.plat;
      const d2 = State.draft;
      d2.platforms = d2.platforms.includes(p) ? d2.platforms.filter((x) => x !== p) : [...d2.platforms, p];
      renderComposer();
    };
  });
  const file = $('#file-input');
  if (file) file.onchange = () => uploadFile(file.files[0]);
}

const accountName = (platform) => {
  const account = (DB.accounts || []).find((a) => a.platform === platform);
  if (account && account.handle) return account.handle;
  return 'Your account';
};

const mediaBg = (m) => `linear-gradient(135deg,hsl(${m.hue} 58% 92%),hsl(${(m.hue + 40) % 360} 52% 84%))`;

function mediaThumb(id) {
  const m = findMedia(id);
  if (!m) return '';
  return `<div class="row" style="border:1px solid var(--line);border-radius:8px;padding:6px 8px;gap:8px;max-width:230px">
    <span style="width:30px;height:30px;border-radius:5px;background:${mediaBg(m)};display:block;flex:none"></span>
    <div style="min-width:0"><div class="truncate" style="font-size:12px;font-weight:550">${esc(m.file_name)}</div>
      <div class="faint" style="font-size:10.5px">${esc(m.type)} · ${esc(m.size)}</div></div>
    <button class="btn ghost sm" onclick="detachMedia(${id})">${ic('x', 12)}</button>
  </div>`;
}

function pickMedia() {
  openModal(modalShell({
    title: 'Media library', wide: true,
    body: DB.media.length ? `<div class="grid g-3">
      ${DB.media.map((m) => `<button class="card" style="padding:10px;text-align:left;cursor:pointer" onclick="attachMedia(${m.id})">
        <span style="display:block;height:74px;border-radius:7px;background:${mediaBg(m)};margin-bottom:8px"></span>
        <div class="truncate" style="font-size:12.5px;font-weight:550">${esc(m.file_name)}</div>
        <div class="faint" style="font-size:11px">${esc(m.type)} · ${esc(m.size)}</div>
      </button>`).join('')}</div>`
      : emptyState('image', 'No media yet', 'Upload an image or video to attach it to a post.'),
    footer: `<button class="btn" onclick="closeModal();openComposer(${State.draft && State.draft.id ? State.draft.id : ''})">Back</button>`,
  }), true);
}

function attachMedia(id) {
  if (!State.draft.media_ids.includes(id)) State.draft.media_ids.push(id);
  openComposer(State.draft.id);
}

function detachMedia(id) {
  State.draft.media_ids = State.draft.media_ids.filter((x) => x !== id);
  renderComposer();
}

async function uploadFile(file) {
  if (!file) return;
  const form = new FormData();
  form.append('file', file);
  form.append('tags', 'upload');
  try {
    const res = await API.upload('/media/upload', form);
    State.draft.media_ids.push(res.media.id);
    DB.media.push(res.media);
    toast('Media uploaded', 'ok');
    renderComposer();
  } catch (err) {
    toast(err.message, 'err', 'Upload failed');
  }
}

async function saveDraft() {
  const d = State.draft;
  if (!d.title.trim() || !d.caption.trim()) return toast('Add a title and a caption first', 'err');
  const body = {
    title: d.title.trim(), caption: d.caption, hashtags: d.hashtags, link_url: d.link_url,
    platforms: d.platforms.length ? d.platforms : ['LinkedIn'], category: d.category,
    campaign: d.campaign, media_ids: d.media_ids,
  };
  const res = await act(async () => {
    if (d.id) return API.patch('/posts/' + d.id, { ...body, change_note: 'Edited in composer' });
    return API.post('/posts', body);
  }, 'Draft saved');
  if (res) { closeModal(); State.draft = null; State.flowTab = 'queue'; navigate('flow'); }
}

async function submitForReview() {
  const d = State.draft;
  if (!d.caption.trim()) return toast('The caption is empty', 'err');
  if (!d.platforms.length) return toast('Choose at least one platform', 'err');
  const res = await act(async () => {
    const body = {
      title: d.title.trim() || 'Untitled post', caption: d.caption, hashtags: d.hashtags,
      link_url: d.link_url, platforms: d.platforms, category: d.category,
      campaign: d.campaign, media_ids: d.media_ids,
    };
    let postId = d.id;
    if (postId) await API.patch('/posts/' + postId, { ...body, change_note: 'Sent for review' });
    else postId = (await API.post('/posts', body)).post.id;
    return API.post(`/posts/${postId}/submit`);
  }, 'Sent for review');
  if (res) { closeModal(); State.draft = null; State.flowTab = 'approvals'; navigate('flow'); }
}

/* ================================================================ 4 · ABOUT */

function viewAbout() {
  const counts = DB.dashboard.counts || {};
  const steps = ['Draft', 'Review', 'Schedule', 'Publish', 'Measure'];
  return `
  <div class="page">
    <section class="about-hero">
      <span class="orb a"></span><span class="orb b"></span>
      <div class="eyebrow reveal">Why Pravah exists</div>
      <h1 class="reveal d1">Social media runs on a schedule.<br>Most teams still run it on WhatsApp.</h1>
      <p class="reveal d2">Pravah is the workspace that takes a post from an idea to a live link — with an approval
        that is recorded, a time that is honoured to the minute, and proof that it actually went out.</p>
      <div class="actions reveal d3">
        <button class="btn primary" onclick="navigate('${canSeeAccounts() ? 'accounts' : 'analytics'}')">
          ${ic('plug', 15)} ${canSeeAccounts() ? 'Connect an account' : 'See analytics'}</button>
        <button class="btn" style="background:transparent;border-color:#39445A;color:#D5DCE6"
          onclick="navigate('flow')">${ic('calendar', 15)} Open Content Flow</button>
      </div>
      <div class="flowline reveal d4">
        <div class="track"></div>
        ${steps.map((s, i) => `<div class="node ${i < 4 ? 'lit' : ''}">
          <div class="lbl">${s}</div>
          <div class="cap">${['an idea', 'a decision', 'a date', 'a live post', 'a number'][i]}</div>
        </div>`).join('')}
      </div>
    </section>

    <div class="grid g-3 mt-4">
      <div class="pillar reveal d1">
        <div class="ic">${ic('layers', 18)}</div>
        <h3>What it is</h3>
        <p>A single workspace for writing, approving, scheduling and publishing to Telegram and LinkedIn —
          with the audit trail a real team needs.</p>
      </div>
      <div class="pillar reveal d2">
        <div class="ic">${ic('plug', 18)}</div>
        <h3>What makes it real</h3>
        <p>Pravah calls the platforms' own APIs with OAuth tokens you grant. When a post is due, a publisher inside
          the server sends it — and stores the permalink it gets back.</p>
      </div>
      <div class="pillar reveal d3">
        <div class="ic">${ic('shield', 18)}</div>
        <h3>What it refuses to do</h3>
        <p>It will not pretend. A platform without credentials runs in sandbox mode and every row says so. A failure
          shows the platform's own error, not a fake success.</p>
      </div>
    </div>

    <div class="split mt-4">
      <div class="card pad">
        <div class="eyebrow">Vision</div>
        <h2 class="mt-1" style="font-size:20px;letter-spacing:-.02em">Make publishing as reliable as sending an email.</h2>
        <p class="muted mt-2" style="font-size:13.5px;line-height:1.75">
          Most content tools stop at the calendar. The hard part is the last hundred metres: the token that expired,
          the token that expired, the approval that happened in a group chat and nobody can prove.
          Pravah is built around that last hundred metres — one publish path, one attempt log, one source of truth
          for who approved what and when.</p>
        <p class="muted mt-2" style="font-size:13.5px;line-height:1.75">
          It is deliberately small: four pages, one flow, no dashboards nobody reads. A creator should be able to
          connect an account and schedule their first post without a manual.</p>
      </div>
      <div class="card">
        <div class="card-head"><h2>In this workspace</h2></div>
        <div class="card-body">
          <div class="impact" style="grid-template-columns:repeat(2,1fr);gap:12px">
            <div class="item"><div class="v">${num(counts.posts || 0)}</div><div class="k">posts in flow</div></div>
            <div class="item"><div class="v">${num(counts.published || 0)}</div><div class="k">published</div></div>
            <div class="item"><div class="v">${num(counts.connected_accounts || 0)}</div><div class="k">accounts</div></div>
            <div class="item"><div class="v">${num(counts.pending_approvals || 0)}</div><div class="k">awaiting review</div></div>
          </div>
          <div class="notice info mt-3">${ic('info', 15)}
            <div>Every number here is read back from a platform or counted from a publish Pravah made.
            Nothing is simulated.</div></div>
        </div>
      </div>
    </div>

    <div class="mt-4">
      <div class="section-title"><h2>Real-world impact</h2></div>
      <div class="impact">
        <div class="item"><div class="v">1</div><div class="k">flow from draft to live</div></div>
        <div class="item"><div class="v">4</div><div class="k">platforms, one composer</div></div>
        <div class="item"><div class="v">&lt;5s</div><div class="k">from due time to live</div></div>
        <div class="item"><div class="v">100%</div><div class="k">of publishes audited</div></div>
      </div>
    </div>

    <div class="card pad mt-4" style="text-align:center;padding:34px">
      <h2 style="font-size:18px">Ready to publish something real?</h2>
      <p class="muted mt-1" style="font-size:13.5px">Connect a platform, schedule a post one minute out, and watch it go live.</p>
      <div class="row" style="justify-content:center;margin-top:16px">
        <button class="btn primary" onclick="navigate('${canSeeAccounts() ? 'accounts' : 'analytics'}')">
          ${canSeeAccounts() ? 'Go to Accounts' : 'Go to Analytics'}</button>
        <button class="btn" onclick="navigate('flow')">Content Flow</button>
      </div>
    </div>
  </div>`;
}

/* ---------------------------------------------------------- team & audit -- */
function showTeam() {
  openModal(`<div class="modal-head"><h2>Team &amp; audit trail</h2>
      <button class="btn ghost sm x" onclick="closeModal()">${ic('x', 15)}</button></div>
    <div class="modal-body">
      <div class="eyebrow mb-2">Users</div>
      <table class="table" style="border:1px solid var(--line);border-radius:9px;overflow:hidden">
        <thead><tr><th>Name</th><th>Role</th><th>Status</th><th></th></tr></thead>
        <tbody>${DB.users.map((u) => `<tr>
          <td><div class="row">${avatarFor(u.full_name, 'sm')}<div>
            <div style="font-size:13px;font-weight:550">${esc(u.full_name)}</div>
            <div class="faint" style="font-size:11px">${esc(u.email)}</div></div></div></td>
          <td><span class="chip grey">${esc(u.role_label || u.role)}</span></td>
          <td><span class="chip ${u.status === 'Active' ? 'green' : 'red'}">${esc(u.status)}</span></td>
          <td class="num">${u.status === 'Active' && u.id !== State.user.id
            ? `<button class="btn sm" onclick="toggleUser(${u.id},'Suspended')">Suspend</button>`
            : u.status !== 'Active' ? `<button class="btn sm" onclick="toggleUser(${u.id},'Active')">Reactivate</button>` : ''}</td>
        </tr>`).join('')}</tbody>
      </table>
      <div class="eyebrow mb-2 mt-4">Audit trail <span class="faint" style="text-transform:none;letter-spacing:0">· append-only</span></div>
      <table class="table" style="border:1px solid var(--line);border-radius:9px;overflow:hidden">
        <thead><tr><th>When</th><th>Actor</th><th>Action</th><th>Entity</th></tr></thead>
        <tbody>${DB.audit.slice(0, 25).map((l) => `<tr>
          <td class="muted" style="white-space:nowrap">${esc(l.at)}</td>
          <td>${esc(l.user)}</td>
          <td><span class="mono" style="font-size:11.5px">${esc(l.action)}</span></td>
          <td class="muted">${esc(l.entity)} ${esc(l.entity_id)}</td>
        </tr>`).join('')}</tbody>
      </table>
    </div>
    <div class="modal-foot"><button class="btn" onclick="closeModal()">Close</button></div>`, true);
}

async function toggleUser(id, status) {
  await act(() => API.patch('/users/' + id, { account_status: status }), 'User updated');
  showTeam();
}

/* ------------------------------------------------------------- utilities -- */
function updateBell() {
  const unread = DB.notifications.filter((n) => !n.read).length;
  const dot = $('#bell-dot');
  if (dot) dot.style.display = unread ? 'block' : 'none';
}

function showNotifications() {
  const items = DB.notifications;
  openModal(modalShell({
    title: 'Notifications',
    body: items.length ? items.map((n) => `
      <div class="row" style="padding:10px 0;border-bottom:1px solid var(--line-2);align-items:flex-start">
        <span class="chip ${n.read ? 'grey' : 'blue'}" style="height:24px;width:24px;padding:0;justify-content:center;border-radius:7px">
          ${ic(n.type === 'publish' ? 'checkCircle' : n.type === 'failure' ? 'alert' : 'info', 13)}</span>
        <div style="flex:1"><div style="font-size:13px;font-weight:550">${esc(n.title)}</div>
          <div class="faint" style="font-size:12px">${esc(n.body)}</div></div>
        <span class="faint" style="font-size:11px;white-space:nowrap">${esc(timeAgo(n.at))}</span>
      </div>`).join('') : emptyState('bell', 'No notifications', 'Publish results and approvals show up here.'),
    footer: `<button class="btn" onclick="closeModal()">Close</button>
      <button class="btn" onclick="markAllRead()">Mark all read</button>`,
  }));
}

async function markAllRead() {
  closeModal();
  await act(() => API.post('/notifications/read-all'), 'All notifications read');
}

function showHelp() {
  openModal(modalShell({
    title: 'How publishing works',
    body: `<div class="col" style="gap:14px">
      <div class="notice info">${ic('info', 15)}<div>Pravah publishes from the server, on the minute. Keep the app
        running while posts are queued.</div></div>
      <div><h3 style="margin-bottom:4px">1 · Connect a platform</h3>
        <p class="muted" style="font-size:13px">Accounts → Connect. The platform asks you to approve; Pravah stores
        the token encrypted.</p></div>
      <div><h3 style="margin-bottom:4px">2 · Schedule a post</h3>
        <p class="muted" style="font-size:13px">Content Flow → Ready to schedule → Schedule. Use the <b>+1 min</b>
        shortcut to watch the publisher work.</p></div>
      <div><h3 style="margin-bottom:4px">3 · Watch it go live</h3>
        <p class="muted" style="font-size:13px">The row turns to <b>Publishing…</b> then <b>Live</b>, with a link to
        the real post.</p></div>
      <div><h3 style="margin-bottom:4px">Sandbox vs live</h3>
        <p class="muted" style="font-size:13px">A platform without credentials runs in sandbox: the post is recorded
        but nothing is sent. The badge on every row tells you which.</p></div>
    </div>`,
    footer: `<button class="btn primary" onclick="closeModal()">Got it</button>`,
  }));
}

/* ------------------------------------------------------------- countdown -- */
function tickCountdowns() {
  const now = Date.now() + State.skew;
  $$('[data-due]').forEach((el) => {
    const due = new Date(el.dataset.due.replace(' ', 'T')).getTime();
    if (isNaN(due)) return;
    const secs = Math.round((due - now) / 1000);
    el.textContent = countdownText(secs);
    el.classList.toggle('soon', secs > 0 && secs <= 120);
    el.classList.toggle('now', secs <= 0);
  });
}
setInterval(tickCountdowns, 1000);

/* live events */
Stream.on('publish.started', (d) => {
  toast(`Sending “${d.title}” to ${d.platform}${d.sandbox ? ' (sandbox)' : ''}…`, 'info', 'Publishing');
  if (['analytics', 'flow'].includes(State.route)) reload();
});
Stream.on('publish.succeeded', (d) => {
  toast(d.sandbox ? 'Recorded in sandbox — nothing was sent' : `Live on ${d.platform}`,
    d.sandbox ? 'info' : 'ok', d.sandbox ? 'Sandbox publish' : 'Published');
  reload();
});
// Serverless fallback: refresh the queue every few seconds instead of streaming.
Stream.on('poll', () => {
  if (['analytics', 'flow'].includes(State.route) && !document.querySelector('.overlay')) {
    reload();
  }
});
Stream.on('publish.failed', (d) => {
  toast(`${d.message}${d.will_retry ? ' — retrying' : ''}`, 'err', 'Publishing failed');
  reload();
});

async function syncClock() {
  if (!API.token) return;
  try {
    const q = await API.get('/schedules');
    if (q.server_now) State.skew = new Date(q.server_now.replace(' ', 'T')).getTime() - Date.now();
  } catch (e) { /* non-fatal */ }
}
setInterval(syncClock, 60000);

document.addEventListener('DOMContentLoaded', boot);
