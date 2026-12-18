#!/usr/bin/env python3
"""Import the marketing site from a Claude Design export (the "linkable-site" zip).

    python3 tools/design/import.py <extracted zip dir containing source/ and site/>

Reads the design files in source/ (each one a body template, its styles and a
logic class) and the media in site/assets, and writes

    src/design/site.css                 styles shared by every page + self-hosted fonts
    src/design/pages/<page>/template.html
    src/design/pages/<page>/page.css    the page's own styles
    src/design/pages/<page>/state.js    the page's logic class as an ES module
    public/assets/site/*                every image and video the pages reference
    src/design/pages/whats-new/template.html   the one page the design does not draw:
                                        the Blog page's header, newsletter box and
                                        footer around tools/design/whats-new.html

`node tools/design/build.mjs` then renders the pages into the site's HTML files.

Every change the site needs on top of the design (real links, the consent module
in place of the design's localStorage flag, real blog posts and legal text in
place of the mock-ups, working forms) is a patch below that asserts how many
times it matched, so a changed design fails loudly instead of quietly shipping a
placeholder.
"""
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if len(sys.argv) != 2:
    sys.exit(__doc__)
SRC = sys.argv[1]
ASSETS_IN = os.path.join(SRC, 'site', 'assets')
EXTRA_IN = os.path.join(ROOT, 'tools', 'design', 'extra-assets')
ASSETS_OUT = os.path.join(ROOT, 'public', 'assets', 'site')
PAGES_OUT = os.path.join(ROOT, 'src', 'design', 'pages')

# design file -> page key. Terms.dc.html is not imported: it is the same layout
# as Privacy.dc.html, which renders all three legal documents (tools/legal).
PAGES = {
    'Main': 'home',
    'Creators': 'creators',
    'Pricing': 'pricing',
    'Autopilot': 'autopilot',
    'Pitch': 'pitch',
    'Contact': 'contact',
    'Blog': 'blog',
    'Post': 'post',
    'Privacy': 'legal',
    'NotFound': 'notfound',
}

APP_LOGIN = 'https://app.linkable.link/auth/login'
APP_SIGNUP = 'https://app.linkable.link/auth/signup'
APP_CREATOR_LOGIN = 'https://app.linkable.link/auth/login?as=creator'
# Brands sign up in the app and connect Shopify after, not through the listing.
APP_BRAND_SIGNUP = 'https://app.linkable.link/auth/brand/sign-up'

# Routes of this site in place of the design's file names and placeholders.
LINKS = {
    'Main.dc.html#start': APP_BRAND_SIGNUP,
    'Main.dc.html': '/',
    'Creators.dc.html': '/creators',
    'Pricing.dc.html#compare': '/pricing#compare',
    'Pricing.dc.html': '/pricing',
    'Blog.dc.html': '/blog',
    'Contact.dc.html': '/contact',
    'Autopilot.dc.html': '/autopilot',
    'Pitch.dc.html': '/pitch',
    'Privacy.dc.html#cookies': '/legal/cookie-policy',
    'Privacy.dc.html': '/legal/privacy-policy',
    'Terms.dc.html': '/legal/terms-of-service',
    '#login': APP_LOGIN,
    '#signup': APP_BRAND_SIGNUP,
    '#start': APP_BRAND_SIGNUP,
    '#facebook': 'https://www.facebook.com/profile.php?id=61571103328154',
    '#instagram': 'https://www.instagram.com/linkable.link/',
    '#linkedin': 'https://www.linkedin.com/company/joinlinkable/',
}
# The creators page signs creators up and logs them in as creators: the plain
# log in is the brand one, whose only sign up is the brand trial.
LINK_OVERRIDES = {'creators': {'#signup': APP_SIGNUP, '#join': APP_SIGNUP, '#login': APP_CREATOR_LOGIN},
                  # Pitch is for creators too; its "Start pitching" buttons sign one up.
                  'pitch': {'#signup': APP_SIGNUP, '#start': APP_SIGNUP, '#login': APP_CREATOR_LOGIN}}
