#!/usr/bin/env python3
"""Import the marketing site from the founder's "Linkable Website" design canvas.

    python3 tools/design/import.py <dir> [--partial]

<dir> holds the canvas files (`<Page>.dc.html`, `seo/seo-config.json`) and, in
`images/`, every image they use, named by its id. Each design file is a head
with the page's metadata, its styles, a body template and a logic class. This
writes, for every page in PAGES,

    src/design/pages/<page>/template.html   the body, shared sections folded in
    src/design/pages/<page>/page.css        every style the page uses, in order
    src/design/pages/<page>/state.js        its logic class as an ES module
    src/design/pages/<page>/meta.json       title, description, social card, JSON-LD
    public/assets/site/*                    every image the pages reference, as WebP

`node tools/design/build.mjs` then renders the pages into the site's HTML files.
--partial skips design files that are not in <dir> instead of failing.

Every change the site needs on top of the design (real links, the consent module
in place of the design's localStorage flag, real blog posts and legal text in
place of the mock-ups, working forms) is a patch below that asserts how many
times it matched, so a changed design fails loudly instead of quietly shipping a
placeholder.
"""
import html
import json
import os
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ARGS = [a for a in sys.argv[1:] if not a.startswith('--')]
if len(ARGS) != 1:
    sys.exit(__doc__)
SRC = ARGS[0]
PARTIAL = '--partial' in sys.argv
ASSETS_IN = os.path.join(SRC, 'images')
ASSETS_OUT = os.path.join(ROOT, 'public', 'assets', 'site')
PAGES_OUT = os.path.join(ROOT, 'src', 'design', 'pages')

# design file -> (page key, address). The key is also the utm_campaign its
# sign-up links carry (src/design/links.js). Terms.dc.html is not imported: it
# is the same layout as Privacy.dc.html, which renders every legal document
# (tools/legal). HelpArticle and Post are templates rendered once per guide or
# article (build.mjs).
PAGES = {
    'Main': ('home', '/'),
    'ProductGifting': ('product-gifting', '/product-gifting'),
    'PaidCollaborations': ('paid-collaborations', '/paid-collaborations'),
    'AffiliateMarketing': ('affiliate-marketing', '/affiliate-marketing'),
    'CreatorDiscovery': ('creator-discovery', '/creator-discovery'),
    'Autopilot': ('autopilot', '/autopilot'),
    'Ecommerce': ('ecommerce', '/ecommerce'),
    'Digital': ('digital-products', '/digital-products'),
    'Services': ('experiences-services', '/experiences-services'),
    'Shopify': ('integrations-shopify', '/integrations/shopify'),
    'WooCommerce': ('integrations-woocommerce', '/integrations/woocommerce'),
    'Squarespace': ('integrations-squarespace', '/integrations/squarespace'),
    'Stripe': ('integrations-stripe', '/integrations/stripe'),
    'ChatGPT': ('integrations-chatgpt', '/integrations/chatgpt'),
    'Claude': ('integrations-claude', '/integrations/claude'),
    'Beauty': ('industries-beauty', '/industries/beauty'),
    'Fashion': ('industries-fashion', '/industries/fashion'),
    'Fitness': ('industries-fitness', '/industries/fitness'),
    'FoodBeverage': ('industries-food-beverage', '/industries/food-beverage'),
    'Home': ('industries-home-living', '/industries/home-living'),
    'Pets': ('industries-pets', '/industries/pets'),
    'Baby': ('industries-baby-parenting', '/industries/baby-parenting'),
    'Wellness': ('industries-wellness', '/industries/wellness'),
    'Pricing': ('pricing', '/pricing'),
    'Creators': ('creators', '/creators'),
    'Pitch': ('pitch', '/pitch'),
    'StrategyBuilder': ('tools-influencer-marketing-strategy-builder', '/tools/influencer-marketing-strategy-builder'),
    'Partnerships': ('partners', '/partners'),
    'Contact': ('contact', '/contact'),
    'Blog': ('blog', '/blog'),
    'Post': ('post', None),
    'HelpCentre': ('help', '/help'),
    'HelpBrands': ('help-brands', '/help/brands'),
    'HelpCreators': ('help-creators', '/help/creators'),
    'HelpArticle': ('help-article', None),
    'Privacy': ('legal', None),
    'NotFound': ('notfound', '/404'),
}
# Sections the design keeps in their own file and places with <dc-import>.
COMPONENTS = ['FinalCta', 'Integrations', 'SolutionSystem']

APP_LOGIN = 'https://app.linkable.link/auth/login'
APP_SIGNUP = 'https://app.linkable.link/auth/signup'
APP_CREATOR_LOGIN = 'https://app.linkable.link/auth/login?as=creator'
# Brands sign up in the app and connect a store after, not through the listing.
APP_BRAND_SIGNUP = 'https://app.linkable.link/auth/brand/sign-up'
COOKIE_POLICY = '/legal/cookie-policy'

# The design's file names and placeholders -> this site's addresses.
LINKS = {f'{name}.dc.html': path for name, (key, path) in PAGES.items() if path}
LINKS.update({
    'Main.dc.html#start': APP_BRAND_SIGNUP,
    'Pricing.dc.html#compare': '/pricing#compare',
    'Privacy.dc.html#cookies': COOKIE_POLICY,
    'Privacy.dc.html': '/legal/privacy-policy',
    'Terms.dc.html': '/legal/terms-of-service',
    '#cookies': '#cookie-settings',
    '#login': APP_LOGIN,
    '#signup': APP_BRAND_SIGNUP,
    '#start': APP_BRAND_SIGNUP,
})
# The creators' pages sign creators up.
LINK_OVERRIDES = {'creators': {'#signup': APP_SIGNUP, '#join': APP_SIGNUP, '#start': APP_SIGNUP, '#login': APP_CREATOR_LOGIN},
                  'pitch': {'#signup': APP_SIGNUP, '#start': APP_SIGNUP, '#login': APP_CREATOR_LOGIN}}
# The design writes the source tags into its sign-up links. links.js adds them
# (and swaps in the campaign a visitor arrived with), so they come off here.
UTM = re.compile(r'\?utm_source=website&(?:amp;)?utm_medium=cta&(?:amp;)?utm_campaign=[\w-]+')
# The ChatGPT and Claude integrations: live since 30 Dec 2026 (the app's /mcp,
# its "assistants" switch). Set to False and re-import to leave the two pages
# and every link, logo, plan row and sentence about them out.
AI_ASSISTANTS = True
ASSISTANT_PAGES = {'ChatGPT', 'Claude'}

COOKIE_READ = "try { const c = window.localStorage.getItem('lk_cookie'); if (c) this.setState({ cookieDone: true }); } catch (e) {}"
COOKIE_ACCEPT = "cookieAccept: () => { try { window.localStorage.setItem('lk_cookie', 'accepted'); } catch (e) {} this.setState({ cookieDone: true }); }"
COOKIE_REJECT = "cookieReject: () => { try { window.localStorage.setItem('lk_cookie', 'rejected'); } catch (e) {} this.setState({ cookieDone: true }); }"


ARROW = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"></path><path d="m13 6 6 6-6 6"></path></svg>'


def patch(text, old, new, count=1, label=''):
    n = text.count(old)
    assert n == count, f'patch {label or old[:50]!r}: expected {count} match(es), found {n}'
    return text.replace(old, new)


def between(text, start, end, new, label):
    """Replace text[start .. end] (both markers included) with `new`."""
    i = text.find(start)
    assert i >= 0 and text.count(start) == 1, f'{label}: start marker found {text.count(start)} times'
    j = text.find(end, i)
    assert j >= 0, f'{label}: end marker not found'
    return text[:i] + new + text[j + len(end):]


# ------------------------------------------- the brand newsletter and What's new
# The box the design drew promised one email a month to brands and creators and
# saved nothing. It is the sign-up for the weekly Brand Newsletter now: the ops
# app keeps the list (src/design/actions.js, subscribe). The hidden field is a
# trap for robots; a person never sees or reaches it.
NEWS_TRAP = ('<input type="text" name="company" id="lk-news-company" tabindex="-1" autocomplete="off" aria-hidden="true" '
             'style="position: absolute; left: -9999px; width: 1px; height: 1px; opacity: 0">')
NEWS_CSS = re.compile(r'[^{}@]*\.bl-(?:news|form|unsub)[^{}]*\{[^{}]*\}')


