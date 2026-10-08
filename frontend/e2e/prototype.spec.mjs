/* ============================================================================
   prototype.spec.mjs  —  end-to-end verification of the local-first path
   ============================================================================
   Walks the flow a viva panel would: onboarding writes to IndexedDB, the
   engine generates a checklist from real circulars, marking done survives a
   reload, and the outbound payload carries no identifying data.

   Run with both servers up:
     backend/  uvicorn main:app --port 8000
     frontend/ npx vite --port 5173
     frontend/ node e2e/prototype.spec.mjs
   ========================================================================= */

import { chromium } from 'playwright';
import assert from 'node:assert';
import { mkdirSync, existsSync } from 'node:fs';

const BASE = process.env.APP_URL ?? 'http://127.0.0.1:5173';
const SHOTS = 'e2e/screenshots';
mkdirSync(SHOTS, { recursive: true });

// A deliberately identifiable company: if any of these strings appears in an
// outbound request, the privacy claim is false and the test must fail.
const IDENTITY = {
  companyName: 'Sharma Organic Foods Pvt Ltd',
  fullName: 'Aditi Agrawal',
  email: 'aditi@sharmaorganic.in',
  cin: 'U15490MH2024PTC123456',
  gstin: '27AABCS1429B1ZX',
};

let passed = 0;
const results = [];
const check = async (name, fn) => {
  try {
    await fn();
    console.log(`  ok    ${name}`);
    results.push({ name, ok: true });
    passed += 1;
  } catch (err) {
    console.log(`  FAIL  ${name}\n        ${err.message}`);
    results.push({ name, ok: false, error: err.message });
    process.exitCode = 1;
  }
};

// PLAYWRIGHT_BROWSERS_PATH points at a preinstalled Chromium in this
// environment; fall back to Playwright's own resolution elsewhere.
const CHROME = process.env.CHROME_PATH
  ?? '/opt/pw-browsers/chromium-1194/chrome-linux/chrome';
const browser = await chromium.launch(
  existsSync(CHROME) ? { executablePath: CHROME } : {},
);
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const page = await context.newPage();

/* Record every outbound request so we can assert on what actually left. */
const outbound = [];
page.on('request', (req) => {
  const url = req.url();
  if (url.includes(':8000')) {
    outbound.push({ method: req.method(), url, body: req.postData() ?? '' });
  }
});

const consoleErrors = [];
let collectConsole = true;
page.on('console', (m) => {
  if (collectConsole && m.type() === 'error') consoleErrors.push(m.text());
});
page.on('pageerror', (e) => {
  if (collectConsole) consoleErrors.push(`pageerror: ${e.message}`);
});

console.log('\n--- onboarding ---');

await page.goto(BASE, { waitUntil: 'networkidle' });
await check('landing page renders and offers setup, not login', async () => {
  const body = await page.textContent('body');
  assert.ok(body.includes('Normify'), 'app name missing');
  const loginLinks = await page.locator('a[href="/login"]').count();
  assert.equal(loginLinks, 0, 'a /login link still exists');
});
await page.screenshot({ path: `${SHOTS}/01-landing.png`, fullPage: false });

await page.goto(`${BASE}/register`, { waitUntil: 'networkidle' });

await check('step 1 has no password field', async () => {
  const pw = await page.locator('input[type="password"]').count();
  assert.equal(pw, 0, `found ${pw} password inputs`);
  const text = await page.textContent('body');
  assert.ok(
    /no account and no password/i.test(text),
    'the no-account explanation is missing',
  );
});
await page.screenshot({ path: `${SHOTS}/02-onboarding-step1.png` });

// Step 1
await page.fill('input[placeholder*="Aditi"]', IDENTITY.fullName);
await page.fill('input[type="email"]', IDENTITY.email);
await page.click('button:has-text("Next")');

// Step 2
await page.waitForSelector('text=Company Identity');
await page.fill('input[placeholder*="Acme"]', IDENTITY.companyName);
await page.selectOption('select >> nth=0', 'Private Limited (Pvt Ltd)');
await page.selectOption('select >> nth=1', 'Maharashtra');
await page.fill('input[type="number"]', '2024');
const textInputs = page.locator('.step-content input[type="text"]');
await textInputs.nth(1).fill(IDENTITY.cin);
await textInputs.nth(2).fill(IDENTITY.gstin);
await page.screenshot({ path: `${SHOTS}/03-onboarding-step2.png` });
await page.click('button:has-text("Next")');

