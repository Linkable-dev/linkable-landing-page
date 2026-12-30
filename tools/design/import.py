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
    'StrategyBuilder': ('strategy-builder', '/tools/influencer-marketing-strategy-builder'),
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
# The Pitch page's creator quotes and its "<name> sent a pitch" pop-up are
# sample content in the design (the canvas notes say: replace with real quotes
# and real sent pitches before it goes live). Off until they are real.
PITCH_SAMPLES = False
# The design sells a ChatGPT and a Claude integration ("connects through MCP").
# Linkable has no such connection yet, so until it ships their two pages are not
# built and every link, logo, plan row and sentence about them is left out.
# Set to True and re-import to bring them all back.
AI_ASSISTANTS = False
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
NEWS_CSS = """.bl-news{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:48px;align-items:center;padding:48px 56px;border-radius:28px;background:#F6F4EF;border:1px solid #ECEAE5}
.bl-form{display:flex;gap:8px;padding:6px;border-radius:999px;background:#FFFFFF;border:1px solid #E3E0DA}
.bl-form input{flex:1;min-width:0;border:0;outline:none;background:transparent;padding:0 16px;font:400 15px 'Satoshi',system-ui,sans-serif;color:#232323}
.bl-form input::placeholder{color:#9C9A95}
@media (max-width: 1000px){.bl-news{grid-template-columns:minmax(0,1fr);gap:24px;padding:32px 22px}}
@media (max-width: 620px){.bl-form{flex-direction:column;border-radius:20px}.bl-form input{height:44px}}
"""


def newsletter_box(body):
    """The Blog page's newsletter box, reworded and wired (runs after blog())."""
    body = patch(body, '>New guides in your inbox.</h2>', '>The weekly brand edition.</h2>', label='newsletter heading')
    body = patch(body, '>One short email a month with our latest guides for brands and creators. Unsubscribe any time.</p>',
                 '>Creator marketing insights and product updates, every Thursday. Unsubscribe any time.</p>', label='newsletter promise')
    # Off and dimmed while the address is on its way.
    body = patch(body, 'onClick="{{subscribe}}" style="', 'onClick="{{subscribe}}" disabled="{{newsBusy}}" aria-busy="{{newsBusy}}" style="', label='newsletter busy')
    body = patch(body, '</div>\n<sc-if value="{{newsError}}">', '</div>\n' + NEWS_TRAP + '\n<sc-if value="{{newsError}}">', label='newsletter trap')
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


def footer_whats_new(body, key):
    """Every page's footer lists What's new under the blog."""
    blog_link = '<a class="foot-a" href="#top">Blog</a>' if key == 'blog' else '<a class="foot-a" href="/blog">Blog</a>'
    return patch(body, blog_link, blog_link + '\n<a class="foot-a" href="/whats-new">What’s new</a>', label=f'{key} footer whats-new')


def whats_new_page(blog_body, middle):
    """/whats-new is not in the design. It is the Blog page's header, newsletter
    box, footer and cookie bar around tools/design/whats-new.html, so a new
    design export restyles it with the rest."""
    head = blog_body[:blog_body.index('</header>') + len('</header>')]
    foot = blog_body[blog_body.index('<footer'):]
    # On the Blog page its own links point at the top of the page.
    head = patch(head, '<a class="navlink" href="#top" style="font-size: 15px; color: #232323; font-weight: 600">Blog</a>',
                 '<a class="navlink" href="/blog" style="font-size: 15px; color: #232323">Blog</a>', label='whats-new nav')
    foot = patch(foot, '<a class="foot-a" href="#top">Blog</a>', '<a class="foot-a" href="/blog">Blog</a>', label='whats-new footer')
    middle = patch(middle.strip('\n'), '<!-- newsletter -->', news_section(blog_body), label='whats-new newsletter')
    assert 'id="top"' in middle, 'whats-new: the hero must keep id="top" (link previews are cut from it)'
    return head + '\n\n' + middle + '\n\n' + foot


def split(name):
    d = open(os.path.join(SRC, 'source', name + '.dc.html'), encoding='utf-8').read()
    helmet = d[d.find('<helmet>'):d.find('</helmet>')]
    styles = re.findall(r'<style[^>]*>(.*?)</style>', helmet, re.S)
    body = d[d.find('</helmet>') + len('</helmet>'):d.find('<script type="text/x-dc"')]
    body = body[:body.rfind('</x-dc>')].strip('\n')
    logic = re.search(r'<script type="text/x-dc"[^>]*>(.*?)</script>', d, re.S).group(1).strip('\n')
    assert logic.startswith('class Component extends DCLogic'), f'{name}: logic class not where expected'
    return styles, body, logic


# ------------------------------------------------------------- page patches
def home(body, logic):
    # The "Combined" way of working has no page of its own; its link starts a trial.
    logic = patch(logic, "more: '#start'", f"more: '{APP_BRAND_SIGNUP}'", label='combined card link')
    return body, logic


