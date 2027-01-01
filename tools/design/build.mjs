// Renders the site's pages from the design templates (src/design/pages/*).
//
//   node tools/design/build.mjs            every page
//   node tools/design/build.mjs static     every page with an address of its own, and the Help Centre guides
//   node tools/design/build.mjs blog       blog index + every post (content/blog)
//   node tools/design/build.mjs legal      the legal documents and /bot (content/legal/documents.json)
//   node tools/design/build.mjs whats-new  the product updates page (content/whats-new/updates.json)
//
// Each page is its template rendered by src/design/render.js with the values its
// logic class (src/design/pages/<key>/state.js) produces before any interaction,
// so a crawler or a visitor without JavaScript gets exactly the first frame the
// browser runtime draws. Pages fed by content (blog, posts, legal, what's new) also embed
// that content as JSON in #lk-data, which the runtime reads back.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { compile, render } from '../../src/design/render.js';
import { tagLink } from '../../src/design/links.js';
import { AUTHOR, CONTENT, SITE, esc, fmtDate, heroInfo, readJson, renderArticle, wordCount } from '../blog/lib.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
// Home and pricing pick £, € or $ from the visitor's time zone. Render the
// first frame in UTC (US dollars, the design's fallback) whoever builds it;
// the browser switches to the visitor's currency when the runtime starts.
process.env.TZ = 'UTC';
const TRACKING = fs.readFileSync(path.join(ROOT, 'tools/design/tracking.html'), 'utf8');
// Link-preview cards rendered by tools/design/og.mjs (1200x630).
const OG = (name) => ({ image: `/og/${name}.png`, imageW: 1200, imageH: 630 });

// Every page the design draws at an address of its own. Its title, description,
// social card and JSON-LD come from the design file (import.py, meta.json).
// Pages without an address are templates: articles, guides, legal documents.
const PAGES_DIR = path.join(ROOT, 'src/design/pages');
const metaOf = (key) => readJson(path.join(PAGES_DIR, key, 'meta.json'), null);
const SITE_FACTS = readJson(path.join(ROOT, 'content/site.json'), null);
const FED = new Set(['blog']); // rendered with their content below
const STATIC = fs.readdirSync(PAGES_DIR).sort().map(metaOf).filter((m) => m?.url && !FED.has(m.key))
  .map((m) => ({ ...m, image: m.ogImage, imageAlt: m.ogAlt, imageW: 1200, imageH: 630, file: m.url === '/' ? 'index.html' : m.url === '/404' ? '404.html' : `${m.url.slice(1)}/index.html` }));

function head({ key, url, title, description, image, imageW, imageH, imageAlt = title, ogTitle = title, ogDescription = description, type = 'website', robots = 'index, follow, max-image-preview:large, max-snippet:-1', extra = '' }) {
  const canonical = SITE + url;
  const img = SITE + image;
  // One stylesheet per page: page.css carries every style (import.py).
  const css = [`/src/design/pages/${key}/page.css`, '/src/consent.css'];
  return `<!doctype html>
<html lang="en" data-page="${key}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<link rel="canonical" href="${canonical}">
<meta name="description" content="${esc(description)}">
<meta name="robots" content="${robots}">
<link href="/assets/images/ReeNovPL1vL307q6rSUWiwC9Qno.png" rel="icon" media="(prefers-color-scheme: light)">
<link href="/assets/images/UPomnZoVcDYorrnvJxuqQ9Vkv2E.png" rel="icon" media="(prefers-color-scheme: dark)">
<link rel="apple-touch-icon" href="/assets/images/6BpXFGzNfTrLv3wAkMxbUP93Ezc.png">
<meta property="og:site_name" content="Linkable">
<meta property="og:locale" content="en_GB">
<meta property="og:type" content="${type}">
<meta property="og:url" content="${canonical}">
<meta property="og:title" content="${esc(ogTitle)}">
<meta property="og:description" content="${esc(ogDescription)}">
<meta property="og:image" content="${img}">
${imageW ? `<meta property="og:image:width" content="${imageW}">\n<meta property="og:image:height" content="${imageH}">\n` : ''}<meta property="og:image:alt" content="${esc(imageAlt)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="${esc(ogTitle)}">
<meta name="twitter:description" content="${esc(ogDescription)}">
<meta name="twitter:image" content="${img}">
<meta name="twitter:image:alt" content="${esc(imageAlt)}">
${extra}<link rel="preload" href="/assets/fonts/satoshi-variable.woff2" as="font" type="font/woff2" crossorigin>
${TRACKING}${css.map((h) => `<link rel="stylesheet" href="${h}">`).join('\n')}
<script type="module" src="/src/design/entry.js"></script>
</head>
`;
}

