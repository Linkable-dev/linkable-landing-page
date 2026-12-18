// The product updates behind /whats-new. They are written and published in
// the ops app; its public list of the published ones is read here.
//
//   node tools/whats-new/feed.mjs --check    prints "changed" or "same"
//
// --check is the blog sync workflow's cheap look (blog-sync.yml): it compares
// the list as it is now with the one last synced
// (content/whats-new/sync-state.json) and never fails. It needs no packages
// and no secret: the list is public.
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
export const WHATS_NEW_DIR = path.join(ROOT, 'content', 'whats-new');
export const UPDATES_FILE = path.join(WHATS_NEW_DIR, 'updates.json');
export const STATE_FILE = path.join(WHATS_NEW_DIR, 'sync-state.json');
// The one place this address is written. WHATS_NEW_FEED_URL replaces it (a
// file:// address reads a local file, for trying a list without the network).
export const FEED_URL = process.env.WHATS_NEW_FEED_URL || 'https://linkable-ops.vercel.app/api/newsletter/updates';
const TIMEOUT_MS = 15_000;

const readJson = (p, fallback) => { try { return JSON.parse(fs.readFileSync(p, 'utf8')); } catch { return fallback; } };
export const hashOf = (text) => crypto.createHash('sha256').update(text).digest('hex');
export const lastHash = () => readJson(STATE_FILE, {}).hash || '';

/** The list's text as the ops app answers it. Throws a plain reason when it cannot be read. */
export async function fetchFeed(url = FEED_URL) {
  if (url.startsWith('file:')) return fs.readFileSync(fileURLToPath(url), 'utf8');
  let res;
  try {
    res = await fetch(url, { headers: { Accept: 'application/json', 'User-Agent': 'linkable-site-sync' }, signal: AbortSignal.timeout(TIMEOUT_MS) });
  } catch (e) {
    throw new Error(e.name === 'TimeoutError' ? 'no answer within 15 seconds' : 'it could not be reached', { cause: e });
  }
  if (!res.ok) throw new Error(`it answered ${res.status}`);
  return res.text();
}

const DAY = /^\d{4}-\d{2}-\d{2}$/;
const line = (v) => String(v ?? '').replace(/\s+/g, ' ').trim();
/**
 * The updates in the list's text, kept to the fields the page uses, newest
 * first. null when the text is not the list we expect (not JSON, no `updates`
 * array, or an entry without an id, a title or a day).
 */
export function parseFeed(text) {
  let body;
  try { body = JSON.parse(text); } catch { return null; }
  if (!body || !Array.isArray(body.updates)) return null;
  const out = [];
  for (const u of body.updates) {
    if (!u || typeof u !== 'object') return null;
    const id = line(u.id), title = line(u.title), day = line(u.published_on).slice(0, 10);
    if (!id || !title || !DAY.test(day)) return null;
    const anchor = /^[a-z][\w-]{0,40}$/i.test(u.anchor || '') ? u.anchor : `u-${id.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 8)}`;
    out.push({ id, anchor, title, summary: line(u.summary), url: line(u.url), published_on: day });
  }
  // Newest first; the list's own order decides within a day.
  return out.map((u, i) => [u, i]).sort((a, b) => (a[0].published_on < b[0].published_on ? 1 : a[0].published_on > b[0].published_on ? -1 : a[1] - b[1])).map((x) => x[0]);
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href && process.argv[2] === '--check') {
  try {
    console.log(hashOf(await fetchFeed()) === lastHash() ? 'same' : 'changed');
  } catch (e) {
    // Out of reach is not a change: the page keeps what it has.
    console.error(`What's new: the list of product updates was not read (${e.message}).`);
    console.log('same');
  }
}