def newsletter_box(body):
    """The Blog page's newsletter box, wired to the list the ops app keeps."""
    body = patch(body, '<input type="email" placeholder="Your email address" aria-label="Email address" autocomplete="off">',
                 '<input type="email" name="email" id="lk-news-email" placeholder="Your email address" aria-label="Email address" autocomplete="email" required>', label='newsletter field')
    # Off and dimmed while the address is on its way.
    body = patch(body, 'onClick="{{subscribe}}" style="', 'onClick="{{subscribe}}" disabled="{{newsBusy}}" aria-busy="{{newsBusy}}" style="', label='newsletter busy')
    body = patch(body, '<p class="bl-unsub">', NEWS_TRAP + '\n<sc-if value="{{newsError}}"><p role="alert" style="margin: 10px 0 0 16px; font-size: 14px; color: #B42318">{{newsError}}</p></sc-if>\n<p class="bl-unsub">', label='newsletter error')
    # The list's own answer in place of the design's fixed line.
    body = patch(body, '</span>You’re subscribed. See you next month.</div>', '</span>{{newsMessage}}</div>', label='newsletter answer')
    return body


def news_section(blog_body):
    """The finished box, for the pages that show it besides the blog index."""
    i = blog_body.find('<section id="newsletter"')
    assert i >= 0 and blog_body.count('<section id="newsletter"') == 1, 'newsletter section not found on the Blog page'
    return blog_body[i:blog_body.index('</section>', i) + len('</section>')]


def post_newsletter(body, box):
    """Under an article written for brands; never under one for creators
    (post.newsletter, set by build.mjs from the article's category)."""
    return patch(body, '</section>\n\n<footer', '</section>\n\n<sc-if value="{{post.newsletter}}">\n' + box + '\n</sc-if>\n\n<footer', label='post newsletter')


def whats_new_page(blog_body, middle):
    """/whats-new is not in the design. It is the Blog page's header, newsletter
    box, footer and cookie bar around tools/design/whats-new.html, so a new
    design export restyles it with the rest."""
    head = blog_body[:blog_body.index('</header>') + len('</header>')]
    foot = blog_body[blog_body.index('<footer'):]
    middle = patch(middle.strip('\n'), '<!-- newsletter -->', news_section(blog_body), label='whats-new newsletter')
    assert 'id="top"' in middle, 'whats-new: the hero must keep id="top" (link previews are cut from it)'
    return head + '\n\n' + middle + '\n\n' + foot


# ------------------------------------------------------------- page patches
def home(body, logic):
    # The "Combined" way of working has no page of its own; its link starts a trial.
    logic = patch(logic, "more: '#start'", f"more: '{APP_BRAND_SIGNUP}'", label='combined card link')
    return body, logic


def pricing(body, logic):
    row = re.search(r'<div class="ct-r"><div class="ct-l">Fee on tracked sales</div>(?:<div class="ct-c[^"]*">2\.5%</div>){4}</div>', body)
    assert row, 'pricing: fee row changed'
    body = body.replace(row.group(0), row.group(0) + row.group(0).replace('Fee on tracked sales', 'Fee on creator payments').replace('2.5%', '5%'))
    # Pitch Pro has no trial of its own: only a Pitch Partner's link gives a free
    # month (service-grpc pitch_partners.go, firstProTrialDays). The design's
    # "30-day free trial" under it would have creators charged on day one.
    logic = patch(logic, "(isB ? '14-day free trial' : '30-day free trial')",
                  "(isB ? '14-day free trial' : (yearly ? 'Billed yearly' : 'Billed monthly'))", label='Pitch Pro trial')
    return body, logic


def contact(body, logic):
    logic = between(logic, 'send: () => {', '\n      },', 'send: (e) => sendDemo(this, e),', 'contact send')
    # The design drew only the success state: a line for what is missing.
    body = patch(body, '<button type="button" class="btn btn-primary ct-send"',
                 '<sc-if value="{{error}}"><p role="alert" class="lk-err">{{error}}</p></sc-if>\n<button type="button" class="btn btn-primary ct-send"', label='contact error')
    logic = patch(logic, 'sent: sent, notSent: !sent,', 'sent: sent, notSent: !sent, error: (this.state && this.state.error) || null,', label='contact state')
    return body, logic


def partners(body, logic):
    body = patch(body, '<p class="pt-priv">', '<sc-if value="{{error}}"><p role="alert" class="lk-err">{{error}}</p></sc-if>\n<p class="pt-priv">', label='partner error')
    m = re.search(r'<a class="btn btn-primary btn-arrow pt-submit" href="#start" role="button" style="([^"]*)">(.*?)</a>', body, re.S)
    assert m, 'partners: submit button changed'
    body = body.replace(m.group(0), f'<button type="button" class="btn btn-primary btn-arrow pt-submit" onClick="{{{{send}}}}" aria-busy="{{{{busy}}}}" style="{m.group(1)}; border: 0; cursor: pointer">{m.group(2)}</button>')
    i = body.index('<form class="pt-form"')
    j = body.index('</form>', i) + len('</form>')
    body = (body[:i] + '<sc-if value="{{notSent}}">' + body[i:j] + '</sc-if>\n<sc-if value="{{sent}}"><div class="pt-form" role="status">'
            '<h3 style="margin: 0; font-size: 24px; line-height: 1.2; letter-spacing: -0.02em; font-weight: 500; color: #222222">Thanks, we have your enquiry.</h3>'
            '<p style="margin: 0; font-size: 16px; line-height: 1.55; color: #666563">Our team will get back to you within one working day.</p></div></sc-if>' + body[j:])
    # linkable.link/partners used to be the creators' Pitch Partner page, and the
    # links people shared still point here.
    body = patch(body, '</div>\n</section>\n\n<section id="start"',
                 '<p class="pt-creators">Are you a creator? Earn by recommending Pitch to other creators. '
                 '<a href="https://app.linkable.link/partners">See the Pitch Partner programme</a></p>\n</div>\n</section>\n\n<section id="start"', label='partners creators line')
    # Its buttons lead to the form at the end of the page, not to the sign-up.
    n = body.count('href="#start"')
    assert n >= 1, 'partners: form links not found'
    body = body.replace('id="start"', 'id="enquire"').replace('href="#start"', 'href="#enquire"')
    logic = patch(logic, "      TID: 'pg-tab-' + t,", "      TID: 'pg-tab-' + t,\n      sent: !!st.sent, notSent: !st.sent, busy: st.busy ? true : null, error: st.error || null,\n      send: (e) => sendPartner(this, e),", label='partners state')
    return body, logic


