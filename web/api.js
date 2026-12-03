/* ==========================================================================
   Pravah — API client, workspace cache and live event stream
   The server is the single source of truth; every view renders from `DB`,
   which is refetched after each mutation.
   ========================================================================== */

const API_BASE = (window.PRAVAH_API_BASE || '').replace(/\/$/, '');
const API = {
  base: API_BASE + '/api',
  token: localStorage.getItem('pravah_token') || null,

  async call(path, opts = {}) {
    const headers = {};
    if (opts.body !== undefined && !(opts.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
    }
    if (this.token) headers['Authorization'] = 'Bearer ' + this.token;

    let res;
    try {
      res = await fetch(this.base + path, {
        method: opts.method || 'GET',
        headers,
        body: opts.body === undefined ? undefined
          : (opts.body instanceof FormData ? opts.body : JSON.stringify(opts.body)),
      });
    } catch (e) {
      const err = new Error('Cannot reach the Pravah server');
      err.status = 0;
      throw err;
    }

    if (res.status === 401) {
      this.clearSession();
    }

    if (!res.ok) {
      let detail = `Request failed (${res.status})`;
      const ct = res.headers.get('content-type') || '';
      if (ct.includes('application/json')) {
        try {
          const body = await res.json();
          if (body && body.detail) {
            detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
          }
        } catch (e) { /* keep the default */ }
      }
      const err = new Error(detail);
      err.status = res.status;
      throw err;
    }

    if (opts.raw) return res;
    if (res.status === 204) return null;
    const ct = res.headers.get('content-type') || '';
    return ct.includes('application/json') ? res.json() : res.text();
  },

  get(p) { return this.call(p); },
  post(p, b) { return this.call(p, { method: 'POST', body: b }); },
  patch(p, b) { return this.call(p, { method: 'PATCH', body: b }); },
  del(p) { return this.call(p, { method: 'DELETE' }); },
  upload(p, form) { return this.call(p, { method: 'POST', body: form }); },

  saveSession(token, user) {
    this.token = token;
    localStorage.setItem('pravah_token', token);
    localStorage.setItem('pravah_user', JSON.stringify(user));
  },
  cachedUser() {
    try { return JSON.parse(localStorage.getItem('pravah_user') || 'null'); }
    catch (e) { return null; }
  },
  clearSession() {
    this.token = null;
    localStorage.removeItem('pravah_token');
    localStorage.removeItem('pravah_user');
  },
};

/* ---------------------------------------------------------------- cache --- */
const DB = {
  meta: { roles: [], platforms: [], campaigns: [], categories: [], templates: [],
          platform_limits: {}, me: null },
  users: [], accounts: [], providers: [], setup: { items: [] }, posts: [], media: [], approvals: [],
  schedules: [], published: { items: [], live_count: 0, sandbox_count: 0, total: 0 },
  engagement: [], notifications: [], audit: [],
  analytics: { summary: {}, deltas: {},
               series: { labels: [], impressions: [], reach: [], clicks: [], published: [] },
               byPlatform: [], topPosts: [] },
  dashboard: { counts: {} },
  integrations: { items: [], scheduler: {} },
  forbidden: {},
};

const canRead = (key) => !DB.forbidden[key];
const ANA_DAYS = { '7d': 7, '14d': 14, '30d': 30 };
const anaDays = () => ANA_DAYS[(typeof State !== 'undefined' && State.anaRange) || '14d'] || 14;

async function _loadAnalytics() {
  const [summary, series, byPlatform, topPosts] = await Promise.all([
    API.get('/analytics/summary?days=' + anaDays()),
    API.get('/analytics/series'),
    API.get('/analytics/by-platform'),
    API.get('/analytics/top-posts'),
  ]);
  DB.analytics = {
    summary: summary.summary,
    deltas: summary.deltas || {},
    series: { labels: series.labels, impressions: series.impressions,
              reach: series.reach, clicks: series.clicks,
              published: series.published || [] },
    byPlatform: byPlatform.items,
    topPosts: topPosts.items,
  };
}

/**
 * Pull everything the current role may see. A 403 records the collection as
 * forbidden instead of failing the whole load, so each role gets a coherent
 * workspace.
 */
async function loadWorkspace() {
  DB.forbidden = {};
  const jobs = [];
  const tryLoad = (key, promise, assign) => {
    jobs.push(promise.then(assign).catch((err) => {
      if (err.status === 403) DB.forbidden[key] = true;
      else if (err.status === 401) throw err;
    }));
  };

  tryLoad('meta', API.get('/meta'), (v) => { DB.meta = v; });
  tryLoad('posts', API.get('/posts'), (v) => { DB.posts = v.items; });
  tryLoad('notifications', API.get('/notifications'), (v) => { DB.notifications = v.items; });
  tryLoad('dashboard', API.get('/dashboard'), (v) => { DB.dashboard = v; });
  tryLoad('media', API.get('/media'), (v) => { DB.media = v.items; });
  tryLoad('accounts', API.get('/accounts'), (v) => { DB.accounts = v.items; });
  tryLoad('providers', API.get('/accounts/providers'), (v) => { DB.providers = v.items; });
  tryLoad('setup', API.get('/setup'), (v) => { DB.setup = v; });
  tryLoad('approvals', API.get('/approvals'), (v) => { DB.approvals = v.items; });
  tryLoad('schedules', API.get('/schedules'), (v) => { DB.schedules = v.items; });
  tryLoad('published', API.get('/schedules/published'), (v) => { DB.published = v; });
  tryLoad('engagement', API.get('/engagement'), (v) => { DB.engagement = v.items; });
  tryLoad('analytics', _loadAnalytics(), () => {});
  tryLoad('users', API.get('/users'), (v) => { DB.users = v.items; });
  tryLoad('audit', API.get('/audit'), (v) => { DB.audit = v.items; });
  tryLoad('integrations', API.get('/integrations'), (v) => { DB.integrations = v; });

  await Promise.all(jobs);
}

/* selectors */
const findPost = (id) => DB.posts.find((p) => p.id === Number(id));
const findAccount = (id) => DB.accounts.find((a) => a.id === Number(id));
const findMedia = (id) => DB.media.find((m) => m.id === Number(id));
const findApproval = (id) => DB.approvals.find((a) => a.id === Number(id));
const findSchedule = (id) => DB.schedules.find((s) => s.id === Number(id));
const findEngagement = (id) => DB.engagement.find((e) => e.id === Number(id));
const findUser = (id) => DB.users.find((u) => u.id === Number(id));
const postMedia = (post) => (post.media_ids || '').split(',').filter(Boolean)
  .map((id) => findMedia(id)).filter(Boolean);

/* --------------------------------------------------------- live stream --- */
const Stream = {
  source: null,
  handlers: {},
  failures: 0,
  pollTimer: null,
  start() {
    if (!API.token || this.source || this.pollTimer) return;
    this.source = new EventSource(`${API.base}/stream?token=${encodeURIComponent(API.token)}`);
    const relay = (name) => (ev) => {
      let data = {};
      try { data = JSON.parse(ev.data); } catch (e) { /* ignore */ }
      (this.handlers[name] || []).forEach((fn) => fn(data));
      (this.handlers['*'] || []).forEach((fn) => fn({ type: name, ...data }));
    };
    ['hello', 'publish.started', 'publish.succeeded', 'publish.failed']
      .forEach((name) => this.source.addEventListener(name, relay(name)));
    // Serverless platforms cannot hold a streaming connection open. After two
    // failures we stop retrying and poll instead, so the queue still updates.
    this.source.onerror = () => {
      this.failures += 1;
      if (this.failures >= 2 && !this.pollTimer) {
        try { this.source.close(); } catch (e) { /* already closed */ }
        this.source = null;
        this.pollTimer = setInterval(() => {
          (this.handlers['poll'] || []).forEach((fn) => fn({}));
        }, 5000);
        (this.handlers['poll'] || []).forEach((fn) => fn({}));
      }
    };
  },
  on(name, fn) { (this.handlers[name] = this.handlers[name] || []).push(fn); },
  stop() {
    if (this.source) { this.source.close(); this.source = null; }
    if (this.pollTimer) { clearInterval(this.pollTimer); this.pollTimer = null; }
  },
};
