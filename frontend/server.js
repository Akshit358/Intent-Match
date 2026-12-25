// Talks to the FastAPI back end. The demo swaps this file for one that runs in the browser.
const Backend = (() => {
  const root = "/api/v1";
  const read = () => { try { return JSON.parse(localStorage.getItem("im-login")); } catch { return null; } };
  let login = read(), writer = false, google = null;
  const keep = (v) => { login = v; try { v ? localStorage.setItem("im-login", JSON.stringify(v)) : localStorage.removeItem("im-login"); } catch {} };
  async function call(method, path, body) {
    const headers = { "Content-Type": "application/json" };
    if (login) headers.Authorization = "Bearer " + login.token;
    const res = await fetch(root + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
    if (res.status === 401 && login) keep(null);
    if (!res.ok) {
      const d = (await res.json().catch(() => ({}))).detail;
      const text = res.status === 429 ? "Too many tries. Wait a minute and try again."
        : Array.isArray(d) ? d.map((x) => x.msg).join(". ") : d || "Something went wrong. Please try again.";
      throw Object.assign(new Error(text), { status: res.status });
    }
    return res.status === 204 ? null : res.json();
  }
  const sign = async (kind, email, password, code) => {
    const t = await call("POST", "/auth/" + kind, { email, password, code });
    keep({ token: t.access_token, email: t.email });
    return t.reset_code;
  };
  return {
    accounts: true,
    user: () => login && { name: login.email },
    async start() { if (login) await call("GET", "/me").catch(() => {}); const s = await call("GET", "/stats"); writer = s.writer; google = s.google; if (Date.now() - new Date(s.updated || 0) > 3 * 36e5) fetch(root + "/cron/refresh").catch(() => {}); return `${s.jobs} open software jobs in Australia, taken from company careers pages and job sites${s.updated ? " and last checked " + new Date(s.updated).toLocaleDateString("en-AU", { day: "numeric", month: "long" }) : ""}.`; },
    search: (query, hideCitizensOnly, _live, days, unstated) => call("POST", "/search", { query, hide_citizens_only: hideCitizensOnly, posted_within_days: days || null, include_unstated: !!unstated, limit: 50 }),
    login: (e, p) => sign("login", e, p), register: (e, p) => sign("register", e, p), reset: (e, p, c) => sign("reset", e, p, c), googleId: () => google, google: async (credential) => { const t = await call("POST", "/auth/google", { credential }); keep({ token: t.access_token, email: t.email }); return t.linked; }, logout: async () => keep(null),
    saved: () => call("GET", "/saved"),
    save: (job, status) => call("PUT", "/saved/" + job.id, { status }),
    unsave: (id) => call("DELETE", "/saved/" + id),
    searches: () => call("GET", "/searches"),
    keepSearch: (query) => call("POST", "/searches", { query }),
    seenSearch: (id) => call("POST", `/searches/${id}/seen`),
    deleteAccount: async () => { await call("DELETE", "/me"); keep(null); },
    canWrite: () => writer,
    report: (level) => call("GET", "/resume/report" + (level ? "?level=" + level : "")),
    putResume: (filename, text) => call("PUT", "/resume", { filename: filename.slice(0, 200), text }),
    dropResume: () => call("DELETE", "/resume"),
    kit: (job) => call("GET", "/kits/" + job.id),
    putKit: (job, kit) => call("PUT", "/kits/" + job.id, kit),
    suggest: (job, blocks) => call("POST", "/write/tailor/" + job.id, { blocks }),
    letter: async (job, blocks, note) => (await call("POST", "/write/letter/" + job.id, { blocks, note })).letter,
    async download(name, blob) { const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: name }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); },
    dropSearch: (id) => call("DELETE", "/searches/" + id),
  };
})();
