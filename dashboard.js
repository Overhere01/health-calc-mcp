// The dashboard's calculations, apart from the page so that dashboard.test.js can check them.
(() => {
  const median = (xs) => {
    const s = [...xs].sort((a, b) => a - b), mid = s.length >> 1;
    return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
  };

  // Exact halves go to the even digit, as Python does it, so the times match results.md.
  const oneDecimal = (x) => {
    const tenths = Math.round(x * 1e6) / 1e5, down = Math.floor(tenths);
    return (tenths - down === 0.5 ? down + (down % 2) : Math.round(tenths)) / 10;
  };

  const parse = (jsonl) => jsonl.trim().split("\n").map((line) => JSON.parse(line));

  // One entry per model and mode, in file order: "alone" or "tools".
  function summarize(rows) {
    const groups = new Map();
    for (const r of rows) {
      const key = `${r.model}|${r.mode}`;
      if (!groups.has(key)) groups.set(key, { model: r.model, mode: r.mode, rows: [] });
      groups.get(key).rows.push(r);
    }
    return [...groups.values()].map(({ model, mode, rows }) => {
      const topics = {};
      for (const r of rows) {
        const t = (topics[r.type] ??= { correct: 0, total: 0 });
        t.total++;
        if (r.correct) t.correct++;
      }
      const wrong = rows.filter((r) => !r.correct);
      const never = wrong.filter((r) => !r.calls.length).length;
      const changed = wrong.filter((r) => r.tool_correct).length;
      return {
        model, mode, topics, total: rows.length, correct: rows.length - wrong.length,
        seconds: oneDecimal(median(rows.map((r) => r.seconds))),
        mistakes: { never, details: wrong.length - never - changed, changed },
      };
    });
  }

  // Replies that bring up race are counted but not shown: the benchmark doesn't cover it.
  const isHidden = (r) => /\brac(e|es|ial)\b|\bblack\b|african|ethnic/i.test(r.reply);

  const api = { parse, summarize, isHidden };
  globalThis.Dashboard = api;
  if (typeof module !== "undefined") module.exports = api;
})();
