// Stands in for server.js on the shared link: same functions, no server needed.
const Backend = (() => {
  let jobs = [], live = [], user = null, db = null, mcp = null, sample = null, saver = null, loading = null, hooks = {}, base = "", modelNote = "";
  const mem = { saved: [], searches: [], resume: [], kits: [] };
  try { Object.assign(mem, JSON.parse(localStorage.getItem("im-demo") || "{}")); } catch {}
  const store = () => { try { localStorage.setItem("im-demo", JSON.stringify(mem)); } catch {} };
  const slim = ({ v, rv, needs, requirements, ...j }) => j;
  const unpack = (b) => { const a = Int8Array.from(atob(b), (c) => c.charCodeAt(0)), n = Math.hypot(...a); return Array.from(a, (x) => x / n); };
  const col = (n) => db.collection(n === "saved" ? `data/users/${user.id}` : `data/users/${user.id}/lists/${n}`);
  const all = async (n) => (db ? (await col(n).get()).docs.map((d) => ({ key: d.id, ...d.data() })) : mem[n]);
  async function put(n, key, val) { if (db) await col(n).doc(key).set(val); else { mem[n] = [{ key, ...val }, ...mem[n].filter((x) => x.key !== key)]; store(); } }
  async function del(n, key) { if (db) await col(n).doc(key).delete(); else { mem[n] = mem[n].filter((x) => x.key !== key); store(); } }

  function fromIndeed(text) {
    const g = (b, k) => ((b.match(new RegExp(`\\*\\*${k}:\\*\\* *(.*)`)) || [])[1] || "").trim();
    return text.split("**Job Title:**").slice(1).map((b) => {
      const title = b.split("\n")[0].trim(), location = g(b, "Location"), company = g(b, "Company"), url = g(b, "View Job URL"), d = new Date(g(b, "Posted on")), pay = g(b, "Compensation");
      const all = title + " " + company;
      return { id: "live-" + url.split("/").pop(), title, company, location, city: Engine.jobCity(location), mode: /remote/i.test(location + title) ? "remote" : "unstated", level: Engine.titleLevel(title), tech: Engine.findTech(title), industries: Engine.pick(RULES.industry, all), citizens_only: false,
        posted: isNaN(d) ? null : `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`, salary: pay && pay !== "N/A" ? pay : null, url, source: "indeed", snippet: "Found just now on Indeed. Open the ad to read it.", title_only: true, needs: [], requirements: [], rv: [] };
    });
  }
  async function askIndeed(query, w) {
    const role = (query.match(/\b(full[- ]?stack|back[- ]?end|front[- ]?end|data|devops|mobile|machine learning|ai|web) (developer|engineer)\b/i) || ["software engineer"])[0];
    const what = [w.levels[0] || "", w.tech.slice(0, 2).join(" "), w.industries[0] || "", role].filter(Boolean).join(" ");
    const r = await mcp.callTool("Indeed", "search_jobs", { search: what, location: w.mode === "remote" ? "remote" : w.cities[0] || "Australia", country_code: "AU" });
    const find = (x) => (typeof x === "string" ? (x.includes("**Job Title:**") ? x : "") : x && typeof x === "object" ? Object.values(x).map(find).find(Boolean) || "" : "");
    const text = find(r);
    const known = new Set([...jobs, ...live].map((j) => (j.title + j.company).toLowerCase()));
    const fresh = fromIndeed(text).filter((j) => j.url.startsWith("https://") && !known.has((j.title + j.company).toLowerCase()));
    for (const j of fresh) j.v = (await Engine.embed(j.title + ". " + j.company)) || new Array(384).fill(0);
    live.push(...fresh); return fresh.length;
  }
  async function ask(fn) {
    try { return await fn(); }
    catch (e) { console.error(e); throw new Error(e.code === "not_granted" ? "You chose not to let this page use Claude. Reload the page to be asked again." : e.code === "rate_limited" ? "Claude is busy or you've reached a usage limit. Try again in a few minutes." : "Claude couldn't finish that. Please try again."); }
  }
  async function run(query, hide) {
    const w = Engine.parse(query); w.hide_citizens_only ||= hide;
    const results = Engine.rank([...jobs, ...live], w, await Engine.embed(query));
    return { understood: w, total: results.length, results };
  }
  return {
    accounts: false, user: () => user || { name: "" },
    async start(h) {
      hooks = h; jobs = await fetch("jobs.json").then((r) => r.json()); for (const j of jobs) j.rv = j.requirements.map((r) => unpack(r.v));
      base = `${jobs.length} real ads collected from Indeed on 25 December 2026. Some may have closed since.`;
      let got = 0, last = 0; const foot = document.getElementById("foot");
      modelNote = "Loading the AI model, so meaning isn't counted yet…";
      loading = Engine.load((n) => { got += n; if (got - last > 1e6) { last = got; foot.textContent = `${base} Loading the AI model: ${Math.round(got / 1e6)} of 38 MB…`; } })
        .then(() => { modelNote = ""; foot.textContent = base + " The AI model is running on this device."; hooks.onReady(); })
        .catch((e) => { console.error(e); modelNote = "The AI model couldn't load in this browser, so results use skills, level and place only."; hooks.onReady(); });
      if (window.claude?.use) {
        claude.use("sample").then((x) => { sample = x; hooks.onWriter?.(); }); claude.use("downloads").then((x) => { saver = x; });
        claude.use("mcp").then((m) => { if (m) { mcp = m; hooks.onLive(); } });
        Promise.all([claude.use("user"), claude.use("db")]).then(async ([u, d]) => { const id = u && (await u.id()); if (id && d) { user = { id, name: "Saved to your account" }; db = d; hooks.onUser(); } }).catch(() => {});
      }
      return base;
    },
    async search(query, hide, wantLive) {
      let note = modelNote;
      if (wantLive) try { const n = await askIndeed(query, Engine.parse(query)); note = n ? `Added ${n} ${n === 1 ? "job" : "jobs"} straight from Indeed.` : "Indeed has nothing new for this search."; }
        catch (e) { console.error(e); note = "Couldn't reach Indeed. Check that it's connected in your Claude account and allowed for this page."; }
      return { ...(await run(query, hide)), note };
    },
    login: async () => {}, register: async () => {}, logout: async () => {},
    saved: async () => (await all("saved")).map(({ job, status }) => ({ job, status })),
    save: (job, status) => put("saved", job.id, { job: slim(job), status }),
    unsave: (id) => del("saved", id),
    async searches() { const rows = await all("searches"); return Promise.all(rows.map(async (s) => ({ id: s.key, query: s.query, new_count: (await run(s.query, false)).results.filter((r) => !s.seen.includes(r.job.id)).length }))); },
    async keepSearch(query) { const seen = (await run(query, false)).results.map((r) => r.job.id); await put("searches", "s" + Date.now(), { query, seen }); },
    async seenSearch(key) { const s = (await all("searches")).find((x) => x.key === key); if (s) await put("searches", key, { query: s.query, seen: (await run(s.query, false)).results.map((r) => r.job.id) }); },
    canWrite: () => !!sample,
    async report(level) { const r = (await all("resume"))[0]; if (!r) return null; await loading; if (!Engine.ready()) throw new Error("The AI model couldn't load in this browser, so your resume can't be scored here. Try Chrome on a computer."); return ResumeEngine.report(r.filename, r.text, level, jobs); },
    putResume: (filename, text) => put("resume", "current", { filename, text }),
    async dropResume() { await del("resume", "current"); for (const k of await all("kits")) await del("kits", k.key); },
    kit: async (job) => (await all("kits")).find((k) => k.key === job.id) || null,
    putKit: (job, { blocks, letter, note, ideas }) => put("kits", job.id, { blocks, letter, note, ideas }),
    async suggest(job, blocks) { const r = await ask(() => sample.json(ResumeEngine.prompt("tailor", job, blocks), { cache: false })); if (!Array.isArray(r?.changes)) throw new Error("The suggestions came back unreadable. Please try again."); return r.changes.map((c) => ({ id: String(c.id), text: String(c.text), why: String(c.why || "") })); },
    letter: async (job, blocks, note) => (await ask(() => sample(ResumeEngine.prompt("letter", job, blocks, note), { cache: false }))).text.trim(),
    async download(name, blob) {
      if (saver) return saver.save({ filename: name, data: blob });
      if (window.claude?.use) throw new Error("Saving files isn't available in this view. Open the page in its own tab and try again.");
      Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name }).click();
    },
    dropSearch: (key) => del("searches", key),
  };
})();