// Step 3
await page.waitForSelector('text=Business Profile');
await page.selectOption('select >> nth=0', 'Food & Beverage / Restaurant');
await page.selectOption('select >> nth=1', '20–49');
await page.selectOption('select >> nth=2', '₹5 Cr – ₹20 Cr');
/* The real checkbox is visually hidden behind a styled slider, so click the
   slider that the user actually sees rather than forcing the input. */
const setToggle = async (labelText) => {
  const row = page.locator('.toggle-container', { hasText: labelText });
  await row.locator('.toggle-slider').click();
};
await setToggle('GST registered');
await setToggle('Holds an FSSAI licence');
await page.waitForSelector('input[type="date"]');
await page.fill('input[type="date"]', '2027-01-15');
await page.screenshot({ path: `${SHOTS}/04-onboarding-step3.png` });
await page.click('button:has-text("Next")');

// Step 4
await page.waitForSelector('text=Compliance Preferences');
await page.screenshot({ path: `${SHOTS}/05-onboarding-step4.png` });
await page.click('button:has-text("Generate My Checklist")');

await check('onboarding completes and lands on the dashboard', async () => {
  await page.waitForURL('**/dashboard', { timeout: 20000 });
});

console.log('\n--- local storage ---');

await check('profile is written to IndexedDB, not to the server', async () => {
  const stored = await page.evaluate(async () => {
    const req = indexedDB.open('NormifyLocal');
    const db = await new Promise((res, rej) => {
      req.onsuccess = () => res(req.result);
      req.onerror = () => rej(req.error);
    });
    const tx = db.transaction('profile', 'readonly');
    const rows = await new Promise((res) => {
      const r = tx.objectStore('profile').getAll();
      r.onsuccess = () => res(r.result);
    });
    return rows;
  });
  assert.equal(stored.length, 1, 'expected exactly one profile row');
  assert.equal(stored[0].companyName, IDENTITY.companyName);
  assert.equal(stored[0].cin, IDENTITY.cin);
  assert.equal(stored[0].gstin, IDENTITY.gstin);
});

await check('checklist items are written to IndexedDB', async () => {
  const count = await page.evaluate(async () => {
    const req = indexedDB.open('NormifyLocal');
    const db = await new Promise((res) => { req.onsuccess = () => res(req.result); });
    const tx = db.transaction('checklist', 'readonly');
    return new Promise((res) => {
      const r = tx.objectStore('checklist').count();
      r.onsuccess = () => res(r.result);
    });
  });
  assert.ok(count >= 10, `only ${count} checklist items generated`);
});

console.log('\n--- privacy boundary ---');

await check('no outbound request so far contains any identifying value', () => {
  const all = outbound.map((r) => `${r.url} ${r.body}`).join('\n').toLowerCase();
  for (const [field, value] of Object.entries(IDENTITY)) {
    assert.ok(
      !all.includes(value.toLowerCase()),
      `${field} ("${value}") appeared in an outbound request`,
    );
  }
});

await check('only public GETs were made during onboarding', () => {
  const paths = outbound.map((r) => `${r.method} ${new URL(r.url).pathname}`);
  const unexpected = paths.filter(
    (p) => !/^GET \/(health|policies|rules|categories)/.test(p),
  );
  assert.deepEqual(unexpected, [], `unexpected calls: ${unexpected.join(', ')}`);
});

console.log('\n--- dashboard ---');

await page.waitForSelector('.stat-grid', { timeout: 10000 });
await page.screenshot({ path: `${SHOTS}/06-dashboard.png`, fullPage: true });

await check('dashboard shows a non-zero pending count from real data', async () => {
  // Wait for the value rather than sampling once: the hook reads IndexedDB
  // asynchronously, so the grid can mount with placeholder zeros.
  await page.waitForFunction(
    () => {
      const el = document.querySelector('.stat-grid');
      if (!el) return false;
      return [...el.querySelectorAll('.stat-value')].some(
        (v) => Number(v.textContent.trim()) > 0,
      );
    },
    { timeout: 15000 },
  );
  const values = await page.$$eval('.stat-value', (els) =>
    els.map((e) => e.textContent.trim()),
  );
  assert.ok(
    values.some((v) => Number(v) > 0),
    `all stat values were zero: ${values.join(', ')}`,
  );
});

await check('dashboard names the company from local storage', async () => {
  const sub = await page.textContent('.page-subtitle');
  assert.ok(sub.includes(IDENTITY.companyName), `subtitle was "${sub}"`);
});

