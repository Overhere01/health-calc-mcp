// Run with: node --test
// The dashboard and bench.py work out the scores separately, so they must agree.
const test = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { parse, summarize } = require("./dashboard.js");

const read = (name) => readFileSync(join(__dirname, name), "utf8");
const cells = (line) => line.split("|").slice(1, -1).map((c) => c.trim().replaceAll("*", ""));
const table = (heading) => {
  const lines = read("results.md").split("\n");
  const start = lines.findIndex((l) => l.startsWith(heading)) + 2;
  const rows = [];
  for (let i = start; lines[i]?.startsWith("|"); i++) rows.push(cells(lines[i]));
  return rows;
};
const groups = summarize(parse(read("results.jsonl")));

test("scores and times match results.md", () => {
  const got = groups.map((g) => [g.model, g.mode, `${g.correct}/${g.total}`,
    ...["bmr", "tdee", "macros", "egfr"].map((t) => `${g.topics[t].correct}/${g.topics[t].total}`)]);
  const want = table("| Model | Mode |");
  assert.ok(want.length > 0);
  assert.deepEqual(got, want.map((r) => r.slice(0, 7)));
  groups.forEach((g, i) => assert.equal(g.seconds, Number(want[i][8]), g.model));
});

test("mistakes match results.md", () => {
  const got = groups.filter((g) => g.mode === "tools")
    .map(({ model, mistakes: m }) => [model, m.never, m.details, m.changed].map(String));
  assert.deepEqual(got, table("| Model | Never called a tool"));
});
