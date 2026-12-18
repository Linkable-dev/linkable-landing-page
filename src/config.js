// Endpoint that receives the contact form.
// Defaults to the Vercel function in api/form.js, which emails each submission to
// federico@linkable.link (see README for the SMTP variables it needs).
export const FORM_ENDPOINT = import.meta.env?.VITE_FORM_ENDPOINT ?? '/api/form';
// The newsletter box signs people up to the weekly Brand Newsletter. The list
// is kept by the ops app, which answers a sentence to show the visitor. It
// accepts sign-ups from www.linkable.link and linkable.link only.
export const NEWSLETTER_ENDPOINT = import.meta.env?.VITE_NEWSLETTER_ENDPOINT ?? 'https://linkable-ops.vercel.app/api/newsletter/subscribe';
// Used when the endpoint is unavailable: opens the visitor's mail client.
export const FALLBACK_MAILTO = 'federico@linkable.link';
