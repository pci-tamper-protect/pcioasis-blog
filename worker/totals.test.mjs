// node --test worker/totals.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { cleanTotals, serveTotals, TOTALS_PATH } from "./totals.js";

const good = JSON.parse(readFileSync(new URL("../data/totals.json", import.meta.url)));
const serve = async (value) => {
  const env = { ASSETS: { fetch: async () => new Response("built copy") } };
  if (value !== undefined) env.TOTALS = { get: async () => value };
  return (await serveTotals(new Request("https://www.pcioasis.com" + TOTALS_PATH), env)).text();
};

test("the built copy is valid", () => assert.deepEqual(cleanTotals(good), good));
test("serves fresh totals and drops anything else", async () => {
  const body = await serve({ ...good, sites: ["shop.example"], platforms: { ...good.platforms, vendor: 3 } });
  assert.deepEqual(JSON.parse(body), good);
});
test("falls back to the built copy", async () => {
  for (const bad of [undefined, null, {}, { ...good, live: "shop.example" }, { ...good, live: good.live + 1 }, { ...good, updated: "shop.example" }])
    assert.equal(await serve(bad), "built copy");
});
