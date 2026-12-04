// Tells Bing (and the engines that share IndexNow: Yandex, Seznam, Naver)
// which pages changed, so they re-read them within hours instead of weeks.
// ChatGPT search leans on Bing's index, so this is how a new or edited page
// reaches ChatGPT answers.
//
//   node tools/indexnow/submit.mjs <base sha> <head sha>
//
// The pages are the built HTML files the two commits changed (blog sync
// commits rewrite blog/<slug>/index.html, page edits rewrite <page>/index.html),
// kept only when the sitemap lists them. A missing base (first push, or a
// zero sha) submits the whole sitemap. Before submitting it waits until the
// key file is served, which also means Vercel has deployed this commit's
// public/ folder.

import { execFileSync } from "node:child_process";
import { readFileSync, readdirSync } from "node:fs";

const SITE = "https://www.linkable.link";
const HOST = "www.linkable.link";
const ENDPOINT = "https://api.indexnow.org/indexnow";

const keyFile = readdirSync("public").find((f) => /^[0-9a-f]{32}\.txt$/.test(f));
if (!keyFile) throw new Error("no IndexNow key file in public/");
const key = readFileSync(`public/${keyFile}`, "utf8").trim();

const sitemap = [...readFileSync("public/sitemap.xml", "utf8").matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
const listed = new Set(sitemap);

export function pageUrl(file) {
    if (file === "index.html") return `${SITE}/`;
    const m = /^(.+)\/index\.html$/.exec(file);
    return m ? `${SITE}/${m[1]}` : null;
}

function changedUrls(base, head) {
    if (!base || /^0+$/.test(base)) return sitemap;
    try {
        execFileSync("git", ["cat-file", "-e", `${base}^{commit}`]);
    } catch {
        return sitemap;
    }
    const files = execFileSync("git", ["diff", "--name-only", base, head, "--", "*.html"], { encoding: "utf8" })
        .split("\n")
        .filter(Boolean);
    return [...new Set(files.map(pageUrl).filter((u) => u && listed.has(u)))];
}

async function waitForKey() {
    for (let i = 0; i < 30; i++) {
        try {
            const r = await fetch(`${SITE}/${keyFile}`, { cache: "no-store" });
            if (r.ok && (await r.text()).trim() === key) return;
        } catch {
            // not deployed yet
        }
        await new Promise((r) => setTimeout(r, 10_000));
    }
    throw new Error(`${SITE}/${keyFile} is not served yet; nothing submitted`);
}

const [base, head = "HEAD"] = process.argv.slice(2);
const urls = changedUrls(base, head);
if (urls.length === 0) {
    console.log("No listed page changed; nothing to submit.");
    process.exit(0);
}
if (process.env.INDEXNOW_DRY_RUN) {
    console.log(`Would submit ${urls.length} page(s):\n${urls.join("\n")}`);
    process.exit(0);
}
await waitForKey();
// Vercel serves the new build all at once, but give its edge a moment.
await new Promise((r) => setTimeout(r, 30_000));
const res = await fetch(ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json; charset=utf-8" },
    body: JSON.stringify({ host: HOST, key, keyLocation: `${SITE}/${keyFile}`, urlList: urls.slice(0, 10_000) }),
});
console.log(`IndexNow ${res.status} for ${urls.length} page(s):\n${urls.join("\n")}`);
// 200 = taken, 202 = taken, key check pending. Anything else is a real failure.
if (res.status !== 200 && res.status !== 202) {
    console.error(await res.text());
    process.exit(1);
}
