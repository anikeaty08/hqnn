// Looks at the pages the other walkthroughs skip: Constraints, Trash, a shared link, an invitation, the notification bell, Ctrl+K.
//   API_URL=https://api.supratik24.tech node e2e/pages2.mjs https://drugs.supratik24.tech e2e/out-pages2
import { chromium } from 'playwright-core';
import fs from 'node:fs';

const BASE = (process.argv[2] || 'http://localhost:3000').replace(/\/$/, '');
const API = process.env.API_URL || BASE.replace('//drugs.', '//api.');
const OUT = process.argv[3] || 'e2e/out-pages2';
fs.mkdirSync(OUT, { recursive: true });
const stamp = Date.now().toString(36);
const results = [];
const check = (n, ok, d = '') => { results.push({ name: n, ok: !!ok }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n}${d ? '  · ' + String(d).slice(0, 200) : ''}`); };
const j = async (method, path, token, body) => { const r = await fetch(API + path, { method, headers: { 'content-type': 'application/json', ...(token ? { authorization: `Bearer ${token}` } : {}) }, body: body ? JSON.stringify(body) : undefined }); return { status: r.status, body: r.status === 204 ? null : await r.json().catch(() => null) }; };

const pw = `Pg2-${stamp}-pw!`;
const A = { email: `pg2a-${stamp}@example.com` }, B = { email: `pg2b-${stamp}@example.com` };
for (const u of [A, B]) { const s = await j('POST', '/auth/signup', null, { email: u.email, password: pw, name: 'Pages Tester' }); u.token = s.body?.access_token || s.body?.token; }
check('two test accounts created', A.token && B.token);
const proj = (await j('POST', '/projects', A.token, { name: `pages-${stamp}` })).body;
const mol = (await j('POST', `/projects/${proj.id}/molecules`, A.token, { smiles: 'CC(=O)Oc1ccccc1C(=O)O', name: 'Aspirin' })).body;
const mol2 = (await j('POST', `/projects/${proj.id}/molecules`, A.token, { smiles: 'CC(C)Cc1ccc(cc1)C(C)C(=O)O', name: 'Ibuprofen' })).body;
const share = await j('POST', '/share', A.token, { project_id: proj.id, days: 7 });
check('share link created', share.status === 201 && share.body?.token, share.status);
const spare = (await j('POST', '/projects', A.token, { name: `trash-me-${stamp}` })).body;
const del = await j('DELETE', `/projects/trash/project/${spare.id}`, A.token);
check('a project moved to Trash', del.status === 204, del.status);
const inv = await j('POST', `/projects/${proj.id}/members`, A.token, { email: B.email, role: 'viewer' });
check('invitation sent to the second account', inv.status === 201, inv.status);

const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'msedge' });
const errors = [];
async function asUser(u) {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 950 } });
  const page = await ctx.newPage();
  page.on('pageerror', (e) => errors.push(String(e).slice(0, 160)));
  await page.goto(BASE + '/login', { waitUntil: 'domcontentloaded' });
  await page.locator('input[type="email"]').fill(u.email);
  await page.locator('input[aria-label="Password"]').fill(pw);
  await page.locator('button[type="submit"]').click();
  await page.waitForURL(/\/app/, { timeout: 30000 });
  return page;
}
const text = (p) => p.evaluate(() => document.body.innerText);
const until = (p, re, ms = 40000) => p.waitForFunction((src) => new RegExp(src, 'i').test(document.body.innerText), re.source, { timeout: ms }).catch(() => {});

const a = await asUser(A);
await a.goto(BASE + '/app/constraints', { waitUntil: 'domcontentloaded' }); await until(a, /CNS-active/); await a.waitForTimeout(500);
let t = await text(a); await a.screenshot({ path: `${OUT}/constraints.png` });
check('Constraints: page loads with presets', /constraint/i.test(t) && /Oral|Lead|Fragment|preset/i.test(t), t.slice(0, 80).replace(/\s+/g, ' '));
check('Constraints: no money text', !/\$\s?\d|\bcents?\b/i.test(t));

await a.goto(BASE + '/app/trash', { waitUntil: 'domcontentloaded' }); await until(a, new RegExp(`trash-me-${stamp}|nothing|empty`)); await a.waitForTimeout(500);
t = await text(a); await a.screenshot({ path: `${OUT}/trash.png` });
check('Trash: the deleted project is listed', new RegExp(`trash-me-${stamp}`).test(t), t.slice(0, 100).replace(/\s+/g, ' '));
const restore = a.getByRole('button', { name: /restore/i }).first();
if (await restore.count()) { await restore.click(); await a.waitForTimeout(2500); t = await text(a); await a.screenshot({ path: `${OUT}/trash-after-restore.png` }); check('Trash: restore works', !new RegExp(`trash-me-${stamp}`).test(t) || /restored/i.test(t)); } else check('Trash: restore button present', false);

await a.goto(BASE + '/app', { waitUntil: 'domcontentloaded' }); await a.waitForTimeout(2500);
await a.keyboard.press('Control+k'); await a.waitForTimeout(1200); await a.screenshot({ path: `${OUT}/ctrl-k.png` });
t = await text(a);
check('Ctrl+K opens the command palette', await a.locator('[role="dialog"], [role="combobox"], input[placeholder*="Search" i], input[placeholder*="Jump" i]').count() > 0, '');
await a.keyboard.type('docking'); await a.waitForTimeout(800); await a.screenshot({ path: `${OUT}/ctrl-k-typed.png` });
await a.keyboard.press('Enter'); await a.waitForTimeout(2500);
check('Ctrl+K: Enter navigates to the Docking page', /\/app\/docking/.test(a.url()), a.url());

const shared = await browser.newPage({ viewport: { width: 1440, height: 950 } });
shared.on('pageerror', (e) => errors.push(String(e).slice(0, 160)));
await shared.goto(`${BASE}/s/${share.body.token}`, { waitUntil: 'domcontentloaded' }); await until(shared, new RegExp(`pages-${stamp}`)); await shared.waitForTimeout(500);
t = await text(shared); await shared.screenshot({ path: `${OUT}/shared.png` });
check('Shared link: opens without signing in and shows the project', new RegExp(`pages-${stamp}`).test(t), t.slice(0, 100).replace(/\s+/g, ' '));
const bad = await browser.newPage(); await bad.goto(`${BASE}/s/not-a-real-token`, { waitUntil: 'domcontentloaded' }); await until(bad, /not found|expired|no longer|invalid|link/);
check('Shared link: a wrong token shows a clear message, not a crash', /not found|expired|no longer|invalid/i.test(await text(bad)), (await text(bad)).slice(0, 80).replace(/\s+/g, ' '));

const b = await asUser(B);
await b.waitForTimeout(2500);
const bell = b.locator('button[aria-label*="otification" i]').first();
if (await bell.count()) { await bell.click(); await b.waitForTimeout(1500); await b.screenshot({ path: `${OUT}/bell.png` }); t = await text(b); check('Notification bell: opens a list', /notification|invit|nothing|no new/i.test(t), ''); await b.keyboard.press('Escape'); } else check('Notification bell: button found', false);
await b.goto(`${BASE}/app/invite/${proj.id}`, { waitUntil: 'domcontentloaded' }); await b.waitForTimeout(3500);
t = await text(b); await b.screenshot({ path: `${OUT}/invite.png` });
check('Invitation page: shows the join prompt', /Join a project|invited|Accept/i.test(t), t.slice(0, 100).replace(/\s+/g, ' '));
const accept = b.getByRole('button', { name: /accept/i }).first();
if (await accept.count()) { await accept.click(); await b.waitForTimeout(3000); await b.screenshot({ path: `${OUT}/invite-accepted.png` }); check('Invitation: after accepting, the project is in the workspace', /pages-/.test(await text(b)) || /\/app\/projects\//.test(b.url()), b.url()); } else check('Invitation: accept button present', false);

check('no script errors on any of these pages', errors.length === 0, errors.slice(0, 3).join(' | '));
await browser.close();
const bads = results.filter((r) => !r.ok);
console.log(`\n${results.length - bads.length}/${results.length} checks passed`);
process.exit(bads.length ? 1 : 0);
