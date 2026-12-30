import { strategyEmail } from '../src/design/strategy-email.js';

// Vercel serverless function: receives the demo, partner and strategy
// builder submissions and emails them to the team (and the strategy to the
// visitor who asked for it) through Resend (RESEND_API_KEY in the
// Vercel project; the linkable.link domain is verified there).
const TO = process.env.FORM_TO || 'federico@linkable.link';
const FROM = process.env.FORM_FROM || 'Linkable <noreply@linkable.link>';
const HONEYPOT = ['website', 'company', 'message', 'subject', 'title', 'description', 'feedback', 'notes'];
// What the team reads in its inbox, by form.
const SUBJECTS = {
  contact: 'Contact request from',
  demo: 'Demo request from',
  partner: 'Partnership enquiry from',
  strategy: 'Strategy builder used by',
  newsletter: 'Newsletter signup:',
};

export default async function handler(req, res) {
  res.setHeader('Cache-Control', 'no-store');
  if (req.method === 'GET') {
    // Diagnostic: which delivery-related variables exist (names only).
    const names = Object.keys(process.env).filter((k) => /^(RESEND|FORM)/i.test(k));
    return res.status(200).json({ configured: Boolean(process.env.RESEND_API_KEY), env: process.env.VERCEL_ENV || null, names });
  }
  if (req.method !== 'POST') return res.status(405).json({ error: 'Method not allowed' });

  const body = typeof req.body === 'string' ? safeJson(req.body) : req.body || {};
  const form = Object.hasOwn(SUBJECTS, body.form) ? body.form : 'contact';

  // Framer's hidden honeypot inputs (lowercase names) must stay empty; the
  // real fields are capitalised (Name, Email, Company, Phone, Message).
  if (HONEYPOT.some((k) => body[k])) return res.status(200).json({ ok: true });

  const email = String(body.Email || '').trim();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return res.status(400).json({ error: 'A valid email is required' });

  const fields = Object.entries(body)
    .filter(([k, v]) => /^[A-Z]/.test(k) && String(v).trim())
    .map(([k, v]) => `${k}: ${String(v).trim().slice(0, 5000)}`);
  fields.push(`Page: ${String(body.page || '').slice(0, 200)}`);

  if (!process.env.RESEND_API_KEY) return res.status(503).json({ error: 'Email delivery is not configured' });

  const toTeam = {
    from: FROM,
    to: [TO],
    reply_to: email,
    subject: `${SUBJECTS[form]} ${String(body.Name || email).replace(/\s+/g, ' ').slice(0, 120)}`,
    text: fields.join('\n'),
  };

  try {
    if (form === 'strategy') {
      const strategy = await strategyEmail(body);
      if (!strategy) return res.status(400).json({ error: 'Please answer every question' });
      const [visitor] = await Promise.all([send({ from: FROM, to: [email], reply_to: TO, ...strategy }), send(toTeam)]);
      return visitor ? res.status(200).json({ ok: true }) : res.status(502).json({ error: 'Could not send the message' });
    }
    const id = await send(toTeam);
    return id ? res.status(200).json({ ok: true, id }) : res.status(502).json({ error: 'Could not send the message' });
  } catch (err) {
    console.error('form email failed', err);
    return res.status(502).json({ error: 'Could not send the message' });
  }
}

/** Sends one email; its id, or null when Resend refused it. */
async function send(message) {
  const r = await fetch('https://api.resend.com/emails', {
    method: 'POST',
    headers: { Authorization: `Bearer ${process.env.RESEND_API_KEY}`, 'Content-Type': 'application/json' },
    body: JSON.stringify(message),
  });
  const out = await r.json().catch(() => ({}));
  if (!r.ok) console.error('resend error', r.status, out);
  return r.ok ? out.id || 'sent' : null;
}

function safeJson(s) {
  try { return JSON.parse(s); } catch { return {}; }
}
