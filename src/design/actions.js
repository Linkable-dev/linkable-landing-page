// Behaviour the design only mocked: the demo and partner forms, the strategy
// builder's answers, the newsletter box and "copy link" on articles. The forms
// post to api/form.js, which emails the submission to the team, with capitalised field names because that function treats
// lowercase ones as spam traps. The newsletter box posts to the ops app, which
// keeps the newsletter's list.

import { FALLBACK_MAILTO, FORM_ENDPOINT, NEWSLETTER_ENDPOINT } from '../config.js';
import { recommendedCreators } from './strategy.js';

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

async function post(payload) {
  const res = await fetch(FORM_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ ...payload, page: location.pathname }),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
}

// Endpoint unreachable: hand the message to the visitor's mail client instead.
function mailto(subject, fields) {
  const body = Object.entries(fields)
    .filter(([, v]) => String(v).trim())
    .map(([k, v]) => `${k}: ${v}`)
    .join('\n');
  location.href = `mailto:${FALLBACK_MAILTO}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
}

const NOT_SENT = 'We could not send this from the page, so your email app is opening with the message instead.';
const valueIn = (box, name) => (box.querySelector(`[name="${name}"]`)?.value || '').trim();

// The first field that needs attention: says why and puts the cursor there.
function incomplete(app, box, checks) {
  const bad = checks.find(([, ok]) => !ok);
  if (!bad) return false;
  app.setState({ error: bad[2] });
  box.querySelector(`[name="${bad[0]}"]`)?.focus();
  return true;
}

// Contact, "Book a demo": the calendar opens with what was typed already in it,
// and the team gets the details too, so a visitor who never picks a time is not
// lost. The calendar must open in the click itself or browsers block it.
const CALENDAR = 'https://calendly.com/federico-linkable/linkable-demo';
export function sendDemo(app, e) {
  const box = e.target.closest('.ct-card');
  if (!box) return;
  const v = (n) => valueIn(box, n);
  if (incomplete(app, box, [
    ['name', v('name'), 'Please add your name.'],
    ['email', EMAIL.test(v('email')), 'Please enter a valid email address.'],
    ['site', v('site'), 'Please add your company website.'],
    ['goal', v('goal'), 'Please choose your main objective.'],
    ['budget', v('budget'), 'Please choose a monthly budget. "Not sure yet" is fine.'],
  ])) return;
  const q = new URLSearchParams({ name: v('name'), email: v('email'), a1: v('site'), a2: v('budget'), a3: v('goal') });
  if (v('message')) q.set('a4', v('message'));
  const calUrl = `${CALENDAR}?${q}`;
  window.open(calUrl, '_blank', 'noopener');
  app.setState({ sent: true, error: null, calUrl });
  post({ form: 'demo', Name: v('name'), Email: v('email'), Website: v('site'), Objective: v('goal'), Budget: v('budget'), Message: v('message') }).catch(() => {});
}

// Partners, "Submit enquiry".
export async function sendPartner(app, e) {
  const box = e.target.closest('.pt-form');
  if (!box || (app.state && app.state.busy)) return;
  const v = (n) => valueIn(box, n);
  if (incomplete(app, box, [
    ['name', v('name'), 'Please add your name.'],
    ['email', EMAIL.test(v('email')), 'Please enter a valid email address.'],
    ['company', v('company'), 'Please add your company name.'],
    ['type', v('type'), 'Please choose a partner type.'],
  ])) return;
  const fields = { Name: v('name'), Email: v('email'), Company: v('company'), 'Partner type': v('type'), Message: v('message') };
  app.setState({ busy: true, error: null });
  try {
    await post({ ...fields, form: 'partner' });
    app.setState({ busy: false, sent: true });
  } catch {
    app.setState({ busy: false, error: NOT_SENT });
    mailto('Partnership enquiry from linkable.link', fields);
  }
}

// The strategy builder's answers: the strategy is emailed to the visitor and the
// answers to the team. It is on the visitor's screen as well, so when the email
// fails the page says so and offers the PDF.
export function sendStrategyLead(app, fields) {
  app.setState({ mailFailed: false, picks: [] });
  recommendedCreators({ ind: fields.Industry, mkt: fields.Market, goal: fields.Goal }).then((picks) => app.setState({ picks }));
  post({ ...fields, form: 'strategy' }).catch(() => app.setState({ mailFailed: true }));
}

// The newsletter box: the weekly Brand Newsletter. The address goes straight
// onto the list the ops app keeps, and the box shows that app's own answer: a
// thank you, or a sentence saying what was wrong. `company` is the hidden
// field of the box; a person leaves it empty, and the list ignores whoever
// fills it.
const NEWS_FAILED = 'We couldn’t sign you up just now. Try again in a moment.';

export async function subscribe(app, e) {
  if (app.state && app.state.newsBusy) return;
  const box = e.target.closest('.bl-news') || document;
  const input = box.querySelector('#lk-news-email');
  const email = (input?.value || '').trim();
  if (!EMAIL.test(email)) {
    app.setState({ newsError: 'Please enter a valid email address.' });
    input?.focus();
    return;
  }
  const company = box.querySelector('#lk-news-company')?.value || '';
  app.setState({ newsBusy: true, newsError: null });
  try {
    const res = await fetch(NEWSLETTER_ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ email, page: location.pathname, company }),
    });
    const answer = await res.json().catch(() => ({}));
    if (res.ok && answer.ok) {
      app.setState({ newsBusy: false, subbed: true, newsError: null, newsMessage: answer.message || 'Thanks. You’re on the list for our weekly newsletter.' });
    } else {
      app.setState({ newsBusy: false, newsError: (typeof answer.error === 'string' && answer.error) || NEWS_FAILED });
    }
  } catch {
    app.setState({ newsBusy: false, newsError: NEWS_FAILED });
  }
}

export async function copyLink(app, e, url) {
  e.preventDefault();
  try {
    await navigator.clipboard.writeText(url);
    app.setState({ copied: true });
    setTimeout(() => app.setState({ copied: false }), 2000);
  } catch {
    // Clipboard blocked (insecure context, permissions): the link still works
    // as an ordinary link to the article.
    location.href = url;
  }
}