def pricing(body, logic):
    # Pitch Pro has no trial of its own: only a Pitch Partner's link gives a free
    # month (service-grpc pitch_partners.go, firstProTrialDays). The design's
    # "30-day free trial" under it would have creators charged on day one.
    logic = patch(logic, "(isB ? '14-day free trial' : '30-day free trial')",
                  "(isB ? '14-day free trial' : (yearly ? 'Billed yearly' : 'Billed monthly'))", label='Pitch Pro trial')
    return body, logic


def contact(body, logic):
    logic = patch(logic, 'send: () => this.setState({ sent: true }),', 'send: (e) => sendContact(this, e),', label='contact send')
    # A visible line for a failed send; the design only drew the success state.
    body = patch(body, '<p style="margin: 12px 0 0; font-size: 13px; line-height: 1.5; color: #666563">We reply the same day.',
                 '<sc-if value="{{error}}"><p role="alert" style="margin: 12px 0 0; font-size: 14px; line-height: 1.5; color: #B42318">{{error}}</p></sc-if>\n'
                 '<p style="margin: 12px 0 0; font-size: 13px; line-height: 1.5; color: #666563">We reply the same day.', label='contact error')
    body = patch(body, 'onClick="{{send}}" style="margin-top: 20px;', 'onClick="{{send}}" aria-busy="{{busy}}" style="margin-top: 20px;', label='contact busy')
    logic = patch(logic, 'sent: sent, notSent: !sent,',
                  'sent: sent, notSent: !sent, error: (this.state && this.state.error) || null, busy: !!(this.state && this.state.busy),', label='contact state')
    logic = patch(logic, 'asBrand: () => this.setState({ creator: false }),', 'asBrand: () => this.setState({ creator: false, error: null }),')
    logic = patch(logic, 'asCreator: () => this.setState({ creator: true }),', 'asCreator: () => this.setState({ creator: true, error: null }),')
    return body, logic


