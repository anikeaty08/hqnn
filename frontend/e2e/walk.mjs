// Manual-style walk: logs in as the demo user, does real things on a page, saves a screenshot per step.
//   node e2e/walk.mjs http://localhost:3000 e2e/out-walk page1,page2
import { chromium } from 'playwright-core';
import fs from 'node:fs';
const BASE = process.argv[2] || 'http://localhost:3000';
const OUT = process.argv[3] || 'e2e/out-walk';
const ONLY = (process.argv[4] || '').split(',').filter(Boolean);
fs.mkdirSync(OUT, { recursive: true });
const b = await chromium.launch({ channel: 'msedge', args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const p = await b.newPage({ viewport: { width: 1440, height: 950 } });
const errs = []; p.on('pageerror', (e) => errs.push(String(e).slice(0, 160)));
const snap = (n) => p.screenshot({ path: `${OUT}/${n}.png` });
const txt = () => p.evaluate(() => document.body.innerText);
await p.goto(BASE + '/login', { waitUntil: 'domcontentloaded' });
await p.getByRole('button', { name: /^sign in$/i }).first().click().catch(() => {});
await p.locator('input[type="email"]').fill(process.env.WALK_EMAIL || 'demo@example.com');
await p.locator('input[aria-label="Password"]').fill(process.env.WALK_PASSWORD || 'Demo-Local-2026!');
await p.locator('button[type="submit"]').click();
await p.waitForURL(/\/app/, { timeout: 30000 });
const steps = {
  async overview() { await p.goto(BASE + '/app'); await p.waitForTimeout(3000); await snap('overview'); },
  async projects() { await p.goto(BASE + '/app/projects'); await p.waitForTimeout(2500); await snap('projects'); await p.getByText('Demo project').first().click(); await p.waitForTimeout(3500); await snap('project-detail'); },
  async predict() {
    await p.goto(BASE + '/app/predict'); await p.waitForTimeout(2500); await snap('predict-0');
    await p.locator('textarea, input[type="text"]').first().fill('CC(C)Cc1ccc(cc1)C(C)C(=O)O');
    await p.getByRole('button', { name: /predict|run|report/i }).first().click(); await p.waitForTimeout(12000); await snap('predict-1');
  },
};
for (const [n, f] of Object.entries(steps)) { if (ONLY.length && !ONLY.includes(n)) continue; try { await f(); console.log('ok', n); } catch (e) { console.log('FAIL', n, String(e).slice(0, 200)); await snap('fail-' + n); } }
console.log('errors:', errs.length, errs.slice(0, 3).join(' | '));
await b.close();
