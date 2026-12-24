// Talks to the FastAPI back end. The demo swaps this file for one that runs in the browser.
const Backend = (() => {
  const root = "/api/v1";
  const read = () => { try { return JSON.parse(localStorage.getItem("im-login")); } catch { return null; } };
  let login = read();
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
  const sign = async (kind, email, password) => {
    const t = await call("POST", "/auth/" + kind, { email, password });
    keep({ token: t.access_token, email: t.email });
  };
  return {
    accounts: true,
    user: () => login && { name: login.email },
    async start() { if (login) await call("GET", "/me").catch(() => {}); const s = await call("GET", "/stats"); return `${s.jobs} job ads in the database.`; },
    search: (query, hideCitizensOnly) => call("POST", "/search", { query, hide_citizens_only: hideCitizensOnly, limit: 50 }),
    login: (e, p) => sign("login", e, p), register: (e, p) => sign("register", e, p), logout: async () => keep(null),
    saved: () => call("GET", "/saved"),
    save: (job, status) => call("PUT", "/saved/" + job.id, { status }),
    unsave: (id) => call("DELETE", "/saved/" + id),
    searches: () => call("GET", "/searches"),
    keepSearch: (query) => call("POST", "/searches", { query }),
    seenSearch: (id) => call("POST", `/searches/${id}/seen`),
    dropSearch: (id) => call("DELETE", "/searches/" + id),
  };
})();
