import { test } from "node:test";
import assert from "node:assert/strict";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { createServer } from "vite";
import { fetchNaturalSearch, fetchScholarships } from "../src/services/api.js";
import { describeSearch } from "../src/services/searchLabels.js";

test("natural search posts attributes privately and keyword mode still uses GET", async t => {
  const fetch = t.mock.method(globalThis, "fetch", async () => Response.json({ results: [] }));
  await fetchNaturalSearch("I scored 85%", { state: "KA", category: "" }, 2);
  const [url, options] = fetch.mock.calls[0].arguments;
  assert.ok(url.endsWith("/scholarships/nlp-search/"));
  assert.equal(options.method, "POST");
  assert.deepEqual(JSON.parse(options.body), { query: "I scored 85%", automatic: true, filters: { state: "KA" }, page: 2 });
  await fetchScholarships({ search: "merit" });
  assert.match(fetch.mock.calls[1].arguments[0], /scholarships\/\?search=merit/);
  fetch.mock.mockImplementation(async () => Response.json({ query: ["Conflict"] }, { status: 400 }));
  await assert.rejects(fetchNaturalSearch("bad", {}, 1), error => error.data.query[0] === "Conflict");
});

test("constraints and degraded warnings are readable", () => {
  assert.deepEqual(describeSearch({
    interpreted_filters: { amount: [["gte", 50000]], course: "Engineering" },
    student_attributes: { percentage: 85 }, warnings: ["Degraded"],
  }), ["amount ≥ 50000", "course Engineering", "Your percentage 85", "Degraded"]);
});

test("discovery shows a single search field and loading state", async () => {
  const vite = await createServer({ server: { middlewareMode: true, ws: false }, appType: "custom" });
  try {
    const { default: Page } = await vite.ssrLoadModule("/src/pages/Scholarships.jsx");
    const { AuthContext } = await vite.ssrLoadModule("/src/context/auth.js");
    const html = renderToStaticMarkup(createElement(MemoryRouter, {}, createElement(AuthContext.Provider, { value: {} }, createElement(Page))));
    assert.doesNotMatch(html, /Natural language search/);
    assert.equal(html.match(/type="search"/g).length, 1);
    assert.match(html, /Search by name, provider, or describe/);
    assert.match(html, /Loading scholarships/);
  } finally {
    await vite.close();
  }
});
