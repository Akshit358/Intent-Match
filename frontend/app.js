// The screens. Knows nothing about where data comes from: see server.js.
{
  const $ = (id) => document.getElementById(id);
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const link = (u) => (/^https:\/\//.test(u || "") ? u : "");
  const cap = (s) => s[0].toUpperCase() + s.slice(1);
  const STATUS = ["saved", "applied", "interview", "offer", "rejected"];
  const FIT = { apply: "Good fit", tailor: "Fair fit", stretch: "Weak fit", blocked: "Citizens only" };
  // The only score shown is how well the uploaded resume fits the ad.
  const scoreOf = (f) => (f ? `<div class="sc v-${f.verdict}">${Math.round(f.fit * 100)}<small>${FIT[f.verdict]}</small></div>` : `<div class="sc none"><small>${App.hasResume() ? "Not scored" : ""}</small></div>`);
  let results = [], shown = 10, saved = new Map(), lastQuery = "", turn = 0;

  const say = (t) => { $("msg").textContent = t || ""; };

  function chips(u) {
    const yes = [...u.levels.map(cap), ...u.tech, ...u.cities, ...(u.mode ? [cap(u.mode)] : []), ...u.industries.map((i) => cap(i))];
    const no = [...u.avoid_industries, ...u.avoid_tech, ...u.avoid_levels, ...(u.hide_citizens_only ? ["citizen-only jobs"] : [])];
    $("read").innerHTML = yes.map((c) => `<span class="chip">${esc(c)}</span>`).join("") + no.map((c) => `<span class="chip no">No ${esc(c)}</span>`).join("")
      || `<span class="note">No specific skills, city or level found, so this shows everything similar.</span>`;
  }
  const AGES = [[1, "last 24 hours"], [2, "last 2 days"], [3, "last 3 days"], [4, "last 4 days"], [5, "last 5 days"], [6, "last 6 days"], [7, "last 7 days"], [14, "last 2 weeks"], [30, "last month"]];
  const ageOptions = (n, days, all) => `<option value="">any time${all === undefined ? "" : ` (${all})`}</option>` + AGES.map(([d, t]) => `<option value="${d}"${d === +days ? " selected" : ""}>${t} (${n(d)})</option>`).join("");
  const within = (j, days) => !days || (j.posted_at && Date.now() - new Date(j.posted_at) <= days * 864e5);
  const ago = (t) => { const h = Math.floor((Date.now() - new Date(t)) / 36e5); return h < 1 ? "just now" : h === 1 ? "1 hour ago" : h < 48 ? h + " hours ago" : ""; };
  const when = (d, t) => (t && ago(t) ? "posted " + ago(t) : d ? "posted " + new Date(d + "T00:00").toLocaleDateString("en-AU", { day: "numeric", month: "short", year: "numeric" }) : "");
  const title = (j) => (link(j.url) ? `<a href="${esc(j.url)}" target="_blank" rel="noopener">${esc(j.title)}</a>` : esc(j.title));
  const facts = (j) => [j.open === false ? "This ad has closed" : "", j.company, j.location, j.mode !== "unstated" && j.location.toLowerCase() !== j.mode ? j.mode : "", j.salary, when(j.posted, j.posted_at)].filter(Boolean).map(esc).join(" · ");

  // Adzuna asks for its name, linked, on every ad that comes from it.
  const credit = (j) => (j.source === "adzuna" ? `<a class="adz" href="https://www.adzuna.com.au/" target="_blank" rel="noopener">Jobs by Adzuna</a>` : "");
  function card(h) {
    const j = h.job, on = saved.has(j.id);
    const fit = App.fits.get(j.id), good = h.good.filter((g) => !g.startsWith("very close"));
    return `<article class="job" data-id="${esc(j.id)}">${scoreOf(fit)}
<div><h3>${title(j)}</h3><p class="who">${facts(j)}</p>${credit(j)}
<ul class="why">${good.map((g) => `<li>${esc(cap(g))}</li>`).join("")}${h.check.map((g) => `<li class="c">${esc(cap(g))}</li>`).join("")}${fit?.missing.length ? `<li class="c">You're missing: ${esc(fit.missing.slice(0, 4).join(", "))}</li>` : ""}</ul>
<details><summary>More about this job</summary><p>${esc(j.snippet)}</p>${j.tech.length ? `<p>Mentions: ${esc(j.tech.join(", "))}</p>` : ""}</details></div>
<div class="act"><button class="btn" data-save aria-pressed="${on}">${on ? "Saved" : "Save"}</button></div></article>`;
  }
  function draw() {
    // What was typed picks the jobs; among the ones close to it, the best resume fit comes first.
    const top = Math.max(0, ...results.map((h) => h.score)), near = (h) => h.score >= top - 0.13, rank = (h) => { const f = App.fits.get(h.job.id); return !f ? -1 : f.verdict === "blocked" ? f.fit - 2 : f.fit; };
    const list = App.fits.size ? [...results].sort((a, b) => near(b) - near(a) || rank(b) - rank(a)) : results, cut = list.findIndex((h) => !near(h));
    $("add-resume").hidden = !!App.hasResume();
    $("list").innerHTML = list.slice(0, shown).map((h, i) => (App.fits.size && i === cut && i > 0 ? `<h3 class="less">Less like your search</h3>` : "") + card(h)).join("");
    $("more").hidden = results.length <= shown;
  }

  let vague = false;
  async function search(live) {
    const q = $("q").value.trim();
    if (q.length < 3) return say("Type a few words about the job you want.");
    const mine = ++turn;
    if (q !== lastQuery) vague = false;
    lastQuery = q; shown = 10; say("");
    $("count").textContent = live ? "Asking Indeed…" : "Searching…"; $("go").disabled = true;
    try {
      const r = await Backend.search(q, $("cit").checked, live, +$("age").value, vague);
      if (mine !== turn) return;
      results = r.results; chips(r.understood);
      $("count").textContent = r.total === 1 ? "1 job fits" : `${r.total} jobs fit`;
      if (r.note) say(r.note);
      $("vague").hidden = !r.unstated; $("vague").textContent = vague ? "Hide jobs that don't say how much experience they want" : `Also show ${r.unstated} ${r.unstated === 1 ? "job that doesn't" : "jobs that don't"} say how much experience they want`;
      if (r.ages) { const d = $("age").value; $("age").innerHTML = ageOptions((n) => r.ages[n] ?? 0, d); $("age").hidden = $("age-l").hidden = false; }
      if (!r.total && $("age").value) say(`Nothing that fits was posted in the ${AGES.find(([d]) => d === +$("age").value)[1]}. Try a longer time.`);
      else if (!r.total) say("Nothing fits all of that. Try removing the city or something you're avoiding.");
      draw();
    } catch (e) { if (mine === turn) { $("count").textContent = "Search didn't work"; say(e.message); } }
    finally { if (mine === turn) $("go").disabled = false; }
  }

  // Runs `fn` now if signed in, otherwise after signing in.
  let after = null;
  const needUser = (fn) => { if (Backend.user()) return fn(); after = fn; openAuth(); };
  async function loadSaved() {
    saved = new Map();
    if (Backend.user()) for (const s of await Backend.saved()) saved.set(s.job.id, s);
    $("saved-n").textContent = saved.size || "";
  }
  window.App = { credit, ageOptions, within, $, esc, cap, say, needUser, guard: (fn) => guard(fn), title, facts, view: (v) => view(v), loadSaved, fits: new Map(), hasResume: () => App.fits.size > 0, scoreOf: (f) => scoreOf(f), onResume() {}, resetResume() {}, async prepare() {} };
  async function guard(fn) { try { await fn(); } catch (e) { if (e.status === 401) { account(); needUser(fn); } else say(e.message); } }

  $("list").onclick = (e) => {
    const b = e.target.closest("[data-save]"); if (!b) return;
    const h = results.find((r) => r.job.id === b.closest(".job").dataset.id);
    needUser(() => guard(async () => {
      if (saved.has(h.job.id)) { await Backend.unsave(h.job.id); saved.delete(h.job.id); }
      else { await Backend.save(h.job, "saved"); saved.set(h.job.id, { job: h.job, status: "saved" }); }
      const on = saved.has(h.job.id), now = $("list").querySelector(`[data-id="${CSS.escape(h.job.id)}"] [data-save]`);
      if (now) { now.setAttribute("aria-pressed", on); now.textContent = on ? "Saved" : "Save"; }
      $("saved-n").textContent = saved.size || "";
    }));
  };

  async function drawSaved() {
    if (!Backend.user()) {
      $("saved").innerHTML = `<div class="empty"><h2>Sign in to keep jobs</h2><p>Save jobs and track which ones you've applied for.</p><button class="btn hot" data-in>Sign in</button></div>`;
      $("watches").innerHTML = ""; $("forget").hidden = true; return;
    }
    $("forget").hidden = !Backend.accounts;
    await loadSaved();
    $("saved").innerHTML = [...saved.values()].map(({ job: j, status }) => `<article class="job" data-id="${esc(j.id)}" style="grid-template-columns:minmax(0,1fr) auto"><div><h3>${title(j)}</h3><p class="who">${facts(j)}</p>${credit(j)}</div><div class="act" style="grid-column:auto"><select aria-label="Progress for ${esc(j.title)}">${STATUS.map((s) => `<option value="${s}"${s === status ? " selected" : ""}>${cap(s)}</option>`).join("")}</select><button class="btn" data-drop>Remove</button></div></article>`).join("")
      || `<div class="empty"><h2>No saved jobs yet</h2><p>Press Save on any result and it will show up here.</p></div>`;
    const ws = await Backend.searches();
    $("watches").innerHTML = ws.map((w) => `<div class="watch" data-id="${esc(w.id)}"><span>${esc(w.query)}</span>${w.new_count ? `<strong>${w.new_count} new</strong>` : `<span class="note" style="flex:none">nothing new</span>`}<button class="link" data-run>Search again</button><button class="link" data-del>Remove</button></div>`).join("")
      || `<p class="note">Press "Keep this search" on the search page to see how many new jobs turn up.</p>`;
    $("watches")._rows = ws;
  }
  $("saved").onchange = (e) => { const s = saved.get(e.target.closest(".job").dataset.id); guard(async () => { await Backend.save(s.job, e.target.value); s.status = e.target.value; }); };
  $("saved").onclick = (e) => {
    if (e.target.closest("[data-in]")) return needUser(() => guard(drawSaved));
    if (e.target.closest("[data-drop]")) guard(async () => { await Backend.unsave(e.target.closest(".job").dataset.id); await drawSaved(); });
  };
  let sure = false;
  $("forget").onclick = () => { if (!sure) { sure = true; $("forget").textContent = "Delete everything for good?"; return; } guard(async () => { await Backend.deleteAccount(); sure = false; $("forget").textContent = "Delete my account"; App.resetResume(); await loadSaved(); account(); view("search"); say("Your account and everything in it has been deleted."); }); };
  $("watches").onclick = (e) => {
    const row = e.target.closest(".watch"); if (!row) return;
    const w = $("watches")._rows.find((x) => String(x.id) === row.dataset.id);
    if (e.target.closest("[data-del]")) guard(async () => { await Backend.dropSearch(w.id); await drawSaved(); });
    if (e.target.closest("[data-run]")) guard(async () => { await Backend.seenSearch(w.id); $("q").value = w.query; view("search"); search(); });
  };

  function view(v) {
    for (const n of ["search", "resume", "kit", "saved"]) $("v-" + n).hidden = n !== v;
    $("hero").hidden = v !== "search"; say("");
    for (const n of ["search", "resume", "saved"]) { const on = n === v || (n === "resume" && v === "kit"); on ? $("nav-" + n).setAttribute("aria-current", "page") : $("nav-" + n).removeAttribute("aria-current"); }
    if (v === "saved") guard(drawSaved); if (v === "search") draw(); if (v === "resume") App.onResume();
  }
  for (const n of ["search", "resume", "saved"]) $("nav-" + n).onclick = () => view(n);

  function account() {
    const u = Backend.user();
    $("account").hidden = !Backend.accounts && !u;
    $("privacy").hidden = !Backend.accounts;
    $("account").textContent = u ? (Backend.accounts ? "Sign out" : u.name) : "Sign in";
    $("account").disabled = !Backend.accounts; $("account").toggleAttribute("data-in", !!u);
  }
  // The sign-in box does three jobs: login, register, and reset (new password with a reset code).
  const BOX = {
    login: { title: "Sign in", go: "Sign in", pw: "Password", swap: "Create an account", to: "register", hint: "" },
    register: { title: "Create an account", go: "Create an account", pw: "Password", swap: "I already have an account", to: "login", hint: "Use at least 10 characters." },
    reset: { title: "Set a new password", go: "Save new password", pw: "New password", swap: "Back to sign in", to: "login", hint: "Use at least 10 characters." },
  };
  let doing = "login";
  function mode(m) {
    doing = m; const b = BOX[m];
    $("dlg-t").textContent = b.title; $("auth-go").textContent = b.go; $("pw-l").textContent = b.pw; $("swap").textContent = b.swap; $("err").textContent = b.hint;
    $("pw").autocomplete = m === "login" ? "current-password" : "new-password";
    $("forgot").hidden = m !== "login"; $("code-in").hidden = m !== "reset"; $("rc").required = m === "reset";
  }
  // Google's own button. It hands back a signed note, which the server checks.
  let googleReady = null;
  function googleButton() {
    const id = Backend.googleId?.(); if (!id) return;
    googleReady ??= new Promise((ok, no) => { const s = Object.assign(document.createElement("script"), { src: "https://accounts.google.com/gsi/client", async: true, onload: ok, onerror: no }); document.head.append(s); }).then(() => {
      google.accounts.id.initialize({ client_id: id, callback: async ({ credential }) => {
        try { const linked = await Backend.google(credential); $("dlg").close(); await signedIn(); proceed(); if (linked) say("This account now uses Google to sign in. Its old password has been switched off."); }
        catch (x) { $("err").textContent = x.message; }
      } });
      $("g-box").hidden = false;
      google.accounts.id.renderButton($("g-btn"), { type: "standard", theme: "outline", size: "large", text: "continue_with", width: Math.min(368, innerWidth - 84) });
    });
    googleReady.catch(() => { googleReady = null; });
  }
  async function signedIn() { account(); App.resetResume(); await loadSaved(); draw(); App.prepare().then(draw, () => {}); }
  function openAuth() { googleButton(); mode("login"); $("auth").hidden = false; $("code-out").hidden = true; $("dlg").showModal(); }
  function proceed() { const fn = after; after = null; if (fn) fn(); }
  $("swap").onclick = () => mode(BOX[doing].to); $("forgot").onclick = () => mode("reset"); $("cancel").onclick = () => $("dlg").close();
  $("code-copy").onclick = async () => { try { await navigator.clipboard.writeText($("code").textContent); $("code-copy").textContent = "Copied"; } catch { getSelection().selectAllChildren($("code")); } };
  $("code-done").onclick = () => $("dlg").close();
  // A stray Escape would lose the code for good.
  $("dlg").addEventListener("cancel", (e) => { if (!$("code-out").hidden) e.preventDefault(); });
  $("dlg").addEventListener("close", () => { $("pw").value = $("rc").value = ""; if ($("code").textContent) { $("code").textContent = ""; proceed(); } });
  $("auth").onsubmit = async (e) => {
    e.preventDefault(); $("auth-go").disabled = true;
    try {
      const code = await Backend[doing]($("em").value, $("pw").value, $("rc").value);
      if (code) { $("code").textContent = code; $("code-copy").textContent = "Copy code"; $("auth").hidden = true; $("code-out").hidden = false; } else $("dlg").close();
      await signedIn();
      if (!code) proceed();
    } catch (x) { $("err").textContent = x.message; } finally { $("auth-go").disabled = false; }
  };
  $("account").onclick = async () => { if (!Backend.user()) { after = null; return openAuth(); } await Backend.logout(); App.resetResume(); await loadSaved(); account(); view("search"); };

  $("form").onsubmit = (e) => { e.preventDefault(); search(); };
  $("q").onkeydown = (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); search(); } };
  $("cit").onchange = $("age").onchange = () => search();
  $("add-resume").onclick = () => view("resume");
  $("more").onclick = () => { shown += 10; draw(); };
  $("vague").onclick = () => { vague = !vague; search(); };
  $("live").onclick = () => search(true);
  $("keep").onclick = () => needUser(() => guard(async () => { await Backend.keepSearch(lastQuery); say("Kept. You'll find it under Saved jobs, with a count of new matches."); }));

  (async () => {
    account();
    try {
      $("foot").textContent = await Backend.start({ onReady: () => search(), onLive: () => { $("live").hidden = false; }, onUser: async () => { account(); App.resetResume(); await loadSaved(); draw(); App.prepare().then(draw, () => {}); } });
      account(); await loadSaved();
    } catch (e) { say(e.message); }
    search(); App.prepare().then(draw, () => {});
  })();
}