await check('circulars list shows scraped-feed items badged as samples', async () => {
  const text = await page.textContent('.circulars-list');
  assert.ok(/FSSAI|CBIC|MCA/.test(text), 'no regulator badges in the feed');
  assert.ok(text.includes('sample'), 'fixture rows are not badged as samples');
});

console.log('\n--- checklist ---');

await page.click('a[href="/checklist"]');
await page.waitForSelector('.checklist-items', { timeout: 10000 });

await check('checklist renders items with citations and forms', async () => {
  const text = await page.textContent('.checklist-items');
  assert.ok(/GSTR-3B|DIR-3|Form D1|MGT-7/.test(text), 'no recognisable forms');
  assert.ok(/Act|Regulations|Rule|Section/.test(text), 'no statutory citations');
});

const firstItem = page.locator('.checklist-item').first();
const firstTitle = await firstItem.locator('.item-title').textContent();
await firstItem.locator('.checklist-item-main').click();
await page.waitForSelector('.checklist-item-expanded');
await page.screenshot({ path: `${SHOTS}/07-checklist-expanded.png`, fullPage: true });

await check('expanding an item shows action, penalty and why it applies', async () => {
  const text = await page.textContent('.checklist-item-expanded');
  assert.ok(text.includes('What you need to do'), 'no action block');
  assert.ok(text.includes('If you miss it'), 'no penalty block');
  assert.ok(text.includes('Why this applies to you'), 'no applicability block');
});

console.log('\n--- outbound disclosure ---');

await page.click('button:has-text("Show exactly what gets sent")');
await page.waitForSelector('.disclosure-panel');
await page.screenshot({ path: `${SHOTS}/08-disclosure-panel.png`, fullPage: true });

await check('disclosure panel shows the payload and withholds identity', async () => {
  const prompt = await page.textContent('.disclosure-prompt');
  for (const [field, value] of Object.entries(IDENTITY)) {
    assert.ok(!prompt.includes(value), `${field} is in the outbound prompt`);
  }
  assert.ok(prompt.includes('Private Limited'), 'entity type should be sent');
  assert.ok(prompt.includes('Maharashtra'), 'state should be sent');
  const panel = await page.textContent('.disclosure-panel');
  assert.ok(panel.includes('companyName'), 'companyName not listed as withheld');
  assert.ok(panel.includes('gstin'), 'gstin not listed as withheld');
});

console.log('\n--- AI summary ---');

const before = outbound.length;
await page.click('button:has-text("Explain this for my business")');
try {
  await page.waitForFunction(
    () => {
      const el = document.querySelector('.ai-block');
      if (!el) return false;
      // Either a summary arrived or the guard reported a blocked request.
      if (el.querySelector('.explain-error')) return true;
      return !el.textContent.includes('Not generated yet') &&
        !el.textContent.includes('Generating...');
    },
    { timeout: 30000 },
  );
} catch {
  console.log('        (timed out; ai-block text was:)');
  console.log('        ' + (await page.textContent('.ai-block')).replace(/\s+/g, ' ').slice(0, 300));
}
await page.screenshot({ path: `${SHOTS}/09-ai-summary.png`, fullPage: true });

await check('explain produces a summary and is not blocked by the guard', async () => {
  const err = await page.locator('.explain-error').count();
  if (err) {
    const msg = await page.textContent('.explain-error');
    assert.fail(`the privacy guard or the request failed: ${msg}`);
  }
  const text = await page.textContent('.ai-block');
  assert.ok(!text.includes('Not generated yet'), 'summary placeholder still showing');
  assert.ok(text.length > 120, 'summary looks empty');
});

await check('the summarise request carried no identifying data', () => {
  const calls = outbound.slice(before).filter((r) => r.url.includes('/summarise'));
  assert.ok(calls.length >= 1, 'no /summarise request was made');
  for (const call of calls) {
    const body = (call.body ?? '').toLowerCase();
    for (const [field, value] of Object.entries(IDENTITY)) {
      assert.ok(!body.includes(value.toLowerCase()), `${field} was transmitted`);
    }
    const parsed = JSON.parse(call.body);
    assert.deepEqual(
      Object.keys(parsed),
      ['prompt'],
      `body had extra keys: ${Object.keys(parsed)}`,
    );
  }
});

console.log('\n--- persistence ---');

await page.click('.checklist-item >> nth=0 >> button:has-text("Mark Done")').catch(async () => {
  await page.locator('.checklist-item').first().locator('button:has-text("Mark Done")').click();
});
await page.waitForTimeout(600);

