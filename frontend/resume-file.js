// Reads a resume file in the browser and makes PDFs. The original file never leaves this device.
const ResumeFile = (() => {
  const CDN = "https://cdn.jsdelivr.net/npm/";
  const once = {};
  const script = (path) => (once[path] ??= new Promise((ok, no) => { const s = document.createElement("script"); s.src = CDN + path; s.onload = ok; s.onerror = () => { delete once[path]; no(new Error("Couldn't load the file reader. Check your connection, or paste your resume instead.")); }; document.head.append(s); }));

  async function pdf(data) {
    await script("pdfjs-dist@3.11.174/build/pdf.min.js"); await script("pdfjs-dist@3.11.174/build/pdf.worker.min.js");
    const doc = await pdfjsLib.getDocument({ data, isEvalSupported: false }).promise, out = [];
    for (let n = 1; n <= Math.min(doc.numPages, 8); n++) {
      const items = (await (await doc.getPage(n)).getTextContent()).items.filter((i) => i.str);
      const rows = [];
      for (const i of items) {
        const [, , , , x, y] = i.transform, h = i.height || 10, row = rows.find((r) => Math.abs(r.y - y) < Math.max(2.5, h * 0.35));
        const cell = { x, w: i.width, h, s: i.str };
        row ? row.cells.push(cell) : rows.push({ y, cells: [cell] });
      }
      rows.sort((a, b) => b.y - a.y);
      let last = null;
      for (const r of rows) {
        r.cells.sort((a, b) => a.x - b.x);
        let s = "", end = null;
        for (const c of r.cells) {
          if (!c.s.trim() && c.w > c.h * 2.5) continue;
          const gap = end === null ? 0 : c.x - end;
          s += (gap > c.h * 2.5 && s.trim() ? "\t" : gap > c.h * 0.15 && !/\s$/.test(s) && !/^\s/.test(c.s) ? " " : "") + c.s; end = c.x + c.w;
        }
        if (!s.trim()) continue;
        if (last !== null && last - r.y > (r.cells[0].h || 10) * 2.1) out.push("");
        out.push(s.trim()); last = r.y;
      }
    }
    return out.join("\n");
  }
  async function docx(data) {
    await script("mammoth@1.8.0/mammoth.browser.min.js");
    const html = (await mammoth.convertToHtml({ arrayBuffer: data })).value, d = new DOMParser().parseFromString(html.replace(/<br\s*\/?>/g, "\n"), "text/html"), out = [];
    for (const e of d.body.querySelectorAll("p,li,h1,h2,h3,h4,h5,h6")) { if (e.querySelector("p,li")) continue; const t = e.textContent.trim(); if (t) out.push((e.closest("li") ? "• " : "") + t); }
    return out.join("\n");
  }
  async function read(file) {
    if (file.size > 5e6) throw new Error("That file is over 5 MB. Try a smaller one.");
    const kind = file.name.toLowerCase().split(".").pop();
    if (!["pdf", "docx", "txt"].includes(kind)) throw new Error("Use a PDF, Word (.docx) or text file.");
    let text;
    try { text = kind === "txt" ? await file.text() : await (kind === "pdf" ? pdf : docx)(await file.arrayBuffer()); }
    catch (e) { throw new Error(/file reader/.test(e.message) ? e.message : "That file couldn't be opened. It may be locked or damaged."); }
    if (text.replace(/\s/g, "").length < 80) throw new Error("No text was found. If it's a scan or a picture, paste the text instead.");
    return text.slice(0, 40000);
  }

  // The built-in PDF fonts only cover Western European characters.
  const safe = (s) => s.replace(/[\u2192\u2794]/g, "->").replace(/\u00a0/g, " ").replace(/[^\x20-\x7e\xa1-\xff\u2013\u2014\u2018\u2019\u201c\u201d\u2022\u2026\u20ac]/g, "");
  const load = () => script("jspdf@2.5.2/dist/jspdf.umd.min.js");

  function layout(blocks, size, gap, M = 46) {
    const d = new jspdf.jsPDF({ unit: "pt", format: "a4" }), W = d.internal.pageSize.getWidth(), H = d.internal.pageSize.getHeight(), lh = size * 1.25;
    let y = M + 4;
    const font = (style, s = size) => { d.setFont("helvetica", style); d.setFontSize(s); }, room = (h) => { if (y + h > H - 30) { d.addPage(); y = 48; } };
    const para = (t, x, w, align) => { for (const l of d.splitTextToSize(safe(t), w)) { room(lh); d.text(l, align === "center" ? W / 2 : x, y, align ? { align } : undefined); y += lh; } };
    blocks.forEach((b, i) => {
      const next = blocks[i + 1];
      if (b.type === "name") { font("bold", 19); d.setTextColor(27, 63, 148); d.text(safe(b.text), W / 2, y, { align: "center" }); d.setTextColor(20); y += 17; return; }
      if (b.type === "contact") { font("normal"); para(b.text + (b.right ? "  " + b.right : ""), M, W - 2 * M, "center"); return; }
      if (b.type === "section") { room(lh * 4); y += gap * 1.6; font("bold", size + 2); d.setTextColor(27, 63, 148); d.text(safe(b.text), M, y); d.setTextColor(20); d.setDrawColor(27, 63, 148); d.setLineWidth(0.6); d.line(M, y + 4, W - M, y + 4); y += lh + 5; return; }
      if (b.type === "head" || (b.type === "text" && b.right)) {
        if (b.type === "head") { room(lh * 3); if (blocks[i - 1]?.type !== "section") y += gap * 0.6; }
        font("normal"); const rw = b.right ? d.getTextWidth(safe(b.right)) + 12 : 0, y0 = y; if (b.right) d.text(safe(b.right), W - M, y0, { align: "right" });
        font("bold"); para(b.text, M, W - 2 * M - rw); return;
      }
      if (b.type === "sub") { font("italic"); para(b.text, M, W - 2 * M); y += 1; return; }
      if (b.type === "bullet") { font("normal"); room(lh); d.text("\u2022", M + 2, y); para(b.text, M + 13, W - 2 * M - 13); y += gap * 0.18; return; }
      const label = b.text.match(/^([A-Z][\w &/]{1,24}:)\s+(.*)$/); font("normal");
      if (label) {
        font("bold"); const lw = d.getTextWidth(label[1] + " "); room(lh); d.text(safe(label[1]), M, y); font("normal");
        const first = d.splitTextToSize(safe(label[2]), W - 2 * M - lw)[0]; d.text(first, M + lw, y); y += lh; const rest = safe(label[2]).slice(first.length).trim(); if (rest) para(rest, M, W - 2 * M);
      } else para(b.text, M, W - 2 * M);
      if (next?.type === "text") y += gap * 0.18;
    });
    return d;
  }
  async function resume(blocks) {
    await load(); let d;
    // Tighten a little to fit one page; otherwise use two comfortable pages.
    for (const [s, g, m] of [[10.5, 9], [10, 8], [10, 5.5], [9.5, 5, 40]]) { d = layout(blocks, s, g, m); if (d.getNumberOfPages() === 1) return d.output("blob"); }
    return layout(blocks, 10.5, 9).output("blob");
  }
  async function letter(text, blocks) {
    await load();
    const d = new jspdf.jsPDF({ unit: "pt", format: "a4" }), W = d.internal.pageSize.getWidth(), H = d.internal.pageSize.getHeight(), M = 64; let y = 70;
    const name = blocks.find((b) => b.type === "name")?.text || "", contact = blocks.filter((b) => b.type === "contact" && /@|\d{4}|\.com/.test(b.text)).slice(0, 2);
    d.setFont("helvetica", "bold"); d.setFontSize(17); d.setTextColor(27, 63, 148); d.text(safe(name), M, y); y += 17; d.setTextColor(70); d.setFont("helvetica", "normal"); d.setFontSize(10);
    for (const c of contact) for (const l of d.splitTextToSize(safe(c.text), W - 2 * M)) { d.text(l, M, y); y += 13; }
    d.setTextColor(20); d.setFontSize(11); y += 16; d.text(new Date().toLocaleDateString("en-AU", { day: "numeric", month: "long", year: "numeric" }), M, y); y += 28;
    for (const p of text.split("\n")) { if (!p.trim()) { y += 9; continue; } for (const l of d.splitTextToSize(safe(p.trim()), W - 2 * M)) { if (y > H - 60) { d.addPage(); y = 64; } d.text(l, M, y); y += 15.5; } }
    return d.output("blob");
  }

  // Anything the AI adds that isn't in the resume (or the person's own note) is caught here.
  function invented(before, after, known) {
    const all = (known + "\n" + before).toLowerCase(), names = (t) => Object.entries(RULES.tech).filter(([n, p]) => new RegExp(p, n === "Go" ? "" : "i").test(t)).map(([n]) => n);
    const has = names(known + "\n" + before), extra = names(after).filter((t) => !has.includes(t));
    for (const n of after.match(/\d[\d,.]*\d|\d/g) || []) if (!new RegExp(`(^|\\D)${n.replace(/[.]/g, "\\.")}(\\D|$)`).test(all)) extra.push(n);
    return [...new Set(extra)];
  }
  return { read, resume, letter, invented };
})();