const compiled = new Map();
// What a page's logic class draws on its first frame: the body's values, and
// the source of the structured data and of llms.txt, so the three cannot
// disagree about a price or an answer.
async function pageVals(key, data) {
  await renderBody(key, data);
  return compiled.get(key).vals;
}
async function renderBody(key, data) {
  if (!compiled.has(key)) {
    const tpl = fs.readFileSync(path.join(ROOT, `src/design/pages/${key}/template.html`), 'utf8');
    const { PageLogic } = await import(pathToFileURL(path.join(ROOT, `src/design/pages/${key}/state.js`)).href);
    compiled.set(key, { tree: compile(tpl), PageLogic });
  }
  const { tree, PageLogic } = compiled.get(key);
  globalThis.__LK_DATA__ = data || {};
  try {
    const app = new PageLogic();
    // The cookie bar depends on the visitor's stored choice, so it is the
    // runtime's call; the static page ships without it.
    app.state = { cookieDone: true };
    const vals = app.renderVals();
    compiled.get(key).vals = vals;
    // Sign-up links carry the page they are on (src/design/links.js); the
    // browser runtime renders with the same function.
    return render(tree, vals, { link: (href) => tagLink(href, key) }).html;
  } finally {
    delete globalThis.__LK_DATA__;
  }
}

async function writePage(meta, data) {
  const body = await renderBody(meta.key, data);
  if (meta.ld) meta = { ...meta, extra: (meta.extra || '') + ldScript(designLd(meta, compiled.get(meta.key).vals)) };
  if (STRUCTURED[meta.key]) meta = { ...meta, extra: (meta.extra || '') + ldScript(STRUCTURED[meta.key](compiled.get(meta.key).vals, meta)) };
  const json = data ? `<script type="application/json" id="lk-data">${JSON.stringify(data).replace(/</g, '\\u003c')}</script>\n` : '';
  const out = head(meta) + `<body>\n<div id="lk-root">\n${body}\n</div>\n${json}</body>\n</html>\n`;
  const file = path.join(ROOT, meta.file);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, out);
}

/* ------------------------------------------------------- structured data */
// JSON-LD for search engines and AI assistants. Everything in it is read from
// what the page itself shows (the values above), never written here: a price or
// an answer that changes in the design changes here on the next build. Blog
// posts add their own (BlogPosting, FAQPage) in buildBlog.
const ldScript = (ld) => (ld ? `<script type="application/ld+json">${JSON.stringify(ld).replace(/</g, '\\u003c')}</script>\n` : '');
const ORG_ID = SITE + '/#organization'; // the design's own node, on every page it draws
// The graph the design file carries, with the questions as the page shows them
// (US dollars, see TZ above), so the two cannot disagree.
function designLd(meta, vals) {
  const ld = structuredClone(meta.ld);
  for (const node of ld['@graph'] || [ld]) {
    if (![].concat(node['@type']).includes('FAQPage')) continue;
    if (!vals.faqs?.length) throw new Error(`${meta.key}: FAQ data without questions on the page`);
    node.mainEntity = faqLd(vals)[0].mainEntity;
  }
  return ld;
}
// The page's FAQ section. Every answer is on the page (one open, the rest a
// click away), in the page's own words.
const faqLd = (vals) => (vals.faqs?.length
  ? [{ '@context': 'https://schema.org', '@type': 'FAQPage', mainEntity: vals.faqs.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })) }]
  : []);
