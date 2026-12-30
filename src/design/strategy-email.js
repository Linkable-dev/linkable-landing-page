// The strategy builder's email. It is built only from the listed answers, never
// from text somebody typed: the form is public, so it must not be possible to
// use it to send words of one's own to somebody else's inbox.
import { buildStrategy, recommendedCreators } from './strategy.js';

const ONE_OF = {
  type: ['E-commerce', 'Service business', 'Digital business'],
  ind: ['Beauty & skincare', 'Fashion & accessories', 'Health & wellness', 'Food & beverage', 'Fitness & sports', 'Home & lifestyle', 'Pets', 'Baby & parenting'],
  goal: ['Brand awareness', 'Content creation', 'Drive sales', 'Launch a new product'],
  model: ['Product gifting', 'Paid collaborations', 'Affiliate commission', 'Not sure yet'],
  mkt: ['United Kingdom', 'United States', 'Europe', 'Worldwide'],
  exp: ['This is my first campaign', 'A few times', 'We run an ongoing programme'],
};
const LABELS = { type: 'Business type', ind: 'Industry', goal: 'Goal', model: 'Approach', mkt: 'Market', exp: 'Experience' };
const budgets = (cs) => [`Under ${cs}500`, `${cs}500–${cs}2,000`, `${cs}2,000–${cs}5,000`, `${cs}5,000+`];
const LAUNCH = 'https://app.linkable.link/auth/brand/sign-up?utm_source=website&utm_medium=email&utm_campaign=strategy-builder';

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

/** {subject, html, text} for the submitted answers, or null when one is not from the list. */
export async function strategyEmail(body) {
  const cs = ['£', '€', '$'].includes(body.cs) ? body.cs : null;
  if (!cs) return null;
  const qa = {};
  for (const [k, allowed] of Object.entries(ONE_OF)) {
    if (!allowed.includes(body[LABELS[k]])) return null;
    qa[k] = body[LABELS[k]];
  }
  const budget = budgets(cs).indexOf(body.Budget);
  if (budget < 0) return null;
  const plan = buildStrategy(qa, budget, cs);

  // Names and numbers only: the photo links expire.
  const picks = (await recommendedCreators(qa)).map((c) => ({ k: c.name, v: `${c.where} · ${c.followers} followers${c.engagement}` }));

  const sections = [
    ['Recommended approach', [{ k: plan.title, v: '' }, ...plan.kpis]],
    ['Budget allocation', plan.split.map((r) => ({ k: r.label, v: `${r.pct} · ${r.sum}` })), plan.basis],
    ...(picks.length ? [['Your recommended creators', picks]] : []),
    ['Creators to look for', plan.creators],
    ['Campaign brief', plan.brief],
    ['30-day roadmap', plan.weeks],
    ['Targets', plan.targets],
  ];
  const intro = 'Here is your creator marketing strategy, built from your answers. Your recommended creators and campaign brief will be ready when you launch your campaign.';
  const why = 'You received this email because this address was entered in the strategy builder on linkable.link. If that wasn’t you, you can ignore it.';

  const row = ({ k, v }) => (v
    ? `<tr><td valign="top" style="padding:8px 16px 8px 0;width:150px;font-size:14px;line-height:21px;font-weight:600;color:#232323">${esc(k)}</td><td valign="top" style="padding:8px 0;font-size:14px;line-height:21px;color:#666563">${esc(v)}</td></tr>`
    : `<tr><td colspan="2" style="padding:8px 0;font-size:18px;line-height:26px;font-weight:600;color:#232323">${esc(k)}</td></tr>`);
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body style="margin:0;background:#FEFDF9;font-family:-apple-system,'Segoe UI',Helvetica,Arial,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:32px 20px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;text-align:left">
<tr><td style="font-size:20px;font-weight:600;color:#232323">Linkable</td></tr>
<tr><td style="padding:28px 0 0;font-size:28px;line-height:34px;font-weight:600;color:#232323">Your creator marketing strategy</td></tr>
<tr><td style="padding:12px 0 0;font-size:16px;line-height:25px;color:#666563">${esc(intro)}</td></tr>
${sections.map(([t, rows, note]) => `<tr><td style="padding:28px 0 0"><div style="padding:0 0 8px;border-bottom:1px solid #ECEAE5;font-size:16px;line-height:24px;font-weight:600;color:#232323">${esc(t)}</div><table role="presentation" width="100%" cellpadding="0" cellspacing="0">${rows.map(row).join('')}</table>${note ? `<div style="padding:4px 0 0;font-size:13px;line-height:20px;color:#666563">${esc(note)}</div>` : ''}</td></tr>`).join('\n')}
<tr><td style="padding:32px 0 0"><a href="${esc(LAUNCH)}" style="display:inline-block;padding:14px 24px;border-radius:999px;background:#232323;color:#FFFFFF;font-size:15px;font-weight:600;text-decoration:none">Launch my campaign</a></td></tr>
<tr><td style="padding:32px 0 0;font-size:12px;line-height:18px;color:#8A8883">${esc(why)}<br>Linkable Ltd, 10 Esprit Court, 21 Brune Street, London E1 7ND</td></tr>
</table></td></tr></table></body></html>`;
  const text = [intro, ...sections.map(([t, rows, note]) => [t.toUpperCase(), ...rows.map(({ k, v }) => (v ? `${k}: ${v}` : k)), note].filter(Boolean).join('\n')), `Launch my campaign: ${LAUNCH}`, why].join('\n\n');
  return { subject: 'Your creator marketing strategy', html, text };
}
