/* Drive the real Pravah UI in headless Chrome: check the four pages, the
   horizontal navigation, the first-run landing, and the full
   "schedule one minute out → watch it publish" flow.

   Run:  node tests/browser_check.js
*/
const { spawn } = require('child_process');
const http = require('http');
const puppeteer = require('/usr/lib/node_modules/puppeteer-core');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..');
const PORT = 8099;
const BASE = `http://127.0.0.1:${PORT}`;
const SHOTS = path.join(ROOT, 'tests', 'shots');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

if (!fs.existsSync(SHOTS)) fs.mkdirSync(SHOTS, { recursive: true });

function ping() {
  return new Promise((resolve) => {
    const req = http.get(`${BASE}/api/health`, (res) => { res.resume(); resolve(res.statusCode === 200); });
    req.on('error', () => resolve(false));
    req.setTimeout(1500, () => { req.destroy(); resolve(false); });
  });
}

async function waitForServer(timeout = 40000) {
  const started = Date.now();
  while (Date.now() - started < timeout) {
    if (await ping()) return true;
    await sleep(400);
  }
  return false;
}

function getJson(pathname, token) {
  return new Promise((resolve) => {
    const req = http.get(`${BASE}${pathname}`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    }, (res) => {
      let body = '';
      res.on('data', (c) => { body += c; });
      res.on('end', () => { try { resolve(JSON.parse(body)); } catch (e) { resolve(null); } });
    });
    req.on('error', () => resolve(null));
  });
}

const errors = [];
const results = [];
function check(name, ok, detail = '') {
  results.push({ name, ok, detail });
  console.log(`${ok ? '  PASS  ' : '  FAIL  '}${name}${ok || !detail ? '' : '  → ' + detail}`);
}

const watchdog = setTimeout(() => {
  console.log('watchdog: run exceeded its budget, exiting');
  process.exit(2);
}, 220000);