// "$1,990" -> "1990". Static pages are rendered in US dollars (TZ above).
const amount = (shown) => String(shown).replace(/[^0-9.]/g, '');
const STRUCTURED = {
  // The updates as the page lists them, each with the address of its own entry.
  'whats-new': (vals, meta) => [
    {
      '@context': 'https://schema.org', '@type': 'CollectionPage', name: WHATS_NEW.heading, description: meta.description, url: SITE + meta.url,
      isPartOf: { '@id': SITE + '/#website' }, publisher: { '@id': ORG_ID }, inLanguage: 'en-GB',
      mainEntity: {
        '@type': 'ItemList',
        itemListElement: vals.months.flatMap((m) => m.items).map((u, i) => ({ '@type': 'ListItem', position: i + 1, name: u.title, description: u.summary || undefined, url: `${SITE}${meta.url}#${u.anchor}` })),
      },
    },
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [{ '@type': 'ListItem', position: 1, name: 'Home', item: SITE + '/' }, { '@type': 'ListItem', position: 2, name: WHATS_NEW.heading, item: SITE + meta.url }] },
  ],
};

// The Help Centre guides: one template (HelpArticle), one page per guide.
async function buildGuides() {
  const graph = metaOf('help').ld['@graph'];
  const shared = graph.filter((n) => ['Organization', 'WebSite'].includes(n['@type']));
  const guides = Object.fromEntries((await import('../../src/design/guides.js')).guides('$').map((g) => [g.slug, g]));
  for (const g of SITE_FACTS.guides) {
    const url = g.url.replace(SITE, '');
    const [side, name] = g.audience === 'brands' ? ['/help/brands', 'For brands'] : ['/help/creators', 'For creators'];
    const { t, steps, help } = guides[g.slug];
    const extra = ldScript({
      '@context': 'https://schema.org',
      '@graph': [...shared, {
        '@type': 'TechArticle', '@id': g.url + '#article', headline: t, description: g.description, url: g.url, mainEntityOfPage: g.url, inLanguage: 'en',
        dateModified: SITE_FACTS.lastmod, author: { '@id': ORG_ID }, publisher: { '@id': ORG_ID }, isPartOf: { '@id': SITE + '/#website' }, image: SITE + '/og/help-guides.png',
        articleBody: [...steps, ...help].map((s) => `${s.h}. ${s.p}`).join(' '),
      }, {
        '@type': 'BreadcrumbList', itemListElement: [['Home', '/'], ['Help Centre', '/help'], [name, side], [t, url]].map(([label, path], i) => ({ '@type': 'ListItem', position: i + 1, name: label, item: SITE + path })),
      }],
    });
    await writePage({ key: 'help-article', file: `${url.slice(1)}/index.html`, url, title: g.title, description: g.description, ...OG('help-guides'), imageAlt: 'Linkable · Step-by-step guides.', type: 'article', extra }, { slug: g.slug });
  }
  return SITE_FACTS.guides.length;
}

export async function buildStatic() {
  for (const meta of STATIC) await writePage(meta);
  const guides = await buildGuides();
  buildSitemap();
  await buildLlms();
  return STATIC.length + guides;
}

