// Browser twin of app/domain/resume_analysis.py (scoring part). Rules come from rules.js.
const ResumeEngine = (() => {
  const R = RULES.resume, L = RULES.levels, tech = Engine.findTech;
  const sections = R.sections.map(([n, p]) => [n, new RegExp(p)]), bullet = new RegExp(R.bullet), squash = (s) => s.trim().split(/\s+/).join(" ").trim();
  const dates = () => new RegExp(R.dates, "gi");
  const round = (x, d) => Math.round(x * 10 ** d) / 10 ** d;

  function looksLikeHeading(line) {
    const c = line[0];
    if ((c === c.toLowerCase() && c !== c.toUpperCase()) || line.endsWith(".")) return false;
    const w = (line.match(/[A-Za-z][\w.]*/g) || []).filter((x) => x.length > 3);
    return line.length < 90 && w.filter((x) => /[A-Z]/.test(x[0])).length >= Math.max(1, w.length * 0.6);
  }
  function parse(text) {
    const blocks = []; let section = "header", full = false;
    const add = (type, v) => { const i = v.indexOf("\t"); blocks.push({ id: "b" + blocks.length, type, section, text: squash(i < 0 ? v : v.slice(0, i)), right: i < 0 ? "" : squash(v.slice(i + 1)) }); };
    for (const raw of text.replace(/\r/g, "").split("\n")) {
      const line = raw.trim();
      if (!line) { full = false; continue; }
      const bare = line.replace(/[:\s]+$/, ""), low = bare.toLowerCase(), name = low.length < 45 && (sections.find(([, p]) => p.test(low)) || [])[0];
      if (name) { section = name; add("section", bare); full = false; continue; }
      const last = blocks.at(-1);
      if (bullet.test(line)) { const b = line.replace(bullet, ""); if (b) { add("bullet", b); full = true; } continue; }
      if (section === "header") { add(blocks.length ? "contact" : "name", line); continue; }
      const wrapped = last && full && !line.includes("\t") && ["bullet", "text"].includes(last.type) && !last.right && !/^[A-Z][\w &/]{1,24}:\s/.test(line) && !dates().test(line) &&
        ((last.type === "text" && ["summary", "skills", "education"].includes(section)) || !looksLikeHeading(line)) && !(last.type === "text" && /[.!?)]$/.test(last.text) && section !== "summary");
      if (wrapped) { last.text += " " + squash(line); continue; }
      if (["experience", "projects"].includes(section)) { add(last?.type === "head" && !line.includes("\t") ? "sub" : "head", line); full = false; }
      else { add("text", line); full = line.length > 60; }
    }
    return blocks;
  }
  function profile(blocks, today, level) {
    const join = (b) => b.map((x) => x.text).join("\n"), months = new Set();
    for (const b of blocks) if (b.section === "experience") for (const m of `${b.text} ${b.right}`.matchAll(dates())) {
      const mon = (x) => R.months.indexOf(x.toLowerCase()), s = +m[2] * 12 + (m[1] ? mon(m[1]) : 0), e = m[3] ? today.getFullYear() * 12 + today.getMonth() : +m[5] * 12 + (m[4] ? mon(m[4]) : 11);
      for (let i = s; i <= Math.min(e, s + 600); i++) months.add(i);
    }
    const all = tech(join(blocks)), proven = tech(join(blocks.filter((b) => ["experience", "projects"].includes(b.section)))), years = round(months.size / 12, 1);
    const guess = years < 1 ? "graduate" : years < 3 ? "junior" : years < 5 ? "mid" : "senior";
    return { years, level: L.includes(level) ? level : guess, guessed_level: guess, tech: all, proven, listed_only: all.filter((t) => !proven.includes(t)), visa: /\bvisa\b/i.test(blocks.map((b) => b.text).join(" ")) };
  }
  const lines = (blocks) => blocks.filter((b) => ["bullet", "text", "sub"].includes(b.type) && ["summary", "experience", "projects"].includes(b.section) && b.text.length > 24);

  function check(blocks, who) {
    const text = blocks.map((b) => b.text + " " + b.right).join("\n"), have = new Set(blocks.map((b) => b.section)), words = text.split(/\s+/).filter(Boolean).length;
    const bullets = blocks.filter((b) => b.type === "bullet" && ["experience", "projects"].includes(b.section)).map((b) => b.text), items = [];
    const item = (name, got, of, note, ls = []) => items.push({ name, got: Math.round(got * of), of, note, lines: ls });
    let lack = Object.entries({ "an email": /@/, "a phone number": /(?:\+?\d[\s()-]?){9,}/, "a GitHub or portfolio link": /github\.com|portfolio|https?:\/\//i, LinkedIn: /linkedin/i }).filter(([, p]) => !p.test(text)).map(([k]) => k);
    item("Contact details", 1 - lack.length / 4, 10, lack.length ? `Add ${lack.join(", ")}.` : "Everything an employer needs is there.");
    lack = Object.entries({ summary: "a short profile", skills: "a skills section", experience: "experience", education: "education" }).filter(([k]) => !have.has(k)).map(([, v]) => v);
    item("Sections", 1 - lack.length / 4, 10, lack.length ? `Couldn't find ${lack.join(", ")}.` : "All the usual sections are there.");
    item("Skills you prove", who.tech.length ? who.proven.length / who.tech.length : 0, 25, who.listed_only.length ? `These are listed but never shown in a job or project: ${who.listed_only.join(", ")}. Mention them in a bullet, if you used them there.` : who.tech.length ? "Every skill you list is backed up by a job or project." : "No technical skills were found.");
    const plain = bullets.filter((b) => !new RegExp(R.result, "i").test(b)), share = bullets.length ? 1 - plain.length / bullets.length : 0;
    item("Results and numbers", Math.min(1, share / 0.5), 25, share < 0.5 ? `${bullets.length - plain.length} of your ${bullets.length} bullet points have a number or clear result. Aim for half. Only use real figures: users, time saved, size, speed.` : "Plenty of your points show a result.", share < 0.5 ? plain.slice(0, 5) : []);
    const weak = bullets.filter((b) => new RegExp(R.weak, "i").test(b)), firsts = bullets.map((b) => b.split(/\s+/)[0].toLowerCase()), rep = [...new Set(firsts.filter((w) => firsts.filter((x) => x === w).length >= 3))].sort(), note = [];
    if (weak.length) note.push("Start these with what you did, such as Built, Fixed or Designed.");
    if (rep.length) note.push(`You start several points with ${rep.map((w) => `“${w[0].toUpperCase() + w.slice(1)}”`).join(", ")}. Vary them.`);
    item("Strong wording", bullets.length ? Math.max(0, 1 - weak.length * 0.25 - rep.length * 0.15) : 0, 15, note.join(" ") || "Your points start with strong verbs.", weak.slice(0, 4));
    const long = bullets.filter((b) => b.split(/\s+/).length > 30);
    item("Length", (words >= 220 && words <= 900 ? 0.6 : 0.2) + (long.length ? 0 : 0.4), 15, `About ${words} words` + (words < 220 ? ", which is thin. Add more detail." : words > 900 ? ", which is long. Cut older or unrelated points." : ", a good length.") + (long.length ? " Shorten these points to under 30 words." : ""), long.slice(0, 3));
    return { score: items.reduce((s, i) => s + i.got, 0), items };
  }

  const cover = (any, t) => { if (any.some((x) => t.includes(x))) return [1, null]; for (const want of any) for (const h of R.related[want] || []) if (t.includes(h)) return [R.credit, { want, have: h }]; return [0, null]; };
  const norm = (s) => Math.max(0, Math.min(1, (s - 0.2) / 0.45)), steady = (g, w) => (g + R.prior * R.priorWeight) / (w + R.priorWeight);
  function match(job, who, ls, sims) {
    const level = R.reach[L.indexOf(job.level) - L.indexOf(who.level)], parts = { level }, after = { level }, words = [], prove = [], missing = [], evidence = [], lead = {};
    let got = 0, best = 0, weight = 0;
    for (const n of job.needs) {
      const w = R.kindWeight[n.kind], [c, swap] = cover(n.any, who.tech);
      weight += w; got += w * c; best += c ? w : 0;
      if (swap) words.push(swap); else if (!c) missing.push(n); else for (const t of n.any) if (who.listed_only.includes(t) && !prove.includes(t)) prove.push(t);
    }
    const askedFor = weight;
    parts.skills = steady(got, weight); after.skills = steady(best, weight); got = best = weight = 0;
    if (ls.length) job.requirements.forEach((req, r) => {
      const row = sims[r], asked = tech(req.text), met = asked.filter((t) => cover([t], who.tech)[0]);
      const naming = ls.map((x, i) => i).filter((i) => tech(ls[i].text).some((t) => met.includes(t))), pool = naming.length ? naming : row.map((_, i) => i);
      const top = pool.reduce((a, i) => (row[i] > row[a] ? i : a), pool[0]);
      let c = norm(Math.max(...row));
      if (asked.length && !met.length) c = Math.min(c, 0.3);
      else if (asked.length && (met.length === asked.length || new RegExp(R.anyOf, "i").test(req.text))) c = Math.max(c, 0.8);
      else if (asked.length) c = Math.min(Math.max(c, 0.5), 0.65);
      const w = R.kindWeight[req.kind]; weight += w; got += w * c; best += w * (c >= 0.3 && (met.length || !asked.length) ? Math.min(1, c + 0.25) : c);
      const status = c >= (met.length ? 0.7 : 0.9) ? "strong" : c >= 0.4 ? "partial" : "missing";
      evidence.push({ text: req.text, kind: req.kind, status, line: status === "missing" ? null : ls[top].text });
      row.forEach((s, i) => { if (ls[i].type === "bullet" && !new RegExp(R.weak, "i").test(ls[i].text)) lead[i] = (lead[i] || 0) + w * norm(s) ** 2; });
    });
    parts.evidence = steady(got, weight); after.evidence = steady(best, weight);
    const total = (p) => Object.entries(R.fitWeights).reduce((s, [k, w]) => s + w * p[k], 0), fit = total(parts), could = total(after);
    const verdict = job.citizens_only && who.visa ? "blocked" : could >= 0.66 && level >= 0.6 ? "apply" : could >= 0.52 && level >= 0.4 ? "tailor" : "stretch";
    return { fit, could, verdict, rough: askedFor + weight < 4, parts, words, prove, missing, evidence, lead: Object.keys(lead).sort((a, b) => lead[b] - lead[a] || a - b).slice(0, 3).filter((i) => lead[i] > 0).map((i) => ls[i].id) };
  }
  function gaps(jobs, ms) {
    const n = {};
    jobs.forEach((_, i) => { if (ms[i].verdict !== "blocked" && ms[i].parts.level >= 0.6) for (const t of new Set(ms[i].missing.filter((x) => x.any.length === 1).map((x) => x.any[0]))) n[t] = (n[t] || 0) + 1; });
    return Object.entries(n).filter(([, c]) => c > 1).sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).slice(0, 8).map(([skill, c]) => ({ skill, jobs: c }));
  }
  async function report(filename, text, level, jobs) {
    const blocks = parse(text), who = profile(blocks, new Date(), level), ls = lines(blocks), vecs = [];
    for (const l of ls) vecs.push(await Engine.embed(l.text));
    const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };
    const ms = jobs.map((j) => match(j, who, ls, j.rv.map((r) => vecs.map((v) => dot(r, v)))));
    const rows = jobs.map((job, i) => ({ job, ...ms[i] })).sort((a, b) => R.verdicts.indexOf(a.verdict) - R.verdicts.indexOf(b.verdict) || b.could - a.could);
    return { filename, blocks, profile: who, check: check(blocks, who), gaps: gaps(jobs, ms), jobs: rows };
  }
  const brief = {
    job: (j) => `${j.title} at ${j.company}, ${j.location}\n${j.snippet}\nWhat the ad asks for:\n${j.requirements.map((r) => `- (${r.kind}) ${r.text}`).join("\n") || "- (the ad gives few details)"}`,
    resume: (b) => b.filter((x) => x.type !== "contact").map((x) => `[${x.id}] ${x.type}: ${x.text}${x.right ? " | " + x.right : ""}`).join("\n"),
  };
  const prompt = (kind, job, blocks, note = "") => { const v = { JOB: brief.job(job), RESUME: brief.resume(blocks), NOTE: note }; return RULES.prompts[kind].replace(/\{\{(JOB|RESUME|NOTE)\}\}/g, (_, k) => v[k]); };
  return { report, parse, prompt };
})();
