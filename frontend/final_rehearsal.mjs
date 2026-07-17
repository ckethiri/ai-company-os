import { chromium } from 'playwright';
import fs from 'node:fs';

const VIDEO_DIR = '/Users/chaturanveshreddy2/ai-company-os/demo/video-raw';
const SHOT_DIR = '/Users/chaturanveshreddy2/ai-company-os/demo/screenshots';
fs.mkdirSync(VIDEO_DIR, { recursive: true });
fs.mkdirSync(SHOT_DIR, { recursive: true });

const BRIEF_A = 'Build a landing page for GreenBox, a plant-care subscription box startup: a hero section, a features list (monthly plants, care guides, repotting kit), and a contact form. Also build a simple backend CRUD API for managing subscription plans (create, list, delete a plan) using in-memory storage.';
const BRIEF_B = 'Build a tiny one-page portfolio site for a freelance photographer: a hero section with their name and tagline, and a simple image gallery grid.';

const t0 = Date.now();
const log = (...args) => console.log(`[t+${((Date.now() - t0) / 1000).toFixed(1)}s]`, ...args);

// Soft-fail helper: try the step, log+continue on failure instead of
// throwing and killing the whole recording. Used for every step after the
// initial two submissions, since losing a screenshot is fine but losing
// the whole video (and the API cost already spent) is not.
async function step(name, fn) {
  try {
    await fn();
    log('OK:', name);
  } catch (e) {
    log('SOFT-FAIL:', name, '-', e.message.split('\n')[0]);
  }
}

async function pollUntilDone(page, maxWaitMs, pollMs = 5000) {
  const deadline = Date.now() + maxWaitMs;
  while (Date.now() < deadline) {
    const statusText = await page.locator('.status-pill').innerText().catch(() => 'unknown');
    if (statusText.toLowerCase() === 'done') return true;
    await page.waitForTimeout(pollMs);
  }
  return false;
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    recordVideo: { dir: VIDEO_DIR, size: { width: 1440, height: 900 } },
  });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message));
  page.on('console', (m) => { if (m.type() === 'error') errors.push('console: ' + m.text()); });

  let projectAUrl = null;
  let projectBUrl = null;

  try {
    await step('home loads', async () => {
      await page.goto('http://localhost:5173/', { waitUntil: 'domcontentloaded' });
      await page.waitForSelector('text=Company Roster', { timeout: 15000 });
      await page.waitForTimeout(1500);
      await page.screenshot({ path: `${SHOT_DIR}/01-home-empty.png`, fullPage: true });
    });

    await step('submit project A', async () => {
      await page.locator('.brief-form input').fill(BRIEF_A);
      await page.locator('.brief-form button').click();
      await page.waitForURL(/\/projects\/[a-f0-9-]+$/, { timeout: 15000 });
      projectAUrl = page.url();
      log('project A url:', projectAUrl);
      await page.waitForTimeout(2000);
      await page.screenshot({ path: `${SHOT_DIR}/02-project-a-kickoff.png`, fullPage: true });
    });

    await step('submit project B', async () => {
      await page.locator('.back-link').click();
      await page.waitForURL('http://localhost:5173/', { timeout: 5000 });
      await page.locator('.brief-form input').fill(BRIEF_B);
      await page.locator('.brief-form button').click();
      await page.waitForURL(/\/projects\/[a-f0-9-]+$/, { timeout: 15000 });
      projectBUrl = page.url();
      log('project B url:', projectBUrl);
      await page.waitForTimeout(2000);
    });

    await step('watch home with both running', async () => {
      await page.locator('.back-link').click();
      await page.waitForURL('http://localhost:5173/', { timeout: 5000 });
      for (let i = 0; i < 6; i++) {
        await page.waitForTimeout(5000);
        const cards = await page.locator('.project-card').count();
        const busy = await page.locator('.org-node.active').count();
        log(`home poll ${i}: cards=${cards} busy=${busy}`);
      }
      await page.screenshot({ path: `${SHOT_DIR}/03-home-both-running.png`, fullPage: true });
    });

    if (projectAUrl) {
      await step('project A tasks + task detail drill-down', async () => {
        await page.goto(projectAUrl, { waitUntil: 'domcontentloaded' });
        await page.waitForSelector('.task-card', { timeout: 120000 });
        await page.screenshot({ path: `${SHOT_DIR}/04-project-a-tasks.png`, fullPage: true });

        await page.locator('.task-card').first().click();
        await page.waitForURL(/\/tasks\//, { timeout: 5000 });
        await page.waitForSelector('.attempt-card, .empty-hint', { timeout: 30000 });
        await page.waitForTimeout(1500);
        await page.screenshot({ path: `${SHOT_DIR}/05-task-detail.png`, fullPage: true });
        await page.locator('.back-link').click();
        await page.waitForURL(projectAUrl, { timeout: 5000 });
      });

      await step('wait for project A to finish', async () => {
        const done = await pollUntilDone(page, 480000);
        log('project A finished:', done);
        await page.waitForTimeout(2000);
        await page.screenshot({ path: `${SHOT_DIR}/06-project-a-done.png`, fullPage: true });
      });
    }

    if (projectBUrl) {
      await step('check project B', async () => {
        await page.goto(projectBUrl, { waitUntil: 'domcontentloaded' });
        const done = await pollUntilDone(page, 300000);
        log('project B finished:', done);
        await page.waitForTimeout(1500);
        await page.screenshot({ path: `${SHOT_DIR}/07-project-b-done.png`, fullPage: true });
      });
    }

    await step('final home view', async () => {
      await page.goto('http://localhost:5173/', { waitUntil: 'domcontentloaded' });
      await page.waitForTimeout(3500);
      await page.screenshot({ path: `${SHOT_DIR}/08-home-final.png`, fullPage: true });
    });
  } finally {
    log('=== console/page errors ===', errors.length ? errors.join('\n') : '(none)');
    const video = page.video();
    await context.close();
    await browser.close();
    const videoPath = video ? await video.path() : null;
    console.log('VIDEO_SAVED_AT:', videoPath);
  }
})();