// The design's pages and the guides, dated the day the design was signed off.
// The blog, what's new and legal tools keep their own lines (updated in place).
function buildSitemap() {
  const file = path.join(ROOT, 'public/sitemap.xml');
  const ours = [...STATIC.filter((m) => !/noindex/.test(m.robots)).map((m) => m.url), '/blog', ...SITE_FACTS.guides.map((g) => g.url.replace(SITE, ''))];
  const locs = new Set(ours.map((u) => SITE + u));
  const theirs = fs.readFileSync(file, 'utf8').split('\n').filter((l) => /<url>/.test(l) && !locs.has(l.match(/<loc>(.*?)<\/loc>/)[1]));
  const line = (u) => `  <url><loc>${SITE}${u}</loc><lastmod>${SITE_FACTS.lastmod}</lastmod></url>`;
  fs.writeFileSync(file, `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${[...ours.sort((a, b) => a.split('/').length - b.split('/').length || (a < b ? -1 : 1)).map(line), ...theirs].join('\n')}\n</urlset>\n`);
}

/* -------------------------------------------------------------- llms.txt */
// A plain-text map of the site for AI assistants (llmstxt.org): what Linkable
// is, what it costs, the pages worth reading and every article. Written on
// every build, the blog sync's included, so a new post or a new price is in it
// without anyone remembering to add it. Facts come from the pages' own values.
const md = (s) => String(s).replace(/\s+/g, ' ').trim();
export async function buildLlms() {
  const page = Object.fromEntries(STATIC.map((m) => [m.key, m]));
  const pricing = await pageVals('pricing');
  const pitch = await pageVals('pitch');
  const home = await pageVals('home');
  const creators = await pageVals('creators');
  const posts = [...readJson(path.join(CONTENT, 'posts.json'), [])].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
  const link = (m) => `- [${m.title.replace(/ \| Linkable$/, '')}](${SITE}${m.url}): ${md(m.description)}`;
  const under = (prefix) => STATIC.filter((m) => m.url.startsWith(prefix)).map(link);
  const post = (p) => `- [${md(p.title)}](${SITE}/blog/${p.slug}): ${md(p.description || p.excerpt)}`;
  // An answer once, whichever pages ask the question.
  const asked = new Set();
  const qa = (...lists) => lists.flat().filter((f) => !asked.has(f.q) && asked.add(f.q)).map((f) => `- **${md(f.q)}** ${md(f.a)}`);
  const forCreators = posts.filter((p) => p.category === CREATOR_CATEGORY);
  const forBrands = posts.filter((p) => p.category !== CREATOR_CATEGORY);
  const guide = (g) => `- [${g.title.replace(/ \| Linkable Help Centre$/, '')}](${g.url}): ${md(g.description)}`;
  // The pricing page's own cards, for each side of its switch.
  const { PageLogic: Pricing } = compiled.get('pricing');
  const plans = (aud) => {
    const app = new Pricing();
    app.state = { cookieDone: true, aud };
    return app.renderVals().tiers.map((t) => `- ${t.name}: ${t.shown} a month (${md([t.sub.replace(/^\+ /, 'plus '), t.ctaNote].filter((x, i, a) => x && a.indexOf(x) === i).join('; ')).toLowerCase()}). ${md(t.blurb)} ${t.feats.map((f) => md(`${f.n} ${f.t}`)).join('. ')}.`);
  };
  const out = [
    '# Linkable',
    '',
    `> ${md(home.faqs[0].a)}`,
    '',
    'Linkable has two sides. Brands run creator campaigns: the pages under "For brands". Creators apply to those campaigns and pitch brands directly with Pitch: the pages under "For creators". Prices below are in US dollars; UK brands pay in British pounds and brands in Europe in euros.',
    '',
    '## For brands',
    '',
    ...['home', 'autopilot', 'creator-discovery', 'product-gifting', 'paid-collaborations', 'affiliate-marketing', 'ecommerce', 'digital-products', 'experiences-services', 'pricing'].map((k) => link(page[k])),
    '',
    '### Plans for brands',
    '',
    ...plans('brands'),
    '',
    '### Questions brands ask',
    '',
    ...qa(home.faqs, pricing.faqs),
    '',
    '### Integrations',
    '',
    ...under('/integrations/'),
    '',
    '### Industries',
    '',
    ...under('/industries/'),
    '',
    '## For creators',
    '',
    link(page.creators), link(page.pitch),
    '',
    '### Plans for creators',
    '',
    ...plans('creators'),
    '',
    '### Questions creators ask',
    '',
    ...qa(creators.faqs, pitch.faqs),
    '',
    '## Help Centre',
    '',
    link(page.help),
    ...SITE_FACTS.guides.map(guide),
    '',
    '## Articles for brands',
    '',
    ...forBrands.map(post),
    '',
    ...(forCreators.length ? ['## Articles for creators', '', ...forCreators.map(post), ''] : []),
    '## More',
    '',
    ...under('/tools/'),
    link(page.partners),
    `- [Blog](${SITE}/blog): every article, newest first`,
    `- [${WHATS_NEW.heading}](${SITE}${WHATS_NEW.url}): ${md(WHATS_NEW.description)}`,
    link(page.contact),
    `- [Sign up as a brand](https://app.linkable.link/auth/brand/sign-up)`,
    `- [Sign up as a creator](https://app.linkable.link/auth/signup)`,
    '',
  ].join('\n');
  fs.writeFileSync(path.join(ROOT, 'public', 'llms.txt'), out);
  return posts.length;
}

