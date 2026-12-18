// Copies the published product updates from the ops app into
// content/whats-new/updates.json and renders /whats-new from them.
//
//   node tools/whats-new/sync.mjs
//
// The blog sync runs this too (tools/blog/sync.mjs), so the same workflow run
// and the same "Sync now" in the ops app refresh both. A list that cannot be
// read, or is not what we expect, changes nothing: the page keeps the updates
// it has and the run carries on.
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { FEED_URL, STATE_FILE, UPDATES_FILE, WHATS_NEW_DIR, fetchFeed, hashOf, parseFeed } from './feed.mjs';
import { buildWhatsNew } from '../design/build.mjs';

const ROOT = path.resolve(WHATS_NEW_DIR, '..', '..');
const PAGE = 'https://www.linkable.link/whats-new';

// Written only when the text differs, so a run with nothing new leaves no change to commit.
function writeIfChanged(file, text) {
  if (fs.existsSync(file) && fs.readFileSync(file, 'utf8') === text) return false;
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text);
  return true;
}
const json = (v) => JSON.stringify(v, null, 2) + '\n';

// The page's line in the sitemap carries the day of its newest update.
function updateSitemap(updates) {
  const file = path.join(ROOT, 'public', 'sitemap.xml');
  const xml = fs.readFileSync(file, 'utf8');
  const newest = updates[0]?.published_on;
  const entry = `  <url><loc>${PAGE}</loc>${newest ? `<lastmod>${newest}</lastmod>` : ''}</url>\n`;
  const at = new RegExp(`  <url><loc>${PAGE.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&')}</loc>[^\\n]*\\n`);
  writeIfChanged(file, at.test(xml) ? xml.replace(at, entry) : xml.replace('</urlset>', entry + '</urlset>'));
}

export async function syncWhatsNew() {
  let text;
  try {
    text = await fetchFeed();
  } catch (e) {
    console.log(`What's new: the list of product updates was not read (${e.message}), so the page keeps the updates it has.`);
    return { changed: false };
  }
  // Remembered whatever the answer was, so the workflow's ten-minute look
  // does not start a full run again and again over the same answer.
  writeIfChanged(STATE_FILE, json({ hash: hashOf(text) }));
  const updates = parseFeed(text);
  if (!updates) {
    console.log(`What's new: ${FEED_URL} did not answer a list of product updates, so the page keeps the updates it has.`);
    return { changed: false };
  }
  const changed = writeIfChanged(UPDATES_FILE, json({ updates }));
  const shown = await buildWhatsNew();
  updateSitemap(updates);
  console.log(`What's new: ${shown} product update(s) on the page${changed ? '' : ', nothing new'}.`);
  return { changed, shown };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await syncWhatsNew();
