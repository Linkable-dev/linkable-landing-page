// The free strategy builder (/tools/influencer-marketing-strategy-builder).
//
// The design drew the questions and a sample report. The strategy is worked out
// here from the answers: the page shows it the moment the last one is given and
// api/form.js emails the same one (strategy-email.js). Every number
// follows from the visitor's own budget and the costs stated under the plan;
// nothing is presented as a result anybody has measured.

export const BUDGETS = [400, 1000, 3000, 6000]; // the planning figure for each budget answer
const GIFT_COST = 27; // product and shipping per creator
const FEE = 150; // a fixed fee for a smaller creator

const money = (cs, n) => cs + Math.round(n).toLocaleString('en-US');
const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, Math.round(n)));

const NICHES = {
  'Beauty & skincare': 'Skincare routines, make-up and honest product reviews',
  'Fashion & accessories': 'Outfit ideas, styling and try-on content',
  'Health & wellness': 'Daily wellness routines, sleep and nutrition',
  'Food & beverage': 'Recipes, tastings and everyday food content',
  'Fitness & sports': 'Workouts, training diaries and sports',
  'Home & lifestyle': 'Interiors, home organisation and daily life',
  Pets: 'Dog and cat owners who film daily life with their pets',
  'Baby & parenting': 'Parents sharing daily family life',
};
const PLACES = { 'United Kingdom': 'Most of the audience in the United Kingdom', 'United States': 'Most of the audience in the United States', Europe: 'Most of the audience in the European countries you ship to', Worldwide: 'English-speaking audiences in the countries you ship to' };

// Where the app looks for creators who fit the answers: its category keys, its
// markets, and the size of account each goal asks for.
const APP_CREATORS = 'https://app.linkable.link/api/website/creators';
const APP_NICHES = {
  'Beauty & skincare': 'BEAUTY_SKINCARE', 'Fashion & accessories': 'FASHION_ACCESSORIES', 'Health & wellness': 'HEALTH_WELLNESS', 'Food & beverage': 'FOOD_BEVERAGE',
  'Fitness & sports': 'FITNESS_SPORTS', 'Home & lifestyle': 'HOME_LIVING', Pets: 'PETS', 'Baby & parenting': 'BABY_PARENTING',
};
const APP_MARKETS = { 'United Kingdom': 'uk', 'United States': 'us', Europe: 'europe' };
const SIZES = { 'Brand awareness': [10000, 100000], 'Content creation': [1000, 25000], 'Drive sales': [5000, 50000], 'Launch a new product': [5000, 50000] };

/**
 * Up to six creators on Linkable who fit, all of whom agreed to be shown on
 * this site. Never fails: with none, or the app out of reach, the strategy
 * still says who to look for.
 */
export async function recommendedCreators(qa) {
  const [min, max] = SIZES[qa.goal] || [0, 0];
  const q = new URLSearchParams({ niche: APP_NICHES[qa.ind] || '', market: APP_MARKETS[qa.mkt] || '', min, max });
  try {
    const res = await fetch(`${APP_CREATORS}?${q}`, { signal: AbortSignal.timeout(5000) });
    const { creators } = res.ok ? await res.json() : {};
    return (Array.isArray(creators) ? creators : []).slice(0, 6).map((c) => ({
      name: String(c.name || ''),
      photo: /^https:\/\//.test(c.photo) ? c.photo : '',
      where: [c.country, String(c.category || '')].filter(Boolean).join(' · '),
      followers: compact(Number(c.followers) || 0),
      engagement: Number(c.engagement) > 0 ? ` · ${Number(c.engagement).toFixed(1).replace(/\.0$/, '')}% engagement` : '',
    })).filter((c) => c.name && c.photo);
  } catch {
    return [];
  }
}

const compact = (n) => (n >= 1e6 ? `${(n / 1e6).toFixed(1).replace(/\.0$/, '')}M` : n >= 1000 ? `${(n / 1000).toFixed(1).replace(/\.0$/, '')}K` : String(n));

const GOALS = {
  'Brand awareness': {
    size: '10K to 100K followers', why: 'large enough to be seen, small enough to be trusted',
    formats: 'Short videos made to be shared: first impressions, a day in the life, before and after',
    rights: 'Permission to repost on your own channels', track: ['Views and reach', 'Saves and shares', 'New followers and brand searches'],
  },
  'Content creation': {
    size: '1K to 25K followers', why: 'judge the quality of their videos before the size of their audience',
    formats: 'Demos, close-ups and voice-over videos you can reuse on your site and in ads',
    rights: 'Usage rights for your website, emails and paid ads, agreed before work starts', track: ['Approved pieces of content', 'Cost per piece of content', 'Results when you reuse it in ads and on product pages'],
  },
  'Drive sales': {
    size: '5K to 50K followers', why: 'close communities buy on a recommendation',
    formats: 'Reviews and how-to videos that show the result, with a personal link and an audience discount',
    rights: 'Permission to repost, plus usage in ads for the videos that sell', track: ['Clicks and sales per creator', 'Cost per sale', 'Creators who sell more than once'],
  },
  'Launch a new product': {
    size: '5K to 50K followers', why: 'several voices in the same week do more than one large post',
    formats: 'Unboxing and first-use videos, all posted in the same launch week',
    rights: 'Permission to repost during the launch', track: ['Posts live in launch week', 'Views in the first seven days', 'Visits and orders on the product page'],
  },
};