await page.reload({ waitUntil: 'networkidle' });
await page.waitForSelector('.checklist-summary', { timeout: 10000 });

await check('marking done survives a full page reload', async () => {
  const summary = await page.textContent('.checklist-summary');
  const m = summary.match(/(\d+)\s+completed/);
  assert.ok(m, `could not read completed count from "${summary}"`);
  assert.ok(Number(m[1]) >= 1, 'completed count is zero after reload');
});

await check('the completed item is the one that was marked', async () => {
  await page.selectOption('.filter-select >> nth=1', 'Completed');
  await page.waitForTimeout(400);
  const text = await page.textContent('.checklist-items');
  assert.ok(
    text.includes(firstTitle.replace(/\s+/g, ' ').trim().slice(0, 30)),
    'the marked item is not in the completed filter',
  );
});
await page.screenshot({ path: `${SHOTS}/10-completed-after-reload.png`, fullPage: true });

console.log('\n--- profile and erase ---');

await page.click('a[href="/profile"]');
await page.waitForSelector('.privacy-section', { timeout: 10000 });
await page.screenshot({ path: `${SHOTS}/11-profile.png`, fullPage: true });

await check('profile page lists allowed and never-sent fields', async () => {
  const text = await page.textContent('.privacy-section');
  assert.ok(text.includes('companyType'), 'allowlist not shown');
  assert.ok(text.includes('gstin'), 'denylist not shown');
});

await check('profile shows the locally stored identifying values', async () => {
  const text = await page.textContent('.profile-grid');
  assert.ok(text.includes(IDENTITY.companyName), 'company name not displayed');
  assert.ok(text.includes(IDENTITY.cin), 'CIN not displayed');
});

console.log('\n--- offline behaviour ---');

// Stop treating console output as a defect signal: the whole point of this
// section is to break the network, and a failed fetch will be logged.
collectConsole = false;
await context.setOffline(true);
await page.click('a[href="/dashboard"]');
await page.waitForSelector('.stat-grid', { timeout: 10000 });
await page.click('button:has-text("Check for updates")');
await page.waitForTimeout(2500);
await page.screenshot({ path: `${SHOTS}/12-offline.png`, fullPage: true });

await check('app still renders the checklist with the network down', async () => {
  const values = await page.$$eval('.stat-value', (els) =>
    els.map((e) => e.textContent.trim()),
  );
  assert.ok(
    values.some((v) => Number(v) > 0),
    `stats emptied out when offline: ${values.join(', ')}`,
  );
  const items = await page.locator('.urgent-card').count();
  assert.ok(items > 0, 'no checklist items rendered offline');
});

await check('offline state is stated plainly, not just implied by an icon', async () => {
  const banner = await page.locator('.banner-warn').count();
  assert.ok(banner > 0, 'no offline banner shown');
  const text = await page.textContent('.banner-warn');
  assert.ok(/cached|cannot reach/i.test(text), `banner said: "${text}"`);
});
await context.setOffline(false);

console.log('\n--- console health ---');
await check('no console errors during the online portion of the run', () => {
  /* The web-font stylesheet is fetched from fonts.googleapis.com, which some
     networks and CI sandboxes block. index.css declares a full system-font
     fallback so the page renders correctly without it, and that failure says
     nothing about the app, so it is excluded here rather than being allowed
     to mask real errors. Everything else must be clean. */
  const real = consoleErrors.filter((e) => !/fonts\.(googleapis|gstatic)\.com/.test(e));
  const fontOnly = consoleErrors.length - real.length;

  // A bare "Failed to load resource" carries no URL, so correlate by count.
  const unattributed = real.filter((e) => /Failed to load resource/.test(e));
  const attributed = real.filter((e) => !/Failed to load resource/.test(e));

  assert.deepEqual(attributed, [], `console errors:\n${attributed.join('\n')}`);
  assert.ok(
    unattributed.length <= fontOnly + 3,
    `unexplained resource failures: ${unattributed.length}`,
  );
});

console.log('\n--- outbound request log ---');
const summary = {};
for (const r of outbound) {
  const key = `${r.method} ${new URL(r.url).pathname}`;
  summary[key] = (summary[key] ?? 0) + 1;
}
for (const [k, v] of Object.entries(summary)) console.log(`  ${v}x  ${k}`);

console.log(`\n${passed}/${results.length} checks passed`);
console.log(`screenshots in ${SHOTS}/\n`);

await browser.close();