# Pages whose design carries its own copy of every style: they get one whole
# stylesheet each and do not load site.css.
STANDALONE = {'home', 'pitch'}
# The Pitch page's creator quotes and its "<name> sent a pitch" pop-up are
# sample content in the design (the canvas notes say: replace with real quotes
# and real sent pitches before it goes live). Off until they are real.
PITCH_SAMPLES = False
# On pages that have a #start section of their own, the hero buttons still mean
# "start the trial"; the design only used the anchor as a placeholder.

COOKIE_READ = "try { const c = window.localStorage.getItem('lk_cookie'); if (c) this.setState({ cookieDone: true }); } catch (e) {}"
COOKIE_ACCEPT = "cookieAccept: () => { try { window.localStorage.setItem('lk_cookie', 'accepted'); } catch (e) {} this.setState({ cookieDone: true }); },"
COOKIE_REJECT = "cookieReject: () => { try { window.localStorage.setItem('lk_cookie', 'rejected'); } catch (e) {} this.setState({ cookieDone: true }); }"
FOOTER_LEGAL = '<a class="foot-a" href="/legal/terms-of-service" style="margin: 0">Terms of Service</a></span>'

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
    # A stray </span> in the "Ella sent content for review" card; browsers
    # ignore it, the renderer does not.
    body = patch(body, '</em></span></span></span></div><div class="ms-me ms-a4">',
                 '</em></span></span></div><div class="ms-me ms-a4">', label='stray span')
    # The creator cards behind the niche chips: leave out any creator whose
    # photo is not in the export, and any content thumbnail that is not,
    # rather than show broken images.
    start = logic.index('    const creatorList = [\n')
    end = logic.index('\n    ];', start)
    rows = logic[start:end].split('\n')
    keep = []
    for r in rows:
        photo = re.search(r"photo: '/_blob/([a-f0-9]{32})'", r)
        name = re.search(r"name: '([^']+)'", r)
        if photo and photo.group(1) not in assets:
            print('home: left out creator', name.group(1), '(photo not in the export)')
            continue
        gone = [i for i in re.findall(r"'/_blob/([a-f0-9]{32})'", r) if i not in assets]
        for i in gone:
            r = re.sub(r",? ?'/_blob/" + i + "'", '', r).replace("thumbs: [, ", 'thumbs: [')
        if gone:
            print('home: creator', name.group(1), 'without', len(gone), 'content thumbnails (not in the export)')
        keep.append(r)
    assert len(keep) >= 5, 'home: fewer than four creators left with photos'
    logic = logic[:start] + '\n'.join(keep) + logic[end:]
    return body, logic


def creators(body, logic):
    # countUp() writes the figure straight into the DOM.
    body = patch(body, '<span class="frn">', '<span class="frn" data-lk-own>', label='count-up')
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


PAGE_PATCHES = {'home': home, 'creators': creators, 'contact': contact,
                'blog': blog, 'post': post, 'legal': legal, 'pitch': pitch}
# Patches that need the real links, so they run after the link mapping.
LINK_PATCHES = {'post': post_links}

# Since the 28 Oct 2026 design every page jumps to the top when it opens: the
# canvas keeps the scroll of an artboard between visits. On the site that would
# break links to a section (/pricing#compare, a post's contents) and the
# browser's own back/forward scroll, so it is left out.
TO_TOP = ("    try { if ('scrollRestoration' in history) history.scrollRestoration = 'manual'; } catch (e) {}\n"
          "    const toTop = () => { try { window.scrollTo(0, 0); document.documentElement.scrollTop = 0; document.body.scrollTop = 0; } catch (e) {} };\n"
          "    toTop(); requestAnimationFrame(toTop); setTimeout(toTop, 60);\n")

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
    '// Generated by tools/design/import.py from the design export; do not edit by hand.\n'
    "import { DCLogic, pageData } from '../../runtime.js';\n"
    "import { copyLink, sendContact, subscribe } from '../../actions.js';\n"
    "import { acceptAll, consentChoice, rejectAll } from '../../../consent.js';\n\n"
)

