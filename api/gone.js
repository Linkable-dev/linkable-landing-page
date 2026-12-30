// 410 for addresses that belonged to the old site's template and will not come
// back (vercel.json, rewrites), so search engines drop them for good.
export default function handler(req, res) {
  res.setHeader('Content-Type', 'text/html; charset=utf-8');
  res.setHeader('X-Robots-Tag', 'noindex');
  res.status(410).send('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>This page is gone | Linkable</title><body style="font-family:system-ui,sans-serif;background:#FFFEFB;color:#222;display:grid;place-content:center;min-height:100vh;margin:0;text-align:center"><h1 style="font-weight:500">This page is gone.</h1><p><a href="/" style="color:#222">Go to the Linkable homepage</a></p></body></html>');
}
