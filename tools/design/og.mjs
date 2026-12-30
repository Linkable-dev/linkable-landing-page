// Draws the link-preview cards (Open Graph / Twitter, 1200x630) from the words
// in content/site.json, one per page of the design.
//
//   node tools/design/og.mjs            every card
//   OG_ONLY=home,pricing node tools/design/og.mjs
//
// Writes public/og/<page>.png and the Organization logo the structured data
// names (public/images/linkable-logo.png). Blog posts use their own photo.
// The three pages the design has no card for (what's new, the cookie policy and
// /bot) are added below.
//
// Needs Playwright with Chrome, which is not a dependency of this repo (CI never
// runs this). Point PLAYWRIGHT at an installed copy if `playwright` does not resolve.

import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const OUT = path.join(ROOT, 'public/og');
const { chromium } = await import(process.env.PLAYWRIGHT ? pathToFileURL(process.env.PLAYWRIGHT).href : 'playwright');
const { cards } = JSON.parse(fs.readFileSync(path.join(ROOT, 'content/site.json'), 'utf8'));
const CARDS = {
  ...cards,
  'whats-new.png': { title: 'What’s new at Linkable.', label: 'Product updates' },
  'legal-cookie-policy.png': { title: 'Cookie Policy', label: 'Linkable' },
  'bot.png': { title: 'LinkableBot', label: 'Our web crawler' },
};
const data = (f, type) => `data:${type};base64,${fs.readFileSync(path.join(ROOT, f)).toString('base64')}`;
const LOGO_ID = '80b30529819b26dcb496aacb1e20a743';
const logoFile = fs.readdirSync(path.join(ROOT, 'public/assets/site')).find((f) => f.startsWith(LOGO_ID));
const logo = data(`public/assets/site/${logoFile}`, logoFile.endsWith('.svg') ? 'image/svg+xml' : 'image/webp');
const font = data('public/assets/fonts/satoshi-variable.woff2', 'font/woff2');
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');

const html = ({ title, label }) => `<!doctype html><meta charset="utf-8"><style>
@font-face{font-family:Satoshi;src:url(${font}) format('woff2');font-weight:300 900}
*{box-sizing:border-box}body{margin:0;width:1200px;height:630px;background:#FFFEFB;font-family:Satoshi,sans-serif;color:#222222;padding:72px 80px;display:flex;flex-direction:column;justify-content:space-between}
img{height:40px;width:auto;align-self:flex-start}h1{margin:0;max-width:980px;font-size:84px;line-height:1.05;letter-spacing:-.04em;font-weight:500;text-wrap:balance}
.l{font-size:20px;font-weight:600;letter-spacing:.2em;text-transform:uppercase;color:#666563;margin-bottom:24px}
.b{display:flex;justify-content:space-between;border-top:1px solid #E8E6E1;padding-top:26px;font-size:24px;color:#666563}
</style><img src="${logo}"><div><div class="l">${esc(label)}</div><h1>${esc(title)}</h1></div><div class="b"><span>Creator marketing, built for growth.</span><span>linkable.link</span></div>`;

const only = (process.env.OG_ONLY || '').split(',').filter(Boolean);
const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
fs.mkdirSync(OUT, { recursive: true });
let n = 0;
for (const [file, card] of Object.entries(CARDS)) {
  if (only.length && !only.includes(file.replace('.png', ''))) continue;
  await page.setContent(html(card));
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(OUT, file) });
  n++;
}
await browser.close();
console.log(`${n} cards in public/og`);

if (!only.length) {
  fs.mkdirSync(path.join(ROOT, 'public/images'), { recursive: true });
  const out = path.join(ROOT, 'public/images/linkable-logo.png');
  execFileSync('magick', ['-background', 'none', '-density', '600', path.join(ROOT, 'public/assets/site', logoFile), '-resize', '791x', out]);
  console.log('logo', execFileSync('magick', ['identify', '-format', '%wx%h', out]).toString());
}