def strategy(body, logic):
    """The design's report is a mock-up: the strategy is worked out from the
    answers (src/design/strategy.js), shown on the page and emailed (api/form.js)."""
    body = patch(body, '<h2 class="sb-q">Your strategy is on its way.</h2><p class="sb-sub">We’ll email your personalised strategy to {{qEmail}}. Your recommended creators and campaign brief will be ready when you launch your campaign.</p>',
                 '<sc-if value="{{qMailed}}"><h2 class="sb-q">Your strategy is on its way.</h2><p class="sb-sub">We’ll email your personalised strategy to {{qEmail}}. Your recommended creators and campaign brief will be ready when you launch your campaign.</p></sc-if><sc-if value="{{qMailFailed}}"><h2 class="sb-q">Your strategy is ready.</h2><p class="sb-sub">We couldn’t email it just now, so save it as a PDF to keep it.</p></sc-if>', label='strategy done')
    row = lambda name: f'<sc-for list="{{{{plan.{name}}}}}" as="r"><div class="sb-line"><b>{{{{r.k}}}}</b><span>{{{{r.v}}}}</span></div></sc-for>'  # noqa: E731
    report = ('<div class="sb-blk"><div class="sb-lbl">Recommended approach</div><div class="sb-ap">{{plan.title}}</div>'
              '<div class="sb-kpis"><sc-for list="{{plan.kpis}}" as="r"><span><em>{{r.k}}</em><b>{{r.v}}</b></span></sc-for></div></div>'
              '<div class="sb-blk"><div class="sb-h3">Budget allocation</div><sc-for list="{{plan.split}}" as="r"><div class="sb-al"><span>{{r.label}} · {{r.sum}}</span><b>{{r.pct}}</b><i><em style="{{r.style}}"></em></i></div></sc-for><p class="sb-basis">{{plan.basis}}</p></div>'
              # Creators on Linkable who agreed to be shown here; the block is
              # there only when somebody fits (actions.js, loadCreators).
              '<sc-if value="{{hasPicks}}"><div class="sb-blk"><div class="sb-h3">Your recommended creators</div><div class="sb-crs sb-picks"><sc-for list="{{picks}}" as="c"><div class="sb-cr"><img loading="lazy" decoding="async" src="{{c.photo}}" alt=""><b>{{c.name}}</b><small>{{c.where}}</small><span><em>{{c.followers}}</em> followers{{c.engagement}}</span></div></sc-for></div></div></sc-if>'
              f'<div class="sb-blk"><div class="sb-h3">Creators to look for</div>{row("creators")}</div>'
              f'<div class="sb-blk"><div class="sb-h3">Campaign brief</div>{row("brief")}</div>'
              f'<div class="sb-blk"><div class="sb-h3">30-day roadmap</div>{row("weeks")}</div>'
              f'<div class="sb-blk"><div class="sb-h3">Targets</div>{row("targets")}</div>')
    i = body.index('<div class="sb-sum">')
    j = body.index('</sc-for></div>', i) + len('</sc-for></div>')
    body = body[:j] + '\n<sc-if value="{{plan}}">' + report + '</sc-if>' + body[j:]
    body = patch(body, 'Start again</button><span></span>', 'Start again</button><span class="sb-gap"></span><button type="button" class="btn btn-ghost" onClick="{{qPrint}}" style="min-height: 48px; font-size: 15px; padding: 0 20px; cursor: pointer; font-family: inherit">Save as PDF</button>', label='strategy pdf')
    logic = patch(logic, "t: 'Where should we send your strategy?', s: 'Your personalised strategy will arrive in a few minutes.'",
                  "t: 'Where should we send your strategy?', s: 'Your personalised strategy will arrive in a few minutes. Our team may write to you about it.'", label='strategy email question')
    logic = patch(logic, '/.+@.+\\..+/.test(qv)', '/^[^\\s@]+@[^\\s@]+\\.[^\\s@]+$/.test(qv.trim())', label='strategy email check')
    logic = patch(logic, 'if (qi === QS.length - 1) this.setState({ qDone: true }); else',
                  "if (qi === QS.length - 1) {\n"
                  "        this.setState({ qDone: true });\n"
                  "        sendStrategyLead(this, { cs, Email: qa.email.trim(), Website: qa.site, 'Business type': qa.type, Industry: qa.ind, Goal: qa.goal, Approach: qa.model, Budget: qa.budget, Market: qa.mkt, Experience: qa.exp });\n"
                  "        document.getElementById('quiz')?.scrollIntoView({ block: 'start' });\n"
                  "      } else", label='strategy finish')
    logic = patch(logic, "      qEmail: qa.email || '',", "      qEmail: (qa.email || '').trim(),\n      qMailed: !st.mailFailed,\n      qMailFailed: !!st.mailFailed,\n      picks: st.picks || [],\n      hasPicks: !!(st.picks && st.picks.length),\n      plan: qDone ? buildStrategy(qa, QS.find((q) => q.id === 'budget').o.indexOf(qa.budget), cs) : null,\n      qPrint: () => window.print(),", label='strategy plan')
    # Enter moves on, as in any form.
    logic = patch(logic, 'componentDidMount() {', "componentDidMount() {\n    document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.classList?.contains('sb-in')) this.renderVals().qNext(); });", label='strategy enter')
    return body, logic


GUIDES = {}


def help_centre(body, logic):
    """The four Help Centre pages carry the same guides; they live once, in
    src/design/guides.js, and every guide has a page of its own (build.mjs)."""
    i = logic.index('const HG = ') + len('const HG = ')
    guides, n = json.JSONDecoder().raw_decode(logic[i:])
    assert GUIDES.setdefault('all', guides) == guides, 'the Help Centre pages disagree about the guides'
    logic = patch(logic[:i - len('const HG = ')] + logic[i + n + 1:], "    const hst = this.state || {};", "    const HG = guides(cs);\n    const hst = this.state || {};", label='help guides')
    # The currency is worked out first: a guide quotes prices.
    m = re.search(r"    let tz = '';\n    try \{ tz = .*?\n    const cs = [^\n]*\n", logic, re.S)
    assert m, 'help: currency block changed'
    logic = logic.replace(m.group(0), '').replace('    const HG = guides(cs);', m.group(0) + '    const HG = guides(cs);')
    logic = patch(logic, "href: 'HelpArticle.dc.html#' + g.slug, go: () => this.setState({ hslug: g.slug }) })", "href: '/help/' + g.aud + '/' + g.slug })", label='help links')
    logic = patch(logic, "    let hslug = hst.hslug;\n    if (!hslug) { try { hslug = (window.location.hash || '').replace('#', ''); } catch (e) {} }\n    const hart = HG.find((g) => g.slug === hslug) || HG[0];",
                  "    const hart = HG.find((g) => g.slug === pageData().slug) || HG[0];", label='help article')
    logic = re.sub(r"\n    if \(!this\.__hcHash\).*?\n", '\n', logic)
    # What the Contact page's form needs is on these pages by accident.
    logic = between(logic, "    const B = [cs + '1,000'", "const on = '#FFFFFF', off = 'transparent', sh = '0 1px 3px rgba(35,35,35,.12)';\n", '', 'help leftovers')
    logic = between(logic, '      asBrand: () =>', 'reset: () => this.setState({ sent: false }),\n', '', 'help leftovers 2')
    body = body.replace(' onClick="{{r.go}}"', '')
    # Each guide has its own date, and ours can end with what to do when stuck.
    body = body.replace('<p class="hc-upd">Last updated 28 December 2026</p>', '<sc-if value="{{art.hasHelp}}" hint-placeholder-val="{{ false }}"><h2 class="hc-fixh">If something isn’t working</h2><sc-for list="{{art.help}}" as="x" hint-placeholder-count="6"><div class="hc-fix"><h3>{{x.h}}</h3><p>{{x.p}}</p></div></sc-for></sc-if><p class="hc-upd">Last updated {{art.updated}}</p>')
    return body, logic


def own_guides():
    """Guides the design doesn't have, written by us."""
    return json.load(open(os.path.join(ROOT, 'tools', 'design', 'own-guides.json'), encoding='utf-8'))


def write_guides():
    """src/design/guides.js: the guides as the design wrote them. Its boxes that
    say "Screenshot placeholder" are left out until there are screenshots."""
    text = json.dumps([dict({'help': [], 'updated': '28 December 2026'}, **g, hasHelp=bool(g.get('help')), hasShot=False, shot='') for g in GUIDES['all'] + own_guides()], ensure_ascii=False, indent=1)
    # Prices follow the visitor's currency, as on every other page.
    text, n = re.subn(r'€(?=\d)', '${cs}', text)
    assert n == 3 and '`' not in text, f'guides: {n} prices'
    text = re.sub(r'"((?:[^"\\]|\\.)*\$\{cs\}(?:[^"\\]|\\.)*)"', r'`\1`', text)
    open(os.path.join(ROOT, 'src', 'design', 'guides.js'), 'w', encoding='utf-8').write(
        '// Generated by tools/design/import.py from the design canvas; do not edit by hand.\n'
        '// The Help Centre guides; `cs` is the currency sign prices are shown in.\n'
        f'export const guides = (cs) => {text};\n')