# --------------------------------------------------------------------- run
assets = {f.split('.')[0]: os.path.join(ASSETS_IN, f) for f in os.listdir(ASSETS_IN)}
# Images the export left out, cut from the founder's PDF print of the site
# (tools/design/extra-assets/README.md). The export's own copy wins.
for f in sorted(os.listdir(EXTRA_IN)):
    if f.endswith('.jpg'):
        assets.setdefault(f.split('.')[0], os.path.join(EXTRA_IN, f))
VIDEO = '1db4202f667f59ea880dc6527a69d732'
if os.path.exists(os.path.join(ASSETS_IN, 'demo-video.mp4')):  # the export renames the video
    assets[VIDEO] = os.path.join(ASSETS_IN, 'demo-video.mp4')
served = lambda i: 'demo-video.mp4' if i == VIDEO else os.path.basename(assets[i])  # noqa: E731
shared = None
# Since the 28 Oct 2026 design the font's block also holds the nav dropdown
# styles (.nd-*); they follow the @font-face.
SATOSHI = re.compile(r'^@font-face\{font-family:"Satoshi";src:url\("/_blob/[a-f0-9]{32}"\) format\("truetype"\);font-weight:300 900;font-style:normal;font-display:swap\}')
used, missing = set(), set()
bodies = {}  # finished templates by page key; later pages borrow from the Blog page
os.makedirs(PAGES_OUT, exist_ok=True)

