// "My resume" and the page that gets one application ready.
{
  const { $, esc, cap, say, needUser, guard, title, facts } = App;
  const GROUP = { apply: ["Apply first", "Your best matches. A little tailoring makes them stronger."], tailor: ["Worth tailoring", "You have a real chance if your resume speaks to the ad."], stretch: ["Long shots", "A big gap in skills or level. Apply only if one really excites you."], blocked: ["Citizens only", "Your resume mentions a visa, and these ads ask for citizenship or a security clearance."] };
  const LEVELS = ["graduate", "junior", "mid", "senior"];
  let report = null, age = 0, tab = "apply", kit = null, row = null, busy = false;
  const pct = (x) => Math.round(x * 100);
  const wait = (t) => `<p class="wait"><i></i>${esc(t)}</p>`;

  // ---- report ---------------------------------------------------------------
  function empty() {
    $("r-body").innerHTML = `<div class="drop" id="drop"><h2>Which jobs fit your resume?</h2><p>Add it once. You'll see how well you match every job, what's missing, and what to change.</p>
<label class="btn hot" for="file">Choose your resume</label><input type="file" id="file" accept=".pdf,.docx,.txt" class="vh"><p class="note">PDF, Word or text. You can also drop the file here.</p></div>
<details class="paste"><summary>Paste the text instead</summary><textarea id="paste" aria-label="Resume text" rows="8"></textarea><button class="btn" id="paste-go">Use this text</button></details>
<p class="note">${Backend.accounts ? "Only the text is kept, in your account. You can delete it at any time." : "Only the text is kept, saved privately to your Claude account. You can delete it at any time."}</p>`;
  }
  async function use(name, text) {
    needUser(() => guard(async () => {
      $("r-body").innerHTML = wait("Reading your resume and comparing it with every job…");
      try { await Backend.putResume(name, text); await load(); } catch (e) { empty(); throw e; }
    }));
  }
  const take = (file) => file && guard(async () => { say(""); $("r-body").innerHTML = wait("Opening " + file.name + "…"); try { await use(file.name, await ResumeFile.read(file)); } catch (e) { empty(); throw e; } });

  let round = 0;
  function setReport(r) { report = r; App.fits = new Map((r?.jobs || []).map((x) => [x.job.id, { fit: x.fit, verdict: x.verdict, missing: lacks(x) }])); }
  // Scores the saved resume quietly so the search page can show it straight away.
  App.prepare = async () => { if (report || !Backend.user()) return; const mine = ++round, r = await Backend.report(); if (mine === round && !report) setReport(r); };
  async function load(level) {
    if (!Backend.user()) { report = null; return empty(); }
    if (!report) $("r-body").innerHTML = wait("Comparing your resume with every job…");
    round++; setReport(await Backend.report(level));
    if (!report) return empty();
    if (!report.jobs.some((r) => r.verdict === tab)) tab = report.jobs[0]?.verdict || "apply";
    draw();
  }
  function draw() {
    const { check, gaps, profile: p, jobs } = report, fresh = (d) => jobs.filter((r) => App.within(r.job, d)), n = (v) => fresh(age).filter((r) => r.verdict === v).length, most = gaps[0]?.jobs || 1;
    $("r-body").innerHTML = `<div class="tools"><h2>${esc(report.filename)}</h2><label for="lvl">My level</label><select id="lvl" class="sel">${LEVELS.map((l) => `<option value="${l}"${l === p.level ? " selected" : ""}>${cap(l)}</option>`).join("")}</select><button class="btn" id="r-new">Replace</button><button class="btn" id="r-del">Delete</button></div>
<p class="note">Found ${p.tech.length} skills and about ${p.years} years of dated work. ${p.level === p.guessed_level ? "Change your level if that's wrong." : ""}</p>
<div class="two"><section><h2><span class="big">${check.score}</span> out of 100 for the resume itself</h2>
${check.items.map((i) => `<div class="ck"><b>${esc(i.name)}</b><i class="mt"><b style="width:${pct(i.got / i.of)}%"></b></i><span>${i.got}/${i.of}</span><p>${esc(i.note)}</p>${i.lines.length ? `<details><summary>Show the lines</summary><ul>${i.lines.map((l) => `<li>${esc(l)}</li>`).join("")}</ul></details>` : ""}</div>`).join("")}</section>
<section><h2>Skills that would open more jobs</h2><p class="note">Asked for by jobs at your level, but not on your resume.</p>${gaps.map((g) => `<div class="gap"><b>${esc(g.skill)}</b><i class="mt"><b style="width:${pct(g.jobs / most)}%"></b></i><span>${g.jobs} jobs</span></div>`).join("") || `<p>No skill is missing from more than one job.</p>`}
<p class="note">Already use one of these? Add it, with where you used it. If not, it's a good one to learn next.</p></section></div>
<div class="tools"><h2>Jobs for you</h2><label for="r-age">Posted</label><select id="r-age" class="sel">${App.ageOptions((d) => fresh(d).length, age, jobs.length)}</select></div>
<div class="tabs" role="group" aria-label="Job groups">${Object.keys(GROUP).filter(n).map((v) => `<button class="btn" data-tab="${v}" aria-pressed="${v === tab}">${GROUP[v][0]} <b>${n(v)}</b></button>`).join("")}</div>
<p class="note">${n(tab) ? esc(GROUP[tab][1]) : "No jobs were posted in that time. Try a longer one."}</p>
${jobs.map((r, i) => [r, i]).filter(([r]) => r.verdict === tab && App.within(r.job, age)).map(([r, i]) => jobCard(r, i)).join("")}`;
  }
  const lacks = (r) => r.missing.filter((m) => m.kind !== "nice").map((m) => m.any.slice(0, 3).join(" or "));
  function jobCard(r, i) {
    const j = r.job, up = pct(r.could) - pct(r.fit), miss = lacks(r), strong = r.evidence.filter((e) => e.status === "strong").length;
    return `<article class="job">${App.scoreOf(r)}<div><h3>${title(j)}</h3><p class="who">${facts(j)}</p>${App.credit(j)}<ul class="why">
${up > 1 ? `<li>Could reach about ${pct(r.could)} with tailoring</li>` : ""}${strong ? `<li>You clearly show ${strong} of the ${r.evidence.length} things it asks for</li>` : ""}${r.words.map((w) => `<li>You have ${esc(w.have)}, so you can add ${esc(w.want)}</li>`).join("")}
${r.parts.level < 0.6 ? `<li class="c">${cap(esc(j.level))} level, and you're set to ${esc(report.profile.level)}</li>` : ""}${miss.length ? `<li class="c">Not on your resume: ${esc(miss.slice(0, 5).join(", "))}</li>` : ""}${r.rough ? `<li class="c">This ad gives few details, so the score is a rough guide</li>` : ""}</ul></div>
<div class="act"><button class="btn hot" data-kit="${i}">Get ready to apply</button></div></article>`;
  }

  // ---- one application --------------------------------------------------------
  const entryOf = (id) => { const b = kit.blocks, i = b.findIndex((x) => x.id === id); let a = i, z = i; while (a > 0 && b[a - 1].type === "bullet") a--; while (z < b.length - 1 && b[z + 1].type === "bullet") z++; return [a, z, i]; };
  function basics() {
    const ideas = [];
    for (const w of row.words) {
      const b = kit.blocks.find((x) => x.section === "skills" && x.type !== "section" && x.text.includes(w.have)) || kit.blocks.findLast((x) => x.section === "skills" && x.type !== "section");
      if (b) ideas.push({ kind: "word", id: b.id, add: w.want, why: `The ad says ${w.want}. You already show ${w.have}.`, on: false });
    }
    for (const id of row.lead) { const [a, , i] = entryOf(id); if (i > a) ideas.push({ kind: "move", id, why: "This is one of your closest lines to this job, so put it first.", on: false }); }
    return ideas;
  }
  let saving = Promise.resolve(), timer;
  const keep = () => { clearTimeout(timer); const k = kit, j = row.job; timer = setTimeout(() => { saving = saving.then(() => Backend.putKit(j, k)).catch((e) => say(e.message)); }, 500); };

  function toggle(i) {
    const x = kit.ideas[i], b = kit.blocks.find((y) => y.id === x.id); if (!b) return;
    if (x.kind === "move") {
      const [a, z, at] = entryOf(x.id);
      if (!x.on) { x.was = at - a; kit.blocks.splice(at, 1); kit.blocks.splice(a, 0, b); } else { kit.blocks.splice(at, 1); kit.blocks.splice(Math.min(a + x.was, z), 0, b); }
    } else if (x.kind === "word") b.text = x.on ? b.text.replace(", " + x.add, "") : b.text + ", " + x.add;
    else if (!x.on) { x.before = b.text; b.text = x.text; } else if (b.text !== x.text && !x.sure) { x.sure = true; return say("You've edited that line since. Press Undo again to go back to the original."); }
    else b.text = x.before;
    x.on = !x.on; delete x.sure; keep(); ideas(); editor();
  }
  function ideas() {
    const list = kit.ideas.map((x, i) => {
      const now = kit.blocks.find((b) => b.id === x.id)?.text || "";
      const what = x.kind === "word" ? `Add <b>${esc(x.add)}</b> to your skills` : x.kind === "move" ? `Move to the top of its job: “${esc(now)}”` : `<s>${esc(x.on ? x.before : now)}</s><br>${esc(x.text)}`;
      return `<div class="idea${x.on ? " on" : ""}"><p>${what}</p><p class="note">${esc(x.why)}</p><button class="btn" data-idea="${i}" aria-pressed="${x.on}">${x.on ? "Undo" : "Use this"}</button></div>`;
    }).join("");
    $("k-ideas").innerHTML = (list || `<p class="note">No quick fixes needed. Ask for rewrites to go further.</p>`) + (kit.dropped ? `<p class="note">${kit.dropped} ${kit.dropped === 1 ? "suggestion was" : "suggestions were"} left out for mentioning something that isn't on your resume.</p>` : "");
    $("k-all").hidden = !kit.ideas.some((x) => !x.on);
  }
  function editor() {
    $("k-doc").innerHTML = kit.blocks.map((b) => `<div class="d-${b.type}"><span contenteditable="plaintext-only" role="textbox" aria-label="${esc(b.type)}" data-b="${esc(b.id)}">${esc(b.text)}</span>${b.right ? `<span class="rt">${esc(b.right)}</span>` : ""}</div>`).join("");
  }
  function warn() {
    const extra = kit.letter ? ResumeFile.invented(report.blocks.map((b) => b.text + " " + b.right).join("\n"), kit.letter, `${kit.note}\n${row.job.title}\n${row.job.company}`) : [];
    $("k-warn").textContent = extra.length ? `Check before sending: the letter mentions ${extra.join(", ")}, which isn't on your resume.` : "";
    $("k-words").textContent = kit.letter ? kit.letter.trim().split(/\s+/).length + " words" : "";
    for (const id of ["k-copy", "k-letter-pdf"]) $(id).hidden = !kit.letter;
  }
  async function openKit(i) {
    row = report.jobs[i]; const j = row.job, held = await Backend.kit(j), miss = lacks(row);
    kit = held ? { blocks: held.blocks, letter: held.letter || "", note: held.note || "", ideas: held.ideas || [] } : { blocks: structuredClone(report.blocks), letter: "", note: "", ideas: [] };
    if (!held) kit.ideas = basics();
    const mark = { strong: "Shown", partial: "Close", missing: "Not shown" }, can = Backend.canWrite();
    $("k-body").innerHTML = `<button class="link" id="k-back">Back to my jobs</button><h2 class="kt">${title(j)}</h2><p class="who">${facts(j)}</p>
<div class="two"><section><h2>What this job asks for</h2>${row.evidence.map((e) => `<div class="ev ${e.status}"><b>${mark[e.status]}</b><p>${esc(e.text)}${e.line ? `<small>Your line: ${esc(e.line.length > 130 ? e.line.slice(0, 130).replace(/\s+\S*$/, "") + "…" : e.line)}</small>` : ""}</p></div>`).join("") || `<p class="note">The ad doesn't list its requirements. Open it to read more.</p>`}
${miss.length ? `<p><b>Not on your resume:</b> ${esc(miss.join(", "))}. Add them only if you've really used them.</p>` : ""}${row.prove.length ? `<p><b>Listed but not shown:</b> ${esc(row.prove.join(", "))}. If you used ${row.prove.length > 1 ? "them" : "it"} in a job or project, say so in that bullet.</p>` : ""}</section>
<section class="stick"><h2>Suggested changes</h2><div class="row"><button class="btn hot" id="k-ai"${can ? "" : " hidden"}>Suggest rewrites with AI</button><button class="btn" id="k-all">Use all</button></div>${can ? "" : `<p class="note">AI writing isn't available here, so these are the built-in suggestions.</p>`}<p class="wait" id="k-wait" hidden><i></i>Writing suggestions. This can take a minute…</p><div id="k-ideas"></div></section></div>
<section class="sheet"><div class="tools"><h2>Your resume for this job</h2><button class="btn" id="k-reset">Start again</button><button class="btn hot" id="k-pdf">Save resume as PDF</button></div><p class="note">Click any line to edit it. Changes save by themselves, and your original resume stays as it was.</p><div class="doc" id="k-doc"></div></section>
<section><div class="tools"><h2>Cover letter</h2><span class="note" id="k-words"></span></div>${can ? `<label for="k-note">Anything it should mention? <span class="note">Optional, such as why you like this company</span></label><input id="k-note" class="in" maxlength="1000" value="${esc(kit.note)}"><div class="row"><button class="btn hot" id="k-write">${kit.letter ? "Write it again" : "Write my cover letter"}</button></div>` : `<p class="note">Write your letter here and save it as a PDF.</p>`}<p class="wait" id="k-wait2" hidden><i></i>Writing your letter. This can take a minute…</p>
<textarea id="k-letter" class="in" rows="16" maxlength="8000" aria-label="Cover letter">${esc(kit.letter)}</textarea><p class="err" id="k-warn"></p><div class="row"><button class="btn" id="k-copy">Copy</button><button class="btn hot" id="k-letter-pdf">Save letter as PDF</button></div></section>
<section class="done"><h2>Ready?</h2><p>Read both once more, then upload them with your application.</p><div class="row">${/^https:\/\//.test(j.url || "") ? `<a class="btn hot" href="${esc(j.url)}" target="_blank" rel="noopener">Open the job ad</a>` : ""}<button class="btn" id="k-applied">Mark as applied</button></div></section>`;
    ideas(); editor(); warn(); App.view("kit"); scrollTo(0, 0);
  }
  async function work(waitId, btn, fn) {
    if (busy) return say("One thing at a time. The last request is still running.");
    const mine = kit; busy = true; $(waitId).hidden = false; $(btn).disabled = true; say("");
    try { await fn(mine); } catch (e) { say(e.message); if (e.status === 401) needUser(() => {}); }
    finally { busy = false; if (kit === mine) { $(waitId).hidden = true; $(btn).disabled = false; } }
  }
  const suggest = () => work("k-wait", "k-ai", async (k) => {
    const got = await Backend.suggest(row.job, k.blocks); if (kit !== k) return;
    const known = report.blocks.map((b) => b.text + " " + b.right).join("\n"); let bad = 0; const fresh = [];
    for (const c of got) {
      const b = k.blocks.find((x) => x.id === c.id && ["bullet", "text", "sub"].includes(x.type)); const text = c.text.replace(/\s+/g, " ").trim();
      if (!b || !text || text === b.text || text.length > 600 || fresh.some((f) => f.id === c.id)) continue;
      if (ResumeFile.invented(b.text, text, known).length) { bad++; continue; }
      fresh.push({ kind: "ai", id: c.id, text, why: c.why, on: false });
    }
    k.ideas = [...k.ideas.filter((x) => x.on || x.kind !== "ai"), ...fresh.filter((f) => !k.ideas.some((x) => x.on && x.kind === "ai" && x.id === f.id))]; k.dropped = bad;
    if (!fresh.length) say("No useful rewrites came back this time. Try again."); keep(); ideas();
  });
  const write = () => work("k-wait2", "k-write", async (k) => { const t = await Backend.letter(row.job, k.blocks, k.note); if (kit !== k) return; k.letter = t.replace(/\s*\u2014\s*/g, ", "); $("k-letter").value = k.letter; $("k-write").textContent = "Write it again"; keep(); warn(); });
  const fname = (what) => `${kit.blocks.find((b) => b.type === "name")?.text || "My"} ${row.job.company} ${what}`.replace(/[^\p{L}\p{N} ._-]/gu, "").replace(/\s+/g, " ").trim().slice(0, 90) + ".pdf";
  const save = (b, make, name) => guard(async () => { b.disabled = true; try { await Backend.download(name, await make()); } catch (e) { throw new Error(e.code === "declined" || e.name === "AbortError" ? "The file wasn't saved." : e.message || "The file couldn't be saved."); } finally { b.disabled = false; } });

  // ---- events ---------------------------------------------------------------
  const R = $("v-resume");
  R.addEventListener("change", (e) => { if (e.target.id === "file") take(e.target.files[0]); if (e.target.id === "r-age") { age = +e.target.value; const left = report.jobs.filter((r) => App.within(r.job, age)); if (left.length && !left.some((r) => r.verdict === tab)) tab = left[0].verdict; draw(); $("r-age").focus(); } if (e.target.id === "lvl") guard(() => load(e.target.value)); });
  R.addEventListener("dragover", (e) => { if ($("drop")) { e.preventDefault(); $("drop").classList.add("over"); } });
  R.addEventListener("dragleave", () => $("drop")?.classList.remove("over"));
  R.addEventListener("drop", (e) => { if ($("drop")) { e.preventDefault(); take(e.dataTransfer.files[0]); } });
  let sure = false;
  R.addEventListener("click", (e) => {
    const t = e.target.closest("button"); if (!t) return;
    if (t.dataset.tab) { tab = t.dataset.tab; draw(); }
    if (t.dataset.kit) guard(() => openKit(+t.dataset.kit));
    if (t.id === "paste-go") { const v = $("paste").value.trim(); v.length < 200 ? say("Paste your whole resume, not just a line or two.") : use("Pasted resume", v); }
    if (t.id === "r-new") empty();
    if (t.id === "r-del") { if (!sure) { sure = true; t.textContent = "Delete for good?"; return; } sure = false; guard(async () => { await Backend.dropResume(); report = null; App.fits = new Map(); empty(); say("Your resume and everything written from it has been deleted."); }); }
  });
  const K = $("v-kit");
  K.addEventListener("input", (e) => {
    if (e.target.dataset.b) { kit.blocks.find((b) => b.id === e.target.dataset.b).text = e.target.textContent.replace(/\s+/g, " "); keep(); }
    if (e.target.id === "k-letter") { kit.letter = e.target.value; keep(); warn(); }
    if (e.target.id === "k-note") { kit.note = e.target.value; keep(); }
  });
  K.addEventListener("keydown", (e) => { if (e.target.dataset.b && e.key === "Enter") { e.preventDefault(); e.target.blur(); } });
  K.addEventListener("click", (e) => {
    const t = e.target.closest("button"); if (!t) return;
    if (t.dataset.idea) return toggle(+t.dataset.idea);
    ({
      "k-back": () => App.view("resume"), "k-ai": suggest, "k-write": write,
      "k-all": () => { for (let i = 0; i < kit.ideas.length; i++) if (!kit.ideas[i].on) toggle(i); },
      "k-reset": () => { kit.blocks = structuredClone(report.blocks); kit.ideas = basics(); kit.dropped = 0; keep(); ideas(); editor(); },
      "k-pdf": () => save(t, () => ResumeFile.resume(kit.blocks.filter((b) => b.text.trim())), fname("Resume")),
      "k-letter-pdf": () => save(t, () => ResumeFile.letter(kit.letter, kit.blocks), fname("Cover Letter")),
      "k-copy": () => navigator.clipboard.writeText(kit.letter).then(() => { t.textContent = "Copied"; }, () => { $("k-letter").select(); say("Press Command C or Control C to copy."); }),
      "k-applied": () => guard(async () => { await Backend.save(row.job, "applied"); t.textContent = "Marked as applied"; await App.loadSaved(); }),
    })[t.id]?.();
  });
  App.onResume = () => { if (report) draw(); else guard(() => load()); };
  App.resetResume = () => { report = null; round++; App.fits = new Map(); };
}