def blog(body, logic):
    # Featured card: the newest post.
    feat_start = '<a class="bl-feat" href="Post.dc.html">'
    i = body.find(feat_start)
    j = body.find('</a>', i) + 4
    f = body[i:j]
    f = patch(f, feat_start, '<a class="bl-feat" href="{{feat.href}}">')
    f, n = re.subn(r'<img src="/_blob/[a-f0-9]{32}" alt="[^"]*"', '<img src="{{feat.src}}" srcset="{{feat.srcset}}" sizes="(max-width: 1000px) 100vw, 640px" alt="{{feat.alt}}" fetchpriority="high"', f)
    assert n == 1, 'blog: featured image'
    f = patch(f, 'Featured</span><span>For brands</span><span>·</span><span>5 min read</span>',
              'Featured</span><span>{{feat.cat}}</span><span>·</span><span>{{feat.mins}}</span>')
    f = patch(f, '>How to run your first gifted creator campaign</h2>', '>{{feat.title}}</h2>')
    f = patch(f, '>A step-by-step guide to finding the right creators, launching your campaign and managing content.</p>', '>{{feat.ex}}</p>')
    f = patch(f, 'font-weight: 600">Linkable team</span><span style="font-size: 14px; color: #666563">8 Oct 2026</span>',
              'font-weight: 600">{{feat.author}}</span><span style="font-size: 14px; color: #666563">{{feat.date}}</span>')
    body = body[:i] + f + body[j:]
    # Post cards.
    body = patch(body, '<a class="bl-card" href="Post.dc.html">', '<a class="bl-card" href="{{p.href}}">')
    body = patch(body, '<img src="{{p.src}}" alt=""',
                 '<img src="{{p.src}}" srcset="{{p.srcset}}" sizes="(max-width: 620px) 100vw, (max-width: 1000px) 50vw, 400px" alt="{{p.alt}}" loading="lazy"')
    # A page at a time; the button goes when there is nothing left.
    m = re.search(r'<div style="margin-top: 40px; text-align: center"><button type="button" class="btn btn-ghost" style="([^"]*)">Load more</button></div>', body)
    assert m, 'blog: load more button'
    body = body.replace(m.group(0), f'<sc-if value="{{{{moreShow}}}}"><div style="margin-top: 40px; text-align: center"><button type="button" class="btn btn-ghost" onClick="{{{{showMore}}}}" style="{m.group(1)}; font-family: inherit">Load more</button></div></sc-if>')
    # Logic: real posts in place of the mock list.
    logic = re.sub(r'const all = \[.*?\n\s*\];', 'const all = pageData().posts;', logic, count=1, flags=re.S)
    assert 'const all = pageData().posts;' in logic, 'blog: mock post list not found'
    logic = patch(logic, "const cat = (this.state && this.state.cat) || 'All articles';",
                  "const cat = (this.state && this.state.cat) || 'All articles';\n"
                  "    const PAGE = 12;\n"
                  "    const limit = (this.state && this.state.limit) || PAGE;\n"
                  "    const inCat = all.filter((p) => cat === 'All articles' || p.cat === cat);")
    logic = patch(logic, "cats: ['All articles', 'For brands', 'For creators'].map((c) => ({ label: c, pick: () => this.setState({ cat: c }),",
                  "feat: pageData().feat,\n      cats: ['All articles', ...pageData().cats].map((c) => ({ label: c, pick: () => this.setState({ cat: c, limit: PAGE }),")
    logic = patch(logic, "posts: all.filter((p) => cat === 'All articles' || p.cat === cat),",
                  "posts: inCat.slice(0, limit),\n"
                  "      moreShow: inCat.length > limit,\n"
                  "      showMore: () => this.setState({ limit: limit + PAGE }),\n"
                  "      newsError: (this.state && this.state.newsError) || null,\n"
                  "      newsMessage: (this.state && this.state.newsMessage) || '',\n"
                  "      newsBusy: (this.state && this.state.newsBusy) ? true : null,")
    logic = patch(logic, 'subscribe: () => this.setState({ subbed: true }),', 'subscribe: (e) => subscribe(this, e),')
    return newsletter_box(body), logic


def post(body, logic):
    body = patch(body, '<div class="ps-progress" aria-hidden="true"><span></span></div>',
                 '<div class="ps-progress" aria-hidden="true"><span data-lk-own></span></div>')
    body = patch(body, '<span class="bl-tag">For brands</span><span>Guide</span><span>·</span><span>5 min read</span>',
                 '<span class="bl-tag">{{post.cat}}</span><span>Guide</span><span>·</span><span>{{post.mins}}</span>')
    body = patch(body, '>How to run your first gifted creator campaign</h1>', '>{{post.title}}</h1>')
    body = patch(body, '>From choosing the product to reviewing content, a step by step guide to getting your first campaign live.</p>', '>{{post.excerpt}}</p>')
    body = patch(body, 'font-weight: 600">Linkable team</span>', 'font-weight: 600">{{post.author}}</span>')
    body = patch(body, '<time datetime="2026-10-08">8 Oct 2026</time></span><span>·</span><span>Updated <time datetime="2026-10-08">8 Oct 2026</time></span>',
                 '<time datetime="{{post.day}}">{{post.date}}</time></span><sc-if value="{{post.updated}}"><span>·</span><span>Updated <time datetime="{{post.updatedDay}}">{{post.updated}}</time></span></sc-if>')
    body, n = re.subn(r'<div class="ps-hero"><img src="/_blob/[a-f0-9]{32}" alt="[^"]*" style="([^"]*)"></div>',
                      r'<div class="ps-hero"><img src="{{post.src}}" srcset="{{post.srcset}}" sizes="(max-width: 1240px) 100vw, 1192px" alt="{{post.alt}}" fetchpriority="high" style="\1; object-position: 50% 28%"></div>' '\n'
                      # The stock photo licence asks for a credit line.
                      r'<sc-if value="{{post.credit}}"><div class="ps-credit">Photo: <a href="{{post.credit.url}}" target="_blank" rel="noopener nofollow">{{post.credit.name}}</a>{{post.credit.on}}</div></sc-if>', body)
    assert n == 1, 'post hero'
    body = between(body, '<nav class="ps-toc">', '</nav>',
                   '<nav class="ps-toc"><sc-for list="{{toc}}" as="t"><a class="{{t.cls}}" href="#{{t.id}}">{{t.label}}</a></sc-for></nav>', 'post toc')
    body = patch(body, 'href="#share-linkedin"', 'href="{{post.shareLinkedin}}" target="_blank" rel="noopener"')
    body = patch(body, 'href="#share-x"', 'href="{{post.shareX}}" target="_blank" rel="noopener"')
    body = patch(body, 'href="#copy-link" aria-label="Copy link"', 'href="{{post.url}}" onClick="{{copyLink}}" aria-label="{{copyLabel}}"')
    mobile = re.search(r'<details class="ps-mtoc"><summary>.*?</summary>', body, re.S).group(0)
    body = between(body, '<article class="ps-body">', '<div class="ps-cta">',
                   '<article class="ps-body">\n<sc-if value="{{post.toc.length}}">' + mobile + '<nav><sc-for list="{{toc}}" as="t"><a href="#{{t.id}}">{{t.label}}</a></sc-for></nav></details></sc-if>\n<sc-html value="{{post.body}}"></sc-html>\n<div class="ps-cta">', 'post body')
    # The box under the article depends on who the post is for: a brand post
    # offers the trial, a creator post offers Pitch (build.mjs, postCta). Its
    # link is swapped in post_links below, once the design's links are mapped.
    body = patch(body, '>Launch your first gifted campaign</div>', '>{{post.cta.title}}</div>')
    body = patch(body, '>Creators apply, you choose who to work with and Linkable handles the rest.</p>', '>{{post.cta.text}}</p>')
    body = patch(body, '>Start your free trial<span class="dot"', '>{{post.cta.label}}<span class="dot"')
    card = ('<sc-for list="{{related}}" as="r"><a class="bl-card" href="{{r.href}}"><div class="bl-img"><img src="{{r.src}}" srcset="{{r.srcset}}" '
            'sizes="(max-width: 620px) 100vw, (max-width: 1000px) 50vw, 400px" alt="{{r.alt}}" loading="lazy" style="width: 100%; height: 100%; object-fit: cover; display: block"></div>'
            '<div style="padding: 18px 4px 4px"><div style="display: flex; align-items: center; gap: 8px; font-size: 13.5px; color: #666563"><span class="bl-tag">{{r.cat}}</span><span>{{r.mins}}</span></div>'
            '<h3 style="margin: 12px 0 0; font-size: 20px; line-height: 1.3; letter-spacing: -0.02em; font-weight: 500; color: #222222">{{r.title}}</h3></div></a></sc-for>')
    # The design's three related cards share this exact markup; check before swapping them for the loop.
    assert body.count('<a class="bl-card" href="#top"><div class="bl-img">') == 3, 'post: related cards changed'
    body = between(body, '<div class="bl-grid"><a class="bl-card" href="#top">', '</div></a></div>\n',
                   '<div class="bl-grid">' + card + '</div>\n', 'post related')
    logic = patch(logic, "    const toc = {};\n    for (let i = 0; i < 7; i++) toc['toc' + i] = i === t ? 'on' : '';\n    return {\n      ...toc,",
                  "    const { post, related } = pageData();\n"
                  "    const copied = !!(this.state && this.state.copied);\n"
                  "    return {\n"
                  "      post, related,\n"
                  "      toc: post.toc.map((x, i) => ({ ...x, cls: i === t ? 'on' : '' })),\n"
                  "      copyLabel: copied ? 'Link copied' : 'Copy link',\n"
                  "      copyLink: (e) => copyLink(this, e, post.url),\n"
                  # The newsletter box under articles for brands (post_newsletter).
                  "      subbed: !!(this.state && this.state.subbed), notSubbed: !(this.state && this.state.subbed),\n"
                  "      newsError: (this.state && this.state.newsError) || null,\n"
                  "      newsMessage: (this.state && this.state.newsMessage) || '',\n"
                  "      newsBusy: (this.state && this.state.newsBusy) ? true : null,\n"
                  "      subscribe: (e) => subscribe(this, e),", label='post logic')
    return body, logic


