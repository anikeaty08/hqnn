// Walks the live site like a user and fails loudly when something is broken.
//   node e2e/smoke.mjs https://drugs.supratik24.tech [outDir]
// Creates one throwaway account and one project per run (named "smoke-…"). Needs: npm i -D playwright-core, and Edge or Chrome.
import { chromium } from 'playwright-core';
import fs from 'node:fs';

const BASE = (process.argv[2] || 'http://localhost:3000').replace(/\/$/, '');
const OUT = process.argv[3] || 'e2e/out';
fs.mkdirSync(OUT, { recursive: true });
const stamp = Date.now().toString(36);
const email = `smoke-${stamp}@entanglebio.test`;
const password = `Smoke-${stamp}-pw!`;

const results = [];
const check = (name, ok, detail = '') => { results.push({ name, ok: !!ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  · ' + detail : ''}`); };

const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'msedge', args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const pageErrors = [];
page.on('pageerror', (e) => pageErrors.push(String(e).slice(0, 160)));

const shot = (n) => page.screenshot({ path: `${OUT}/${n}.png` }).catch(() => {});
const bodyText = () => page.evaluate(() => document.body.innerText);
const MONEY = /\$\s?\d|\bcents?\b|Estimated cost|\bbudget\b/i;

async function visit(name, path, { expect = [], forbid = [], wait = 2500 } = {}) {
  const before = pageErrors.length;
  await page.goto(BASE + path, { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(wait);
  const text = await bodyText();
  await shot(name);
  for (const e of expect) check(`${name}: shows "${e}"`, text.toLowerCase().includes(e.toLowerCase()));
  for (const f of forbid) check(`${name}: does not show "${f}"`, !text.toLowerCase().includes(f.toLowerCase()));
  check(`${name}: no money text`, !MONEY.test(text), (text.match(MONEY) || [''])[0]);
  check(`${name}: no script errors`, pageErrors.length === before, pageErrors.slice(before).join(' | '));
  const alerts = (await page.locator('[role="alert"]').allInnerTexts()).map((t) => t.trim()).filter(Boolean);
  check(`${name}: no error banner`, alerts.length === 0, alerts.join(' | ').slice(0, 160));
  return text;
}

try {
  // sign up through the real form
  await page.goto(BASE + '/login', { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: /create an account/i }).click();
  await page.locator('input[autocomplete="name"]').fill('Smoke Test');
  await page.locator('input[type="email"]').fill(email);
  await page.locator('input[aria-label="Password"]').fill(password);
  await page.locator('button[type="submit"]').click();
  await page.waitForURL(/\/app/, { timeout: 30000 });
  check('sign up and land in the app', true, email);

  const home = await visit('overview', '/app', { expect: ['Smoke'] });
  check('overview: assistant card, no Discovery', /assistant/i.test(home) && !/propose a discovery plan/i.test(home));

  // a project to work in, created the way the UI does
  await visit('projects', '/app/projects');
  const apiBase = process.env.API_URL || BASE.replace('//drugs.', '//api.');
  check('API address', /^https?:\/\//.test(apiBase), apiBase);
  const created = await page.evaluate(async ({ apiBase, name }) => {
    const s = JSON.parse(localStorage.getItem('eb.session') || 'null');
    const r = await fetch(`${apiBase}/projects`, { method: 'POST', headers: { 'content-type': 'application/json', authorization: `Bearer ${s.token}` }, body: JSON.stringify({ name }) });
    return r.ok ? (await r.json()).id : `HTTP ${r.status}`;
  }, { apiBase, name: `smoke-${stamp}` });
  check('create a project', /^[0-9a-f-]{36}$/.test(String(created)), String(created));

  await visit('constraints', '/app/constraints', { expect: ['Oral drug', 'Drug-like', 'CNS-active'] });

  // predict a molecule and read the report
  await page.goto(BASE + '/app/predict', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(2000);
  const box = page.locator('textarea, input[type="text"]').first();
  await box.fill('CC(=O)Oc1ccccc1C(=O)O');
  await page.getByRole('button', { name: /predict|report|run/i }).first().click();
  await page.waitForTimeout(9000);
  const rep = await bodyText();
  await shot('predict-report');
  check('predict: a report appears for aspirin', /molecular weight|logp|solubility|report/i.test(rep));
  check('predict: no money text', !MONEY.test(rep));

  for (const [n, p, e] of [['jobs', '/app/jobs', []], ['screening', '/app/screening', ['screen']], ['studio', '/app/studio', ['generat']], ['docking', '/app/docking', ['dock']], ['lab', '/app/lab', ['quantum']], ['trash', '/app/trash', []], ['settings', '/app/settings', ['API keys', 'Memory']]]) {
    await visit(n, p, { expect: e, forbid: n === 'docking' ? ['Open a run'] : [] });
  }

  // the chat: one choice up front, the mode pill in the box after
  await visit('assistant', '/app/ask', { expect: ['Chat', 'Agent'] });
  await page.getByRole('tab', { name: 'Agent' }).click();
  await page.waitForTimeout(600);
  check('assistant: the mode pill appears with Agent on', await page.getByRole('button', { name: /^Normal/ }).count() > 0);
  await page.getByRole('button', { name: /^Normal/ }).first().click();
  const menu = await bodyText();
  check('assistant: Normal, Plan and Auto are offered', /Plan/.test(menu) && /Auto/.test(menu));
  await shot('assistant-agent');

  // removed things stay removed
  const gone = await page.goto(BASE + '/app/discovery', { waitUntil: 'domcontentloaded' });
  check('the old Discovery page is gone', gone.status() === 404, `HTTP ${gone.status()}`);
} catch (err) {
  check('the walkthrough finished', false, String(err).slice(0, 300));
  await shot('failure');
}

await browser.close();
const bad = results.filter((r) => !r.ok);
console.log(`\n${results.length - bad.length}/${results.length} checks passed`);
fs.writeFileSync(`${OUT}/results.json`, JSON.stringify(results, null, 2));
process.exit(bad.length ? 1 : 0);
