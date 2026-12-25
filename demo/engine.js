// Browser twin of app/domain/text_analysis.py. The rules come from rules.js, which Python generates.
const Engine = (() => {
  const hit = (p, t) => new RegExp(p, "i").test(t);
  const findTech = (t) => Object.entries(RULES.tech).filter(([n, p]) => (n === "Go" ? new RegExp(p).test(t) || /\bgolang\b/i.test(t) : hit(p, t))).map(([n]) => n);
  const pick = (table, t) => Object.entries(table).filter(([, p]) => hit(p, t)).map(([k]) => k);
  const cities = (t) => Object.entries(RULES.cities).filter(([k]) => hit(`\\b${k}\\b`, t)).map(([, v]) => v);
  const levels = (t) => RULES.queryLevels.filter(([p]) => hit(p, t)).map(([, l]) => l);
  const jobCity = (loc) => cities(loc)[0] || RULES.stateCity[(loc.match(/\b(VIC|NSW|QLD|WA|SA|ACT|TAS|NT)\b/) || [])[1]] || null;
  const titleLevel = (t) => (/\bgrad(?:uate|udate)?s?\b|\bintern(?:ship)?\b|\bundergraduate\b/i.test(t) ? "graduate" : /\b(senior|sr|lead|principal|staff|head|manager)\b/i.test(t) ? "senior" : /\b(junior|jr|entry|associate)\b/i.test(t) ? "junior" : "mid");

  const early = (l, no) => (l.some((x) => x === "graduate" || x === "junior") ? RULES.levels.filter((x) => (l.includes(x) || x === "graduate" || x === "junior") && !no.includes(x)) : l);

  function parse(text) {
    text = text.replace(/\u2019/g, "'");
    const neg = new RegExp(RULES.negation, "gi");
    const no = [...text.matchAll(neg)].map((m) => m[1]).join(" ; "), yes = text.replace(neg, " ");
    return {
      levels: early(levels(yes), levels(no)), tech: findTech(yes), cities: cities(yes),
      mode: hit(RULES.hybrid, yes) ? "hybrid" : hit(RULES.remote, yes) ? "remote" : null,
      industries: pick(RULES.queryIndustry, yes), avoid_industries: pick(RULES.queryIndustry, no),
      avoid_tech: findTech(no), avoid_levels: levels(no), hide_citizens_only: hit(RULES.nonCitizen, text),
    };
  }
  const meets = (a, b) => a.some((x) => b.includes(x));
  const excluded = (j, w) =>
    (w.cities.length && j.mode !== "remote" && !w.cities.includes(j.city)) || (w.hide_citizens_only && j.citizens_only) ||
    meets(w.avoid_industries, j.industries) || w.avoid_levels.includes(j.level) || (w.levels.length && !w.levels.includes(j.level)) || meets(w.avoid_tech, findTech(j.title));

  function score(j, w, sim) {
    const p = { meaning: Math.max(0, Math.min(1, (sim - 0.1) / 0.5)) }, L = RULES.levels;
    if (w.tech.length) p.skills = w.tech.filter((t) => j.tech.includes(t)).length / w.tech.length;
    if (w.levels.length) p.level = RULES.levelFit[Math.min(...w.levels.map((l) => Math.abs(L.indexOf(j.level) - L.indexOf(l))))];
    if (w.industries.length) p.industry = meets(w.industries, j.industries) ? 1 : 0;
    if (w.mode) p.mode = { remote: { remote: 1, hybrid: 0.5 }, hybrid: { remote: 1, hybrid: 1 } }[w.mode][j.mode] ?? 0.3;
    let a = 0, b = 0;
    for (const k in p) { a += RULES.weights[k] * p[k]; b += RULES.weights[k]; }
    return { score: a / b, parts: p };
  }
  function explain(j, w, p) {
    const good = [], check = [], has = w.tech.filter((t) => j.tech.includes(t)), miss = w.tech.filter((t) => !j.tech.includes(t));
    if (has.length) good.push("asks for " + has.join(", "));
    if (miss.length && !j.title_only) check.push("ad doesn't mention " + miss.join(", "));
    if ("level" in p) p.level === 1 ? good.push(`${j.level} level`) : check.push(`looks like a ${j.level}-level role`);
    if (w.cities.length) w.cities.includes(j.city) ? good.push("in " + j.city) : j.mode === "remote" && good.push("remote, so location is open");
    if (w.mode) ["remote", "hybrid"].includes(j.mode) ? good.push(j.mode + " work") : j.title_only || check.push("ad doesn't say if you can work from home");
    const ind = w.industries.filter((i) => j.industries.includes(i));
    if (ind.length) good.push(ind.join(", ") + " sector");
    if (p.meaning >= 0.6) good.push("very close to what you described");
    if (j.citizens_only) check.push("citizens or security clearance only");
    if (j.title_only) check.push("live result: only the job title has been read, so open the ad to check the details");
    return { good, check };
  }
  function rank(jobs, w, vec) {
    const dot = (a) => a.reduce((s, x, i) => s + x * vec[i], 0);
    return jobs.filter((j) => !excluded(j, w)).map((job) => { const s = score(job, w, vec ? dot(job.v) : 0.35); return { job, ...s, ...explain(job, w, s.parts) }; }).sort((a, b) => b.score - a.score);
  }

  // all-MiniLM-L6-v2, running on this computer. Same model and steps as the server.
  let session, vocab;
  async function load(onBytes) {
    const [v, m, w] = await Promise.all([fetch("vocab.json").then((r) => r.json()), bytes("model.wasm", onBytes), bytes("runtime.wasm", onBytes)]);
    vocab = new Map(v.map((t, i) => [t, i]));
    ort.env.wasm.numThreads = 1; ort.env.wasm.wasmBinary = w;
    session = await ort.InferenceSession.create(m, { executionProviders: ["wasm"] });
  }
  async function bytes(url, onBytes) {
    const r = await fetch(url); if (!r.ok) throw new Error(url + " " + r.status);
    const parts = [], rd = r.body.getReader(); let n = 0;
    for (;;) { const { done, value } = await rd.read(); if (done) break; parts.push(value); n += value.length; onBytes?.(value.length); }
    const out = new Uint8Array(n); let o = 0; for (const p of parts) { out.set(p, o); o += p.length; } return out;
  }
  function tokens(text) {
    const words = text.toLowerCase().normalize("NFD").replace(/\p{Mn}/gu, "").match(/[\p{L}\p{N}]+|[^\s\p{L}\p{N}]/gu) || [], ids = [101];
    for (const w of words) {
      const got = []; let i = 0;
      while (i < w.length) { let e = w.length, id; while (e > i && (id = vocab.get((i ? "##" : "") + w.slice(i, e))) === undefined) e--; if (e === i) { got.length = 0; got.push(100); break; } got.push(id); i = e; }
      ids.push(...got);
    }
    return [...ids.slice(0, 255), 102];
  }
  // The model can only do one thing at a time, so requests queue. Repeats come from memory.
  let queue = Promise.resolve(); const seen = new Map();
  function embed(text) {
    if (!session) return Promise.resolve(null);
    if (seen.has(text)) return seen.get(text);
    const job = queue.then(() => run(text)); queue = job.catch(() => {});
    seen.set(text, job); job.catch(() => seen.delete(text)); if (seen.size > 500) seen.delete(seen.keys().next().value);
    return job;
  }
  async function run(text) {
    const ids = tokens(text), t = (a) => new ort.Tensor("int64", BigInt64Array.from(a, BigInt), [1, ids.length]);
    const all = { input_ids: t(ids), attention_mask: t(ids.map(() => 1)), token_type_ids: t(ids.map(() => 0)) };
    const out = Object.values(await session.run(Object.fromEntries(session.inputNames.map((n) => [n, all[n]]))))[0];
    const d = out.dims.at(-1), v = new Array(d).fill(0);
    for (let i = 0; i < out.data.length; i++) v[i % d] += out.data[i];
    const len = Math.hypot(...v); return v.map((x) => x / len);
  }
  return { parse, rank, load, embed, tokens, findTech, pick, jobCity, titleLevel, ready: () => !!session };
})();