def legal(body, logic):
    # The eyebrow is LEGAL on the legal documents; /bot reuses this layout with its own.
    body = patch(body, '>LEGAL</div>', '>{{doc.eyebrow}}</div>')
    body = patch(body, '>Privacy Policy</h1>', '>{{doc.title}}</h1>')
    body = patch(body, '>How we collect, use and protect personal data when you use Linkable.</p>', '>{{doc.lede}}</p>')
    body = patch(body, '>Last updated 8 October 2026</div>', '>Last updated {{doc.updated}}</div>')
    body = between(body, '<nav class="lg-toc">', '</nav>',
                   '<nav class="lg-toc"><sc-for list="{{doc.toc}}" as="t"><a href="#{{t.id}}">{{t.label}}</a></sc-for></nav>', 'legal toc')
    # One link per other legal document (the design had one, to the terms).
    body = between(body, '<div style="margin-top: 24px; padding-top: 20px; border-top: 1px solid #ECEAE5; font-size: 14.5px"><a href="Terms.dc.html"', '</a></div>',
                   '<div style="margin-top: 24px; padding-top: 20px; border-top: 1px solid #ECEAE5; font-size: 14.5px; display: flex; flex-direction: column; align-items: flex-start; gap: 10px">'
                   '<sc-for list="{{doc.others}}" as="o"><a href="{{o.href}}" style="display: inline-flex; align-items: center; gap: 6px; color: #232323; font-weight: 600; text-decoration: none">{{o.label}}' + ARROW + '</a></sc-for></div>',
                   'legal side links')
    body = between(body, '<article class="lg-body">', '</article>',
                   '<article class="lg-body"><sc-html value="{{doc.body}}"></sc-html></article>', 'legal body')
    logic = patch(logic, 'return {\n      cookieShow:', 'return {\n      doc: pageData().doc,\n      cookieShow:', label='legal logic')
    return body, logic


def post_links(body):
    return patch(body, f'<a class="btn btn-arrow btn-inv" href="{APP_BRAND_SIGNUP}" style="margin-top: 20px', '<a class="btn btn-arrow btn-inv" href="{{post.cta.href}}" style="margin-top: 20px', label='post cta link')


PAGE_PATCHES = {'home': home, 'pricing': pricing, 'contact': contact, 'partners': partners,
                'tools-influencer-marketing-strategy-builder': strategy,
                'help': help_centre, 'help-brands': help_centre, 'help-creators': help_centre, 'help-article': help_centre,
                'blog': blog, 'post': post, 'legal': legal}
# Patches that need the real links, so they run after the link mapping.
LINK_PATCHES = {'post': post_links}

# Every page jumps to the top when it opens: the canvas keeps the scroll of an
# artboard between visits. On the site that would break links to a section
# (/pricing#compare, a post's contents) and the browser's own back/forward
# scroll, so it is left out.
TO_TOP = re.compile(r"\n *try \{ if \('scrollRestoration' in history\) history\.scrollRestoration = 'manual'; \} catch \(e\) \{\}"
                    r"\n *const toTop = .*?\n *toTop\(\); requestAnimationFrame\(toTop\); setTimeout\(toTop, \d+\);", re.S)


def scroll_to_top(logic, name):
    out = TO_TOP.sub('', logic)
    assert 'scrollRestoration' not in out and 'toTop' not in out, f'{name}: scroll to top block changed'
    return out


# Styles added on top of a page's own block, for content the mock-ups did not have.
PAGE_CSS = {
    'post': """
/* --- added for real articles: the mock-up only used h2, p and ul ------------ */
.ps-body h3{margin:36px 0 0;font-size:22px;line-height:1.3;letter-spacing:-0.02em;font-weight:500;color:#232323}
.ps-body ol{margin:16px 0 0;padding:0 0 0 24px;display:flex;flex-direction:column;gap:10px}
.ps-body ol li{padding-left:4px}
.ps-body ol li::before{content:none}
.ps-body ol li::marker{font-weight:600;color:#232323}
.ps-body blockquote{margin:24px 0 0;padding:20px 24px;border-radius:18px;background:#F6F4EF;border:1px solid #ECEAE5;font-size:17px;line-height:1.6;color:#232323}
.ps-body blockquote p{margin:0}
.ps-body strong{font-weight:600;color:#232323}
.ps-body a{color:#232323;text-decoration:underline;text-underline-offset:3px}
.ps-body .ps-cta a{text-decoration:none}
.ps-credit{margin-top:10px;text-align:right;font-size:13px;color:#666563}
.ps-credit a{color:inherit;text-decoration:underline;text-underline-offset:2px}
""",
    'help-article': """
/* The numbers are drawn; the list's own markers stay off. */
.hc-steps,.hc-steps>li{list-style:none}
html body .hc-steps>li{padding-left:0}
.hc-steps>li::before{content:none!important}
html body .hc-body h2.hc-fixh{margin:48px 0 0}
.hc-fix{margin-top:24px}
.hc-fix h3{margin:0;font-size:17px;line-height:1.4;font-weight:500;color:#222222}
.hc-fix p{margin:6px 0 0}
.hc-steps p,.hc-fix p{overflow-wrap:anywhere}
""",
    'partners': """
.pt-creators{margin:32px 0 0;font-size:16px;line-height:1.55;color:#666563}
.pt-creators a{color:#222222;font-weight:500;text-decoration:underline;text-underline-offset:3px}
""",
    'tools-influencer-marketing-strategy-builder': """
/* --- added: the finished strategy, and how it prints --- */
.sb-line{display:grid;grid-template-columns:150px minmax(0,1fr);gap:16px;padding:10px 0;font-size:15px;line-height:1.5;color:#666563}
.sb-line b{font-weight:500;color:#222222}
.sb-picks .sb-cr:nth-child(3){display:flex}
.sb-basis{margin:16px 0 0;font-size:13.5px;line-height:1.5;color:#777672}
.sb-gap{flex:1}
#quiz{scroll-margin-top:96px}
@media (max-width:760px){.sb-line{grid-template-columns:minmax(0,1fr);gap:2px}.sb-done .sb-nav{flex-wrap:wrap}}
@media print{header,footer,main>section:not(#top),.pg-crumb,.sb-hero,.sb-done .sb-nav,.sb-ok,.sb-done>.sb-sub{display:none!important}#top{padding:0!important}.sb-quiz{max-width:none;margin:0;padding:0;border:0;box-shadow:none}.sb-blk{break-inside:avoid}.sb-bar,.sb-al i,.sb-al em{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
""",
    'legal': """
/* --- added for the real legal text (h3 subsections, numbered lists, an intro before the first h2) --- */
.lg-body > :first-child{margin-top:0}
.lg-body > p + h2:first-of-type{margin-top:48px}
.lg-body h3{margin:32px 0 0;font-size:19px;line-height:1.35;letter-spacing:-0.01em;font-weight:600;color:#232323}
.lg-body ol{margin:12px 0 0;padding:0 0 0 22px;display:flex;flex-direction:column;gap:8px}
.lg-body strong{font-weight:600;color:#232323}
/* --- added for /bot (a user agent, an IP list and robots.txt examples) --- */
.lg-body code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.88em;padding:1px 6px;border-radius:6px;background:#F6F4EF;border:1px solid #ECEAE5;color:#232323;overflow-wrap:anywhere}
.lg-body pre{margin:12px 0 0;padding:14px 18px;border-radius:12px;background:#F6F4EF;border:1px solid #ECEAE5;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:14.5px;line-height:1.6;color:#232323;white-space:pre-wrap;overflow-wrap:anywhere}
""",
}