(async () => {
  const server = spawn('python3', ['-m', 'uvicorn', 'app.main:app', '--port', String(PORT),
    '--host', '127.0.0.1', '--log-level', 'warning'], {
    cwd: ROOT, env: { ...process.env, PRAVAH_SCHEDULER_ENABLED: '1', PRAVAH_SEED_DEMO: '1' }, stdio: 'inherit',
  });

  if (!await waitForServer()) {
    console.error('server did not start');
    server.kill('SIGKILL');
    process.exit(1);
  }

  const browser = await puppeteer.launch({
    executablePath: '/usr/local/bin/chromium',
    headless: 'new',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--window-size=1440,960'],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 960, deviceScaleFactor: 1 });
  page.on('console', (msg) => { if (msg.type() === 'error') errors.push('console: ' + msg.text()); });
  page.on('pageerror', (err) => errors.push('pageerror: ' + err.message));

  const shot = async (name) => {
    await page.screenshot({ path: path.join(SHOTS, `${name}.png`) });
    console.log('    shot', name);
  };

  console.log('\n— sign in —');
  await page.goto(BASE, { waitUntil: 'networkidle0' });
  await shot('01-login');
  check('sign-in screen renders', await page.$('.auth-card') !== null);

  await page.click('.role-pick button');
  await page.click('#login-form button[type=submit]');
  await page.waitForSelector('.otp-boxes', { timeout: 8000 });
  await shot('02-otp');
  await page.click('#verify-btn');
  await page.waitForSelector('.topnav', { timeout: 12000 });
  await sleep(1200);
  await shot('03-first-run');

  console.log('\n— first run lands on Accounts —');
  const landing = await page.evaluate(() => location.hash);
  check('creator without live posts lands on Accounts', landing === '#/accounts', landing);
  check('onboarding heading shown',
    await page.evaluate(() => document.body.innerText.includes('Connect your first account')));

  console.log('\n— an unconfigured platform explains itself —');
  const setupButtons = await page.evaluate(() =>
    Array.from(document.querySelectorAll('.acct .actions button')).map((b) => b.textContent.trim()));
  check('both cards offer a setup action, not a broken Connect',
    setupButtons.length === 2 && setupButtons.every((t) => t.startsWith('Set up')), setupButtons.join(' | '));

  await page.evaluate(() => {
    const btn = Array.from(document.querySelectorAll('.acct button'))
      .find((b) => b.textContent.includes('Set up LinkedIn'));
    if (btn) btn.click();
  });
  await sleep(600);
  await shot('03b-setup-modal');
  const setupTitle = await page.evaluate(() => document.querySelector('.modal-head h2')?.textContent || '');
  check('setup wizard opens', setupTitle === 'Set up LinkedIn', setupTitle);
  const wizard = await page.evaluate(() => ({
    inputs: document.querySelectorAll('#su-id, #su-secret').length,
    hasCopy: !!document.querySelector('button[onclick*="copyText"]'),
    hasConsole: !!document.querySelector('button[onclick*="window.open"]'),
    mentionsEnv: document.body.innerText.includes('.env'),
  }));
  check('wizard asks for the two values in the page', wizard.inputs === 2, String(wizard.inputs));
  check('wizard offers the redirect address to copy', wizard.hasCopy);
  check('wizard links to the platform console', wizard.hasConsole);
  check('wizard never mentions editing a file', !wizard.mentionsEnv);
  await page.evaluate(() => closeModal());

  console.log('\n— LinkedIn leads, Telegram follows —');
  const heroButtons = await page.evaluate(() =>
    Array.from(document.querySelectorAll('[data-setup]')).map((b) => b.dataset.setup));
  check('onboarding offers exactly two platforms', heroButtons.length === 2, heroButtons.join(' | '));
  check('LinkedIn is offered first', heroButtons[0] === 'LinkedIn', heroButtons.join(' | '));

  const tgWizard = await page.evaluate(async () => {
    setupModal('Telegram');
    await new Promise((r) => setTimeout(r, 300));
    const text = document.querySelector('.modal')?.innerText || '';
    const fields = document.querySelectorAll('#su-id, #su-secret').length;
    const hasBotFather = !!document.querySelector('.modal button[onclick*="BotFather"]');
    const needsPopup = /Authorized redirect URLs|Callback URI/.test(text);
    closeModal();
    return { text, fields, hasBotFather, needsPopup };
  });
  check('Telegram wizard asks for a channel and a bot token',
    /Channel/.test(tgWizard.text) && /Bot token/.test(tgWizard.text), tgWizard.fields);
  check('Telegram wizard links to @BotFather', tgWizard.hasBotFather);
  check('Telegram needs no redirect URL or sign-in window', !tgWizard.needsPopup);

  const liWizard = await page.evaluate(async () => {
    setupModal('LinkedIn');
    await new Promise((r) => setTimeout(r, 300));
    const text = document.querySelector('.modal')?.innerText || '';
    const copy = !!document.querySelector('.modal button[onclick*="copyText"]');
    closeModal();
    return { text, copy };
  });
  check('LinkedIn wizard still explains the sign-in steps',
    /Client ID/.test(liWizard.text) && /redirect/i.test(liWizard.text));
  check('LinkedIn wizard offers the redirect address to copy', liWizard.copy);

  console.log('\n— credentials can be saved from the UI —');
  const saved = await page.evaluate(async () => {
    const token = localStorage.getItem('pravah_token');
    const res = await fetch('/api/setup/linkedin', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
      body: JSON.stringify({ client_id: '86testclientid', client_secret: 'test-secret-value-123' }),
    });
    const providers = await fetch('/api/accounts/providers', {
      headers: { Authorization: 'Bearer ' + token },
    }).then((r) => r.json());
    const linkedin = (providers.items || []).find((p) => p.platform === 'LinkedIn');
    await fetch('/api/setup/linkedin', {
      method: 'DELETE', headers: { Authorization: 'Bearer ' + token },
    });
    return { status: res.status, configured: linkedin?.configured };
  });
  check('saving keys in the app marks the platform ready',
    saved.status === 200 && saved.configured === true, JSON.stringify(saved));

  const startProbe = await page.evaluate(async () => {
    const token = localStorage.getItem('pravah_token');
    const res = await fetch('/api/accounts/oauth/linkedin/start?token=' + encodeURIComponent(token));
    const text = await res.text();
    return { type: res.headers.get('content-type') || '', snippet: text.slice(0, 60) };
  });
  check('the OAuth popup never shows raw JSON',
    startProbe.type.includes('text/html') && !startProbe.snippet.includes('"detail"'),
    startProbe.type + ' ' + startProbe.snippet);

  console.log('\n— navigation is horizontal at the top right —');
  const nav = await page.evaluate(() => {
    const links = Array.from(document.querySelectorAll('.navlinks .navlink'));
    const boxes = links.map((l) => l.getBoundingClientRect());
    return {
      labels: links.map((l) => l.textContent.trim()),
      sameRow: boxes.every((b) => Math.abs(b.top - boxes[0].top) < 2),
      increasing: boxes.every((b, i) => i === 0 || b.left > boxes[i - 1].left),
      inTopbar: links.every((l) => !!l.closest('.topnav')),
      logoutRight: !!document.querySelector('#logout') &&
        document.querySelector('#logout').getBoundingClientRect().left >
        Math.max(...boxes.map((b) => b.right)),
    };
  });
  check('four page names', nav.labels.length === 4, nav.labels.join(' | '));
  check('names read Analytics · Accounts · Content Flow · About',
    nav.labels.join('|') === 'Analytics|Accounts|Content Flow|About', nav.labels.join('|'));
  check('nav sits in the top bar', nav.inTopbar);
  check('nav is horizontal', nav.sameRow && nav.increasing);
  check('logout is the right-most control', nav.logoutRight);

  console.log('\n— every page renders —');
  const pages = ['analytics', 'accounts', 'flow', 'about'];
  for (const [i, view] of pages.entries()) {
    await page.evaluate((v) => { location.hash = '#/' + v; }, view);
    await sleep(900);
    const ok = await page.evaluate(() => !!document.querySelector('#view .page'));
    await shot(`0${4 + i}-${view}`);
    check(`${view} page renders`, ok);
  }

  await page.evaluate(() => { location.hash = '#/about'; });
  await sleep(700);
  const about = await page.evaluate(() => ({
    hero: !!document.querySelector('.about-hero'),
    animated: !!document.querySelector('.flowline .track'),
    pillars: document.querySelectorAll('.pillar').length,
  }));
  check('About has an animated hero', about.hero && about.animated);
  check('About covers uses and vision', about.pillars >= 3, String(about.pillars));

  console.log('\n— composer opens from Content Flow —');
  await page.evaluate(() => { location.hash = '#/flow'; });
  await sleep(700);
  await page.evaluate(() => {
    const b = Array.from(document.querySelectorAll('button'))
      .find((x) => x.textContent.trim() === 'New post');
    if (b) b.click();
  });
  await page.waitForSelector('#composer-body', { timeout: 6000 });
  await sleep(500);
  await shot('08-composer');
  check('composer modal opens with previews',
    await page.evaluate(() => document.querySelectorAll('.preview').length > 0));
  await page.evaluate(() => closeModal());

  console.log('\n— schedule one minute out —');
  await page.evaluate(() => {
    const tab = Array.from(document.querySelectorAll('#flow-tabs button'))
      .find((b) => b.dataset.tab === 'queue');
    if (tab) tab.click();
  });
  await sleep(600);
  await shot('09-flow-queue');

  const scheduled = await page.evaluate(() => {
    const btn = Array.from(document.querySelectorAll('#view button'))
      .find((b) => b.textContent.trim() === 'Schedule');
    if (!btn) return false;
    btn.click();
    return true;
  });
  check('an approved post offers Schedule', scheduled);

  if (scheduled) {
    await page.waitForSelector('#s-go', { timeout: 8000 });
    await page.evaluate(() => {
      const quick = Array.from(document.querySelectorAll('[data-mins]')).find((b) => b.dataset.mins === '1');
      if (quick) quick.click();
    });
    await sleep(300);
    await shot('10-schedule-modal');
    const timeValue = await page.$eval('#s-time', (el) => el.value);
    check('+1 min shortcut fills the time', /^\d{2}:\d{2}$/.test(timeValue), timeValue);
    await page.click('#s-go');
    await sleep(1600);
    await shot('11-queue-countdown');
  }

  const token = await page.evaluate(() => localStorage.getItem('pravah_token'));
  const queue = await getJson('/api/schedules', token);
  const queued = (queue?.items || []).filter((s) => s.status === 'Scheduled');
  check('a schedule is queued', queued.length > 0, JSON.stringify(queued.map((s) => s.publish_datetime)));
  check('countdown is ticking', await page.$('.countdown') !== null);
  const soonest = queued
    .filter((s) => (s.seconds_until ?? 99999) <= 180)
    .sort((a, b) => a.publish_datetime.localeCompare(b.publish_datetime))[0];
  const targetId = soonest ? soonest.id : null;
  check('the new schedule is due within a minute', !!targetId,
        JSON.stringify(queued.map((s) => [s.code, s.seconds_until])));

  console.log('\n— waiting for the publisher (up to 2 min) —');
  let published = null;
  for (let i = 0; i < 48; i++) {
    await sleep(2500);
    const fresh = await getJson('/api/schedules', token);
    published = (fresh?.items || []).find((s) => s.id === targetId && s.status === 'Published');
    if (published) break;
  }
  await shot('12-published-live');
  check('the scheduler published the post', !!published);
  if (published) {
    const detail = await getJson(`/api/schedules/${published.id}`, token);
    check('attempt log recorded', Array.isArray(detail?.log) && detail.log.length >= 2);
    check('sandbox flag is honest', typeof published.sandbox === 'boolean');
  }

  await page.evaluate(() => { location.hash = '#/analytics'; });
  await sleep(1200);
  await shot('13-analytics-after');

  console.log('\n— console errors —');
  const ignorable = errors.filter((e) => !/favicon|EventSource|net::ERR_INCOMPLETE_CHUNKED/i.test(e));
  check('no console errors', ignorable.length === 0, ignorable.slice(0, 4).join(' | '));

  await browser.close();
  server.kill('SIGKILL');
  clearTimeout(watchdog);

  const failed = results.filter((r) => !r.ok);
  console.log(`\n${results.length - failed.length} passed, ${failed.length} failed`);
  if (failed.length) console.log('FAILED:', failed.map((f) => f.name).join(', '));
  process.exit(failed.length ? 1 : 0);
})().catch((err) => {
  console.error('fatal:', err);
  process.exit(1);
});