/* ------------------------------------------------------------------ blog */
// The box under an article. The ops app files posts written for creators under
// this one category (linkable-ops server/lib/blog-core.js, CREATOR_CATEGORY);
// they end with the Pitch sign-up, every other post with the brand trial. The
// links carry UTM tags because the app records them on a new account
// (signup_attributions) and a plain link from this site says nothing more than
// "came from linkable.link".
const CREATOR_CATEGORY = 'For creators';
const APP = 'https://app.linkable.link';
export function postCta(p) {
  const tags = `?utm_source=blog&utm_medium=post_cta&utm_campaign=${encodeURIComponent(p.slug)}`;
  return p.category === CREATOR_CATEGORY
    ? { title: 'Pitch the brands you want to work with', text: 'Pick a brand, Linkable writes the pitch and sends it to the person who runs partnerships. 10 pitches a month are free.', label: 'Start pitching for free', href: `${APP}/auth/signup${tags}` }
    : { title: 'Launch your first gifted campaign', text: 'Creators apply, you choose who to work with and Linkable handles the rest.', label: 'Start your free trial', href: `${APP}/auth/brand/sign-up${tags}` };
}

const minutes = (p) => p.readMinutes || Math.max(3, Math.round((p.words || 0) / 220));

function card(p) {
  const img = heroInfo(p);
  return {
    slug: p.slug,
    href: `/blog/${p.slug}`,
    src: img.src,
    srcset: img.srcset || null,
    day: p.date,
    updatedDay: p.updated && p.updated > p.date ? p.updated : null,
    updated: p.updated && p.updated > p.date ? fmtDate(p.updated) : null,
    imgW: img.width,
    imgH: img.height,
    alt: p.imageAlt || p.heroImage?.alt || p.title,
    cat: p.category || 'Playbook',
    date: fmtDate(p.date),
    mins: `${minutes(p)} min read`,
    title: p.title,
    ex: p.excerpt,
  };
}

function credit(p) {
  const c = p.heroImage?.credit;
  if (!c?.name) return null;
  // Some contributors are listed as a bare URL; show the hostname instead.
  const name = /^https?:\/\//i.test(c.name) ? c.name.replace(/^https?:\/\/(www\.)?/i, '').replace(/\/.*$/, '') : c.name;
  const provider = p.heroImage.provider === 'pexels' ? 'Pexels' : p.heroImage.provider;
  return { name, url: c.url || p.heroImage.page || null, on: provider ? ` on ${provider}` : '' };
}