for name, key in PAGES.items():
    styles, body, logic = split(name)
    # Every page opens with the same Satoshi @font-face pointing at the export's
    # .ttf; FONTS above serves a woff2 copy instead.
    font = SATOSHI.match(styles[0])
    assert font, f'{name}: first style block is not the Satoshi font'
    styles = [styles[0][font.end():]] + styles[1:]
    # Since the 21 Oct 2026 design the home page holds its own edited copies of
    # both shared blocks, its page rules folded in, and lacks a few rules the
    # other pages share (.ap2, .ways-pinned). Layering it over site.css would
    # let those leak in, so it gets one whole stylesheet of its own instead.
    # Pitch (28 Oct) is the same: its own nav and base styles, then 25 blocks
    # of its own.
    if key == 'home':
        assert len(styles) == 3, f'{name}: expected the nav block and its own 2 style blocks, got {len(styles)}'
    elif key not in STANDALONE:
        assert len(styles) in (3, 4), f'{name}: expected 3 or 4 style blocks after the font, got {len(styles)}'
        if shared is None:
            shared = styles[:3]
        for n in range(3):
            assert styles[n] == shared[n], f'{name}: shared style block {n} differs from the other pages'

    if 'componentDidMount' in logic:
        logic = patch(logic, TO_TOP, '', label=f'{name} scroll to top')

    if key in PAGE_PATCHES:
        body, logic = PAGE_PATCHES[key](body, logic)

    links = dict(LINKS, **LINK_OVERRIDES.get(key, {}))
    for old, new in links.items():
        body = body.replace(f'href="{old}"', f'href="{new}"')
    if key in LINK_PATCHES:
        body = LINK_PATCHES[key](body)
    body = footer_whats_new(body, key)
    if key == 'post':
        body = post_newsletter(body, news_section(bodies['blog']))
    # Anchors left must point at an id on the same page.
    for target in set(re.findall(r'href="#([\w-]+)"', body)):
        assert f'id="{target}"' in body, f'{name}: link to #{target} has no target on the page'
    left = re.findall(r'href="([^"]*\.dc\.html[^"]*)"', body)
    assert not left, f'{name}: unmapped links {left}'

    # A way back to the cookie preferences, in the footer's own style.
    body = patch(body, FOOTER_LEGAL,
                 FOOTER_LEGAL.replace('</span>', '') + '<a class="foot-a" href="#cookie-settings" style="margin: 0">Cookie settings</a></span>',
                 label=f'{name} cookie settings link')

    # Consent lives in src/consent.js (it also gates the tracking tags).
    logic = patch(logic, COOKIE_READ, 'if (consentChoice()) this.setState({ cookieDone: true });', label=f'{name} cookie read')
    logic = patch(logic, COOKIE_ACCEPT, 'cookieAccept: () => { acceptAll(); this.setState({ cookieDone: true }); },', label=f'{name} cookie accept')
    logic = patch(logic, COOKIE_REJECT, 'cookieReject: () => { rejectAll(); this.setState({ cookieDone: true }); }', label=f'{name} cookie reject')
    logic = patch(logic, 'class Component extends DCLogic', 'export class PageLogic extends DCLogic')

    for i in re.findall(r'/_blob/([a-f0-9]{32})', body + logic):
        (used if i in assets else missing).add(i)
    blob = lambda m: '/assets/site/' + (served(m.group(1)) if m.group(1) in assets else m.group(1))  # noqa: E731
    body = re.sub(r'/_blob/([a-f0-9]{32})', blob, body)
    logic = re.sub(r'/_blob/([a-f0-9]{32})', blob, logic)

    bodies[key] = body
    out = os.path.join(PAGES_OUT, key)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, 'template.html'), 'w', encoding='utf-8').write(body + '\n')
    open(os.path.join(out, 'state.js'), 'w', encoding='utf-8').write(HEADER + logic + '\n')
    if key in STANDALONE:
        # build.mjs reads the "standalone" marker and leaves site.css out.
        open(os.path.join(out, 'page.css'), 'w', encoding='utf-8').write(
            f'/* standalone: {name}.dc.html carries its own copy of every style, so this page does not load ../../site.css. */\n'
            + FONTS + '\n/* --- nav dropdowns --- */' + styles[0]
            + ''.join(f'\n/* --- design styles (block {n}) --- */' + s for n, s in enumerate(styles[1:], 1))
            + PAGE_CSS.get(key, '') + FIXES)
    else:
        css = (styles[3] if len(styles) == 4 else '') + PAGE_CSS.get(key, '')
        # The shared styles are imported here rather than linked beside this
        # file: Vite emits a CSS chunk shared by several pages after the page's
        # own, so linked separately the shared rules would win every tie the
        # design meant this page's rules to win (Creators' phone paddings).
        open(os.path.join(out, 'page.css'), 'w', encoding='utf-8').write(
            "@import '../../site.css';\n"
            f'/* {name}.dc.html: styles of this page only, after the shared ones as in the design. */' + css)
    print(f'wrote src/design/pages/{key}/ from {name}.dc.html')

# What's new: its page.css and state.js are written by hand and stay as they are.
open(os.path.join(PAGES_OUT, 'whats-new', 'template.html'), 'w', encoding='utf-8').write(
    whats_new_page(bodies['blog'], open(os.path.join(ROOT, 'tools', 'design', 'whats-new.html'), encoding='utf-8').read()) + '\n')
print('wrote src/design/pages/whats-new/template.html from Blog.dc.html and tools/design/whats-new.html')

open(os.path.join(ROOT, 'src', 'design', 'site.css'), 'w', encoding='utf-8').write(
    FONTS + '\n/* --- nav dropdowns --- */' + shared[0]
    + '\n/* --- design styles shared by every page (block 1) --- */' + shared[1]
    + '\n/* --- design styles shared by every page (block 2) --- */' + shared[2] + FIXES)

shutil.rmtree(ASSETS_OUT, ignore_errors=True)
os.makedirs(ASSETS_OUT)
for i in sorted(used):
    shutil.copyfile(assets[i], os.path.join(ASSETS_OUT, served(i)))
print(f'assets: {len(used)} copied to public/assets/site')
if missing:
    print(f'referenced by the design but not in the export ({len(missing)}): {sorted(missing)}')