FONTS = """/* Self-hosted fonts. Satoshi is the design's own variable font (weights
   300-900, converted to woff2); Fraunces is a copy of the Google Font the design
   links (latin + latin-ext subsets). */
@font-face{font-family:'Satoshi';font-style:normal;font-weight:300 900;font-display:swap;src:url(/assets/fonts/satoshi-variable.woff2) format('woff2')}
@font-face{font-family:'Fraunces';font-style:normal;font-weight:600;font-display:swap;src:url(/assets/fonts/fraunces-600-latin-ext.woff2) format('woff2');unicode-range:U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF}
@font-face{font-family:'Fraunces';font-style:normal;font-weight:600;font-display:swap;src:url(/assets/fonts/fraunces-600-latin.woff2) format('woff2');unicode-range:U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD}
"""
FIXES = """
/* --- fixes on top of the design --------------------------------------------- */
/* The featured review rides a scroll-driven entry animation; the design's
   reduced-motion override forgot it, which left the card invisible. */
@media (prefers-reduced-motion: reduce){.rv2-feat{animation:none!important}}
/* What a form is missing, or why it could not be sent. */
.lk-err{margin:12px 0 0;font-size:14px;line-height:1.5;color:#B42318}
/* Busy state for the form buttons. */
.btn[aria-busy="true"]{opacity:.6;pointer-events:none}
"""

HEADER = (
    '// Generated by tools/design/import.py from the design canvas; do not edit by hand.\n'
    "import { DCLogic, pageData } from '../../runtime.js';\n"
    "import { copyLink, sendDemo, sendPartner, sendStrategyLead, subscribe } from '../../actions.js';\n"
    "import { buildStrategy } from '../../strategy.js';\n"
    "import { guides } from '../../guides.js';\n"
    "import { acceptAll, consentChoice, rejectAll } from '../../../consent.js';\n\n"
)


# ------------------------------------------------------------------- images
def load_sizes():
    """The widest each image is drawn, in CSS pixels (tools/design/measure.mjs)."""
    p = os.path.join(ROOT, 'tools', 'design', 'image-widths.json')
    return json.load(open(p)) if os.path.exists(p) else {}


SIZES = load_sizes()
images = {f.split('.')[0]: os.path.join(ASSETS_IN, f) for f in os.listdir(ASSETS_IN)}
served = {}  # id -> {src, w, srcset}
missing = set()


POOL = ThreadPoolExecutor(max_workers=6)
encoding = []


def encode(im, w, out):
    from PIL import Image
    small = im if w == im.width else im.resize((w, max(1, round(im.height * w / im.width))), Image.LANCZOS)
    small.save(out, 'WEBP', quality=84, method=4)


def serve(i):
    """Write image `i` for the web once and return how to reference it."""
    if i in served:
        return served[i]
    if i not in images:
        missing.add(i)
        served[i] = {'src': f'/assets/site/{i}', 'w': 0, 'srcset': None}
        return served[i]
    src = images[i]
    ext = src.rsplit('.', 1)[1].lower()
    if ext not in ('jpg', 'jpeg', 'png', 'webp'):  # SVG and the rest as they are
        shutil.copyfile(src, os.path.join(ASSETS_OUT, os.path.basename(src)))
        served[i] = {'src': f'/assets/site/{os.path.basename(src)}', 'w': 0, 'srcset': None}
        return served[i]
    from PIL import Image
    im = Image.open(src)
    im = im.convert('RGBA' if im.mode in ('RGBA', 'LA', 'P') else 'RGB')
    drawn = SIZES.get(i)
    full = min(im.width, 1800, max(48, round(drawn * 2)) if drawn else 1800)
    widths = sorted({full, *([800] if full > 1100 else [])})
    names = {}
    for w in widths:
        names[w] = i + ('' if w == full else f'-{w}') + '.webp'
        encoding.append(POOL.submit(encode, im, w, os.path.join(ASSETS_OUT, names[w])))
    served[i] = {
        'src': f'/assets/site/{names[full]}', 'w': full,
        'srcset': ', '.join(f'/assets/site/{names[w]} {w}w' for w in widths) if len(widths) > 1 else None,
        'sizes': f'(max-width: 760px) 100vw, {min(round(drawn), 900) if drawn else 900}px',
    }
    return served[i]


BLOB = re.compile(r'/_blob/([a-f0-9]{32})')


def with_images(text):
    return BLOB.sub(lambda m: serve(m.group(1))['src'], text)


def body_images(body):
    """Static <img>s get their smaller copy and load late below the first screen."""
    first = body.find('</section>')

    def tag(m):
        t = m.group(0)
        i = BLOB.search(t)
        add = ''
        if i:
            s = serve(i.group(1))
            if s['srcset'] and 'srcset=' not in t:
                add += f' srcset="{s["srcset"]}" sizes="{s["sizes"]}"'
        if m.start() > first and 'loading=' not in t:
            add += ' loading="lazy" decoding="async"'
        return re.sub(r'^<img', '<img' + add, t)
    return with_images(re.sub(r'<img\b[^>]*>', tag, body))


# ------------------------------------------------------------ reading a page
# Sentences that say something the product does not do. They are corrected in the
# whole file, so the page, its description and its structured data agree.
# Brands pay 2.5% on tracked sales and 5% on creators' fees (service-grpc
# fees_engine.go, feeServiceFeePercent); the design said 2.5% on both.
SAYS = {
    'CreatorDiscovery': [('+ 2.5% transaction fee', '+ 2.5% of tracked sales')],
    'Main': [('+ 2.5% transaction fee', '+ 2.5% of tracked sales'),
             ('What is the 2.5% transaction fee?', 'What are the transaction fees?'),
             ('Linkable charges a 2.5% transaction fee on tracked affiliate sales and paid creator fees, regardless of your subscription plan.',
              'Linkable charges 2.5% on tracked affiliate sales and 5% on fees paid to creators, on every plan.')],
    'Ecommerce': [('A 2.5% transaction fee applies to tracked affiliate sales and paid creator fees.', 'Linkable charges 2.5% on tracked affiliate sales and 5% on fees paid to creators.')],
    'Pricing': [('+ 2.5% transaction fee', '+ 2.5% of tracked sales'),
                ('How does the 2.5% transaction fee work?', 'How do the transaction fees work?'),
                ('Linkable charges 2.5% on tracked affiliate sales and on fees paid to creators through Linkable. For example, a $100 creator fee carries a $2.50 transaction fee. The same rate applies on every plan, including Free.',
                 'Linkable charges 2.5% on tracked affiliate sales and 5% on fees paid to creators through Linkable. For example, a $100 creator fee carries a $5 transaction fee. The same rates apply on every plan, including Free.'),
                # The trial starts with a card and turns into the plan by itself.
                ("If you don't continue with a paid subscription, your account moves to the Free plan. Your public campaigns become private, and you can continue managing your existing collaborations.",
                 "Your plan starts and your card is charged, unless you cancel before the last day. If you don't continue with a paid subscription, your account moves to the Free plan. Your public campaigns become private, and you can continue managing your existing collaborations."),
                ('The 2.5% transaction fee only applies to affiliate sales and fees paid to creators.', 'Transaction fees only apply to affiliate sales and fees paid to creators.'),
                ('<div class="ct-l">Transaction fee</div>', '<div class="ct-l">Fee on tracked sales</div>')],
    'StrategyBuilder': [('strategy in minutes, with recommended creators, budget allocation,', 'strategy in minutes, with the creators to look for, budget allocation,'),
                        ('Six relevant creators selected specifically for your brand.', 'The niche, audience size and location that fit your brand.'),
                        ('<h3>Recommended creators</h3>', '<h3>Creators to look for</h3>'),
                        ('Your recommended creators</div>', 'Examples of creators to look for</div>'),
                        ('Get a personalised influencer marketing strategy, recommended creators and a 30-day action plan in minutes.', 'Get a personalised influencer marketing strategy, the creators to look for and a 30-day action plan in minutes.'),
                        ('Your strategy is based on your website, products, goals, budget and target market, so the collaboration models, budget split and roadmap reflect your brand.',
                         'Your strategy is based on your business type, industry, goal, budget, market and experience, so the collaboration model, budget split and roadmap fit your brand.'),
                        ('We match your brand against creators on Linkable by niche, audience location, audience size and engagement.',
                         'Your strategy describes the creators to look for: niche, audience size and location. When you launch a campaign, Linkable finds creators who match and shows you why.'),
                        ('Your strategy, campaign brief and recommended creators will be ready for you when you sign up.', 'Use the brief from your strategy to set up the campaign, and creators can apply.')],
}
# How a brand really connects, until Linkable is in the assistants' own directories.
SAYS['ChatGPT'] = [('Connect your Linkable account to ChatGPT through the supported integration.',
                    'Add Linkable to ChatGPT with the address in your Linkable settings. This needs a ChatGPT Business, Enterprise or Edu plan.'),
                   ('Linkable connects to ChatGPT through MCP, so ChatGPT can work with your Linkable workspace using the permissions you approve.',
                    'Linkable connects to ChatGPT through MCP, so ChatGPT can work with your Linkable workspace using the permissions you approve. You need a ChatGPT Business, Enterprise or Edu plan to add it.')]
