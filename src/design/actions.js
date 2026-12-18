// Behaviour the design only mocked: the contact form, the newsletter box and
// "copy link" on articles. The contact form posts to api/form.js, which emails
// the submission, with capitalised field names because that function treats
// lowercase ones as spam traps. The newsletter box posts to the ops app, which
// keeps the newsletter's list.

import { FALLBACK_MAILTO, FORM_ENDPOINT, NEWSLETTER_ENDPOINT } from '../config.js';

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

export async function sendContact(app, e) {
  const card = e.target.closest('.ct-card');
  if (!card || (app.state && app.state.busy)) return;
  const field = (name) => card.querySelector(`[name="${name}"]`);
  const value = (name) => (field(name)?.value || '').trim();
  const creator = !!(app.state && app.state.creator);
  const fields = {
    Type: creator ? 'Creator' : 'Brand',
    Name: value('name'),
    Email: value('email'),
    [creator ? 'Handle' : 'Website']: value('org'),
    Message: value('message'),
  };
  const missing = !fields.Name ? ['name', 'Please add your name.']
    : !EMAIL.test(fields.Email) ? ['email', 'Please enter a valid email address.']
    : !fields.Message ? ['message', 'Please tell us how we can help.']
    : null;
  if (missing) {
    app.setState({ error: missing[1] });
    field(missing[0])?.focus();
    return;
  }
  app.setState({ busy: true, error: null });
  try {
    await post({ ...fields, form: 'contact' });
    app.setState({ busy: false, sent: true });
  } catch {
    app.setState({ busy: false, error: 'We could not send this from the page, so your email app is opening with the message instead.' });
    mailto('Contact request from linkable.link', fields);
  }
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