def blog(body, logic):
    # Featured card: the newest post.
    feat_start = '<a class="bl-feat" href="Post.dc.html">'
    i = body.find(feat_start)
    j = body.find('</a>', i) + 4
    f = body[i:j]
    f = patch(f, feat_start, '<a class="bl-feat" href="{{feat.href}}">')
    f = patch(f, '<img src="/_blob/805a37b5a4a7d21d3c5ca41108d60d5e" alt=""',
              '<img src="{{feat.src}}" srcset="{{feat.srcset}}" sizes="(max-width: 1000px) 100vw, 640px" alt="{{feat.alt}}"')
    f = patch(f, 'Featured</span><span>For brands</span><span>·</span><span>5 min read</span>',
              'Featured</span><span>{{feat.cat}}</span><span>·</span><span>{{feat.mins}}</span>')
    f = patch(f, '>How to run your first gifted creator campaign</h2>', '>{{feat.title}}</h2>')
    f = patch(f, '>From choosing the product to picking creators and reviewing content, a step by step guide to getting your first campaign live.</p>', '>{{feat.ex}}</p>')
    f = patch(f, 'font-weight: 600">Linkable team</span><span style="font-size: 14px; color: #666563">8 Oct 2026</span>',
              'font-weight: 600">{{feat.author}}</span><span style="font-size: 14px; color: #666563">{{feat.date}}</span>')
    body = body[:i] + f + body[j:]
    # Post cards.
    body = patch(body, '<a class="bl-card" href="Post.dc.html">', '<a class="bl-card" href="{{p.href}}">')
    body = patch(body, '<img src="{{p.src}}" alt=""',
                 '<img src="{{p.src}}" srcset="{{p.srcset}}" sizes="(max-width: 620px) 100vw, (max-width: 1000px) 50vw, 400px" alt="{{p.alt}}" loading="lazy"')
    # The design shows six mock posts; the real blog grows daily, so it shows a
    # page at a time with a button in the design's ghost style.
    body = patch(body, '</a>\n</sc-for>\n</div>\n</div>\n</section>',
                 '</a>\n</sc-for>\n</div>\n'
                 '<sc-if value="{{moreShow}}"><div style="margin-top: 48px; text-align: center">'
                 '<button type="button" class="btn btn-ghost" onClick="{{showMore}}" style="cursor: pointer; font-family: inherit">Show more posts</button>'
                 '</div></sc-if>\n</div>\n</section>', label='show more')
    # Newsletter.
    body = patch(body, '<input type="email" placeholder="you@example.com" aria-label="Email address" autocomplete="off">',
                 '<input type="email" name="email" id="lk-news-email" placeholder="you@example.com" aria-label="Email address" autocomplete="email" required>')
    body = patch(body, '</div>\n</sc-if>\n<sc-if value="{{subbed}}"',
                 '</div>\n<sc-if value="{{newsError}}"><p role="alert" style="margin: 10px 0 0 16px; font-size: 14px; color: #B42318">{{newsError}}</p></sc-if>\n'
                 '</sc-if>\n<sc-if value="{{subbed}}"', label='newsletter error')
    # Logic: real posts in place of the mock list.
    logic = re.sub(r'const all = \[.*?\n\];', 'const all = pageData().posts;', logic, count=1, flags=re.S)
    assert 'const all = pageData().posts;' in logic, 'blog: mock post list not found'
    logic = patch(logic, "const cat = (this.state && this.state.cat) || 'All posts';",
                  "const cat = (this.state && this.state.cat) || 'All posts';\n"
                  "    const PAGE = 12;\n"
                  "    const limit = (this.state && this.state.limit) || PAGE;\n"
                  "    const inCat = all.filter((p) => cat === 'All posts' || p.cat === cat);")
    logic = patch(logic, "cats: ['All posts', 'For brands', 'For creators'].map((c) => ({ label: c, pick: () => this.setState({ cat: c }),",
                  "feat: pageData().feat,\n      cats: ['All posts', ...pageData().cats].map((c) => ({ label: c, pick: () => this.setState({ cat: c, limit: PAGE }),")
    logic = patch(logic, "posts: all.filter((p) => cat === 'All posts' || p.cat === cat),",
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
    body = patch(body, 'font-weight: 600">L</span><span style="color: #232323; font-weight: 600">Linkable team</span><span>·</span><span>8 Oct 2026</span>',
                 'font-weight: 600">{{post.initial}}</span><span style="color: #232323; font-weight: 600">{{post.author}}</span><span>·</span><span>{{post.date}}</span>')
    body = patch(body, '<div class="ps-hero"><img src="/_blob/805a37b5a4a7d21d3c5ca41108d60d5e" alt="" style="width: 100%; height: 100%; object-fit: cover; display: block"></div>',
                 '<div class="ps-hero"><img src="{{post.src}}" srcset="{{post.srcset}}" sizes="(max-width: 1240px) 100vw, 1192px" alt="{{post.alt}}" style="width: 100%; height: 100%; object-fit: cover; display: block"></div>\n'
                 # The stock photo licence asks for a credit line.
                 '<sc-if value="{{post.credit}}"><div class="ps-credit">Photo: <a href="{{post.credit.url}}" target="_blank" rel="noopener nofollow">{{post.credit.name}}</a>{{post.credit.on}}</div></sc-if>',
                 label='post hero')
    body = between(body, '<nav class="ps-toc">', '</nav>',
                   '<nav class="ps-toc"><sc-for list="{{toc}}" as="t"><a class="{{t.cls}}" href="#{{t.id}}">{{t.label}}</a></sc-for></nav>', 'post toc')
    body = patch(body, 'href="#share-linkedin"', 'href="{{post.shareLinkedin}}" target="_blank" rel="noopener"')
    body = patch(body, 'href="#share-x"', 'href="{{post.shareX}}" target="_blank" rel="noopener"')
    body = patch(body, 'href="#copy-link" aria-label="Copy link"', 'href="{{post.url}}" onClick="{{copyLink}}" aria-label="{{copyLabel}}"')
    body = between(body, '<article class="ps-body">', '<div class="ps-cta">',
                   '<article class="ps-body">\n<sc-html value="{{post.body}}"></sc-html>\n<div class="ps-cta">', 'post body')
    # The box under the article depends on who the post is for: a brand post
    # offers the trial, a creator post offers Pitch (build.mjs, postCta). Its
    # link is swapped in post_links below, once the design's links are mapped.
    body = patch(body, '>Launch your first gifted campaign</div>', '>{{post.cta.title}}</div>')
    body = patch(body, '>Creators apply, you choose who to work with and Linkable handles the rest.</p>', '>{{post.cta.text}}</p>')
    body = patch(body, '>Start your free trial<span class="dot"', '>{{post.cta.label}}<span class="dot"')
    card = ('<sc-for list="{{related}}" as="r"><a class="bl-card" href="{{r.href}}"><div class="bl-img"><img src="{{r.src}}" srcset="{{r.srcset}}" '
            'sizes="(max-width: 620px) 100vw, (max-width: 1000px) 50vw, 400px" alt="{{r.alt}}" loading="lazy" style="width: 100%; height: 100%; object-fit: cover; display: block"></div>'
            '<div style="padding: 18px 4px 4px"><div style="display: flex; align-items: center; gap: 8px; font-size: 13.5px; color: #666563"><span class="bl-tag">{{r.cat}}</span><span>{{r.mins}}</span></div>'
            '<h3 style="margin: 12px 0 0; font-size: 20px; line-height: 1.3; letter-spacing: -0.02em; font-weight: 500; color: #232323">{{r.title}}</h3></div></a></sc-for>')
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


def pitch(body, logic):
    if not PITCH_SAMPLES:
        body = between(body, '<section id="creator-quotes"', '</section>\n', '', 'pitch quotes')
        body = between(body, '<div class="{{ntCls}}" aria-hidden="true">', '</small></span></div>\n', '', 'pitch ticker')
        logic = patch(logic, "    const ntTick = () => { if (document.hidden) return; this.setState({ nt: ((this.state && this.state.nt) || 0) + 1 }); };\n"
                      "    this._ntT = setTimeout(() => { ntTick(); this._nt = setInterval(ntTick, 15000); }, 8000);\n", '', label='pitch ticker timer')
    return body, logic


def post_links(body):
    return patch(body, f'<a class="btn btn-arrow" href="{APP_BRAND_SIGNUP}"', '<a class="btn btn-arrow" href="{{post.cta.href}}"', label='post cta link')


PAGE_PATCHES = {'home': home, 'pricing': pricing, 'contact': contact,
                'blog': blog, 'post': post, 'legal': legal, 'pitch': pitch}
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
/* --- the newsletter box under articles for brands (the Blog page's own rules) --- */
""" + NEWS_CSS,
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
/* Busy state for the contact and newsletter buttons. */
.btn[aria-busy="true"]{opacity:.6;pointer-events:none}
"""

HEADER = (
    '// Generated by tools/design/import.py from the design canvas; do not edit by hand.\n'
    "import { DCLogic, pageData } from '../../runtime.js';\n"
    "import { copyLink, sendContact, subscribe } from '../../actions.js';\n"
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
def read_design(name):
    return open(os.path.join(SRC, name + '.dc.html'), encoding='utf-8').read()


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
    if PARTIAL and not os.path.exists(os.path.join(SRC, name + '.dc.html')):
        skipped.append(name)
        continue
    styles, body, logic = split(name)
    body, classes, instances = fold_components(name, body, styles)
    if not AI_ASSISTANTS:
        body, logic = without_assistants(name, body, logic, styles)
    styles = [SATOSHI.sub('', s) for s in styles]
    assert '/_blob/4ffc2a20e893d1ca298945ba7eb477bb' not in ''.join(styles), f'{name}: Satoshi block changed'

    named = set(re.findall(r'utm_campaign=([\w-]+)', body + logic))
    assert named <= {key}, f'{name}: its links say {named}, this page is {key}'
    body, logic = UTM.sub('', body), UTM.sub('', logic)
    logic = scroll_to_top(logic, name)
    if key in PAGE_PATCHES:
        body, logic = PAGE_PATCHES[key](body, logic)

    links = dict(LINKS, **LINK_OVERRIDES.get(key, {}))
    for old, new in links.items():
        body = body.replace(f'href="{old}"', f'href="{new}"')
        if old.endswith('.dc.html') or '.dc.html#' in old:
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
    assert '30-day' not in body + logic, f'{name}: still promises a 30-day trial'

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
    out = os.path.join(PAGES_OUT, key)
    os.makedirs(out, exist_ok=True)
    write = lambda f, t: open(os.path.join(out, f), 'w', encoding='utf-8').write(t)  # noqa: E731
    write('template.html', body + '\n')
    write('state.js', HEADER + logic + '\n')
    write('page.css', f'/* Every style of {name}.dc.html, in the design\'s own order. */\n' + FONTS
          + ''.join(f'\n/* --- block {n} --- */\n' + with_images(s).strip('\n') for n, s in enumerate(styles, 1))
          + PAGE_CSS.get(key, '') + FIXES)
    write('meta.json', json.dumps(dict(read_meta(name), key=key, url=address), ensure_ascii=False, indent=1) + '\n')
    print(f'wrote src/design/pages/{key}/ from {name}.dc.html')

if 'blog' in bodies:
    # What's new: its page.css and state.js are written by hand and stay as they are.
    open(os.path.join(PAGES_OUT, 'whats-new', 'template.html'), 'w', encoding='utf-8').write(
        whats_new_page(bodies['blog'], open(os.path.join(ROOT, 'tools', 'design', 'whats-new.html'), encoding='utf-8').read()) + '\n')

# What the handoff fixes for the whole site: the day the design was signed off
# (sitemap lastmod), the words on each social card (og.mjs) and the metadata of
# the Help Centre guides (build.mjs).
seo = json.load(open(os.path.join(SRC, 'seo', 'seo-config.json'), encoding='utf-8'))
json.dump({
    'lastmod': seo['lastmod'],
    'cards': {p['og_image'].rsplit('/', 1)[1]: {'title': p['card'][0], 'label': p['card'][1]} for p in seo['pages'] if p.get('card') and p.get('og_image')},
    'guides': seo['help_guides'],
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