SAYS['Claude'] = [('Connect your Linkable account to Claude.</p>',
                   'Add Linkable to Claude as a custom connector, with the address in your Linkable settings.</p>')]
FEES_BOTH = 'A 2.5% transaction fee applies to tracked sales and paid creator fees.'
for _page in ('HelpCentre', 'HelpBrands', 'HelpCreators', 'HelpArticle'):
    SAYS[_page] = [(FEES_BOTH, 'Linkable charges brands 2.5% on tracked sales and 5% on fees paid to creators.')]


def read_design(name):
    d = open(os.path.join(SRC, name + '.dc.html'), encoding='utf-8').read()
    # The registered office is the one on the Companies House record (tools/legal/content.py).
    d = d.replace('"streetAddress": "10 York Road"', '"streetAddress": "10 Esprit Court, 21 Brune Street"').replace('"postalCode": "SE1 7ND"', '"postalCode": "E1 7ND"')
    assert 'York Road' not in d, f'{name}: old address'
    for old, new in SAYS.get(name, []):
        assert old in d, f'{name}: {old[:60]!r} is not there any more'
        d = d.replace(old, new)
    assert not re.search(r'2\.5% transaction fee', d), f'{name}: check what it says about fees'
    return d


# The layouts of the legal documents and of the 404 as the site already had them
# (tools/design/pages), for an export that comes without those two files: they
# take the Blog page's header, footer and styles, like What's new.
KEPT = {'Privacy': 'legal', 'NotFound': 'notfound'}


def kept_page(name):
    key = KEPT[name]
    middle, css = (open(os.path.join(ROOT, 'tools', 'design', 'pages', f'{key}.{ext}'), encoding='utf-8').read() for ext in ('html', 'css'))
    styles, body, logic = split('Blog')
    head = body[:body.index('</header>') + len('</header>')]
    foot = body[body.index('<footer'):]
    # Only what the header, footer and cookie bar need.
    logic = between(logic, '    const all = [', "const subbed = !!(this.state && this.state.subbed);\n", '', f'{name} logic')
    logic = between(logic, '      cats:', 'subscribe: () => this.setState({ subbed: true }),\n', '', f'{name} logic 2')
    return styles + [css], head + '\n\n' + middle + '\n\n' + foot, logic


def split(name):
    d = read_design(name)
    cut = d.find('</helmet>')
    styles = re.findall(r'<style[^>]*>(.*?)</style>', d[:cut], re.S)
    body = d[cut + len('</helmet>'):d.find('<script type="text/x-dc"')]
    body = body[:body.rfind('</x-dc>')].strip('\n')
    logic = re.search(r'<script type="text/x-dc"[^>]*>(.*?)</script>', d, re.S).group(1).strip('\n')
    assert logic.startswith('class Component extends DCLogic'), f'{name}: logic class not where expected'
    return styles, body, logic


def read_meta(name):
    """The metadata the design carries between its seo markers."""
    d = read_design(name)
    m = re.search(r'<!-- seo:start.*?-->(.*?)<!-- seo:end -->', d, re.S)
    assert m, f'{name}: no metadata block'
    s = m.group(1)
    get = lambda attr, key: html.unescape(re.search(rf'<meta {attr}="{key}" content="([^"]*)"', s).group(1))  # noqa: E731
    ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', s, re.S)
    return {
        'title': html.unescape(re.search(r'<title>(.*?)</title>', s).group(1)),
        'description': get('name', 'description'),
        'robots': get('name', 'robots'),
        'ogTitle': get('property', 'og:title'),
        'ogDescription': get('property', 'og:description'),
        'ogImage': get('property', 'og:image').replace('https://www.linkable.link', ''),
        'ogAlt': get('property', 'og:image:alt'),
        'ld': json.loads(ld.group(1)) if ld else None,
    }


def kept_meta(key):
    title = 'Page Not Found | Linkable'
    desc = 'We couldn’t find that page. Here are a few places to start instead.'
    return {'title': title, 'description': desc, 'robots': 'noindex, follow', 'ogTitle': title, 'ogDescription': desc, 'ogImage': '/og/home.png', 'ogAlt': 'Linkable', 'ld': None}


# The font each file loads for itself; FONTS above serves a woff2 copy instead.
SATOSHI = re.compile(r'@font-face\{font-family:"Satoshi";src:url\("/_blob/[a-f0-9]{32}"\) format\("truetype"\);font-weight:300 900;font-style:normal;font-display:swap\}')


def fold_components(name, body, styles):
    """Put each <dc-import>ed section into the page. Its values live under a name
    of their own, so nothing collides with the page's; its class joins state.js."""
    classes, instances = {}, []

    def place(m):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))
        comp = attrs.pop('name')
        attrs.pop('hint-size', None)
        assert comp in COMPONENTS, f'{name}: unknown section {comp}'
        cstyles, cbody, clogic = split(comp)
        own = re.findall(r'<style[^>]*>(.*?)</style>', cbody, re.S)
        cbody = re.sub(r'<style[^>]*>.*?</style>\n?', '', cbody, flags=re.S)
        assert '<sc-for' not in cbody and 'componentDidMount' not in clogic, f'{comp}: more than plain values'
        if comp == 'FinalCta':
            # The trial is 14 days for every brand that starts one (tracker row 243).
            if '30-day free trial' in cbody:
                cbody = patch(cbody, '30-day free trial', '14-day free trial', label='FinalCta trial length')
        if comp not in classes:
            styles.extend(own)
            classes[comp] = clogic.replace('class Component extends DCLogic', f'class {comp} extends DCLogic')
        slot = f'lk{comp}{len(instances)}'
        instances.append((slot, comp, {k: html.unescape(v) for k, v in attrs.items()}))
        return re.sub(r'\{\{\s*([\w.]+)\s*\}\}', lambda b: '{{' + slot + '.' + b.group(1) + '}}', cbody)
    body = re.sub(r'<dc-import\b([^>]*)>\s*(?:</dc-import>)?', place, body)
    return body, classes, instances


def without_assistants(name, body, logic, styles):
    """Take the ChatGPT and Claude integrations out of a page (AI_ASSISTANTS)."""
    link = re.compile(r'<a\b[^>]*href="(?:ChatGPT|Claude)\.dc\.html"[^>]*>.*?</a>', re.S)
    body = link.sub('', body)
    # A plan-comparison row: drop the whole <div class="ct-r">.
    while (i := body.find('<div class="ct-l">ChatGPT integration (MCP)')) >= 0 or (i := body.find('<div class="ct-l">Claude integration (MCP)')) >= 0:
        start = body.rindex('<div class="ct-r">', 0, i)
        depth, end = 0, start
        for m in re.finditer(r'<div\b|</div>', body[start:]):
            depth += 1 if m.group(0) != '</div>' else -1
            if not depth:
                end = start + m.end()
                break
        body = body[:start] + body[end:]
    if name == 'Main':
        body = re.sub(r'<span>\s*<img\b[^>]*alt="(?:ChatGPT|Claude)"[^>]*>\s*</span>', '', body)
        # The scrolling strip repeats its logos (class int-dup, no alt) for the loop.
        for i in set(re.findall(r'<img\b[^>]*src="/_blob/([a-f0-9]{32})"[^>]*alt="(?:ChatGPT|Claude)"', body)):
            body = re.sub(rf'<img\b[^>]*src="/_blob/{i}"[^>]*>', '', body)
        body = patch(body, 'Connect your store, payment platforms and AI assistants to streamline', 'Connect your store and payment platforms to streamline', label='home integrations text')
    if name == 'Pricing':
        logic = patch(logic, 'Connect your store, payment tools, ChatGPT and Claude.', 'Connect your store and payment tools.', label='pricing integrations text')
    # The Integrations section's grid: four cells in place of six.
    for n, s in enumerate(styles):
        if '#integrations .in-strip' in s:
            s = patch(s, 'grid-template-columns:repeat(6,minmax(0,1fr))!important;margin-top:48px', 'grid-template-columns:repeat(4,minmax(0,1fr))!important;margin-top:48px', label='integrations grid')
            styles[n] = s + '\n@media (max-width:900px){html body #integrations:not(.in-store) .in-strip{grid-template-columns:repeat(2,minmax(0,1fr))!important}html body #integrations:not(.in-store) .in-cell{border-left:0!important;border-top:0!important}html body #integrations:not(.in-store):not(.in-dig) .in-cell:nth-child(even),html body #integrations.in-dig .in-cell:nth-child(1),html body #integrations.in-dig .in-cell:nth-child(3){border-left:1px solid #E8E6E1!important}html body #integrations:not(.in-store):not(.in-dig) .in-cell:nth-child(n+3),html body #integrations.in-dig .in-cell:nth-child(2),html body #integrations.in-dig .in-cell:nth-child(3){border-top:1px solid #E8E6E1!important}}\n'
    left = re.findall(r'.{40}(?:ChatGPT|Claude|\bMCP\b).{30}', body + logic)
    assert not left, f'{name}: still mentions the assistants: {left[:3]}'
    return body, logic


