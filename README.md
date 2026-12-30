# Linkable landing page

Static marketing site for [linkable.link](https://www.linkable.link/), built with Vite and deployed on Vercel.
Every page is rendered from the "Linkable Website" design canvas into plain HTML, with a
small vanilla JavaScript runtime for the interactions. There is no framework and nothing from Framer is left.

## Pages

| Route | Template (`src/design/pages/`) |
| --- | --- |
| `/`, `/pricing`, `/creators`, `/pitch`, `/autopilot`, `/contact`, `/partners` | `home`, and one per page |
| `/product-gifting`, `/paid-collaborations`, `/affiliate-marketing`, `/creator-discovery` | one per page |
| `/ecommerce`, `/digital-products`, `/experiences-services` | one per page |
| `/integrations/<name>`, `/industries/<name>` | `integrations-<name>`, `industries-<name>` |
| `/tools/influencer-marketing-strategy-builder` | `tools-influencer-marketing-strategy-builder` |
| `/help`, `/help/brands`, `/help/creators`, `/help/<side>/<guide>` | `help`, `help-brands`, `help-creators`, `help-article` |
| `/blog`, `/blog/<slug>` | `blog`, `post` |
| `/whats-new` | `whats-new` |
| `/legal/<document>`, `/bot` | `legal` |
| not-found page (`404.html`) | `notfound` |

`/projects/asterisk` answers 410 (`api/gone.js`), `/r/<handle>` goes to the app, and
`linkable-landing-page.vercel.app` sends every page to www.linkable.link (`vercel.json`).

These HTML files are generated; do not edit them by hand. Design media is in `public/assets/site`, blog photos in
`public/assets/blog` and `public/assets/images`, fonts in `public/assets/fonts`. `public/sitemap.xml` and
`public/robots.txt` list the public pages; the build writes the design's pages into the sitemap.

## Develop / build

```bash
npm install
npm run dev      # http://localhost:5173
npm run build    # -> dist/
npm run preview  # no clean URLs here: open /pricing/index.html, not /pricing
```

`vite.config.js` picks up every `*/index.html` automatically (multi-page build) and serves clean URLs in dev.
`vercel.json` enables `cleanUrls` so `/pricing` serves `pricing/index.html` in production. Vercel auto-detects
Vite: build command `vite build`, output directory `dist`.

## How the pages are built

```bash
python3 tools/design/import.py <folder>   # design files -> src/design/, public/assets/site, content/site.json
node tools/design/build.mjs                                    # templates + content -> the HTML files above
```

- **Import.** The folder holds the canvas's `project/*.dc.html` files, its images as `images/<id>.<ext>` and
  `seo/seo-config.json`. Each design file is a body template (`{{...}}` bindings, `<sc-for>`, `<sc-if>`), its
  styles, its search metadata and a logic class whose `renderVals()` drives every animation and interaction. The
  importer writes them to `src/design/pages/<page>/{template.html,page.css,state.js,meta.json}` (sections kept in
  their own file are folded in) and the pictures, as WebP at the size they are drawn
  (`tools/design/image-widths.json`), to `public/assets/site`. On the way it patches in the real links, the
  consent module, working forms and data bindings. Every patch asserts how often it matched, so a reworked design
  fails the import rather than shipping a placeholder.
  - `SAYS` corrects sentences that do not match the product (transaction fees, the follower minimum, how a trial
    ends). Change it when the product changes.
  - `AI_ASSISTANTS = False` leaves the ChatGPT and Claude integrations out everywhere: the product has no such
    connection yet. Set it to True and import again when it ships.
  - The strategy builder works out its plan on the page (`src/design/strategy.js`); the design only had a sample.
  - The Privacy and 404 layouts come from `tools/design/pages/` when the folder has no file for them.
- **Build.** `tools/design/build.mjs` renders each template with `src/design/render.js` at its initial state,
  adds the `<head>` (the design's metadata, the consent-gated tracking tags in
  `tools/design/tracking.html`, font preloads) and writes the page. Pages fed by content also embed it as JSON.
  `node tools/design/build.mjs static|blog|legal|whats-new` rebuilds one group.
- **Runtime.** `src/design/entry.js` loads the page's template and logic class, and `src/design/runtime.js`
  re-renders on every state change, patching the live DOM in place so the demo video keeps playing and entry
  animations do not replay. `src/design/actions.js` holds the forms, the newsletter box and "copy link".
- **Link previews.** Each page has Open Graph and Twitter tags with a 1200x630 card from `public/og/`, drawn from
  the words in `content/site.json` by `node tools/design/og.mjs` (needs Playwright and Chrome; run it by hand when
  a title changes). Articles use their own hero photo.
- **Search engines and AI assistants.** `public/robots.txt` lets in search engines and the AI crawlers that
  search or fetch a page for a user, and blocks the ones that collect pages to train models. It is the file from
  the website design; to allow training, remove that block. `public/llms.txt` is a plain-text map of the site
  for them: what Linkable is, the plans, the pages' own questions and answers and every article, grouped for
  brands and for creators. It is written by the build (`buildLlms` in `tools/design/build.mjs`), the blog sync
  included, so do not edit it by hand. The JSON-LD graph of each page comes from its
  design file, with the questions replaced by the ones the page shows.
- **Sign-up links.** Every link to the app's sign up says where it was clicked: `utm_source=website`,
  `utm_medium=cta`, `utm_campaign=<page>` (`src/design/links.js`). The app stores these on a new account. A visitor
  who arrives with a campaign of ours (`utm_*` or an ad click id) keeps that campaign on the sign-up links and on
  the site's own links as they move between pages; nothing is stored on their device. `render.js` applies it to
  every `href`, so the built pages and the browser's re-renders agree, and a design import cannot drop it. The box
  under a blog article keeps its own tags (`postCta`), and log in links are never tagged.
- **Fonts** are self-hosted (`satoshi-variable.woff2`, `fraunces-*.woff2`), so no request goes to Google before consent.
- **Cookies.** Pages draw the design's cookie bar; `src/consent.js` keeps the tracking tags parked until the
  visitor accepts, and the footer's "Cookie settings" link (added by the importer) reopens the preferences dialog.

To change copy or layout, edit the template under `src/design/pages/`, or re-run the importer on a new export,
then rebuild.

## Forms

The demo form (`/contact`, which also opens the booking calendar), the partner form and the strategy builder POST
to `api/form.js`, a Vercel serverless function that emails each submission to
`federico@linkable.link` through Resend. Environment variables on the Vercel project:

| Variable | Value |
| --- | --- |
| `RESEND_API_KEY` | Resend API key (the linkable.link domain is verified in that Resend account) |
| `FORM_TO` | optional, recipient (default `federico@linkable.link`) |
| `FORM_FROM` | optional, sender (default `Linkable website <noreply@linkable.link>`) |

If the function is unavailable the page falls back to opening the visitor's mail client, addressed to
`federico@linkable.link`. To use another backend instead, set `VITE_FORM_ENDPOINT` at build time (the form
POSTs JSON `{ ...fields, form, page }`).

The newsletter box is the sign-up for the weekly Brand Newsletter. It POSTs JSON `{ email, page, company }` to the
ops app (`NEWSLETTER_ENDPOINT` in `src/config.js`, `VITE_NEWSLETTER_ENDPOINT` to override), which keeps the list and
answers the sentence the box shows. `company` is a hidden field only a robot fills. The ops app takes sign-ups from
`www.linkable.link` and `linkable.link` only, so on a preview deployment or on localhost the box answers that it
could not sign you up. The box is on the blog index, under every article for brands and on `/whats-new`; an
article in the category `For creators` does not show it (`post.newsletter` in `tools/design/build.mjs`).

## What's new

`/whats-new` lists Linkable's product updates, newest first, under month headings. They are written and published
in the ops app (Brand newsletter, Product updates), and the weekly newsletter links to the page and to single
entries (`/whats-new#u-1a2b3c4d`; the anchor comes from the update's id and never changes).

- `tools/whats-new/sync.mjs` reads the ops app's public list of published updates (`FEED_URL` in
  `tools/whats-new/feed.mjs`, `WHATS_NEW_FEED_URL` to override, `file://` allowed), writes
  `content/whats-new/updates.json`, renders the page and sets its day in the sitemap. The blog sync calls it, so
  the same workflow run and the same commit carry both; `npm run whats-new:sync` runs it alone. A list that cannot
  be read, or is not a list of updates, leaves the page as it is.
- The workflow's ten-minute check also compares the list with the one last synced
  (`content/whats-new/sync-state.json`), and the ops app asks for a run whenever a published update changes.
- The page is not in the design export. `tools/design/import.py` builds its template from the Blog page's header,
  newsletter box and footer around `tools/design/whats-new.html`; its styles are the Blog page's plus
  `tools/design/whats-new.css`, and its `state.js` is written by hand.

## Blog articles

Articles are stored in the blog Supabase project (tables `blog_posts` / `blog_topics`) and managed from the
Linkable Ops app (Blog section), which also writes one AI-drafted article per day. This repo only renders them:

- `.github/workflows/blog-sync.yml` checks every 10 minutes, and runs on a `blog-publish` repository dispatch from the ops
  app, or manually. It executes `tools/blog/sync.mjs`, which pulls the published rows into the content cache,
  renders the blog index and every post from the design templates, updates `public/sitemap.xml`, removes pages
  for unpublished articles and commits. Vercel deploys the push.
- Repo secrets: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` (the blog project).
- Posts are written for brands or for creators. A post in the category `For creators` ends with the Pitch sign-up
  ("Start pitching for free"); every other post ends with the brand trial. `postCta` in `tools/design/build.mjs`
  holds both, and tags the link with `utm_source=blog` and the post's slug so the app can tell which article a
  new account came from. The category name is shared with the ops app (`CREATOR_CATEGORY` in its
  `server/lib/blog-core.js`).
- `content/blog/posts.json` lists every post and `content/blog/posts/*.json` holds their bodies, so
  `npm run blog:render` rebuilds the blog offline. Six posts predate the database; they were written in Framer and
  `tools/blog/extract-framer-posts.py` converted them once into the same format.
- Hero images: a per-article stock photo chosen in the ops app (downloaded into `public/assets/blog` by the sync,
  with a credit line under the hero), falling back to `content/blog/images.json` (on-brand photos by asset id).
- The sync workflow polls the database every 10 minutes with a two-request fingerprint check
  (`content/blog/sync-state.json`) and only renders when something changed, so edits go live within about 10
  minutes even without a GitHub token.
- The blog index features the newest post and lists the rest twelve at a time ("Load more"). The category
  chips are the categories in use, most common first.

## Legal pages

The privacy policy, terms and cookie policy are written in `tools/legal/content.py`, which records the verified
company details. `python3 tools/build-legal.py` turns them into `content/legal/documents.json` and renders them in
the design's legal layout. The design export's own legal copy is not used: it was a draft with the company number
and address left as placeholders.

The LinkableBot page at `/bot` is written in the same file (`BOT`, listed in `OTHER_PAGES`) and rendered in the same
layout by the same command. It is the public documentation for Linkable's crawler that Cloudflare's Verified Bots
program reviews: its user agent and IP addresses must match what the crawler sends and `public/bot/ips.txt`, the
plain-text list of the crawler's IP addresses served at `/bot/ips.txt`.