function approach(a) {
  const goal = a.goal;
  let gift = a.model === 'Product gifting';
  let paid = a.model === 'Paid collaborations';
  let aff = a.model === 'Affiliate commission';
  if (!gift && !paid && !aff) { // not sure yet: from the goal and the budget
    gift = true;
    if (goal === 'Launch a new product' && a.money >= 3000) paid = true;
  }
  if (goal === 'Drive sales') aff = true;
  return { gift, paid, aff };
}

/** The strategy for a full set of answers (`qa`, by question id), in `cs`. */
export function buildStrategy(qa, budgetIndex, cs) {
  const budget = BUDGETS[budgetIndex] || BUDGETS[0];
  const goods = qa.type === 'E-commerce';
  const gifted = goods ? 'Product gifting' : qa.type === 'Digital business' ? 'Free access' : 'Complimentary service';
  const use = approach({ ...qa, money: budget });
  const goal = GOALS[qa.goal] || GOALS['Brand awareness'];
  const first = qa.exp === 'This is my first campaign';

  // Where the money goes, in percent.
  const split = use.paid
    ? [['Creator fees', use.aff ? 65 : 80], [goods ? 'Products and shipping' : gifted, 15], ...(use.aff ? [['Creator commissions', 15]] : [])]
    : use.gift
      ? [[gifted, goods ? 60 : 80], ...(goods ? [['Shipping', 20]] : []), ...(use.aff ? [['Creator commissions', 15]] : [])]
      : [['Creator commissions', 70], [goods ? 'Samples and shipping' : gifted, 20]];
  split.push(['Contingency', 100 - split.reduce((n, [, p]) => n + p, 0)]);

  const share = (label) => (split.find(([l]) => l === label) || [0, 0])[1] / 100;
  const creators = use.paid ? clamp(budget * share('Creator fees') / FEE, 2, 40)
    : use.gift ? clamp(budget * (share(gifted) + share('Shipping')) / GIFT_COST, 5, first ? 60 : 100)
      : clamp(budget * 0.2 / GIFT_COST, 5, 50);
  const invites = creators * 5;
  const names = [use.paid && 'Paid collaborations', use.gift && gifted, use.aff && 'Affiliate commission'].filter(Boolean);
  const title = names.map((n, i) => (i ? n[0].toLowerCase() + n.slice(1) : n)).join(' + ');
  const unit = goods ? 'product' : 'offer';

  return {
    title,
    kpis: [{ k: 'Monthly budget', v: money(cs, budget) }, { k: 'Target creators', v: String(creators) }, { k: 'Campaign duration', v: '30 days' }],
    split: split.map(([label, pct]) => ({ label, pct: pct + '%', sum: money(cs, budget * pct / 100), style: `width: ${pct}%` })),
    basis: use.paid ? `Planned on a fee of about ${money(cs, FEE)} per creator. Change the number of creators if your fees are higher.`
      : `Planned on about ${money(cs, GIFT_COST)} of cost per creator${goods ? ' for the product and shipping' : ''}. Divide your budget by your own cost to adjust it.`,
    creators: [
      { k: 'Niche', v: NICHES[qa.ind] || qa.ind || '' },
      { k: 'Audience size', v: `${goal.size}: ${goal.why}` },
      { k: 'Location', v: PLACES[qa.mkt] || PLACES.Worldwide },
      { k: 'What to check', v: 'Real comments on recent posts, steady views and content your customers would watch' },
    ],
    brief: [
      { k: 'What creators receive', v: [use.gift && (goods ? 'Your product, sent for free' : 'Free use of what you offer'), use.paid && `A fixed fee from about ${money(cs, FEE)}`, use.aff && 'A commission on every sale through their link, 10% to 20% is common'].filter(Boolean).join('. ') + '.' },
      { k: 'Content', v: goal.formats },
      { k: 'Deliverables', v: use.paid ? '1 Reel or TikTok and 3 Stories per creator, with a draft before posting' : '1 Reel or TikTok per creator, with Stories as a welcome extra' },
      { k: 'Usage rights', v: goal.rights },
      { k: 'Keep it short', v: `Who the ${unit} is for, the one message to remember and anything to avoid. Leave the rest to the creator.` },
    ],
    weeks: [
      { k: 'Week 1', v: `${first ? 'Choose one ' + (goods ? 'bestselling product' : 'offer') + ', write' : 'Write'} the brief and invite about ${invites} creators, to have enough replies to choose from.` },
      { k: 'Week 2', v: `Choose your ${creators} creators, agree deliverables and deadlines, and ${goods ? 'send the products' : 'set up their access'}.` },
      { k: 'Week 3', v: 'Answer questions quickly, review drafts and approve the first posts.' },
      { k: 'Week 4', v: `Publish the rest, compare results and invite your best ${Math.max(1, Math.round(creators / 5))} creators back${first ? ' for a second campaign' : ''}.` },
    ],
    targets: [
      { k: 'By day 14', v: `${creators} creators confirmed` },
      { k: 'By day 30', v: `${Math.max(1, Math.round(creators * 0.8))} or more posts live` },
      { k: 'What to measure', v: goal.track.map((t, i) => (i ? t[0].toLowerCase() + t.slice(1) : t)).join(', ') },
    ],
  };
}