# --------------------------------------------------------------------- run
shutil.rmtree(ASSETS_OUT, ignore_errors=True)
os.makedirs(ASSETS_OUT)
bodies = {}  # finished templates by page key; later pages borrow from the Blog page
skipped = []

for name, (key, address) in PAGES.items():
    if name in ASSISTANT_PAGES and not AI_ASSISTANTS:
        shutil.rmtree(os.path.join(PAGES_OUT, key), ignore_errors=True)
        continue
    kept = name in KEPT and not os.path.exists(os.path.join(SRC, name + '.dc.html'))
    if PARTIAL and not kept and not os.path.exists(os.path.join(SRC, name + '.dc.html')):
        skipped.append(name)
        continue
    styles, body, logic = kept_page(name) if kept else split(name)
    body, classes, instances = fold_components(name, body, styles)
    if not AI_ASSISTANTS:
        body, logic = without_assistants(name, body, logic, styles)
    styles = [SATOSHI.sub('', s) for s in styles]
    assert '/_blob/4ffc2a20e893d1ca298945ba7eb477bb' not in ''.join(styles), f'{name}: Satoshi block changed'

    named = set(re.findall(r'utm_campaign=([\w-]+)', body + logic))
    assert named <= {key, (address or '').strip('/')} or kept or not address, f'{name}: its links say {named}, this page is {key}'
    body, logic = UTM.sub('', body), UTM.sub('', logic)
    logic = scroll_to_top(logic, name)
    if kept:
        if key == 'legal':
            logic = patch(logic, 'return {\n      cookieShow:', 'return {\n      doc: pageData().doc,\n      cookieShow:', label='legal logic')
    elif key in PAGE_PATCHES:
        body, logic = PAGE_PATCHES[key](body, logic)

    links = dict(LINKS, **LINK_OVERRIDES.get(key, {}))
    for old, new in links.items():
        body = body.replace(f'href="{old}"', f'href="{new}"')
        if old.endswith('.dc.html') or '.dc.html#' in old or old in ('#signup', '#login'):
            logic = logic.replace(f"'{old}'", f"'{new}'").replace(f'"{old}"', f'"{new}"')
    if key in LINK_PATCHES:
        body = LINK_PATCHES[key](body)
    if key == 'post':
        body = post_newsletter(body, news_section(bodies['blog']))
    # Anchors left must point at an id on the same page.
    for target in set(re.findall(r'href="#([\w-]+)"', body)) - {'cookie-settings'}:
        assert f'id="{target}"' in body, f'{name}: link to #{target} has no target on the page'
    left = re.findall(r'[\w]+\.dc\.html[^"\']*', body + logic)
    assert not left, f'{name}: unmapped links {sorted(set(left))}'
    assert not re.search(r'30-day(?! (?:roadmap|action plan))', body + logic), f'{name}: still promises a 30-day trial'

    # Consent lives in src/consent.js (it also gates the tracking tags).
    logic = patch(logic, COOKIE_READ, 'if (consentChoice()) this.setState({ cookieDone: true });', label=f'{name} cookie read')
    logic = patch(logic, COOKIE_ACCEPT, 'cookieAccept: () => { acceptAll(); this.setState({ cookieDone: true }); }', label=f'{name} cookie accept')
    logic = patch(logic, COOKIE_REJECT, 'cookieReject: () => { rejectAll(); this.setState({ cookieDone: true }); }', label=f'{name} cookie reject')
    logic = patch(logic, 'class Component extends DCLogic', 'export class PageLogic extends DCLogic' if not instances else 'class Page extends DCLogic')
    if instances:
        logic += '\n\n' + '\n\n'.join(classes.values())
        logic += '\n\n// The page with the values of the shared sections placed on it.\nexport class PageLogic extends Page {\n  renderVals() {\n    return {\n      ...super.renderVals(),\n'
        logic += ''.join(f'      {slot}: new {comp}({json.dumps(props, ensure_ascii=False)}).renderVals(),\n' for slot, comp, props in instances)
        logic += '    };\n  }\n}'

    body, logic = body_images(body), with_images(logic)
    bodies[key] = body
    if key == 'blog':
        news_css = '\n/* --- the Blog page\'s newsletter box --- */\n' + ''.join(NEWS_CSS.findall(''.join(styles)))
        blog_css = with_images(''.join(styles))
    out = os.path.join(PAGES_OUT, key)
    os.makedirs(out, exist_ok=True)
    write = lambda f, t: open(os.path.join(out, f), 'w', encoding='utf-8').write(t)  # noqa: E731
    write('template.html', body + '\n')
    write('state.js', HEADER + logic + '\n')
    write('page.css', f'/* Every style of {name}.dc.html, in the design\'s own order. */\n' + FONTS
          + ''.join(f'\n/* --- block {n} --- */\n' + with_images(s).strip('\n') for n, s in enumerate(styles, 1))
          + PAGE_CSS.get(key, '') + (news_css if key == 'post' else '') + FIXES)
    write('meta.json', json.dumps(dict(kept_meta(key) if kept or key == 'notfound' else read_meta(name), key=key, url=address), ensure_ascii=False, indent=1) + '\n')
    print(f'wrote src/design/pages/{key}/ from ' + (f'tools/design/pages/{key}.html' if kept else f'{name}.dc.html'))

if GUIDES:
    write_guides()
if 'blog' in bodies:
    # What's new: its state.js is written by hand and stays as it is. Its styles
    # are the Blog page's plus its own few (tools/design/whats-new.css).
    open(os.path.join(PAGES_OUT, 'whats-new', 'page.css'), 'w', encoding='utf-8').write(
        '/* Generated: every style of Blog.dc.html, then tools/design/whats-new.css. */\n' + FONTS + blog_css + '\n'
        + open(os.path.join(ROOT, 'tools', 'design', 'whats-new.css'), encoding='utf-8').read() + FIXES)
    open(os.path.join(PAGES_OUT, 'whats-new', 'template.html'), 'w', encoding='utf-8').write(
        whats_new_page(bodies['blog'], open(os.path.join(ROOT, 'tools', 'design', 'whats-new.html'), encoding='utf-8').read()) + '\n')

# What the handoff fixes for the whole site: the day the design was signed off
# (sitemap lastmod), the words on each social card (og.mjs) and the metadata of
# the Help Centre guides (build.mjs).
seo = json.load(open(os.path.join(SRC, 'seo', 'seo-config.json'), encoding='utf-8'))
json.dump({
    'lastmod': seo['lastmod'],
    'cards': {p['og_image'].rsplit('/', 1)[1]: {'title': p['card'][0], 'label': p['card'][1]} for p in seo['pages'] if p.get('card') and p.get('og_image') and (AI_ASSISTANTS or p['file'] not in ASSISTANT_PAGES)},
    # Two guides share a name; the creators' one says so in its title.
    'guides': [dict(g, title='Getting started for creators | Linkable Help Centre') if g['slug'] == 'creator-start' else g for g in seo['help_guides']] + [{
        'slug': g['slug'], 'audience': g['aud'], 'title': f"{g['t']} | Linkable Help Centre", 'description': g['s'],
        'url': f"https://www.linkable.link/help/{g['aud']}/{g['slug']}", 'robots': 'index, follow', 'schema': 'TechArticle + BreadcrumbList',
    } for g in own_guides()],
}, open(os.path.join(ROOT, 'content', 'site.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

for job in encoding:
    job.result()
total = sum(os.path.getsize(os.path.join(ASSETS_OUT, f)) for f in os.listdir(ASSETS_OUT))
print(f'images: {len(served) - len(missing)} written, {total // 1024} KB')
if skipped:
    print(f'not in {SRC}, skipped: {", ".join(skipped)}')
if missing:
    print(f'images missing ({len(missing)}): {" ".join(sorted(missing))}')
    if not PARTIAL:
        sys.exit(1)
