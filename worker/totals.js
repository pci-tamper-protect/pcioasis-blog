// Totals for /blog/dashboard/, refreshed hourly in the TOTALS KV namespace by a private job.
// Only the whole numbers named here are ever served, whatever the stored value holds.
// Without the binding, or if the value is missing or malformed, the copy built from data/totals.json is served.
export const TOTALS_PATH = "/blog/dashboard/totals.json";
const COUNTS = ["seen", "live", "dormant", "recheck", "cleaned", "captured", "told"];
const PLATFORMS = ["prestashop", "woocommerce", "magento", "opencart", "shopify", "other", "unknown"];

export function cleanTotals(raw) {
  const pick = (from, keys) => Object.fromEntries(keys.map((k) => {
    if (!Number.isInteger(from?.[k]) || from[k] < 0) throw new Error(`bad count: ${k}`);
    return [k, from[k]];
  }));
  if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(raw?.updated)) throw new Error("bad date");
  const out = { updated: raw.updated, ...pick(raw, COUNTS), platforms: pick(raw.platforms, PLATFORMS) };
  if (out.seen < 1 || out.live + out.dormant + out.recheck + out.cleaned !== out.seen) throw new Error("parts don't add up");
  return out;
}

export async function serveTotals(request, env) {
  if (env.TOTALS) {
    try {
      const totals = cleanTotals(await env.TOTALS.get("latest", { type: "json", cacheTtl: 300 }));
      return new Response(JSON.stringify(totals), {
        headers: { "Content-Type": "application/json", "Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff" },
      });
    } catch (e) {
      console.error("totals:", e.message);
    }
  }
  return env.ASSETS.fetch(request);
}
