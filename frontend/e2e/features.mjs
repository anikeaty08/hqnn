// Deep feature walkthrough in a real browser: a real docking run with the 3D viewer, chat, memory, plan mode and approvals.
//   API_URL=http://localhost:8000 node e2e/features.mjs http://localhost:3000 [outDir]
// Needs the API plus cpu and heavy workers, and a model key for the chat steps.
import { chromium } from 'playwright-core';
import fs from 'node:fs';

const BASE = (process.argv[2] || 'http://localhost:3000').replace(/\/$/, '');
const API = process.env.API_URL || BASE.replace('//drugs.', '//api.');
const OUT = process.argv[3] || 'e2e/out-features';
fs.mkdirSync(OUT, { recursive: true });
const stamp = Date.now().toString(36);
const results = [];
const check = (n, ok, d = '') => { results.push({ name: n, ok: !!ok, detail: d }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${n}${d ? '  · ' + String(d).slice(0, 220) : ''}`); };

const browser = await chromium.launch({ channel: process.env.PW_CHANNEL || 'msedge', args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const errors = [];
page.on('pageerror', (e) => errors.push(String(e).slice(0, 200)));
const shot = (n) => page.screenshot({ path: `${OUT}/${n}.png` }).catch(() => {});
const text = () => page.evaluate(() => document.body.innerText);
const token = () => page.evaluate(() => JSON.parse(localStorage.getItem('eb.session') || 'null')?.token);
const apiCall = (method, path, body) => page.evaluate(async ({ API, method, path, body }) => {
  const s = JSON.parse(localStorage.getItem('eb.session') || 'null');
  const r = await fetch(API + path, { method, headers: { 'content-type': 'application/json', authorization: `Bearer ${s.token}` }, body: body ? JSON.stringify(body) : undefined });
  return { status: r.status, body: r.status === 204 ? null : await r.json().catch(() => null) };
}, { API, method, path, body });
const step = async (name, fn) => { try { await fn(); } catch (e) { check(`${name}: did not complete`, false, String(e).slice(0, 240)); await shot(`fail-${name.replace(/\W+/g, '-')}`); } };

async function sendMessage(msg, { timeout = 150000 } = {}) {
  const box = page.locator('textarea[aria-label="Message"]');
  await box.fill(msg);
  await page.getByRole('button', { name: 'Send' }).click();
  await page.waitForTimeout(1500);
  await page.waitForFunction(() => { const b = document.querySelector('button[aria-label="Send"]'); const t = document.querySelector('textarea[aria-label="Message"]'); return t && !/Working/.test(t.placeholder || ''); }, null, { timeout }).catch(() => {});
  await page.waitForTimeout(800);
  return text();
}

await step('sign-up', async () => {
  await page.goto(BASE + '/login', { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: /create an account/i }).click();
  await page.locator('input[autocomplete="name"]').fill('Feature Tester');
  await page.locator('input[type="email"]').fill(`feat-${stamp}@example.com`);
  await page.locator('input[aria-label="Password"]').fill(`Feat-${stamp}-pw!`);
  await page.locator('button[type="submit"]').click();
  await page.waitForURL(/\/app/, { timeout: 30000 });
  check('sign up through the form', true);
});

let projectId;
await step('seed', async () => {
  const p = await apiCall('POST', '/projects', { name: `features-${stamp}` });
  projectId = p.body?.id;
  check('create a project', !!projectId, p.status);
  const m = await apiCall('POST', `/projects/${projectId}/molecules`, { smiles: 'CC(=O)Oc1ccccc1C(=O)O', name: 'Aspirin', label: 'Aspirin' });
  check('add a molecule', m.status === 201, m.status);
  const t = await apiCall('POST', `/projects/${projectId}/targets`, { name: 'HIV-1 protease', pdb_ids: ['1HSG'] });
  check('add a target', t.status === 201, t.status);
});

await step('docking', async () => {
  await page.goto(BASE + '/app/docking', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(3000);
  await page.getByRole('button', { name: /Aspirin/ }).first().click();
  await page.locator('input[placeholder="4IVT"]').fill('1HSG');
  await page.getByRole('button', { name: 'Start docking' }).click();
  check('docking: started from the page', true);
  const viewer = page.locator('[aria-label="3D view of the docked pose"]');
  await viewer.waitFor({ timeout: 300000 });  // appears only once the run has succeeded and has a pose
  await viewer.scrollIntoViewIfNeeded();
  await page.waitForTimeout(6000);
  const t = await text();
  check('docking: finishes with a score', /kcal\/mol/.test(t) && /[-−]\d+\.\d+/.test(t), (t.match(/Best score[\s\S]{0,40}/i) || [''])[0].replace(/\s+/g, ' '));
  check('docking: contacts table', /residue/i.test(t));
  const hasCanvas = await viewer.locator('canvas').count();
  check('3D viewer: a canvas is created', hasCanvas > 0, `${hasCanvas} canvas`);
  const png = await viewer.screenshot();
  fs.writeFileSync(`${OUT}/viewer.png`, png);
  // the picture must contain real content, not a blank white box
  const nonWhite = await page.evaluate(async (b64) => {
    const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
    const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
    const x = c.getContext('2d'); x.drawImage(img, 0, 0);
    const d = x.getImageData(0, 0, c.width, c.height).data; let n = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i] < 235 || d[i + 1] < 235 || d[i + 2] < 235) n++;
    return n / (d.length / 4);
  }, png.toString('base64'));
  check('3D viewer: shows molecules, not a blank box', nonWhite > 0.02, `${(nonWhite * 100).toFixed(1)}% of pixels drawn`);
  await page.getByRole('button', { name: 'Show surface' }).click();
  await page.waitForTimeout(1500);
  check('3D viewer: surface toggle works', await page.getByRole('button', { name: 'Hide surface' }).count() > 0);
  await page.getByRole('button', { name: 'Reset view' }).click();
  const [video] = await Promise.all([
    page.waitForEvent('download', { timeout: 30000 }).catch(() => null),
    page.getByRole('button', { name: 'Record turntable' }).click(),
  ]);
  let videoBytes = 0;
  if (video) { const path = await video.path(); videoBytes = fs.statSync(path).size; fs.copyFileSync(path, `${OUT}/turntable.webm`); }
  check('3D viewer: "Record turntable" downloads a video', !!video && videoBytes > 20000, video ? `${video.suggestedFilename()} ${videoBytes} bytes` : 'no download');
  await shot('docking-viewer');
  check('docking: no "Open a run" tab, no money text', !/Open a run/.test(t) && !/\$\s?\d|\bcents?\b/i.test(t));
});

await step('chat', async () => {
  await page.goto(BASE + '/app/ask', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(2500);
  let t = await sendMessage('What does logP tell me about a drug candidate? Two sentences.');
  check('chat: answers a plain question', /lipophil|partition|fat|membrane/i.test(t), '');
  await shot('chat-answer');
  t = await sendMessage('Remember that I work on BACE-1 inhibitors');
  check('memory: "Memory updated" appears with Undo', /Memory updated/.test(t) && /Undo/.test(t));
  await shot('chat-memory');
  await page.goto(BASE + '/app/settings', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(2500);
  check('memory: the fact is listed in Settings', /BACE-1/i.test(await text()));
});

await step('agent-plan', async () => {
  await page.goto(BASE + '/app/ask', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(2500);
  await page.getByRole('button', { name: /New chat/ }).first().click().catch(() => {});
  await page.getByRole('tab', { name: 'Agent' }).click();
  await page.getByRole('button', { name: /^Normal/ }).first().click();
  await page.getByRole('menuitemradio', { name: /Plan/ }).click();
  const t = await sendMessage('Generate 10 candidates from aspirin that satisfy my Oral drug constraints, then dock the best one into 1HSG', { timeout: 200000 });
  await shot('agent-plan');
  check('agent plan mode: a task list is written', /approve, ask me at each step/i.test(t) || /task/i.test(t), '');
  check('agent plan mode: asks for approval', /Approve, ask me at each step/i.test(t));
  check('agent plan mode: no job ran yet', !/Running|Queued/.test(t));
  check('agent plan mode: it knows the active project', !/not linked to a project/i.test(t), '');
});

await step('agent-normal', async () => {
  await page.getByRole('button', { name: 'Approve, ask me at each step' }).click();
  // the agent now works through the list; each action pauses for approval
  const deadline = Date.now() + 240000;
  let approvals = 0;
  while (Date.now() < deadline) {
    const ap = page.getByRole('button', { name: 'Approve', exact: true });
    if (await ap.count()) { await shot(`agent-approval-${approvals}`); await ap.first().click(); approvals++; await page.waitForTimeout(2500); continue; }
    const q = page.locator('text=The agent needs a choice');
    if (await q.count()) { await page.locator('button.rounded-xl').first().click(); await page.waitForTimeout(2500); continue; }
    const busy = await page.locator('textarea[aria-label="Message"]').getAttribute('placeholder');
    if (!/Working/.test(busy || '') && approvals > 0) break;
    await page.waitForTimeout(3000);
  }
  const t = await text();
  await shot('agent-final');
  check('agent normal mode: stopped to ask before acting', approvals > 0, `${approvals} approvals`);
  check('agent normal mode: finished with an answer', t.length > 800, `${t.length} chars on screen`);
  check('agent: no "I will notify you" promises', !/I(?:'ll| will) (notify|message|let you know)/i.test(t));
});

check('no script errors during the whole walkthrough', errors.length === 0, errors.slice(0, 3).join(' | '));
await browser.close();
const bad = results.filter((r) => !r.ok);
console.log(`\n${results.length - bad.length}/${results.length} checks passed`);
fs.writeFileSync(`${OUT}/results.json`, JSON.stringify(results, null, 2));
process.exit(bad.length ? 1 : 0);