const blogDesign = metaOf('blog');
const BLOG_META = { title: blogDesign.title, description: blogDesign.description, ogTitle: blogDesign.ogTitle, ogDescription: blogDesign.ogDescription, ...OG('blog'), imageAlt: blogDesign.ogAlt, ld: blogDesign.ld };
export async function buildBlog() {
  const registry = readJson(path.join(CONTENT, 'posts.json'), []);
  const posts = [...registry].sort((a, b) => (a.date < b.date ? 1 : a.date > b.date ? -1 : 0));
  const cards = posts.map(card);
  const slugs = new Set(posts.map((p) => p.slug));

  // Category chips: the categories in use, most common first.
  const counts = new Map();
  for (const c of cards) counts.set(c.cat, (counts.get(c.cat) || 0) + 1);
  const cats = [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a) || a.localeCompare(b));

  await writePage(
    { key: 'blog', file: 'blog/index.html', url: '/blog', ...BLOG_META },
    { feat: { ...cards[0], author: posts[0].author || AUTHOR.name }, posts: cards.slice(1), cats },
  );

  let n = 0;
  for (const [i, p] of posts.entries()) {
    const file = path.join(CONTENT, 'posts', p.slug + '.json');
    if (!fs.existsSync(file)) {
      console.warn(`no content for /blog/${p.slug}, page not rendered`);
      continue;
    }
    const { blocks = [], faqs = [] } = readJson(file, {});
    const article = renderArticle(blocks, faqs);
    const toc = article.toc;
    // A link to an article that is not published (yet) is only its words.
    const html = article.html.replace(/<a href="\/blog\/([a-z0-9-]+)">(.*?)<\/a>/g, (link, slug, words) => (slugs.has(slug) ? link : words));
    const url = `${SITE}/blog/${p.slug}`;
    const c = cards[i];
    const author = p.author || AUTHOR.name;
    // Keep reading: same category first, then the newest of the rest.
    const others = cards.filter((x) => x.slug !== p.slug);
    const related = [...others.filter((x) => x.cat === c.cat), ...others.filter((x) => x.cat !== c.cat)].slice(0, 3);
    const data = {
      post: {
        ...c,
        excerpt: p.excerpt,
        author,
        url,
        shareLinkedin: `https://www.linkedin.com/sharing/share-offsite/?url=${encodeURIComponent(url)}`,
        shareX: `https://x.com/intent/post?url=${encodeURIComponent(url)}&text=${encodeURIComponent(p.title)}`,
        credit: credit(p),
        cta: postCta(p),
        // The newsletter box is the brand newsletter's: not under an article for creators.
        newsletter: p.category !== CREATOR_CATEGORY,
        toc,
        body: html,
      },
      related,
    };
    const ld = [
      { '@context': 'https://schema.org', '@type': 'BlogPosting', headline: p.title, description: p.description || p.excerpt, image: SITE + c.src, datePublished: p.date, dateModified: p.updated || p.date, author: { '@type': 'Organization', name: 'Linkable', url: SITE }, publisher: { '@type': 'Organization', name: 'Linkable', url: SITE, logo: { '@type': 'ImageObject', url: SITE + AUTHOR.avatar } }, mainEntityOfPage: url, wordCount: wordCount(blocks), inLanguage: 'en-GB', keywords: p.keyword },
      { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [{ '@type': 'ListItem', position: 1, name: 'Home', item: SITE + '/' }, { '@type': 'ListItem', position: 2, name: 'Blog', item: SITE + '/blog' }, { '@type': 'ListItem', position: 3, name: p.title, item: url }] },
    ];
    if (faqs.length) ld.push({ '@context': 'https://schema.org', '@type': 'FAQPage', mainEntity: faqs.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })) });
    const extra = `<meta property="article:published_time" content="${p.date}T08:00:00Z">\n<meta property="article:modified_time" content="${p.updated || p.date}T08:00:00Z">\n<script type="application/ld+json">${JSON.stringify(ld).replace(/</g, '\\u003c')}</script>\n`;
    await writePage({ key: 'post', file: `blog/${p.slug}/index.html`, url: `/blog/${p.slug}`, title: p.title, description: p.description || p.excerpt, image: c.src, imageW: c.imgW, imageH: c.imgH, imageAlt: c.alt, type: 'article', extra }, data);
    n++;
  }
  await buildLlms(); // the article list in llms.txt follows every blog sync
  return n;
}

/* ------------------------------------------------------------ what's new */
// The product updates page. The updates are written and published in the ops
// app (Brand newsletter, Product updates); tools/whats-new/sync.mjs copies the
// published ones into content/whats-new/updates.json, newest first, and this
// renders them under month headings. Each entry's id is the anchor the weekly
// newsletter links to (/whats-new#u-1a2b3c4d), so it must not change.
const WHATS_NEW = {
  key: 'whats-new', file: 'whats-new/index.html', url: '/whats-new', heading: 'What’s new at Linkable',
  title: 'What’s New: Product Releases and Updates | Linkable',
  description: 'Product releases, features, integrations and improvements from Linkable, the creator marketing platform for ecommerce brands. Newest first.',
  ...OG('whats-new'),
};
const MONTH_NAMES = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
// "Learn more" goes to a page of ours and nowhere else, and is left out when
// the update's link is this page (its own entry, or the page as a whole).
const OUR_PAGE = /^https:\/\/(?:(www|app)\.)?linkable\.link(\/[^\s"<>]*)?$/;
function learnMore(url) {
  const m = OUR_PAGE.exec(String(url || ''));
  if (!m) return null;
  if (m[1] === 'app') return m[0];
  const rest = m[2] || '/';
  return /^\/whats-new\/?(?:[?#].*)?$/.test(rest) ? null : rest;
}
export function whatsNewData(updates) {
  const months = [];
  const seen = new Set();
  const dated = (updates || [])
    .filter((u) => u && /^\d{4}-\d{2}-\d{2}$/.test(u.published_on || '') && /^[a-z][\w-]*$/i.test(u.anchor || '') && String(u.title || '').trim())
    .sort((a, b) => (a.published_on < b.published_on ? 1 : a.published_on > b.published_on ? -1 : 0));
  for (const u of dated) {
    if (seen.has(u.anchor)) continue; // an id must be on the page once
    seen.add(u.anchor);
    const d = new Date(u.published_on + 'T00:00:00Z');
    const label = `${MONTH_NAMES[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
    if (months[months.length - 1]?.label !== label) months.push({ label, items: [] });
    months[months.length - 1].items.push({
      anchor: u.anchor, day: u.published_on, date: `${d.getUTCDate()} ${label}`,
      title: md(u.title), summary: md(u.summary || ''), more: learnMore(u.url),
    });
  }
  return { months };
}
export async function buildWhatsNew() {
  const { updates = [] } = readJson(path.join(ROOT, 'content/whats-new/updates.json'), {});
  const data = whatsNewData(updates);
  await writePage(WHATS_NEW, data);
  return data.months.reduce((n, m) => n + m.items.length, 0);
}

/* ----------------------------------------------------------------- legal */
export async function buildLegal() {
  const docs = readJson(path.join(ROOT, 'content/legal/documents.json'), []);
  for (const doc of docs) {
    const url = doc.path || `/legal/${doc.slug}`; // /bot shares this layout (tools/build-legal.py)
    await writePage({ key: 'legal', file: `${url.slice(1)}/index.html`, url, title: `${doc.title} | Linkable`, description: doc.meta, ...OG(doc.path === '/bot' ? 'bot' : `legal-${doc.slug}`) }, { doc });
  }
  return docs.length;
}

/* ------------------------------------------------------------------- cli */
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const what = process.argv[2] || 'all';
  if (what === 'all' || what === 'static') console.log(`static pages: ${await buildStatic()}`);
  if (what === 'all' || what === 'blog') console.log(`blog posts: ${await buildBlog()} (+ index)`);
  if (what === 'all' || what === 'legal') console.log(`legal pages: ${await buildLegal()}`);
  if (what === 'all' || what === 'whats-new') console.log(`what's new: ${await buildWhatsNew()} update(s)`);
}
